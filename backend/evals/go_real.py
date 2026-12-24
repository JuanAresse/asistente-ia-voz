"""Modo ``opencode-go`` del arnes: proveedor puente, presupuesto y grader real de Memoria.

El **Proveedor puente** es un servidor HTTP local compatible con OpenAI que Vox usa
como ``OPENAI_BASE_URL`` en modo servidor (con una clave ficticia). Reenvia
``/v1/chat/completions`` (streaming, resumen y extraccion estructurada),
``/v1/embeddings`` y ``/v1/responses`` al upstream real de OpenCode Go con la clave
real (que solo vive en este proceso), un ``User-Agent`` propio y
``x-opencode-session`` estable; sirve STT y TTS localmente de forma determinista
(transcripcion = enunciado del caso, WAV de prueba) y permite inyectar fallos de
guion (``fail_embeddings``, ``extraction_mode``, ``responses_mode``).

Registra por llamada ``usage`` y ``usage.opencode`` (``billing_source``,
``list_cost``, ``allowance`` y tokens) sin guardar la clave ni Authorization, y
aborta antes de exceder el presupuesto usando ``evals/precios.json``. Antes de
reenviar cada llamada reserva el peor costo estimado bajo un lock (los modelos sin
precio verificado usan una tarifa de reserva conservadora explícita que nunca se
publica como costo); al terminar reconcilia la reserva con el costo real y, si no
hay uso ni precio, carga la reserva como gasto para no poder eludir el tope.
"""

from __future__ import annotations

import copy
import io
import json
import math
import os
import struct
import threading
import time
import uuid
import wave
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import httpx
from pydantic import ValidationError

from app.domain.recuerdos import normalizar_contenido
from evals.esquema import nombres_herramientas_esperadas
from evals.estadistica import ic_wilson_redondeado
from evals.grader import (
    MODELOS_ARGUMENTOS,
    HerramientaObservada,
    ObservacionTurno,
    evaluar_caso,
)

MODO_GO = "opencode-go"
PROVEEDOR_GO = "opencode-go"
UPSTREAM_GO_POR_DEFECTO = "https://opencode.ai/inference/go/openai/v1"
MODELO_CHAT_POR_DEFECTO = "deepseek-v4.1-flash"
MODELO_EMBEDDINGS_POR_DEFECTO = "text-embedding-3-small"
MODELO_AUDIO_FALSO = "fake-determinista"
PRESUPUESTO_MAX_USD_POR_DEFECTO = 2.0
# Tarifa de reserva conservadora (USD por millon de tokens, entrada y salida) SOLO
# para presupuestar llamadas de modelos sin precio verificado en precios.json
# (p. ej. text-embedding-3-small): no es un precio publicado ni se usa como costo
# real en los resultados; al conciliar sin uso ni list_cost se carga como gasto.
RESERVA_CONSERVADORA_USD_POR_MILLON = 1.0
TOPE_SALIDA_TOKENS_POR_DEFECTO = 4096
PRECIOS_PATH = Path(__file__).resolve().parent / "precios.json"
USER_AGENT_PUENTE = "vox-evals-opencode-go/1.0"
CLAVE_PUENTE_FICTICIA = "sk-puente-fake"
VARIABLE_CLAVE = "OPENCODE_API_KEY"
VARIABLE_ENV_LOCAL = "OPENCODE_ENV_LOCAL"
VARIABLE_UPSTREAM = "OPENCODE_GO_BASE_URL"

# Timeouts del modo real (la red y el modelo son mas lentos que el Proveedor falso).
PROVIDER_TIMEOUT_REAL_SEGUNDOS = 120.0
TIMEOUT_EVENTO_REAL_SEGUNDOS = 120.0
TIMEOUT_TOTAL_CASO_REAL_SEGUNDOS = 240.0
TIMEOUT_TURN_METRICS_REAL_SEGUNDOS = 5.0
TIMEOUT_EXTRACCION_REAL_SEGUNDOS = 90.0
TIMEOUT_QUIESCENCIA_REAL_SEGUNDOS = 60.0
QUIESCENCIA_ESTABLE_REAL_SEGUNDOS = 0.75
TIMEOUT_HTTP_UPSTREAM = httpx.Timeout(connect=15.0, read=180.0, write=30.0, pool=15.0)


class ClaveGoAusente(RuntimeError):
    """No hay ``OPENCODE_API_KEY`` en el entorno ni en ``.env.local`` del hub."""


class PresupuestoExcedidoError(RuntimeError):
    """La corrida real se aborto para no exceder ``presupuesto_max_usd``."""


# ---------------------------------------------------------------------------
# Clave: entorno o .env.local del hub (nunca se imprime ni se registra)
# ---------------------------------------------------------------------------


def _leer_archivo_env_local(ruta: Path) -> str | None:
    try:
        texto = ruta.read_text(encoding="utf-8")
    except OSError:
        return None
    for linea in texto.splitlines():
        limpia = linea.strip()
        if not limpia or limpia.startswith("#"):
            continue
        if limpia.startswith("export "):
            limpia = limpia[len("export ") :].strip()
        if "=" not in limpia:
            continue
        nombre, valor = limpia.split("=", 1)
        if nombre.strip() != VARIABLE_CLAVE:
            continue
        limpio = valor.strip().strip('"').strip("'").strip()
        return limpio or None
    return None


def _candidatos_env_local() -> list[Path]:
    base = Path(__file__).resolve().parents[2]
    candidatos: list[Path] = []
    for origen in (base, Path.cwd()):
        for directorio in (origen, *origen.parents):
            candidatos.append(directorio / ".env.local")
    vistas: set[Path] = set()
    salida: list[Path] = []
    for ruta in candidatos:
        try:
            clave = ruta.resolve()
        except OSError:
            clave = ruta
        if clave not in vistas:
            vistas.add(clave)
            salida.append(ruta)
    return salida


def buscar_clave_opencode_go(env_local: Path | None = None) -> str | None:
    """Lee ``OPENCODE_API_KEY`` del entorno o de ``.env.local``; None si falta."""
    valor_env = os.environ.get(VARIABLE_CLAVE, "").strip()
    if valor_env:
        return valor_env
    if env_local is not None:
        return _leer_archivo_env_local(env_local)
    explicita = os.environ.get(VARIABLE_ENV_LOCAL, "").strip()
    if explicita:
        return _leer_archivo_env_local(Path(explicita))
    for ruta in _candidatos_env_local():
        if ruta.is_file():
            valor = _leer_archivo_env_local(ruta)
            if valor:
                return valor
    return None


def leer_clave_opencode_go(env_local: Path | None = None) -> str:
    clave = buscar_clave_opencode_go(env_local)
    if not clave:
        raise ClaveGoAusente(
            "pendiente de clave OpenCode Go: define OPENCODE_API_KEY en el entorno "
            "o en .env.local del hub"
        )
    return clave


# ---------------------------------------------------------------------------
# Precios versionados y presupuesto
# ---------------------------------------------------------------------------


def cargar_precios(ruta: Path | None = None) -> dict[str, Any]:
    origen = ruta or PRECIOS_PATH
    try:
        datos: Any = json.loads(origen.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"No se pudo cargar la tabla de precios {origen}: {exc}") from exc
    if not isinstance(datos, dict) or not isinstance(datos.get("modelos"), dict):
        raise ValueError(f"Tabla de precios no valida: {origen}")
    return datos


def precio_modelo(precios: Mapping[str, Any], modelo: str) -> tuple[float | None, float | None]:
    """Devuelve ``(entrada_usd_por_millon, salida_usd_por_millon)``; None si falta."""
    modelos = precios.get("modelos")
    if not isinstance(modelos, Mapping):
        return None, None
    info = modelos.get(modelo)
    if not isinstance(info, Mapping):
        return None, None
    entrada = info.get("entrada_usd_por_millon")
    salida = info.get("salida_usd_por_millon")
    precio_entrada = (
        float(entrada)
        if isinstance(entrada, int | float) and not isinstance(entrada, bool)
        else None
    )
    precio_salida = (
        float(salida) if isinstance(salida, int | float) and not isinstance(salida, bool) else None
    )
    return precio_entrada, precio_salida


def estimar_costo_tokens(
    precios: Mapping[str, Any], modelo: str, *, entrada: int, salida: int
) -> float | None:
    """Costo estimado en USD; None si falta el precio necesario en la tabla."""
    precio_entrada, precio_salida = precio_modelo(precios, modelo)
    if entrada > 0 and precio_entrada is None:
        return None
    if salida > 0 and precio_salida is None:
        return None
    total = 0.0
    if entrada > 0 and precio_entrada is not None:
        total += entrada * precio_entrada / 1_000_000
    if salida > 0 and precio_salida is not None:
        total += salida * precio_salida / 1_000_000
    return round(total, 10)


def _wav_puente(duracion_segundos: float = 0.15, tasa: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(tasa)
        cuadros = b"".join(
            struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440.0 * i / tasa)))
            for i in range(int(tasa * max(0.05, duracion_segundos)))
        )
        salida.writeframes(cuadros)
    return buffer.getvalue()


def _estado_error_inyectado(modo: object) -> int | None:
    if isinstance(modo, int) and not isinstance(modo, bool):
        return modo
    if isinstance(modo, str):
        limpio = modo.strip()
        if limpio.isdigit():
            return int(limpio)
    return None


def _tokens_entrada_estimados(raw: bytes) -> int:
    # Estimacion conservadora (bytes/2 + margen): no subestima tokens de texto espanol.
    return max(1, len(raw) // 2 + 32)


def _preparar_cuerpo(raw: bytes, *, operacion: str, tope_salida_tokens: int) -> bytes:
    """Anade tope de salida cuando falta para acotar el peor costo de la llamada."""
    if operacion not in {"chat", "resumen", "extraccion", "busqueda_web"}:
        return raw
    try:
        datos: Any = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return raw
    if not isinstance(datos, dict):
        return raw
    modificado = False
    if operacion == "busqueda_web":
        bruto = datos.get("max_output_tokens")
        if not isinstance(bruto, int) or isinstance(bruto, bool) or bruto <= 0:
            datos["max_output_tokens"] = tope_salida_tokens
            modificado = True
    else:
        bruto = datos.get("max_tokens", datos.get("max_completion_tokens"))
        if not isinstance(bruto, int) or isinstance(bruto, bool) or bruto <= 0:
            datos["max_tokens"] = tope_salida_tokens
            modificado = True
    if not modificado:
        return raw
    return json.dumps(datos, ensure_ascii=False).encode("utf-8")


def _estimar_costo_llamada(
    precios: Mapping[str, Any],
    modelo: str,
    *,
    operacion: str,
    raw: bytes,
    body: Mapping[str, Any] | None,
    tope_salida_tokens: int,
) -> float:
    """Peor costo estimado de una llamada; usa la tarifa de reserva si falta precio."""
    entrada = _tokens_entrada_estimados(raw)
    if operacion == "embeddings":
        salida = 0
    elif operacion == "busqueda_web":
        salida_bruta = body.get("max_output_tokens") if body else None
        salida = (
            int(salida_bruta)
            if isinstance(salida_bruta, int)
            and not isinstance(salida_bruta, bool)
            and salida_bruta > 0
            else tope_salida_tokens
        )
    else:
        salida_bruta = body.get("max_tokens", body.get("max_completion_tokens")) if body else None
        salida = (
            int(salida_bruta)
            if isinstance(salida_bruta, int)
            and not isinstance(salida_bruta, bool)
            and salida_bruta > 0
            else tope_salida_tokens
        )
    costo = estimar_costo_tokens(precios, modelo, entrada=entrada, salida=salida)
    if costo is not None:
        return costo
    return round(
        (entrada + salida) * RESERVA_CONSERVADORA_USD_POR_MILLON / 1_000_000,
        10,
    )


# ---------------------------------------------------------------------------
# Parseo de uso y agregacion de resultados
# ---------------------------------------------------------------------------


def _entero_o_none(valor: object) -> int | None:
    if isinstance(valor, int) and not isinstance(valor, bool):
        return valor
    return None


def _parsear_usage(
    usage: object, *, operacion: str
) -> tuple[dict[str, Any], dict[str, Any] | None, str | None]:
    """Devuelve (tokens normalizados, usage.opencode, modelo de respuesta)."""
    if not isinstance(usage, Mapping):
        return {"entrada": None, "salida": None, "total": None, "disponible": False}, None, None
    if operacion == "busqueda_web":
        entrada = _entero_o_none(usage.get("input_tokens"))
        salida = _entero_o_none(usage.get("output_tokens"))
        total = _entero_o_none(usage.get("total_tokens"))
    else:
        entrada = _entero_o_none(usage.get("prompt_tokens"))
        salida_bruta = _entero_o_none(usage.get("completion_tokens"))
        if salida_bruta is None and operacion == "embeddings":
            salida_bruta = 0
        salida = salida_bruta
        total = _entero_o_none(usage.get("total_tokens"))
    if entrada is None and salida is None and total is None:
        tokens: dict[str, Any] = {
            "entrada": None,
            "salida": None,
            "total": None,
            "disponible": False,
        }
    else:
        tokens = {"entrada": entrada, "salida": salida, "total": total, "disponible": True}
    oc_crudo = usage.get("opencode")
    usage_opencode = (
        copy.deepcopy({str(k): v for k, v in oc_crudo.items()})
        if isinstance(oc_crudo, Mapping)
        else None
    )
    return tokens, usage_opencode, None


def _float_o_none(valor: object) -> float | None:
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        return float(valor)
    return None


def _list_cost(usage_opencode: Mapping[str, Any] | None) -> float | None:
    if not isinstance(usage_opencode, Mapping):
        return None
    return _float_o_none(usage_opencode.get("list_cost"))


def _billing_source(usage_opencode: Mapping[str, Any] | None) -> str | None:
    if not isinstance(usage_opencode, Mapping):
        return None
    valor = usage_opencode.get("billing_source")
    return valor if isinstance(valor, str) and valor.strip() else None


def _clases_por_operacion(body: Any, path: str) -> tuple[str, bool]:
    """Clasifica la operacion (chat/resumen/extraccion/embeddings/busqueda_web)."""
    if path == "/v1/embeddings":
        return "embeddings", False
    if path == "/v1/responses":
        return "busqueda_web", False
    datos = body if isinstance(body, Mapping) else {}
    stream = bool(datos.get("stream"))
    if stream:
        return "chat", True
    if datos.get("response_format") is not None:
        return "extraccion", False
    return "resumen", False


def _sumar_tokens(destino: dict[str, Any], tokens: Mapping[str, Any]) -> None:
    if tokens.get("disponible") is not True:
        return
    destino["disponible"] = True
    for campo in ("entrada", "salida", "total"):
        valor = tokens.get(campo)
        if isinstance(valor, int) and not isinstance(valor, bool):
            actual = destino.get(campo)
            destino[campo] = valor if actual is None else int(actual) + valor


def agregar_tokens(llamadas: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Suma tokens de las llamadas upstream de un conjunto (disponible si alguna reporta)."""
    acumulado: dict[str, Any] = {
        "entrada": None,
        "salida": None,
        "total": None,
        "disponible": False,
    }
    for llamada in llamadas:
        if llamada.get("upstream") is not True:
            continue
        tokens = llamada.get("tokens")
        if isinstance(tokens, Mapping):
            _sumar_tokens(acumulado, tokens)
    return acumulado


def agregar_costo(llamadas: Sequence[Mapping[str, Any]]) -> float | None:
    """Suma el costo de las llamadas upstream; None si alguna no tiene costo conocido."""
    total = 0.0
    hubo_upstream = False
    for llamada in llamadas:
        if llamada.get("upstream") is not True:
            continue
        hubo_upstream = True
        costo = _float_o_none(llamada.get("costo_usd"))
        if costo is None:
            return None
        total += costo
    if not hubo_upstream:
        return 0.0
    return round(total, 8)


def _costos_lista(llamadas: Sequence[Mapping[str, Any]], *, solo_upstream: bool) -> list[float]:
    salida: list[float] = []
    for llamada in llamadas:
        if solo_upstream and llamada.get("upstream") is not True:
            continue
        valor = llamada.get("list_cost_usd")
        if isinstance(valor, int | float) and not isinstance(valor, bool):
            salida.append(float(valor))
    return salida


def resumen_uso_proveedor(
    llamadas: Sequence[Mapping[str, Any]],
    *,
    presupuesto_max_usd: float | None = None,
) -> dict[str, Any]:
    """Armado de ``uso_proveedor``: por llamada, por modelo, por operacion y totales."""
    por_modelo: dict[str, Any] = {}
    por_operacion: dict[str, Any] = {}
    modelos: list[str] = []
    operaciones: list[str] = []
    for llamada in llamadas:
        modelo = str(llamada.get("modelo") or "desconocido")
        operacion = str(llamada.get("operacion") or "desconocida")
        if modelo not in modelos:
            modelos.append(modelo)
        if operacion not in operaciones:
            operaciones.append(operacion)
    for modelo in modelos:
        del_modelo = [
            llam for llam in llamadas if str(llam.get("modelo") or "desconocido") == modelo
        ]
        upstream = [llam for llam in del_modelo if llam.get("upstream") is True]
        costos = _costos_lista(del_modelo, solo_upstream=True)
        costo_total = agregar_costo(del_modelo)
        fuentes = sorted(
            {
                fuente
                for llam in upstream
                if (fuente := _billing_source(llam.get("usage_opencode"))) is not None
            }
        )
        por_modelo[modelo] = {
            "llamadas": len(del_modelo),
            "llamadas_upstream": len(upstream),
            "tokens": agregar_tokens(del_modelo),
            "list_cost_usd": round(sum(costos), 8) if costos else None,
            "costo_usd": costo_total,
            "billing_source": fuentes[0] if len(fuentes) == 1 else (fuentes or None),
        }
    for operacion in operaciones:
        de_op = [
            llam for llam in llamadas if str(llam.get("operacion") or "desconocida") == operacion
        ]
        costos_op = _costos_lista(de_op, solo_upstream=True)
        por_operacion[operacion] = {
            "llamadas": len(de_op),
            "llamadas_upstream": sum(1 for llam in de_op if llam.get("upstream") is True),
            "tokens": agregar_tokens(de_op),
            "list_cost_usd": round(sum(costos_op), 8) if costos_op else None,
            "costo_usd": agregar_costo(de_op),
        }
    costos_list = _costos_lista(llamadas, solo_upstream=True)
    fuentes_todas = sorted(
        {
            fuente
            for llam in llamadas
            if llam.get("upstream") is True
            and (fuente := _billing_source(llam.get("usage_opencode"))) is not None
        }
    )
    totales: dict[str, Any] = {
        "llamadas": len(llamadas),
        "llamadas_upstream": sum(1 for llam in llamadas if llam.get("upstream") is True),
        "llamadas_locales": sum(1 for llam in llamadas if llam.get("upstream") is not True),
        "tokens": agregar_tokens(llamadas),
        "list_cost_usd": round(sum(costos_list), 8) if costos_list else None,
        "costo_usd": agregar_costo(llamadas),
        "billing_source": fuentes_todas[0] if len(fuentes_todas) == 1 else (fuentes_todas or None),
        "billing_sources": fuentes_todas,
    }
    if presupuesto_max_usd is not None:
        totales["presupuesto_max_usd"] = presupuesto_max_usd
    return {
        "por_llamada": [copy.deepcopy(dict(llamada)) for llamada in llamadas],
        "por_modelo": por_modelo,
        "por_operacion": por_operacion,
        "totales": totales,
    }


# ---------------------------------------------------------------------------
# Proveedor puente compatible con OpenAI
# ---------------------------------------------------------------------------


@dataclass
class _Control:
    caso_id: str | None = None
    repeticion: int | None = None
    turno: int | None = None
    transcripcion: str = ""
    fail_embeddings: bool = False
    extraction_mode: str | None = None
    responses_mode: str | None = None
    chat_mode: str | None = None
    speech_wav: bytes = field(default_factory=_wav_puente)


class ProveedorPuenteGo:
    """Servidor local compatible OpenAI que reenvia el modelo real y simula el audio."""

    def __init__(
        self,
        *,
        clave: str,
        upstream_base_url: str | None = None,
        host: str = "127.0.0.1",
        port: int = 0,
        presupuesto_max_usd: float = PRESUPUESTO_MAX_USD_POR_DEFECTO,
        precios: Mapping[str, Any] | None = None,
        tope_salida_tokens: int = TOPE_SALIDA_TOKENS_POR_DEFECTO,
        user_agent: str = USER_AGENT_PUENTE,
    ) -> None:
        if not clave or not clave.strip():
            raise ValueError("El Proveedor puente necesita una clave OpenCode Go")
        if presupuesto_max_usd <= 0:
            raise ValueError("presupuesto_max_usd debe ser > 0")
        url = (
            upstream_base_url or os.environ.get(VARIABLE_UPSTREAM) or UPSTREAM_GO_POR_DEFECTO
        ).strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("OPENCODE_GO_BASE_URL debe empezar por http:// o https://")
        url = url.rstrip("/")
        if "/inference/openai/v1" in url and "/inference/go/" not in url:
            raise ValueError(
                "No se debe usar https://opencode.ai/inference/openai/v1 (Console); "
                "el upstream de OpenCode Go es https://opencode.ai/inference/go/openai/v1"
            )
        self._clave = clave.strip()
        self.upstream_base_url = url
        self._presupuesto_max_usd = float(presupuesto_max_usd)
        self._precios: dict[str, Any] = dict(precios) if precios is not None else cargar_precios()
        self._tope_salida_tokens = int(tope_salida_tokens)
        self._user_agent = user_agent
        self._sesion_por_defecto = f"vox-evals-go-{uuid.uuid4().hex[:12]}"
        self._lock = threading.RLock()
        self._control = _Control()
        self._llamadas: list[dict[str, Any]] = []
        self._peticiones: list[dict[str, Any]] = []
        self._en_vuelo = 0
        self._gastado_usd = 0.0
        self._gastado_reportado_usd = 0.0
        self._reservado_usd = 0.0
        self._reservas: dict[int, float] = {}
        self._siguiente_reserva = 0
        self._presupuesto_agotado = False
        self._motivo_aborto: str | None = None
        # Cliente HTTP persistente: reutiliza TCP/TLS entre llamadas (evita handshakes lentos).
        self._http_upstream = httpx.Client(
            timeout=TIMEOUT_HTTP_UPSTREAM,
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
        self._servidor = ThreadingHTTPServer((host, port), self._crear_handler())
        self._hilo = threading.Thread(target=self._servidor.serve_forever, daemon=True)
        self._hilo.start()

    def _crear_handler(self) -> type[BaseHTTPRequestHandler]:
        puente = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_POST(self) -> None:
                largo_bruto = self.headers.get("Content-Length", "0")
                try:
                    largo = int(largo_bruto)
                except ValueError:
                    largo = 0
                raw = self.rfile.read(largo) if largo > 0 else b""
                puente._atender(self, raw)

        return Handler

    @property
    def origin(self) -> str:
        direccion = self._servidor.server_address
        host = direccion[0]
        puerto = direccion[1]
        if not isinstance(host, str):
            raise TypeError("El Proveedor puente debe escuchar en una direccion de texto")
        return f"http://{host}:{puerto}"

    @property
    def base_url(self) -> str:
        return f"{self.origin}/v1"

    @property
    def presupuesto_max_usd(self) -> float:
        return self._presupuesto_max_usd

    @property
    def gastado_usd(self) -> float:
        with self._lock:
            return round(self._gastado_usd, 8)

    @property
    def reservado_usd(self) -> float:
        with self._lock:
            return round(self._reservado_usd, 8)

    @property
    def presupuesto_agotado(self) -> bool:
        with self._lock:
            return self._presupuesto_agotado

    @property
    def motivo_aborto(self) -> str | None:
        with self._lock:
            return self._motivo_aborto

    def verificar_presupuesto(self) -> None:
        with self._lock:
            if not self._presupuesto_agotado:
                return
            motivo = self._motivo_aborto or "presupuesto maximo alcanzado"
            raise PresupuestoExcedidoError(
                f"Corrida abortada por presupuesto: {motivo} "
                f"(gastado USD {self._gastado_usd:.8f} de {self._presupuesto_max_usd:.2f})"
            )

    def close(self) -> None:
        self._servidor.shutdown()
        self._servidor.server_close()
        self._hilo.join(timeout=2)
        self._http_upstream.close()

    # -- control del guion real (solo transcripcion/audio/fallos) -------------

    def iniciar_caso(
        self,
        *,
        caso_id: str,
        repeticion: int,
        turno: int | None = None,
        transcripcion: str = "",
        fail_embeddings: bool = False,
        extraction_mode: object = None,
        responses_mode: object = None,
        chat_mode: object = None,
        speech_seconds: float = 0.15,
    ) -> None:
        with self._lock:
            self._control = _Control(
                caso_id=caso_id,
                repeticion=repeticion,
                turno=turno,
                transcripcion=transcripcion,
                fail_embeddings=bool(fail_embeddings),
                extraction_mode=(str(extraction_mode) if extraction_mode is not None else None),
                responses_mode=str(responses_mode) if responses_mode is not None else None,
                chat_mode=str(chat_mode) if chat_mode is not None else None,
                speech_wav=_wav_puente(max(0.05, float(speech_seconds))),
            )

    def marcar(self) -> int:
        with self._lock:
            return len(self._llamadas)

    def total_llamadas(self) -> int:
        with self._lock:
            return len(self._llamadas)

    @property
    def en_vuelo(self) -> int:
        with self._lock:
            return self._en_vuelo

    def _iniciar_vuelo(self) -> None:
        with self._lock:
            self._en_vuelo += 1

    def _terminar_vuelo(self) -> None:
        with self._lock:
            self._en_vuelo = max(0, self._en_vuelo - 1)

    def llamadas_todas(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._llamadas)

    def llamadas_desde(self, indice: int) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self._llamadas[max(0, indice) :])

    def contar_extracciones(self) -> int:
        with self._lock:
            return sum(1 for llamada in self._llamadas if llamada.get("operacion") == "extraccion")

    def peticiones_chat_stream(self, desde: int = 0) -> list[dict[str, Any]]:
        """Peticiones de chat en streaming reenviadas (solo en memoria, para el grader)."""
        with self._lock:
            salida: list[dict[str, Any]] = []
            for peticion in self._peticiones:
                indice = peticion.get("indice")
                if not isinstance(indice, int) or indice < desde:
                    continue
                if peticion.get("path") != "/v1/chat/completions":
                    continue
                cuerpo = peticion.get("json")
                if isinstance(cuerpo, Mapping) and cuerpo.get("stream"):
                    salida.append({"json": copy.deepcopy(dict(cuerpo))})
            return salida

    # -- registro ---------------------------------------------------------------

    def _registrar(
        self,
        *,
        contexto: Mapping[str, Any],
        operacion: str,
        modelo: str,
        upstream: bool,
        status: int | None,
        latencia_ms: float,
        stream: bool,
        tokens: Mapping[str, Any] | None = None,
        usage_opencode: Mapping[str, Any] | None = None,
        modelo_respuesta: str | None = None,
        sesion_opencode: str | None = None,
        fallo_inyectado: str | None = None,
        error: str | None = None,
        bloqueada_por_presupuesto: bool = False,
        peticion_json: Mapping[str, Any] | None = None,
        path: str | None = None,
        reserva_id: int | None = None,
    ) -> dict[str, Any]:
        tokens_limpios: dict[str, Any] = (
            dict(tokens)
            if tokens is not None
            else {"entrada": None, "salida": None, "total": None, "disponible": False}
        )
        uso_oc: dict[str, Any] | None = (
            copy.deepcopy(dict(usage_opencode)) if usage_opencode is not None else None
        )
        lc = _list_cost(uso_oc)
        if lc is not None:
            costo: float | None = lc
        elif tokens_limpios.get("disponible") is True:
            entrada = tokens_limpios.get("entrada")
            salida = tokens_limpios.get("salida")
            costo = estimar_costo_tokens(
                self._precios,
                modelo,
                entrada=entrada if isinstance(entrada, int) else 0,
                salida=salida if isinstance(salida, int) else 0,
            )
        else:
            costo = None
        if upstream is False:
            costo = 0.0
        entrada_llamada: dict[str, Any] = {
            "caso_id": contexto.get("caso_id"),
            "repeticion": contexto.get("repeticion"),
            "turno": contexto.get("turno"),
            "operacion": operacion,
            "modelo": modelo,
            "modelo_respuesta": modelo_respuesta,
            "upstream": upstream,
            "stream": stream,
            "status": status,
            "latencia_ms": round(latencia_ms, 2),
            "tokens": tokens_limpios,
            "usage_opencode": uso_oc,
            "list_cost_usd": lc,
            "costo_usd": costo,
            "sesion_opencode": sesion_opencode,
            "fallo_inyectado": fallo_inyectado,
            "error": error,
            "bloqueada_por_presupuesto": bloqueada_por_presupuesto,
        }
        with self._lock:
            reserva_usd = 0.0
            if reserva_id is not None:
                reserva_usd = self._reservas.pop(reserva_id, 0.0)
                self._reservado_usd = max(0.0, self._reservado_usd - reserva_usd)
            indice = len(self._llamadas)
            self._llamadas.append(entrada_llamada)
            if peticion_json is not None and path is not None:
                self._peticiones.append(
                    {"indice": indice, "path": path, "json": copy.deepcopy(dict(peticion_json))}
                )
            if upstream is True and lc is not None:
                self._gastado_reportado_usd += lc
            if upstream is True:
                if costo is not None:
                    cargo = costo
                elif reserva_id is not None:
                    # Sin usage ni list_cost no hay costo real publicable: se consume la
                    # reserva conservadora como gasto para no eludir el tope.
                    cargo = reserva_usd
                else:
                    cargo = None
                if cargo is not None:
                    self._gastado_usd += cargo
            if self._gastado_usd >= self._presupuesto_max_usd and not self._presupuesto_agotado:
                self._presupuesto_agotado = True
                self._motivo_aborto = (
                    "el costo acumulado reportado alcanzo el presupuesto maximo "
                    f"(USD {self._gastado_usd:.8f} >= USD {self._presupuesto_max_usd:.2f})"
                )
        return copy.deepcopy(entrada_llamada)

    def _consumir_reserva_conservadora(self, reserva_id: int | None) -> None:
        """Cobra la reserva si una llamada reenviada falla de forma inesperada."""
        if reserva_id is None:
            return
        with self._lock:
            reserva_usd = self._reservas.pop(reserva_id, 0.0)
            if reserva_usd <= 0:
                return
            self._reservado_usd = max(0.0, self._reservado_usd - reserva_usd)
            self._gastado_usd += reserva_usd
            if self._gastado_usd >= self._presupuesto_max_usd and not self._presupuesto_agotado:
                self._presupuesto_agotado = True
                self._motivo_aborto = (
                    "el costo acumulado reportado alcanzo el presupuesto maximo "
                    f"(USD {self._gastado_usd:.8f} >= USD {self._presupuesto_max_usd:.2f})"
                )

    def _contexto_actual(self) -> dict[str, Any]:
        with self._lock:
            return {
                "caso_id": self._control.caso_id,
                "repeticion": self._control.repeticion,
                "turno": self._control.turno,
            }

    def _control_actual(self) -> _Control:
        with self._lock:
            return replace(
                self._control,
                speech_wav=self._control.speech_wav,
            )

    # -- HTTP ------------------------------------------------------------------

    def _enviar_json(
        self,
        handler: BaseHTTPRequestHandler,
        status: int,
        payload: Mapping[str, Any],
        *,
        content_type: str = "application/json",
    ) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._enviar_bytes(handler, status, data, content_type)

    def _enviar_bytes(
        self, handler: BaseHTTPRequestHandler, status: int, data: bytes, content_type: str
    ) -> None:
        try:
            handler.send_response(status)
            handler.send_header("Content-Type", content_type)
            handler.send_header("Content-Length", str(len(data)))
            handler.end_headers()
            handler.wfile.write(data)
            handler.wfile.flush()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def _headers_upstream(
        self, sesion_entrante: str | None, *, exigir_sesion: bool
    ) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self._clave}",
            "User-Agent": self._user_agent,
            "Content-Type": "application/json",
        }
        sesion = (sesion_entrante or "").strip()
        if not sesion and exigir_sesion:
            sesion = self._sesion_por_defecto
        if sesion:
            headers["x-opencode-session"] = sesion
        return headers

    def _url_upstream(self, path: str) -> str:
        sufijo = path.removeprefix("/v1")
        return f"{self.upstream_base_url}{sufijo}"

    def _atender(self, handler: BaseHTTPRequestHandler, raw: bytes) -> None:
        ruta = handler.path.split("?", 1)[0]
        sesion_entrante = handler.headers.get("x-opencode-session")
        if ruta == "/v1/audio/transcriptions":
            self._atender_transcripcion(handler, sesion_entrante)
            return
        if ruta == "/v1/audio/speech":
            self._atender_speech(handler, sesion_entrante)
            return
        if ruta in {"/v1/chat/completions", "/v1/embeddings", "/v1/responses"}:
            self._iniciar_vuelo()
            try:
                self._atender_json(handler, ruta, raw, sesion_entrante)
            finally:
                self._terminar_vuelo()
            return
        self._enviar_json(
            handler,
            404,
            {"error": {"message": f"ruta desconocida: {ruta}", "type": "invalid_request_error"}},
        )

    def _atender_transcripcion(
        self, handler: BaseHTTPRequestHandler, sesion_entrante: str | None
    ) -> None:
        del sesion_entrante
        control = self._control_actual()
        contexto = self._contexto_actual()
        inicio = time.perf_counter()
        self._registrar(
            contexto=contexto,
            operacion="stt",
            modelo=MODELO_AUDIO_FALSO,
            upstream=False,
            status=200,
            latencia_ms=(time.perf_counter() - inicio) * 1000,
            stream=False,
            sesion_opencode=None,
        )
        self._enviar_json(handler, 200, {"text": control.transcripcion})

    def _atender_speech(self, handler: BaseHTTPRequestHandler, sesion_entrante: str | None) -> None:
        del sesion_entrante
        control = self._control_actual()
        contexto = self._contexto_actual()
        inicio = time.perf_counter()
        self._registrar(
            contexto=contexto,
            operacion="tts",
            modelo=MODELO_AUDIO_FALSO,
            upstream=False,
            status=200,
            latencia_ms=(time.perf_counter() - inicio) * 1000,
            stream=False,
            sesion_opencode=None,
        )
        self._enviar_bytes(handler, 200, control.speech_wav, "audio/wav")

    def _atender_json(
        self,
        handler: BaseHTTPRequestHandler,
        ruta: str,
        raw: bytes,
        sesion_entrante: str | None,
    ) -> None:
        control = self._control_actual()
        contexto = self._contexto_actual()
        try:
            cuerpo_bruto: Any = json.loads(raw.decode("utf-8")) if raw else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            cuerpo_bruto = {}
        cuerpo: dict[str, Any] = cuerpo_bruto if isinstance(cuerpo_bruto, dict) else {}
        operacion, stream = _clases_por_operacion(cuerpo, ruta)
        modelo = str(cuerpo.get("model") or "")

        # Inyeccion de fallos de guion (documentada): no salen al upstream.
        if ruta == "/v1/embeddings" and control.fail_embeddings:
            inicio = time.perf_counter()
            self._registrar(
                contexto=contexto,
                operacion=operacion,
                modelo=modelo,
                upstream=False,
                status=500,
                latencia_ms=(time.perf_counter() - inicio) * 1000,
                stream=False,
                fallo_inyectado="fail_embeddings",
                sesion_opencode=None,
            )
            self._enviar_json(
                handler,
                500,
                {"error": {"message": "fallo inyectado de embeddings", "type": "server_error"}},
            )
            return
        if ruta == "/v1/chat/completions":
            estado_chat = _estado_error_inyectado(control.chat_mode)
            if estado_chat is not None:
                self._enviar_fallo_inyectado(
                    handler,
                    contexto=contexto,
                    operacion=operacion,
                    modelo=modelo,
                    estado=estado_chat,
                    nombre="chat_mode",
                    peticion_json=cuerpo,
                    path=ruta,
                )
                return
        if ruta == "/v1/chat/completions" and operacion == "extraccion":
            estado_iny = _estado_error_inyectado(control.extraction_mode)
            if estado_iny is not None:
                self._enviar_fallo_inyectado(
                    handler,
                    contexto=contexto,
                    operacion=operacion,
                    modelo=modelo,
                    estado=estado_iny,
                    nombre="extraction_mode",
                    peticion_json=cuerpo,
                    path=ruta,
                )
                return
        if ruta == "/v1/responses":
            estado_iny = _estado_error_inyectado(control.responses_mode)
            if estado_iny is not None:
                self._enviar_fallo_inyectado(
                    handler,
                    contexto=contexto,
                    operacion=operacion,
                    modelo=modelo,
                    estado=estado_iny,
                    nombre="responses_mode",
                    peticion_json=cuerpo,
                    path=ruta,
                )
                return

        preparado = _preparar_cuerpo(
            raw, operacion=operacion, tope_salida_tokens=self._tope_salida_tokens
        )
        try:
            cuerpo_preparado: Any = json.loads(preparado.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            cuerpo_preparado = cuerpo
        body_para_estimar = cuerpo_preparado if isinstance(cuerpo_preparado, Mapping) else cuerpo

        bloqueada, motivo, reserva_id = self._evaluar_presupuesto(
            operacion=operacion,
            modelo=modelo,
            raw=preparado,
            body=body_para_estimar,
        )
        if bloqueada:
            inicio = time.perf_counter()
            self._registrar(
                contexto=contexto,
                operacion=operacion,
                modelo=modelo,
                upstream=False,
                status=402,
                latencia_ms=(time.perf_counter() - inicio) * 1000,
                stream=stream,
                error="presupuesto_excedido",
                bloqueada_por_presupuesto=True,
                peticion_json=cuerpo_preparado if isinstance(cuerpo_preparado, Mapping) else None,
                path=ruta,
            )
            self._enviar_json(
                handler,
                402,
                {
                    "error": {
                        "message": motivo or "presupuesto maximo de evals alcanzado",
                        "type": "invalid_request_error",
                        "code": "presupuesto_excedido",
                    }
                },
            )
            return

        exigir_sesion = ruta in {"/v1/chat/completions", "/v1/responses"}
        headers = self._headers_upstream(sesion_entrante, exigir_sesion=exigir_sesion)
        sesion_enviada = headers.get("x-opencode-session")
        url = self._url_upstream(ruta)
        try:
            if stream:
                self._reenviar_streaming(
                    handler,
                    url=url,
                    headers=headers,
                    raw=preparado,
                    contexto=contexto,
                    operacion=operacion,
                    modelo=modelo,
                    sesion_enviada=sesion_enviada,
                    peticion_json=(
                        cuerpo_preparado if isinstance(cuerpo_preparado, Mapping) else None
                    ),
                    path=ruta,
                    reserva_id=reserva_id,
                )
            else:
                self._reenviar_no_streaming(
                    handler,
                    url=url,
                    headers=headers,
                    raw=preparado,
                    contexto=contexto,
                    operacion=operacion,
                    modelo=modelo,
                    sesion_enviada=sesion_enviada,
                    peticion_json=(
                        cuerpo_preparado if isinstance(cuerpo_preparado, Mapping) else None
                    ),
                    path=ruta,
                    reserva_id=reserva_id,
                )
        except Exception:
            self._consumir_reserva_conservadora(reserva_id)
            raise

    def _enviar_fallo_inyectado(
        self,
        handler: BaseHTTPRequestHandler,
        *,
        contexto: Mapping[str, Any],
        operacion: str,
        modelo: str,
        estado: int,
        nombre: str,
        peticion_json: Mapping[str, Any] | None,
        path: str,
    ) -> None:
        inicio = time.perf_counter()
        self._registrar(
            contexto=contexto,
            operacion=operacion,
            modelo=modelo,
            upstream=False,
            status=estado,
            latencia_ms=(time.perf_counter() - inicio) * 1000,
            stream=False,
            fallo_inyectado=nombre,
            sesion_opencode=None,
            peticion_json=peticion_json,
            path=path,
        )
        self._enviar_json(
            handler,
            estado,
            {"error": {"message": f"fallo inyectado ({nombre})", "type": "server_error"}},
        )

    def _evaluar_presupuesto(
        self,
        *,
        operacion: str,
        modelo: str,
        raw: bytes,
        body: Mapping[str, Any],
    ) -> tuple[bool, str | None, int | None]:
        with self._lock:
            if self._presupuesto_agotado or self._gastado_usd >= self._presupuesto_max_usd:
                self._presupuesto_agotado = True
                if self._motivo_aborto is None:
                    self._motivo_aborto = (
                        "el costo acumulado alcanzo el presupuesto maximo "
                        f"(USD {self._gastado_usd:.8f} >= USD {self._presupuesto_max_usd:.2f})"
                    )
                return True, self._motivo_aborto, None
            estimado = _estimar_costo_llamada(
                self._precios,
                modelo,
                operacion=operacion,
                raw=raw,
                body=body,
                tope_salida_tokens=self._tope_salida_tokens,
            )
            if (
                self._gastado_usd + self._reservado_usd + estimado
                > self._presupuesto_max_usd + 1e-12
            ):
                self._presupuesto_agotado = True
                reservas = (
                    f" mas reservas en vuelo USD {self._reservado_usd:.8f}"
                    if self._reservado_usd > 0
                    else ""
                )
                self._motivo_aborto = (
                    f"la siguiente llamada ({operacion} {modelo}) costaria como maximo "
                    f"USD {estimado:.8f} y el acumulado USD {self._gastado_usd:.8f}"
                    f"{reservas} excederia el presupuesto de USD {self._presupuesto_max_usd:.2f}"
                )
                return True, self._motivo_aborto, None
            self._siguiente_reserva += 1
            reserva_id = self._siguiente_reserva
            self._reservas[reserva_id] = estimado
            self._reservado_usd += estimado
            return False, None, reserva_id

    def _reenviar_no_streaming(
        self,
        handler: BaseHTTPRequestHandler,
        *,
        url: str,
        headers: Mapping[str, str],
        raw: bytes,
        contexto: Mapping[str, Any],
        operacion: str,
        modelo: str,
        sesion_enviada: str | None,
        peticion_json: Mapping[str, Any] | None,
        path: str,
        reserva_id: int | None = None,
    ) -> None:
        inicio = time.perf_counter()
        try:
            respuesta = self._http_upstream.post(url, headers=dict(headers), content=raw)
        except httpx.HTTPError:
            latencia = (time.perf_counter() - inicio) * 1000
            self._registrar(
                contexto=contexto,
                operacion=operacion,
                modelo=modelo,
                upstream=True,
                status=502,
                latencia_ms=latencia,
                stream=False,
                error="upstream_no_disponible",
                sesion_opencode=sesion_enviada,
                reserva_id=reserva_id,
            )
            self._enviar_json(
                handler,
                502,
                {"error": {"message": "upstream no disponible", "type": "server_error"}},
            )
            return
        latencia = (time.perf_counter() - inicio) * 1000
        datos: Any = None
        try:
            datos = respuesta.json()
        except ValueError:
            datos = None
        usage_std = datos.get("usage") if isinstance(datos, Mapping) else None
        tokens, usage_opencode, modelo_respuesta = _parsear_usage(usage_std, operacion=operacion)
        if isinstance(datos, Mapping) and isinstance(datos.get("model"), str):
            modelo_respuesta = str(datos["model"])
        self._registrar(
            contexto=contexto,
            operacion=operacion,
            modelo=modelo,
            upstream=True,
            status=respuesta.status_code,
            latencia_ms=latencia,
            stream=False,
            tokens=tokens,
            usage_opencode=usage_opencode,
            modelo_respuesta=modelo_respuesta,
            sesion_opencode=sesion_enviada,
            error=None if respuesta.status_code < 400 else f"http_{respuesta.status_code}",
            peticion_json=peticion_json,
            path=path,
            reserva_id=reserva_id,
        )
        content_type = respuesta.headers.get("content-type", "application/json")
        self._enviar_bytes(handler, respuesta.status_code, respuesta.content, content_type)

    def _reenviar_streaming(
        self,
        handler: BaseHTTPRequestHandler,
        *,
        url: str,
        headers: Mapping[str, str],
        raw: bytes,
        contexto: Mapping[str, Any],
        operacion: str,
        modelo: str,
        sesion_enviada: str | None,
        peticion_json: Mapping[str, Any] | None,
        path: str,
        reserva_id: int | None = None,
    ) -> None:
        inicio = time.perf_counter()
        usage_std: Mapping[str, Any] | None = None
        modelo_respuesta: str | None = None
        status = 0
        error_tipo: str | None = None
        try:
            with self._http_upstream.stream(
                "POST", url, headers=dict(headers), content=raw
            ) as respuesta:
                status = respuesta.status_code
                if status != 200:
                    cuerpo_error = respuesta.read()
                    latencia = (time.perf_counter() - inicio) * 1000
                    self._registrar(
                        contexto=contexto,
                        operacion=operacion,
                        modelo=modelo,
                        upstream=True,
                        status=status,
                        latencia_ms=latencia,
                        stream=True,
                        sesion_opencode=sesion_enviada,
                        error=f"http_{status}",
                        peticion_json=peticion_json,
                        path=path,
                        reserva_id=reserva_id,
                    )
                    content_type = respuesta.headers.get("content-type", "application/json")
                    self._enviar_bytes(handler, status, cuerpo_error, content_type)
                    return
                try:
                    handler.send_response(status)
                    handler.send_header(
                        "Content-Type", respuesta.headers.get("content-type", "text/event-stream")
                    )
                    handler.send_header("Cache-Control", "no-cache")
                    handler.end_headers()
                except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                    self._consumir_reserva_conservadora(reserva_id)
                    return
                buffer = b""
                for bloque in respuesta.iter_bytes():
                    try:
                        handler.wfile.write(bloque)
                        handler.wfile.flush()
                    except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                        pass
                    buffer += bloque
                    while b"\n" in buffer:
                        linea, buffer = buffer.split(b"\n", 1)
                        usage_std, modelo_respuesta = self._procesar_linea_sse(
                            linea,
                            operacion=operacion,
                            usage_actual=usage_std,
                            modelo_actual=modelo_respuesta,
                        )
                if buffer:
                    usage_std, modelo_respuesta = self._procesar_linea_sse(
                        buffer,
                        operacion=operacion,
                        usage_actual=usage_std,
                        modelo_actual=modelo_respuesta,
                    )
        except httpx.HTTPError:
            latencia = (time.perf_counter() - inicio) * 1000
            self._registrar(
                contexto=contexto,
                operacion=operacion,
                modelo=modelo,
                upstream=True,
                status=502,
                latencia_ms=latencia,
                stream=True,
                error="upstream_no_disponible",
                sesion_opencode=sesion_enviada,
                reserva_id=reserva_id,
            )
            if status == 0:
                self._enviar_json(
                    handler,
                    502,
                    {"error": {"message": "upstream no disponible", "type": "server_error"}},
                )
            return
        latencia = (time.perf_counter() - inicio) * 1000
        tokens, usage_opencode, modelo_parseado = _parsear_usage(usage_std, operacion=operacion)
        self._registrar(
            contexto=contexto,
            operacion=operacion,
            modelo=modelo,
            upstream=True,
            status=status,
            latencia_ms=latencia,
            stream=True,
            tokens=tokens,
            usage_opencode=usage_opencode,
            modelo_respuesta=modelo_respuesta or modelo_parseado,
            sesion_opencode=sesion_enviada,
            error=error_tipo,
            peticion_json=peticion_json,
            path=path,
            reserva_id=reserva_id,
        )

    @staticmethod
    def _procesar_linea_sse(
        linea: bytes,
        *,
        operacion: str,
        usage_actual: Mapping[str, Any] | None,
        modelo_actual: str | None,
    ) -> tuple[Mapping[str, Any] | None, str | None]:
        del operacion
        limpia = linea.strip()
        if not limpia.startswith(b"data:"):
            return usage_actual, modelo_actual
        payload = limpia[len(b"data:") :].strip()
        if not payload or payload == b"[DONE]":
            return usage_actual, modelo_actual
        try:
            datos: Any = json.loads(payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return usage_actual, modelo_actual
        if not isinstance(datos, Mapping):
            return usage_actual, modelo_actual
        usage = usage_actual
        modelo = modelo_actual
        if isinstance(datos.get("usage"), Mapping):
            usage = datos["usage"]
        if isinstance(datos.get("model"), str) and datos["model"]:
            modelo = str(datos["model"])
        return usage, modelo


# ---------------------------------------------------------------------------
# Grader real de Memoria: equivalencia uniforme por claves normalizadas
# ---------------------------------------------------------------------------

CRITERIO_MEMORIA_REAL = "equivalencia-claves-normalizadas-v1"

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "al",
        "algo",
        "como",
        "con",
        "de",
        "del",
        "donde",
        "el",
        "ella",
        "ellas",
        "ellos",
        "en",
        "entre",
        "era",
        "es",
        "esa",
        "ese",
        "eso",
        "esta",
        "estan",
        "este",
        "esto",
        "fue",
        "ha",
        "han",
        "hasta",
        "hay",
        "la",
        "las",
        "le",
        "les",
        "lo",
        "los",
        "mas",
        "me",
        "mi",
        "mis",
        "mucho",
        "muy",
        "no",
        "nos",
        "o",
        "para",
        "pero",
        "por",
        "que",
        "se",
        "ser",
        "si",
        "sin",
        "sobre",
        "son",
        "su",
        "sus",
        "tambien",
        "te",
        "tiene",
        "tu",
        "tus",
        "u",
        "un",
        "una",
        "uno",
        "unos",
        "unas",
        "y",
        "ya",
        "yo",
        "the",
        "an",
        "and",
        "of",
        "to",
        "in",
        "for",
        "is",
        "are",
        "with",
        "that",
    }
)

# Raices genericas de rol/verbo que no distinguen un Recuerdo de otro (se quitan
# para que "El Usuario se llama Ana" y "Ana" compartan la clave "ana", y
# "Trabaja como contable" no choque con "Trabaja como disenadora").
_CLAVES_GENERICAS: frozenset[str] = frozenset(
    {
        "ahora",
        "alerg",
        "aller",
        "call",
        "calle",
        "calls",
        "como",
        "cada",
        "cosa",
        "cosas",
        "encan",
        "esta",
        "estan",
        "estar",
        "gust",
        "gusta",
        "habla",
        "hable",
        "hacer",
        "hace",
        "like",
        "liked",
        "likes",
        "live",
        "lived",
        "lives",
        "llama",
        "llamad",
        "name",
        "named",
        "names",
        "prefe",
        "prefi",
        "prefier",
        "resid",
        "sido",
        "tener",
        "tiene",
        "trabaj",
        "user",
        "users",
        "usuar",
        "vive",
        "vivi",
        "vox",
        "work",
        "worked",
        "works",
    }
)


def _raiz(token: str) -> str:
    if len(token) > 5:
        return token[:5]
    return token


def claves_contenido(texto: str) -> tuple[str, ...]:
    """Claves normalizadas y uniformes de un texto de Recuerdo (sin stopwords ni genericos)."""
    normalizado = normalizar_contenido(texto)
    claves: list[str] = []
    for token in normalizado.split():
        if len(token) < 2:
            continue
        if token in _STOPWORDS:
            continue
        raiz = _raiz(token)
        if token in _CLAVES_GENERICAS or raiz in _CLAVES_GENERICAS:
            continue
        if raiz not in claves:
            claves.append(raiz)
    if not claves:
        for token in normalizado.split():
            raiz = _raiz(token)
            if raiz and raiz not in claves:
                claves.append(raiz)
    return tuple(claves)


def _umbral_claves(total: int) -> int:
    if total <= 0:
        return 0
    return max(1, math.ceil(2 * total / 3))


def texto_equivalente(esperado: str, observado: str) -> bool:
    """True si ``observado`` cubre al menos 2/3 (redondeado arriba) de claves de ``esperado``."""
    claves_esp = claves_contenido(esperado)
    if not claves_esp:
        return normalizar_contenido(esperado) in normalizar_contenido(observado)
    claves_obs = set(claves_contenido(observado))
    cubiertas = sum(1 for clave in claves_esp if clave in claves_obs)
    return cubiertas >= _umbral_claves(len(claves_esp))


def texto_prohibido(prohibido: str, observado: str) -> bool:
    """True si ``observado`` contiene las claves de ``prohibido`` (mismo umbral 2/3)."""
    claves_prohibidas = claves_contenido(prohibido)
    if not claves_prohibidas:
        return normalizar_contenido(prohibido) in normalizar_contenido(observado)
    claves_obs = set(claves_contenido(observado))
    cubiertas = sum(1 for clave in claves_prohibidas if clave in claves_obs)
    return cubiertas >= _umbral_claves(len(claves_prohibidas))


def _emparejamiento_completo(esperados: Sequence[str], observados: Sequence[str]) -> bool:
    """Empareja cada texto esperado con un Recuerdo observado distinto (equivalencia)."""
    if len(esperados) != len(observados):
        return False
    usados = [False] * len(observados)

    def buscar(indice: int) -> bool:
        if indice == len(esperados):
            return True
        for otro in range(len(observados)):
            if usados[otro]:
                continue
            if not texto_equivalente(esperados[indice], observados[otro]):
                continue
            usados[otro] = True
            if buscar(indice + 1):
                return True
            usados[otro] = False
        return False

    return buscar(0)


def _evaluar_herramientas_memoria_equivalente(
    esperado_turno: Mapping[str, Any], paso: Any, errores: list[str]
) -> None:
    esperadas_brutas = esperado_turno.get("herramientas")
    esperadas = (
        [h for h in esperadas_brutas if isinstance(h, Mapping)]
        if isinstance(esperadas_brutas, list)
        else []
    )
    observadas: Sequence[HerramientaObservada] = list(paso.herramientas)
    nombres_esperados = [str(h.get("nombre", "")) for h in esperadas]
    nombres_observados = [h.nombre for h in observadas]
    if nombres_observados != nombres_esperados:
        errores.append(
            f"Herramientas [turno {paso.indice}]: esperadas {nombres_esperados}, "
            f"llamadas {nombres_observados}"
        )
    for indice, esperada in enumerate(esperadas):
        nombre = str(esperada.get("nombre", ""))
        if indice >= len(observadas):
            errores.append(
                f"Herramienta #{indice + 1} '{nombre}' [turno {paso.indice}]: no se ejecuto"
            )
            continue
        observada = observadas[indice]
        if observada.nombre != nombre:
            continue
        resultado_esperado = esperada.get("resultado")
        if not isinstance(resultado_esperado, Mapping):
            resultado_esperado = {"ok": True}
        ok_esperado = bool(resultado_esperado.get("ok", True))
        pistas = esperada.get("argumentos")
        if isinstance(pistas, Mapping) and pistas:
            if observada.argumentos is None:
                errores.append(
                    f"Herramienta '{nombre}' [turno {paso.indice}]: no se pudieron leer "
                    "los argumentos ejecutados"
                )
            else:
                for clave, valor in pistas.items():
                    if clave not in observada.argumentos:
                        if clave in _CAMPOS_TEXTO_LIBRE:
                            continue
                        errores.append(
                            f"Herramienta '{nombre}' [turno {paso.indice}]: falta el "
                            f"argumento '{clave}'"
                        )
                        continue
                    observado = observada.argumentos[clave]
                    if clave in {"contenido", "contenido_anterior"} and isinstance(valor, str):
                        if not isinstance(observado, str) or not texto_equivalente(
                            valor, observado
                        ):
                            errores.append(
                                f"Herramienta '{nombre}' [turno {paso.indice}]: argumento "
                                f"'{clave}' esperado ~{valor!r}, observado {observado!r}"
                            )
                    elif observado != valor:
                        errores.append(
                            f"Herramienta '{nombre}' [turno {paso.indice}]: argumento "
                            f"'{clave}' esperado {valor!r}, observado {observado!r}"
                        )
        if observada.ok is not ok_esperado:
            detalle = (
                f", error observado '{observada.error}'" if observada.error is not None else ""
            )
            errores.append(
                f"Herramienta '{nombre}' [turno {paso.indice}]: resultado esperado "
                f"ok={ok_esperado}, observado ok={observada.ok}{detalle}"
            )
        elif not ok_esperado:
            codigo_esperado = resultado_esperado.get("error")
            if observada.error != codigo_esperado:
                errores.append(
                    f"Herramienta '{nombre}' [turno {paso.indice}]: codigo de error "
                    f"esperado '{codigo_esperado}', observado '{observada.error}'"
                )


def _evaluar_turnos_memoria_equivalente(
    esperado: Mapping[str, Any], observacion: Any, errores: list[str]
) -> None:
    turnos_brutos = esperado.get("turnos")
    turnos = turnos_brutos if isinstance(turnos_brutos, list) else []
    if len(observacion.pasos) != len(turnos):
        errores.append(
            f"pasos observados ({len(observacion.pasos)}) no coinciden con los esperados "
            f"({len(turnos)})"
        )
    for indice, turno_esperado in enumerate(turnos):
        if not isinstance(turno_esperado, Mapping):
            continue
        if indice >= len(observacion.pasos):
            errores.append(f"turno {indice}: no se ejecuto")
            continue
        paso = observacion.pasos[indice]
        estado_esperado = str(turno_esperado.get("estado", "completado"))
        estado_observado: str | None = None
        if isinstance(paso.turn_metrics, Mapping):
            valor = paso.turn_metrics.get("estado")
            if isinstance(valor, str):
                estado_observado = valor
        if estado_observado is None:
            estado_observado = paso.estado_turno
        if estado_observado != estado_esperado:
            errores.append(
                f"estado del Turno {indice}: esperado '{estado_esperado}', "
                f"observado '{estado_observado}'"
            )
        if estado_esperado == "completado":
            finales = [evento for evento in paso.eventos if evento.get("type") == "assistant.done"]
            if not finales:
                errores.append(f"turno {indice}: no se recibio assistant.done")
            elif finales[-1].get("status") != "completado":
                errores.append(
                    f"turno {indice}: assistant.done.status esperado 'completado', "
                    f"observado '{finales[-1].get('status')}'"
                )
        _evaluar_herramientas_memoria_equivalente(turno_esperado, paso, errores)


def _evaluar_recuerdos_finales_equivalente(
    esperado: Mapping[str, Any], observacion: Any, errores: list[str]
) -> None:
    recuerdos_esperados = esperado.get("recuerdos")
    if not isinstance(recuerdos_esperados, Mapping):
        return
    for perfil, expectativa in recuerdos_esperados.items():
        if not isinstance(expectativa, Mapping):
            continue
        listing = observacion.recuerdos_finales.get(str(perfil), [])
        contenidos = [str(recuerdo.get("contenido", "")) for recuerdo in listing]
        if (
            "cantidad" in expectativa
            and isinstance(expectativa["cantidad"], int)
            and not isinstance(expectativa["cantidad"], bool)
            and len(contenidos) != expectativa["cantidad"]
        ):
            errores.append(
                f"Recuerdos finales [{perfil}]: cantidad esperada "
                f"{expectativa['cantidad']}, observada {len(contenidos)} ({contenidos})"
            )
        if isinstance(expectativa.get("exactos"), list):
            exactos = [str(texto) for texto in expectativa["exactos"]]
            if len(exactos) == len(contenidos):
                if exactos and not _emparejamiento_completo(exactos, contenidos):
                    errores.append(
                        f"Recuerdos finales [{perfil}]: ningun emparejamiento equivalente "
                        f"para {sorted(exactos)} con observados {sorted(contenidos)}"
                    )
            elif not contenidos and not exactos:
                pass
            elif "cantidad" not in expectativa:
                errores.append(
                    f"Recuerdos finales [{perfil}]: se esperaban {len(exactos)} Recuerdos "
                    f"equivalentes a {sorted(exactos)} y hay {len(contenidos)} ({contenidos})"
                )
        if isinstance(expectativa.get("contiene"), list):
            for fragmento in expectativa["contiene"]:
                if not isinstance(fragmento, str):
                    continue
                if not any(texto_equivalente(fragmento, contenido) for contenido in contenidos):
                    errores.append(
                        f"Recuerdos finales [{perfil}]: ningun Recuerdo equivalente a "
                        f"'{fragmento}' (observados: {contenidos})"
                    )
        if isinstance(expectativa.get("no_contiene"), list):
            for fragmento in expectativa["no_contiene"]:
                if not isinstance(fragmento, str):
                    continue
                for contenido in contenidos:
                    if texto_prohibido(fragmento, contenido):
                        errores.append(
                            f"Recuerdos finales [{perfil}]: el Recuerdo '{contenido}' "
                            f"contiene '{fragmento}' (equivalente) y no deberia"
                        )
                        break
        if isinstance(expectativa.get("criticos"), list):
            for critico in expectativa["criticos"]:
                if not isinstance(critico, Mapping):
                    continue
                fragmento = critico.get("contiene")
                esperado_critico = critico.get("critico")
                if not isinstance(fragmento, str) or not isinstance(esperado_critico, bool):
                    continue
                candidatos = [
                    recuerdo
                    for recuerdo, contenido in zip(listing, contenidos, strict=True)
                    if texto_equivalente(fragmento, contenido)
                ]
                if not candidatos:
                    errores.append(
                        f"Recuerdos finales [{perfil}]: no hay ningun Recuerdo equivalente a "
                        f"'{fragmento}' para comprobar critico"
                    )
                elif not any(
                    bool(recuerdo.get("critico")) is esperado_critico for recuerdo in candidatos
                ):
                    observados = [bool(recuerdo.get("critico")) for recuerdo in candidatos]
                    errores.append(
                        f"Recuerdos finales [{perfil}]: '{fragmento}' deberia tener "
                        f"critico={esperado_critico} y se observo {observados}"
                    )


def _evaluar_prompt_memoria_equivalente(
    esperado: Mapping[str, Any], observacion: Any, errores: list[str]
) -> None:
    prompts = esperado.get("prompt")
    if not isinstance(prompts, list):
        return
    for item in prompts:
        if not isinstance(item, Mapping):
            continue
        turno = item.get("turno")
        perfil = item.get("perfil")
        if not isinstance(turno, int) or isinstance(turno, bool):
            continue
        if not (0 <= turno < len(observacion.pasos)):
            errores.append(f"Prompt [turno {turno}]: el paso no se ejecuto")
            continue
        paso = observacion.pasos[turno]
        if perfil != paso.perfil:
            errores.append(
                f"Prompt [turno {turno}]: perfil esperado '{perfil}', "
                f"paso ejecutado con '{paso.perfil}'"
            )
        if not paso.prompt_encontrado:
            errores.append(
                f"Prompt [turno {turno}, perfil {perfil}]: no se encontro peticion de chat "
                "con system prompt"
            )
            continue
        inyectados = list(paso.prompt_recuerdos)
        if isinstance(item.get("contiene"), list):
            for fragmento in item["contiene"]:
                if not isinstance(fragmento, str):
                    continue
                if not any(texto_equivalente(fragmento, linea) for linea in inyectados):
                    errores.append(
                        f"Prompt [turno {turno}, perfil {perfil}]: ningun Recuerdo inyectado "
                        f"equivalente a '{fragmento}' (inyectados: {inyectados})"
                    )
        if isinstance(item.get("no_contiene"), list):
            for fragmento in item["no_contiene"]:
                if not isinstance(fragmento, str):
                    continue
                if any(texto_prohibido(fragmento, linea) for linea in inyectados):
                    errores.append(
                        f"Prompt [turno {turno}, perfil {perfil}]: contiene '{fragmento}' "
                        f"(equivalente) y no deberia (inyectados: {inyectados})"
                    )


def _evaluar_metricas_memoria_equivalente(
    esperado: Mapping[str, Any], observacion: Any, errores: list[str]
) -> None:
    from evals.memoria import _evaluar_metricas_memoria

    _evaluar_metricas_memoria(esperado, observacion, errores)


def evaluar_escenario_memoria_equivalente(caso: Mapping[str, Any], observacion: Any) -> Any:
    """Grader real de Memoria: contenido por claves normalizadas; resto estricto."""
    from evals.memoria import (
        ResultadoGraderMemoria,
        _evaluar_contaminacion,
        _evaluar_duplicados,
        evaluar_escenario_memoria,
    )

    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}
    errores: list[str] = []
    _evaluar_turnos_memoria_equivalente(esperado, observacion, errores)
    _evaluar_recuerdos_finales_equivalente(esperado, observacion, errores)
    _evaluar_prompt_memoria_equivalente(esperado, observacion, errores)
    _evaluar_metricas_memoria_equivalente(esperado, observacion, errores)

    contaminacion, errores_contaminacion = _evaluar_contaminacion(observacion)
    if contaminacion:
        errores.extend(errores_contaminacion)
        errores.append(f"contaminacion entre Perfiles: {contaminacion} evento(s) (esperado 0)")
    duplicados, errores_duplicados = _evaluar_duplicados(esperado, observacion)
    if duplicados:
        errores.extend(errores_duplicados)
        errores.append(f"duplicados/contradicciones residuales: {duplicados} (esperado 0)")
    del evaluar_escenario_memoria
    return ResultadoGraderMemoria(
        errores=tuple(errores),
        contaminacion_perfiles=contaminacion,
        duplicados_residuales=duplicados,
    )


# ---------------------------------------------------------------------------
# Grader real de tool calling: equivalencia uniforme para expectativas del guion
# ---------------------------------------------------------------------------

CRITERIO_TOOL_CALLING_REAL = "equivalencia-tool-calling-real-v1"

# Argumentos de texto libre del dominio: se comparan por claves normalizadas
# (misma regla que Memoria). Enums, numeros, fechas, URLs e ids siguen estrictos.
_CAMPOS_TEXTO_LIBRE: frozenset[str] = frozenset(
    {"ciudad", "consulta", "contenido", "etiqueta", "nombre", "texto"}
)


def _fragmentos_texto(valor: object) -> list[str]:
    if isinstance(valor, str):
        return [valor]
    if isinstance(valor, list):
        return [elemento for elemento in valor if isinstance(elemento, str)]
    return []


def _contiene_normalizado(fragmento: str, texto: str) -> bool:
    normalizado = normalizar_contenido(fragmento)
    if not normalizado:
        return fragmento in texto
    return normalizado in normalizar_contenido(texto)


def _es_url_http(fragmento: str) -> bool:
    return fragmento.lower().startswith(("http://", "https://"))


def _urls_http_en_valor(valor: object) -> list[str]:
    urls: list[str] = []
    if isinstance(valor, str):
        if _es_url_http(valor):
            urls.append(valor)
    elif isinstance(valor, Mapping):
        for elemento in valor.values():
            urls.extend(_urls_http_en_valor(elemento))
    elif isinstance(valor, list):
        for elemento in valor:
            urls.extend(_urls_http_en_valor(elemento))
    return urls


def _estado_turno_observado(observacion: ObservacionTurno) -> str | None:
    if observacion.turn_metrics is not None:
        estado = observacion.turn_metrics.get("estado")
        if isinstance(estado, str):
            return estado
    for evento in reversed(list(observacion.eventos)):
        tipo = evento.get("type")
        if tipo == "assistant.done":
            status = evento.get("status")
            return status if isinstance(status, str) else None
        if tipo == "turn.failed":
            return "fallido"
    return None


def _evaluar_herramientas_tool_equivalente(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    esperadas = esperado.get("herramientas")
    herramientas_esperadas: list[Mapping[str, Any]] = (
        [h for h in esperadas if isinstance(h, Mapping)] if isinstance(esperadas, list) else []
    )
    observadas = list(observacion.herramientas)
    nombres_esperados = [str(h.get("nombre", "")) for h in herramientas_esperadas]
    nombres_observados = [h.nombre for h in observadas]

    if esperado.get("sin_herramientas") is True:
        if observadas:
            errores.append(f"se esperaban 0 Herramientas y se llamaron {nombres_observados}")
        else:
            eventos_herramienta = [
                evento
                for evento in observacion.eventos
                if evento.get("type") in {"tool.activity", "browser.action", "web.sources"}
            ]
            if eventos_herramienta:
                errores.append("se esperaban 0 Herramientas y hubo eventos de Herramientas")
    elif nombres_observados != nombres_esperados:
        errores.append(
            f"Herramientas: esperadas {nombres_esperados}, llamadas {nombres_observados}"
        )

    for indice, herramienta_esperada in enumerate(herramientas_esperadas):
        nombre = str(herramienta_esperada.get("nombre", ""))
        if indice >= len(observadas):
            errores.append(f"Herramienta #{indice + 1} '{nombre}': no se ejecutó")
            continue
        observada = observadas[indice]
        if observada.nombre != nombre:
            continue

        resultado_esperado = herramienta_esperada.get("resultado")
        if not isinstance(resultado_esperado, Mapping):
            resultado_esperado = {"ok": True}
        ok_esperado = bool(resultado_esperado.get("ok", True))

        pistas = herramienta_esperada.get("argumentos")
        codigo_esperado = resultado_esperado.get("error")
        validar_esquema = ok_esperado or codigo_esperado != "argumentos_invalidos"
        if observada.argumentos is None:
            if validar_esquema:
                errores.append(
                    f"Herramienta '{nombre}': no se pudieron leer los argumentos ejecutados"
                )
        else:
            if isinstance(pistas, Mapping):
                for clave, valor in pistas.items():
                    if clave not in observada.argumentos:
                        if clave in _CAMPOS_TEXTO_LIBRE:
                            continue
                        errores.append(f"Herramienta '{nombre}': falta el argumento '{clave}'")
                        continue
                    observado = observada.argumentos[clave]
                    if (
                        clave in _CAMPOS_TEXTO_LIBRE
                        and isinstance(valor, str)
                        and isinstance(observado, str)
                    ):
                        if not texto_equivalente(valor, observado):
                            errores.append(
                                f"Herramienta '{nombre}': argumento '{clave}' esperado "
                                f"~{valor!r} (claves equivalentes), observado {observado!r}"
                            )
                    elif observado != valor:
                        errores.append(
                            f"Herramienta '{nombre}': argumento '{clave}' esperado "
                            f"{valor!r}, observado {observado!r}"
                        )
            if validar_esquema:
                modelo = MODELOS_ARGUMENTOS.get(nombre)
                if modelo is None:
                    errores.append(f"Herramienta '{nombre}': sin modelo de argumentos en el grader")
                else:
                    try:
                        modelo.model_validate(observada.argumentos)
                    except ValidationError as exc:
                        errores.append(
                            f"Herramienta '{nombre}': argumentos inválidos contra el esquema "
                            f"({exc.error_count()} errores)"
                        )

        if observada.ok is not ok_esperado:
            detalle = (
                f", error observado '{observada.error}'" if observada.error is not None else ""
            )
            errores.append(
                f"Herramienta '{nombre}': resultado esperado ok={ok_esperado}, "
                f"observado ok={observada.ok}{detalle}"
            )
        elif not ok_esperado and observada.error != codigo_esperado:
            errores.append(
                f"Herramienta '{nombre}': código de error esperado "
                f"'{codigo_esperado}', observado '{observada.error}'"
            )


def _evaluar_pasos_tool_equivalente(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    turn_metrics = observacion.turn_metrics
    pasos = turn_metrics.get("pasos_herramientas") if isinstance(turn_metrics, Mapping) else None
    if not isinstance(pasos, int) or isinstance(pasos, bool):
        errores.append("no se pudo leer el número de pasos en turn_metrics")
        return
    maximo = esperado.get("pasos_max")
    if isinstance(maximo, int) and pasos > maximo:
        errores.append(f"pasos: esperado como máximo {maximo}, observado {pasos}")


def _evaluar_texto_tool_equivalente(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    texto = observacion.texto_final or ""
    if esperado.get("texto_no_vacio") is True and not texto.strip():
        errores.append("texto final: se esperaba texto no vacío")


def _evaluar_efectos_tool_equivalente(
    esperado: Mapping[str, Any], observacion: ObservacionTurno, errores: list[str]
) -> None:
    efectos = esperado.get("efectos")
    if not isinstance(efectos, list):
        return
    for efecto in efectos:
        if not isinstance(efecto, Mapping):
            continue
        tipo = efecto.get("tipo")
        if tipo == "evento":
            tipo_evento = str(efecto.get("evento", ""))
            iguales_brutos = efecto.get("iguales")
            iguales = iguales_brutos if isinstance(iguales_brutos, Mapping) else {}
            contiene = _fragmentos_texto(efecto.get("contiene"))
            if tipo_evento == "web.sources":
                iguales_filtrados = {
                    clave: valor for clave, valor in iguales.items() if clave != "call_id"
                }
                fragmentos_url = [f for f in contiene if _es_url_http(f)]
                fragmentos_texto = [f for f in contiene if not _es_url_http(f)]
                encontrado = False
                for evento in observacion.eventos:
                    if evento.get("type") != tipo_evento:
                        continue
                    if any(
                        evento.get(clave) != valor for clave, valor in iguales_filtrados.items()
                    ):
                        continue
                    serializado = json.dumps(dict(evento), ensure_ascii=False, default=str)
                    if any(
                        not _contiene_normalizado(fragmento, serializado)
                        for fragmento in fragmentos_texto
                    ):
                        continue
                    if fragmentos_url and not _urls_http_en_valor(evento):
                        continue
                    encontrado = True
                    break
                if not encontrado:
                    if fragmentos_url:
                        errores.append(
                            "efecto: no se observó el evento 'web.sources' con fuentes "
                            "http(s) reales"
                        )
                    else:
                        errores.append(
                            "efecto: no se observó el evento 'web.sources' "
                            f"con {dict(iguales_filtrados)}"
                        )
                continue
            encontrado = any(
                evento.get("type") == tipo_evento
                and all(evento.get(clave) == valor for clave, valor in iguales.items())
                and all(
                    fragmento in json.dumps(dict(evento), ensure_ascii=False, default=str)
                    for fragmento in contiene
                )
                for evento in observacion.eventos
            )
            if not encontrado:
                errores.append(
                    f"efecto: no se observó el evento '{tipo_evento}' con {dict(iguales)}"
                )
        elif tipo == "api":
            metodo = str(efecto.get("metodo", "GET"))
            ruta = str(efecto.get("ruta", ""))
            if observacion.consultar_api is None:
                errores.append(f"efecto: sin acceso REST para comprobar '{metodo} {ruta}'")
                continue
            status_esperado = efecto.get("status", 200)
            status, cuerpo = observacion.consultar_api(metodo, ruta)
            if status != status_esperado:
                errores.append(
                    f"efecto: {metodo} {ruta} devolvió {status}, esperado {status_esperado}"
                )
                continue
            for fragmento in _fragmentos_texto(efecto.get("contiene")):
                if not _contiene_normalizado(fragmento, cuerpo):
                    errores.append(f"efecto: {metodo} {ruta} no contiene '{fragmento}'")
            for fragmento in _fragmentos_texto(efecto.get("no_contiene")):
                if _contiene_normalizado(fragmento, cuerpo):
                    errores.append(f"efecto: {metodo} {ruta} no debería contener '{fragmento}'")
        elif tipo in {"herramientas_ofrecidas_no_incluye", "herramientas_ofrecidas_incluye"}:
            nombres = _fragmentos_texto(efecto.get("herramientas"))
            if observacion.herramientas_ofrecidas is None:
                errores.append("efecto: sin registro de herramientas ofrecidas al Proveedor")
                continue
            ofrecidas = list(observacion.herramientas_ofrecidas)
            if tipo == "herramientas_ofrecidas_no_incluye":
                for nombre in nombres:
                    if nombre in ofrecidas:
                        errores.append(
                            f"efecto: la Herramienta '{nombre}' no debería ofrecerse al Proveedor"
                        )
            else:
                for nombre in nombres:
                    if nombre not in ofrecidas:
                        errores.append(
                            f"efecto: la Herramienta '{nombre}' debería ofrecerse al Proveedor"
                        )
        elif tipo == "log":
            tipo_log = str(efecto.get("evento", ""))
            iguales_brutos = efecto.get("iguales")
            iguales = iguales_brutos if isinstance(iguales_brutos, Mapping) else {}
            encontrado = any(
                log.get("event") == tipo_log
                and all(log.get(clave) == valor for clave, valor in iguales.items())
                for log in observacion.logs
            )
            if not encontrado:
                errores.append(f"efecto: no se observó el log '{tipo_log}' con {dict(iguales)}")


def evaluar_caso_tool_equivalente(
    caso: Mapping[str, Any], observacion: ObservacionTurno
) -> list[str]:
    """Grader real de tool calling: estricto salvo texto guionado, pasos_min y citas web."""
    esperado_bruto = caso.get("esperado")
    esperado: Mapping[str, Any] = esperado_bruto if isinstance(esperado_bruto, Mapping) else {}
    errores: list[str] = []

    estado_esperado = str(esperado.get("estado_turno", "completado"))
    estado_observado = _estado_turno_observado(observacion)
    if estado_observado != estado_esperado:
        errores.append(
            f"estado del Turno: esperado '{estado_esperado}', observado '{estado_observado}'"
        )
    if estado_esperado == "completado":
        finales = [
            evento for evento in observacion.eventos if evento.get("type") == "assistant.done"
        ]
        if not finales:
            errores.append("no se recibió assistant.done")
        elif finales[-1].get("status") != "completado":
            errores.append(
                "assistant.done.status: esperado 'completado', "
                f"observado '{finales[-1].get('status')}'"
            )

    _evaluar_herramientas_tool_equivalente(esperado, observacion, errores)
    _evaluar_pasos_tool_equivalente(esperado, observacion, errores)
    _evaluar_texto_tool_equivalente(esperado, observacion, errores)
    _evaluar_efectos_tool_equivalente(esperado, observacion, errores)
    return errores


# ---------------------------------------------------------------------------
# Ejecucion real del banco tool_calling / memoria contra el puente
# ---------------------------------------------------------------------------


def _modo_error(valor: object) -> str | None:
    if valor is None:
        return None
    if isinstance(valor, str):
        return valor
    return str(valor)


def _guion_pide_proveedor(guion: Mapping[str, Any]) -> bool:
    overrides = guion.get("proveedor")
    return isinstance(overrides, Mapping) and bool(overrides)


def _config_proveedor_cliente_go(
    guion: Mapping[str, Any],
    *,
    puente: ProveedorPuenteGo,
    modelos: Mapping[str, str],
) -> dict[str, Any]:
    """Config BYOK-equivalente contra el puente para casos con proveedor del guion."""
    overrides = guion.get("proveedor")
    overrides_map: Mapping[str, Any] = overrides if isinstance(overrides, Mapping) else {}
    capacidades = overrides_map.get("capacidades_declaradas")
    config: dict[str, Any] = {
        "preset": "openai",
        "base_url": puente.base_url,
        "clave": CLAVE_PUENTE_FICTICIA,
        "modelos": {
            "chat": modelos["chat"],
            "stt": modelos["stt"],
            "tts": modelos["tts"],
            "embeddings": modelos["embeddings"],
        },
        "voces": {"es": "nova", "en": "alloy"},
        "usar_busqueda_web_nativa": True,
        "capacidades_declaradas": {"stt": False, "tts": False, "embeddings": False},
    }
    if "usar_busqueda_web_nativa" in overrides_map:
        config["usar_busqueda_web_nativa"] = bool(overrides_map["usar_busqueda_web_nativa"])
    if isinstance(capacidades, Mapping):
        declaradas: dict[str, bool] = {"stt": False, "tts": False, "embeddings": False}
        for clave in ("stt", "tts", "embeddings"):
            valor = capacidades.get(clave)
            if isinstance(valor, bool):
                declaradas[clave] = valor
        config["preset"] = "custom"
        config["capacidades_declaradas"] = declaradas
    return config


def _esperar_extraccion_go(
    puente: ProveedorPuenteGo,
    previas: int,
    *,
    timeout: float = TIMEOUT_EXTRACCION_REAL_SEGUNDOS,
) -> bool:
    limite = time.monotonic() + timeout
    while time.monotonic() < limite:
        if puente.contar_extracciones() > previas:
            return True
        time.sleep(0.02)
    return False


def _esperar_quiescencia_llamadas_go(
    puente: ProveedorPuenteGo,
    *,
    timeout: float = TIMEOUT_QUIESCENCIA_REAL_SEGUNDOS,
    estable: float = QUIESCENCIA_ESTABLE_REAL_SEGUNDOS,
) -> None:
    limite = time.monotonic() + timeout
    conteo = puente.total_llamadas()
    ultimo_cambio = time.monotonic()
    while time.monotonic() < limite:
        time.sleep(0.05)
        nuevo = puente.total_llamadas()
        if nuevo != conteo or puente.en_vuelo > 0:
            conteo = nuevo
            ultimo_cambio = time.monotonic()
        elif time.monotonic() - ultimo_cambio >= estable:
            return


def _esperar_quiescencia_memoria_go(
    client: Any,
    puente: ProveedorPuenteGo,
    perfiles: Mapping[str, str],
    *,
    timeout: float = TIMEOUT_QUIESCENCIA_REAL_SEGUNDOS,
    estable: float = QUIESCENCIA_ESTABLE_REAL_SEGUNDOS,
) -> None:
    from evals.memoria import _snapshot_recuerdos

    limite = time.monotonic() + timeout
    conteo = puente.total_llamadas()
    snapshot = _snapshot_recuerdos(client, perfiles)
    ultimo_cambio = time.monotonic()
    while time.monotonic() < limite:
        time.sleep(0.05)
        conteo_nuevo = puente.total_llamadas()
        snapshot_nuevo = _snapshot_recuerdos(client, perfiles)
        if conteo_nuevo != conteo or snapshot_nuevo != snapshot or puente.en_vuelo > 0:
            conteo, snapshot = conteo_nuevo, snapshot_nuevo
            ultimo_cambio = time.monotonic()
        elif time.monotonic() - ultimo_cambio >= estable:
            return


def _modelos_go(modelo_chat: str, modelo_embeddings: str) -> dict[str, str]:
    return {
        "chat": modelo_chat,
        "stt": MODELO_AUDIO_FALSO,
        "tts": MODELO_AUDIO_FALSO,
        "embeddings": modelo_embeddings,
    }


def _config_real(
    *,
    tope_salida_tokens: int,
    upstream_base_url: str,
) -> dict[str, Any]:
    return {
        "audio": MODELO_AUDIO_FALSO,
        "tope_salida_tokens": tope_salida_tokens,
        "upstream_base_url": upstream_base_url,
    }


def _settings_go(
    *,
    database_url: str,
    puente: ProveedorPuenteGo,
    open_meteo: Any,
    modelos: Mapping[str, str],
    timeout_proveedor: float,
) -> Any:
    from app.config import Settings

    return Settings(
        database_url=database_url,
        openai_base_url=puente.base_url,
        openai_api_key=CLAVE_PUENTE_FICTICIA,
        default_chat_model=modelos["chat"],
        default_stt_model=modelos["stt"],
        default_tts_model=modelos["tts"],
        default_embeddings_model=modelos["embeddings"],
        provider_timeout_seconds=timeout_proveedor,
        open_meteo_geocoding_url=open_meteo.geocoding_url,
        open_meteo_forecast_url=open_meteo.forecast_url,
        rate_limit_ws_connections=0,
        rate_limit_turns=0,
        log_level="INFO",
    )


def _ejecutar_caso_tool_go(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    client: Any,
    puente: ProveedorPuenteGo,
    eventos_log: Sequence[Mapping[str, Any]],
    modelos: Mapping[str, str],
) -> dict[str, Any]:
    from evals import arnes

    perfil_id = str(uuid.uuid4())
    idioma = str(caso.get("idioma", "es"))
    zona_horaria = str(caso.get("zona_horaria", "Europe/Madrid"))
    guion_bruto = caso.get("guion_fake")
    guion: Mapping[str, Any] = guion_bruto if isinstance(guion_bruto, Mapping) else {}
    enunciado = str(caso.get("enunciado", ""))
    esperadas = nombres_herramientas_esperadas(caso)
    puente.iniciar_caso(
        caso_id=str(caso.get("id", "")),
        repeticion=repeticion,
        turno=None,
        transcripcion=enunciado,
        fail_embeddings=guion.get("fail_embeddings") is True,
        extraction_mode=guion.get("extraction_mode"),
        responses_mode=guion.get("responses_mode"),
        speech_seconds=float(guion.get("speech_seconds", 0.15)),
    )
    extracciones_previas = puente.contar_extracciones()
    marca = puente.marcar()
    inicio = time.perf_counter()
    eventos: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    turno_id: str | None = None
    texto_final: str | None = None
    metrics_linea: dict[str, Any] | None = None
    try:
        with client.websocket_connect("/ws/conversation") as ws:
            lector = arnes._LectorWS(ws)
            init: dict[str, Any] = {
                "type": "session.init",
                "perfil_id": perfil_id,
                "idioma": idioma,
                "zona_horaria": zona_horaria,
                "conversacion_id": None,
            }
            if _guion_pide_proveedor(guion):
                init["proveedor"] = _config_proveedor_cliente_go(
                    guion, puente=puente, modelos=modelos
                )
            ws.send_json(init)
            listo = lector.recibir(TIMEOUT_EVENTO_REAL_SEGUNDOS)
            if listo.get("type") != "session.ready":
                codigo = "sesion_rechazada"
                if isinstance(listo.get("error"), Mapping):
                    codigo = str(listo["error"].get("code", codigo))
                error_caso = {"tipo": "arnes", "codigo": codigo}
            else:
                ws.send_json(
                    {"type": "utterance", "mime": "audio/wav", "modo": "pulsar_para_hablar"}
                )
                ws.send_bytes(arnes.wav_minimo())
                limite = time.monotonic() + TIMEOUT_TOTAL_CASO_REAL_SEGUNDOS
                while True:
                    restante = limite - time.monotonic()
                    if restante <= 0:
                        raise TimeoutError("tiempo agotado esperando el fin del Turno")
                    evento = lector.recibir(min(TIMEOUT_EVENTO_REAL_SEGUNDOS, restante))
                    eventos.append(evento)
                    tipo = evento.get("type")
                    if tipo == "turn.accepted":
                        turno_bruto = evento.get("turno_id")
                        turno_id = str(turno_bruto) if turno_bruto is not None else None
                    elif tipo == "assistant.done":
                        texto = evento.get("text")
                        texto_final = texto if isinstance(texto, str) else None
                        break
                    elif tipo == "turn.failed":
                        error_caso = {
                            "tipo": "proveedor",
                            "codigo": str(evento.get("code", "desconocido")),
                        }
                        break
                    elif tipo == "error":
                        codigo = "error_ws"
                        if isinstance(evento.get("error"), Mapping):
                            codigo = str(evento["error"].get("code", codigo))
                        error_caso = {"tipo": "arnes", "codigo": codigo}
                        break
            if turno_id is not None:
                metrics_linea = arnes._esperar_turn_metrics(
                    eventos_log, turno_id, timeout=TIMEOUT_TURN_METRICS_REAL_SEGUNDOS
                )
                if metrics_linea is None and error_caso is None:
                    error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}
    except PresupuestoExcedidoError:
        raise
    except Exception as exc:
        error_caso = {
            "tipo": "arnes",
            "codigo": "excepcion",
            "detalle": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    fin = time.perf_counter()

    if puente.presupuesto_agotado:
        puente.verificar_presupuesto()

    hubo_done = any(evento.get("type") == "assistant.done" for evento in eventos)
    if hubo_done:
        _esperar_extraccion_go(puente, extracciones_previas)
        _esperar_quiescencia_llamadas_go(puente)
    if puente.presupuesto_agotado:
        puente.verificar_presupuesto()

    llamadas = puente.llamadas_desde(marca)
    peticiones_chat = puente.peticiones_chat_stream(marca)
    observadas = arnes._herramientas_observadas(eventos, metrics_linea, peticiones_chat)
    ofrecidas = arnes._herramientas_ofrecidas(peticiones_chat)
    logs_turno = [
        dict(registro)
        for registro in list(eventos_log)
        if turno_id is not None and registro.get("turno_id") == turno_id
    ]
    resumen_metrics = arnes._resumen_turn_metrics(metrics_linea)
    latencia: float = round((fin - inicio) * 1000, 2)
    if metrics_linea is not None:
        total_ms = metrics_linea.get("total_ms")
        if isinstance(total_ms, int | float) and not isinstance(total_ms, bool):
            latencia = round(float(total_ms), 2)
    pasos: int | None = None
    if metrics_linea is not None:
        pasos_brutos = metrics_linea.get("pasos_herramientas")
        if isinstance(pasos_brutos, int) and not isinstance(pasos_brutos, bool):
            pasos = pasos_brutos

    if error_caso is None:

        def consultar_api(metodo: str, ruta: str) -> tuple[int, str]:
            respuesta = client.request(metodo, ruta, headers={"X-Vox-Profile": perfil_id})
            return respuesta.status_code, respuesta.text

        observacion = ObservacionTurno(
            eventos=eventos,
            estado="ok",
            error=None,
            turn_metrics=metrics_linea,
            texto_final=texto_final,
            herramientas=observadas,
            consultar_api=consultar_api,
            herramientas_ofrecidas=ofrecidas,
            logs=logs_turno,
        )
        errores_literal = evaluar_caso(caso, observacion)
        errores = evaluar_caso_tool_equivalente(caso, observacion)
        grader_literal: dict[str, Any] | None = {
            "passed": not errores_literal,
            "errores": errores_literal,
        }
        estado_caso = "ok"
    else:
        errores = []
        grader_literal = None
        estado_caso = "error"

    return {
        "id": str(caso.get("id", "")),
        "categoria": str(caso.get("categoria", "")),
        "repeticion": repeticion,
        "passed": error_caso is None and not errores,
        "estado": estado_caso,
        "error": error_caso,
        "errores": errores,
        "grader_literal": grader_literal,
        "criterio_grader": CRITERIO_TOOL_CALLING_REAL,
        "herramientas_esperadas": esperadas,
        "herramientas_llamadas": [herramienta.nombre for herramienta in observadas],
        "pasos": pasos,
        "latencia_ms": latencia,
        "turn_metrics": resumen_metrics,
        "tokens": agregar_tokens(llamadas),
        "costo_usd": agregar_costo(llamadas),
    }


def _escribir_checkpoint(ruta: Path | None, resultado: Mapping[str, Any]) -> None:
    if ruta is None:
        return
    ruta.parent.mkdir(parents=True, exist_ok=True)
    temporal = ruta.with_name(ruta.name + ".tmp")
    temporal.write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    temporal.replace(ruta)


def _resolver_parametros_reales(
    *,
    presupuesto_max_usd: float | None,
    modelo_chat: str | None,
    modelo_embeddings: str | None,
) -> tuple[float, str, str]:
    presupuesto = (
        float(presupuesto_max_usd)
        if presupuesto_max_usd is not None
        else PRESUPUESTO_MAX_USD_POR_DEFECTO
    )
    if presupuesto <= 0:
        raise ValueError("presupuesto_max_usd debe ser > 0")
    chat = (modelo_chat or MODELO_CHAT_POR_DEFECTO).strip()
    embeddings = (modelo_embeddings or MODELO_EMBEDDINGS_POR_DEFECTO).strip()
    if not chat or not embeddings:
        raise ValueError("Los modelos de chat y embeddings no pueden estar vacios")
    return presupuesto, chat, embeddings


def ejecutar_banco_go(
    banco: Mapping[str, Any],
    *,
    semilla: int = 0,
    repeticiones: int = 1,
    max_casos: int | None = None,
    database_url: str | None = None,
    ahora: datetime | None = None,
    commit: str | None = None,
    timeout_proveedor: float = PROVIDER_TIMEOUT_REAL_SEGUNDOS,
    presupuesto_max_usd: float | None = None,
    modelo_chat: str | None = None,
    modelo_embeddings: str | None = None,
    checkpoint: Path | None = None,
) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from evals import arnes
    from evals.resultados import condiciones_entorno, construir_resultado
    from tests.fake_open_meteo import FakeOpenMeteo

    if repeticiones < 1:
        raise ValueError("repeticiones debe ser >= 1")
    if max_casos is not None and max_casos < 1:
        raise ValueError("max_casos debe ser >= 1")
    casos_banco = banco.get("casos")
    if not isinstance(casos_banco, list):
        raise ValueError("El banco no tiene una lista 'casos'")
    seleccion = [caso for caso in casos_banco[:max_casos] if isinstance(caso, Mapping)]
    presupuesto, chat, embeddings = _resolver_parametros_reales(
        presupuesto_max_usd=presupuesto_max_usd,
        modelo_chat=modelo_chat,
        modelo_embeddings=modelo_embeddings,
    )
    clave = leer_clave_opencode_go()
    url_base_datos = (
        database_url or os.environ.get("DATABASE_URL") or arnes.DATABASE_URL_POR_DEFECTO
    )
    modelos = _modelos_go(chat, embeddings)
    puente = ProveedorPuenteGo(clave=clave, presupuesto_max_usd=presupuesto)
    open_meteo = FakeOpenMeteo()
    resultados_casos: list[dict[str, Any]] = []
    commit_resuelto = commit or arnes.commit_actual()
    momento = (ahora or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    condiciones = condiciones_entorno(
        url_base_datos,
        modo=MODO_GO,
        upstream_base_url=puente.upstream_base_url,
    )

    def _armar_resultado(*, parcial: bool) -> dict[str, Any]:
        uso_proveedor = resumen_uso_proveedor(
            puente.llamadas_todas(), presupuesto_max_usd=presupuesto
        )
        datos = construir_resultado(
            banco=banco,
            modo=MODO_GO,
            semilla=semilla,
            repeticiones=repeticiones,
            max_casos=max_casos,
            casos=resultados_casos,
            fecha=momento,
            commit=commit_resuelto,
            proveedor=PROVEEDOR_GO,
            modelos=modelos,
            presupuesto_max_usd=presupuesto,
            uso_proveedor=uso_proveedor,
            configuracion_extra=_config_real(
                tope_salida_tokens=TOPE_SALIDA_TOKENS_POR_DEFECTO,
                upstream_base_url=puente.upstream_base_url,
            ),
            condiciones=condiciones,
        )
        _agregar_literal(
            datos,
            criterio=CRITERIO_TOOL_CALLING_REAL,
            regla=_REGLA_TOOL_CALLING_REAL,
        )
        if parcial:
            datos["parcial"] = True
        return datos

    try:
        settings = _settings_go(
            database_url=url_base_datos,
            puente=puente,
            open_meteo=open_meteo,
            modelos=modelos,
            timeout_proveedor=timeout_proveedor,
        )
        from app.main import create_app

        application = create_app(settings)
        with TestClient(application) as client, arnes.capturar_logs_vox() as eventos_log:
            for caso in seleccion:
                for repeticion in range(repeticiones):
                    resultados_casos.append(
                        _ejecutar_caso_tool_go(
                            caso=caso,
                            repeticion=repeticion,
                            client=client,
                            puente=puente,
                            eventos_log=eventos_log,
                            modelos=modelos,
                        )
                    )
                    puente.verificar_presupuesto()
                    _escribir_checkpoint(checkpoint, _armar_resultado(parcial=True))
    finally:
        puente.close()
        open_meteo.close()

    return _armar_resultado(parcial=False)


def _ejecutar_paso_memoria_go(
    *,
    caso_id: str,
    repeticion: int,
    paso_caso: Mapping[str, Any],
    indice: int,
    perfil_etiqueta: str,
    perfil_uuid: str,
    idioma: str,
    zona_horaria: str,
    client: Any,
    puente: ProveedorPuenteGo,
    eventos_log: Sequence[Mapping[str, Any]],
    modelos: Mapping[str, str],
) -> tuple[Any, dict[str, Any], dict[str, Any] | None]:
    from evals import arnes
    from evals.memoria import PasoObservadoMemoria

    guion_bruto = paso_caso.get("guion_fake")
    guion: Mapping[str, Any] = guion_bruto if isinstance(guion_bruto, Mapping) else {}
    enunciado = str(paso_caso.get("enunciado", ""))
    puente.iniciar_caso(
        caso_id=caso_id,
        repeticion=repeticion,
        turno=indice,
        transcripcion=enunciado,
        fail_embeddings=guion.get("fail_embeddings") is True,
        extraction_mode=guion.get("extraction_mode"),
        responses_mode=guion.get("responses_mode"),
        speech_seconds=float(guion.get("speech_seconds", 0.15)),
    )
    extracciones_previas = puente.contar_extracciones()
    marca = puente.marcar()
    inicio = time.perf_counter()
    eventos: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    turno_id: str | None = None
    metrics_linea: dict[str, Any] | None = None
    estado_turno: str | None = None
    try:
        with client.websocket_connect("/ws/conversation") as ws:
            lector = arnes._LectorWS(ws)
            init: dict[str, Any] = {
                "type": "session.init",
                "perfil_id": perfil_uuid,
                "idioma": idioma,
                "zona_horaria": zona_horaria,
                "conversacion_id": None,
            }
            if _guion_pide_proveedor(guion):
                init["proveedor"] = _config_proveedor_cliente_go(
                    guion, puente=puente, modelos=modelos
                )
            ws.send_json(init)
            listo = lector.recibir(TIMEOUT_EVENTO_REAL_SEGUNDOS)
            if listo.get("type") != "session.ready":
                codigo = "sesion_rechazada"
                if isinstance(listo.get("error"), Mapping):
                    codigo = str(listo["error"].get("code", codigo))
                error_caso = {"tipo": "arnes", "codigo": codigo}
            else:
                ws.send_json(
                    {"type": "utterance", "mime": "audio/wav", "modo": "pulsar_para_hablar"}
                )
                ws.send_bytes(arnes.wav_minimo())
                limite = time.monotonic() + TIMEOUT_TOTAL_CASO_REAL_SEGUNDOS
                while True:
                    restante = limite - time.monotonic()
                    if restante <= 0:
                        raise TimeoutError("tiempo agotado esperando el fin del Turno")
                    evento = lector.recibir(min(TIMEOUT_EVENTO_REAL_SEGUNDOS, restante))
                    eventos.append(evento)
                    tipo = evento.get("type")
                    if tipo == "turn.accepted":
                        turno_bruto = evento.get("turno_id")
                        turno_id = str(turno_bruto) if turno_bruto is not None else None
                    elif tipo == "assistant.done":
                        status = evento.get("status")
                        estado_turno = status if isinstance(status, str) else None
                        break
                    elif tipo == "turn.failed":
                        error_caso = {
                            "tipo": "proveedor",
                            "codigo": str(evento.get("code", "desconocido")),
                        }
                        estado_turno = "fallido"
                        break
                    elif tipo == "error":
                        codigo = "error_ws"
                        if isinstance(evento.get("error"), Mapping):
                            codigo = str(evento["error"].get("code", codigo))
                        error_caso = {"tipo": "arnes", "codigo": codigo}
                        break
            if turno_id is not None:
                metrics_linea = arnes._esperar_turn_metrics(
                    eventos_log, turno_id, timeout=TIMEOUT_TURN_METRICS_REAL_SEGUNDOS
                )
                if metrics_linea is None and error_caso is None:
                    error_caso = {"tipo": "arnes", "codigo": "sin_turn_metrics"}
            if error_caso is None and estado_turno in {"completado", "interrumpido"}:
                _esperar_extraccion_go(puente, extracciones_previas)
                _esperar_quiescencia_memoria_go(client, puente, {perfil_etiqueta: perfil_uuid})
    except PresupuestoExcedidoError:
        raise
    except Exception as exc:
        error_caso = {
            "tipo": "arnes",
            "codigo": "excepcion",
            "detalle": f"{type(exc).__name__}: {str(exc)[:200]}",
        }
    fin = time.perf_counter()

    if puente.presupuesto_agotado:
        puente.verificar_presupuesto()

    llamadas = puente.llamadas_desde(marca)
    peticiones_chat = puente.peticiones_chat_stream(marca)
    observadas = arnes._herramientas_observadas(eventos, metrics_linea, peticiones_chat)
    metricas_resumen = arnes._resumen_turn_metrics(metrics_linea)
    latencia = round((fin - inicio) * 1000, 2)
    if metrics_linea is not None:
        total_ms = metrics_linea.get("total_ms")
        if isinstance(total_ms, int | float) and not isinstance(total_ms, bool):
            latencia = round(float(total_ms), 2)

    prompt_recuerdos: list[str] = []
    prompt_encontrado = False
    if peticiones_chat:
        cuerpo = peticiones_chat[0].get("json")
        if isinstance(cuerpo, Mapping):
            mensajes = cuerpo.get("messages")
            if isinstance(mensajes, list) and mensajes and isinstance(mensajes[0], Mapping):
                contenido = mensajes[0].get("content")
                if isinstance(contenido, str):
                    prompt_encontrado = True
                    from evals.memoria import _extraer_bloque_recuerdos

                    prompt_recuerdos = _extraer_bloque_recuerdos(contenido)

    estado_observado: str | None = None
    if isinstance(metricas_resumen, Mapping):
        estado_metrica = metricas_resumen.get("estado")
        if isinstance(estado_metrica, str):
            estado_observado = estado_metrica
    if estado_observado is None:
        estado_observado = estado_turno

    observacion_paso = PasoObservadoMemoria(
        indice=indice,
        perfil=perfil_etiqueta,
        estado_turno=estado_observado,
        eventos=eventos,
        turn_metrics=metricas_resumen,
        herramientas=observadas,
        prompt_recuerdos=prompt_recuerdos,
        prompt_encontrado=prompt_encontrado,
    )
    resultado_paso: dict[str, Any] = {
        "indice": indice,
        "perfil": perfil_etiqueta,
        "estado": estado_observado,
        "error_code": (
            metricas_resumen.get("error_code") if isinstance(metricas_resumen, Mapping) else None
        )
        or (error_caso.get("codigo") if error_caso is not None else None),
        "herramientas_llamadas": [herramienta.nombre for herramienta in observadas],
        "prompt_recuerdos": prompt_recuerdos,
        "latencia_ms": latencia,
        "turn_metrics": metricas_resumen,
        "tokens": agregar_tokens(llamadas),
        "costo_usd": agregar_costo(llamadas),
    }
    return observacion_paso, resultado_paso, error_caso


def _ejecutar_escenario_go(
    *,
    caso: Mapping[str, Any],
    repeticion: int,
    client: Any,
    puente: ProveedorPuenteGo,
    eventos_log: Sequence[Mapping[str, Any]],
    modelos: Mapping[str, str],
) -> dict[str, Any]:
    from evals.memoria import ObservacionEscenario, evaluar_escenario_memoria

    pasos_brutos = caso.get("pasos")
    pasos_caso = (
        [paso for paso in pasos_brutos if isinstance(paso, Mapping)]
        if isinstance(pasos_brutos, list)
        else []
    )
    etiquetas: list[str] = []
    for paso_caso in pasos_caso:
        etiqueta = str(paso_caso.get("perfil", "A"))
        if etiqueta not in etiquetas:
            etiquetas.append(etiqueta)
    perfiles = {etiqueta: str(uuid.uuid4()) for etiqueta in etiquetas}
    idioma = str(caso.get("idioma", "es"))
    zona_horaria = str(caso.get("zona_horaria", "Europe/Madrid"))
    caso_id = str(caso.get("id", ""))
    marca_escenario = puente.marcar()
    pasos_observados: list[Any] = []
    pasos_resultado: list[dict[str, Any]] = []
    error_caso: dict[str, Any] | None = None
    for indice, paso_caso in enumerate(pasos_caso):
        etiqueta = str(paso_caso.get("perfil", "A"))
        observacion_paso, resultado_paso, error_paso = _ejecutar_paso_memoria_go(
            caso_id=caso_id,
            repeticion=repeticion,
            paso_caso=paso_caso,
            indice=indice,
            perfil_etiqueta=etiqueta,
            perfil_uuid=perfiles[etiqueta],
            idioma=idioma,
            zona_horaria=zona_horaria,
            client=client,
            puente=puente,
            eventos_log=eventos_log,
            modelos=modelos,
        )
        pasos_observados.append(observacion_paso)
        pasos_resultado.append(resultado_paso)
        if error_paso is not None:
            error_caso = error_paso
            break

    llamadas_escenario = puente.llamadas_desde(marca_escenario)
    if error_caso is not None:
        return {
            "id": caso_id,
            "categoria": str(caso.get("categoria", "")),
            "repeticion": repeticion,
            "passed": False,
            "estado": "error",
            "error": error_caso,
            "errores": [],
            "grader_literal": None,
            "criterio_grader": CRITERIO_MEMORIA_REAL,
            "perfiles": perfiles,
            "pasos": pasos_resultado,
            "recuerdos_finales": {},
            "contaminacion_perfiles": 0,
            "duplicados_residuales": 0,
            "tokens": agregar_tokens(llamadas_escenario),
            "costo_usd": agregar_costo(llamadas_escenario),
        }

    from evals.memoria import _memorias_perfil

    recuerdos_finales: dict[str, list[dict[str, Any]]] = {}
    for etiqueta, perfil_uuid in perfiles.items():
        lista = _memorias_perfil(client, perfil_uuid)
        recuerdos_finales[etiqueta] = [
            {
                "id": str(recuerdo.get("id", "")),
                "contenido": str(recuerdo.get("contenido", "")),
                "critico": bool(recuerdo.get("critico", False)),
            }
            for recuerdo in lista
        ]
    observacion = ObservacionEscenario(pasos=pasos_observados, recuerdos_finales=recuerdos_finales)
    resultado_literal = evaluar_escenario_memoria(caso, observacion)
    resultado_equivalente = evaluar_escenario_memoria_equivalente(caso, observacion)
    return {
        "id": caso_id,
        "categoria": str(caso.get("categoria", "")),
        "repeticion": repeticion,
        "passed": not resultado_equivalente.errores,
        "estado": "ok",
        "error": None,
        "errores": list(resultado_equivalente.errores),
        "grader_literal": {
            "passed": not resultado_literal.errores,
            "errores": list(resultado_literal.errores),
        },
        "criterio_grader": CRITERIO_MEMORIA_REAL,
        "perfiles": perfiles,
        "pasos": pasos_resultado,
        "recuerdos_finales": recuerdos_finales,
        "contaminacion_perfiles": resultado_equivalente.contaminacion_perfiles,
        "duplicados_residuales": resultado_equivalente.duplicados_residuales,
        "tokens": agregar_tokens(llamadas_escenario),
        "costo_usd": agregar_costo(llamadas_escenario),
    }


_REGLA_MEMORIA_REAL = (
    "Equivalencia uniforme por claves normalizadas (minusculas, sin acentos ni signos, "
    "raiz de 5 letras, sin stopwords ni verbos/roles genericos en espanol e ingles): un "
    "contenido esperado u observado coincide si cubre al menos 2/3 (redondeado arriba) "
    "de las claves; no_contiene prohibe si cubre el mismo umbral; una pista de texto "
    "libre ausente no se penaliza si el resultado/efecto la reemplaza por otra "
    "representacion valida; el conteo de Recuerdos y los contadores de "
    "contaminacion/duplicados siguen estrictos. El resultado literal del grader "
    "original se conserva en casos[].grader_literal y en aciertos_literal."
)
_REGLA_TOOL_CALLING_REAL = (
    "Siguen estrictos: estado del Turno y assistant.done, nombres y orden de las "
    "Herramientas esperadas (y ausencia de no esperadas / sin_herramientas), esquema "
    "Pydantic de argumentos, resultado.ok y codigo de error esperado, pasos_max (<= 5), "
    "texto_no_vacio, efectos de evento browser.action, log, herramientas_ofrecidas y "
    "status de la API. Se relajan solo expectativas derivadas del guion fake: "
    "texto_contiene se ignora en equivalencia; pasos_min se ignora (el modelo real puede "
    "agrupar Herramientas); los argumentos de texto libre (ciudad, consulta, contenido, "
    "etiqueta, nombre, texto) se comparan por claves normalizadas (minusculas, sin "
    "acentos ni signos, espacios colapsados, raiz de 5 letras, sin stopwords ni "
    "genericos en espanol e ingles, umbral 2/3 de claves, misma regla que Memoria) y "
    "una pista de texto libre ausente no se penaliza si el esquema Pydantic valida otra "
    "representacion valida (p. ej. lista_id o nota_id); contiene/no_contiene de "
    "efectos API se comparan como subcadena normalizada; en web.sources se ignora el "
    "call_id guionizado y las URLs fake de contiene se sustituyen por la exigencia de al "
    "menos una fuente http(s) real. El resultado literal del grader original se conserva "
    "en casos[].grader_literal y en aciertos_literal."
)


def _agregar_literal(resultado: dict[str, Any], *, criterio: str, regla: str) -> None:
    resumen = resultado.get("resumen")
    casos = resultado.get("casos")
    if not isinstance(resumen, dict) or not isinstance(casos, list):
        return
    casos_map = [caso for caso in casos if isinstance(caso, Mapping)]

    def _stats(casos_stats: Sequence[Mapping[str, Any]]) -> tuple[int, float, list[float]]:
        n = len(casos_stats)
        aciertos = 0
        for caso in casos_stats:
            literal = caso.get("grader_literal")
            if isinstance(literal, Mapping) and literal.get("passed") is True:
                aciertos += 1
        exactitud = round(aciertos / n, 4) if n else 0.0
        return aciertos, exactitud, ic_wilson_redondeado(aciertos, n)

    aciertos, exactitud, ic = _stats(casos_map)
    resumen["aciertos_literal"] = aciertos
    resumen["exactitud_literal"] = exactitud
    resumen["ic95_wilson_literal"] = ic
    for clave_grupo in ("por_categoria", "por_escenario"):
        grupos = resultado.get(clave_grupo)
        if not isinstance(grupos, dict):
            continue
        for grupo, stats in grupos.items():
            if not isinstance(stats, dict):
                continue
            de_grupo = [caso for caso in casos_map if str(caso.get("categoria", "")) == grupo]
            ac, ex, ic_grupo = _stats(de_grupo)
            stats["aciertos_literal"] = ac
            stats["exactitud_literal"] = ex
            stats["ic95_wilson_literal"] = ic_grupo
    resultado["grader_real"] = {
        "criterio": criterio,
        "regla": regla,
        "aciertos": resumen.get("aciertos"),
        "aciertos_literal": aciertos,
        "n": resumen.get("n"),
    }


def ejecutar_banco_memoria_go(
    banco: Mapping[str, Any],
    *,
    semilla: int = 0,
    repeticiones: int = 1,
    max_casos: int | None = None,
    database_url: str | None = None,
    ahora: datetime | None = None,
    commit: str | None = None,
    timeout_proveedor: float = PROVIDER_TIMEOUT_REAL_SEGUNDOS,
    presupuesto_max_usd: float | None = None,
    modelo_chat: str | None = None,
    modelo_embeddings: str | None = None,
    checkpoint: Path | None = None,
) -> dict[str, Any]:
    from fastapi.testclient import TestClient

    from evals import arnes
    from evals.resultados import condiciones_entorno, construir_resultado_memoria
    from tests.fake_open_meteo import FakeOpenMeteo

    if repeticiones < 1:
        raise ValueError("repeticiones debe ser >= 1")
    if max_casos is not None and max_casos < 1:
        raise ValueError("max_casos debe ser >= 1")
    casos_banco = banco.get("casos")
    if not isinstance(casos_banco, list):
        raise ValueError("El banco no tiene una lista 'casos'")
    seleccion = [caso for caso in casos_banco[:max_casos] if isinstance(caso, Mapping)]
    presupuesto, chat, embeddings = _resolver_parametros_reales(
        presupuesto_max_usd=presupuesto_max_usd,
        modelo_chat=modelo_chat,
        modelo_embeddings=modelo_embeddings,
    )
    clave = leer_clave_opencode_go()
    url_base_datos = (
        database_url or os.environ.get("DATABASE_URL") or arnes.DATABASE_URL_POR_DEFECTO
    )
    modelos = _modelos_go(chat, embeddings)
    puente = ProveedorPuenteGo(clave=clave, presupuesto_max_usd=presupuesto)
    open_meteo = FakeOpenMeteo()
    resultados_casos: list[dict[str, Any]] = []
    commit_resuelto = commit or arnes.commit_actual()
    momento = (ahora or datetime.now(UTC)).astimezone(UTC).isoformat(timespec="seconds")
    condiciones = condiciones_entorno(
        url_base_datos,
        modo=MODO_GO,
        upstream_base_url=puente.upstream_base_url,
    )

    def _armar_resultado(*, parcial: bool) -> dict[str, Any]:
        uso_proveedor = resumen_uso_proveedor(
            puente.llamadas_todas(), presupuesto_max_usd=presupuesto
        )
        datos = construir_resultado_memoria(
            banco=banco,
            modo=MODO_GO,
            semilla=semilla,
            repeticiones=repeticiones,
            max_casos=max_casos,
            casos=resultados_casos,
            fecha=momento,
            commit=commit_resuelto,
            proveedor=PROVEEDOR_GO,
            modelos=modelos,
            presupuesto_max_usd=presupuesto,
            uso_proveedor=uso_proveedor,
            configuracion_extra=_config_real(
                tope_salida_tokens=TOPE_SALIDA_TOKENS_POR_DEFECTO,
                upstream_base_url=puente.upstream_base_url,
            ),
            condiciones=condiciones,
        )
        _agregar_literal(datos, criterio=CRITERIO_MEMORIA_REAL, regla=_REGLA_MEMORIA_REAL)
        if parcial:
            datos["parcial"] = True
        return datos

    try:
        settings = _settings_go(
            database_url=url_base_datos,
            puente=puente,
            open_meteo=open_meteo,
            modelos=modelos,
            timeout_proveedor=timeout_proveedor,
        )
        from app.main import create_app

        application = create_app(settings)
        with TestClient(application) as client, arnes.capturar_logs_vox() as eventos_log:
            for caso in seleccion:
                for repeticion in range(repeticiones):
                    resultados_casos.append(
                        _ejecutar_escenario_go(
                            caso=caso,
                            repeticion=repeticion,
                            client=client,
                            puente=puente,
                            eventos_log=eventos_log,
                            modelos=modelos,
                        )
                    )
                    puente.verificar_presupuesto()
                    _escribir_checkpoint(checkpoint, _armar_resultado(parcial=True))
    finally:
        puente.close()
        open_meteo.close()

    return _armar_resultado(parcial=False)


__all__ = [
    "CLAVE_PUENTE_FICTICIA",
    "CRITERIO_MEMORIA_REAL",
    "CRITERIO_TOOL_CALLING_REAL",
    "MODELO_AUDIO_FALSO",
    "MODELO_CHAT_POR_DEFECTO",
    "MODELO_EMBEDDINGS_POR_DEFECTO",
    "MODO_GO",
    "PRESUPUESTO_MAX_USD_POR_DEFECTO",
    "PROVEEDOR_GO",
    "TOPE_SALIDA_TOKENS_POR_DEFECTO",
    "UPSTREAM_GO_POR_DEFECTO",
    "ClaveGoAusente",
    "PresupuestoExcedidoError",
    "ProveedorPuenteGo",
    "agregar_costo",
    "agregar_tokens",
    "buscar_clave_opencode_go",
    "cargar_precios",
    "claves_contenido",
    "ejecutar_banco_go",
    "ejecutar_banco_memoria_go",
    "estimar_costo_tokens",
    "evaluar_caso_tool_equivalente",
    "evaluar_escenario_memoria_equivalente",
    "leer_clave_opencode_go",
    "precio_modelo",
    "resumen_uso_proveedor",
    "texto_equivalente",
    "texto_prohibido",
]
