"""Generador y verificador del reporte consolidado ``docs/evaluacion-voz.md``.

Todo el contenido numérico del reporte se deriva de los resultados crudos JSON de
``evals/resultados/`` y de los metadatos de los bancos; no hay cifras escritas a
mano. El texto de método, alcance y límites es una plantilla fija. Un resultado
real ausente se publica como pendiente con su comando reproducible.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

from evals.esquema import BANCOS_DIR
from evals.resultados import RESULTADOS_DIR
from evals.tablas import tablas_markdown

ORDEN_BANCOS: tuple[str, ...] = ("tool_calling", "memoria", "interrupcion", "latencia")
ORDEN_MODOS: tuple[str, ...] = ("fake", "opencode-go", "opencode-console")
_ETIQUETAS_MODO = {
    "fake": "fake (determinista)",
    "opencode-go": "opencode-go (real: chat+embeddings; audio falso)",
    "opencode-console": "opencode-console (previsto: audio real, no implementado)",
}
_TITULOS_SUITE = {
    "tool_calling": "Tool calling",
    "memoria": "Memoria",
    "interrupcion": "Interrupción y Manos libres",
    "latencia": "Latencia y costo",
}


def _clave_orden(banco_id: str, modo: str) -> tuple[int, int, str]:
    posicion_banco = ORDEN_BANCOS.index(banco_id) if banco_id in ORDEN_BANCOS else len(ORDEN_BANCOS)
    posicion_modo = ORDEN_MODOS.index(modo) if modo in ORDEN_MODOS else len(ORDEN_MODOS)
    return (posicion_banco, posicion_modo, modo)


def _seleccionar_con_rutas(
    resultados_dir: Path,
) -> dict[tuple[str, str], tuple[Path, dict[str, Any]]]:
    candidatos: dict[tuple[str, str], tuple[tuple[str, str], Path, dict[str, Any]]] = {}
    for ruta in sorted(resultados_dir.glob("*.json")):
        try:
            datos: Any = json.loads(ruta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(datos, dict):
            continue
        banco = datos.get("banco")
        modo = datos.get("modo")
        if not isinstance(banco, Mapping) or not isinstance(modo, str):
            continue
        banco_id = banco.get("id")
        if not isinstance(banco_id, str) or banco_id not in ORDEN_BANCOS:
            continue
        clave = (banco_id, modo)
        prioridad = (str(datos.get("fecha", "")), ruta.name)
        actual = candidatos.get(clave)
        if actual is None or prioridad > actual[0]:
            candidatos[clave] = (prioridad, ruta, datos)
    seleccion: dict[tuple[str, str], tuple[Path, dict[str, Any]]] = {}
    for clave in sorted(candidatos, key=lambda item: _clave_orden(*item)):
        _, ruta, datos = candidatos[clave]
        seleccion[clave] = (ruta, datos)
    return seleccion


def seleccionar_resultados(
    resultados_dir: Path = RESULTADOS_DIR,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Elige la corrida más reciente (fecha, nombre) por banco y modo."""
    return {clave: datos for clave, (_, datos) in _seleccionar_con_rutas(resultados_dir).items()}


def _etiqueta_modo(modo: object) -> str:
    texto = str(modo)
    return _ETIQUETAS_MODO.get(texto, texto)


def _v(valor: object) -> str:
    if valor is None:
        return "—"
    if isinstance(valor, bool):
        return "true" if valor else "false"
    return str(valor)


def _pct_num(valor: object) -> str | None:
    if isinstance(valor, int | float) and not isinstance(valor, bool):
        porcentaje = (Decimal(str(valor)) * Decimal(100)).quantize(
            Decimal("0.1"), rounding=ROUND_HALF_UP
        )
        return f"{porcentaje}"
    return None


def _pct(valor: object) -> str:
    numero = _pct_num(valor)
    return "—" if numero is None else f"{numero} %"


def _ic_texto(ic: object) -> str:
    if isinstance(ic, list) and len(ic) == 2:
        inferior = _pct_num(ic[0])
        superior = _pct_num(ic[1])
        if inferior is not None and superior is not None:
            return f"[{inferior}, {superior}]"
    return "—"


def _json_texto(valor: object) -> str:
    if isinstance(valor, (Mapping, list)):
        return json.dumps(valor, ensure_ascii=False)
    return "—"


def _resumen_stats(resultado: Mapping[str, Any]) -> Mapping[str, Any]:
    resumen = resultado.get("resumen")
    return resumen if isinstance(resumen, Mapping) else {}


def _modelos_texto(modelos: object) -> str:
    if not isinstance(modelos, Mapping) or not modelos:
        return "—"
    orden = ["chat", "stt", "tts", "embeddings"]
    claves = [clave for clave in orden if clave in modelos] + [
        str(clave) for clave in modelos if clave not in orden
    ]
    return ", ".join(f"{clave}={_v(modelos.get(clave))}" for clave in claves)


def _configuracion_texto(configuracion: object) -> str:
    if not isinstance(configuracion, Mapping) or not configuracion:
        return "—"
    return ", ".join(f"{clave}={_v(valor)}" for clave, valor in configuracion.items())


_SIN_CONDICIONES = "no registrada en el crudo (corrida anterior al campo)"

# Corridas versionadas anteriores al campo `condiciones`: la nota histórica con las
# condiciones conocidas de la sesión solo se emite si el conjunto seleccionado contiene
# exactamente estos archivos con estos commits (más la corrida real de latencia de la
# misma sesión). Con otro directorio de resultados no se atribuyen SO/DB ajenos.
_HISTORICOS_SIN_CONDICIONES: dict[tuple[str, str], tuple[str, str]] = {
    ("tool_calling", "fake"): (
        "20261222-002011-tool_calling-fake.json",
        "86b463125f0a595ccabe19759c4405659a42bb6e",
    ),
    ("tool_calling", "opencode-go"): (
        "20261223-154537-tool_calling-opencode-go.json",
        "5bb40edafd4401eb5153b89b244d9a0c3bd0ee43",
    ),
    ("memoria", "fake"): (
        "20261222-001136-memoria-fake.json",
        "6dde5f1466eec38786757f88c74c2d5d30c02103",
    ),
    ("memoria", "opencode-go"): (
        "20261223-160435-memoria-opencode-go.json",
        "5bb40edafd4401eb5153b89b244d9a0c3bd0ee43",
    ),
}
_LATENCIA_REAL_HISTORICA = (
    "20261223-162527-latencia-opencode-go.json",
    "d9a83046233c017fc88aa4a233d8d79a4335d468",
)


def _nota_condiciones_historicas(
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
) -> list[str]:
    """Nota histórica solo si están exactamente los JSON versionados sin `condiciones`."""
    for clave, (archivo, commit) in _HISTORICOS_SIN_CONDICIONES.items():
        entrada = seleccionados.get(clave)
        if entrada is None:
            return []
        ruta, resultado = entrada
        if ruta.name != archivo or str(resultado.get("commit", "")) != commit:
            return []
        if resultado.get("condiciones"):
            return []
    latencia = seleccionados.get(("latencia", "opencode-go"))
    if latencia is None:
        return []
    ruta_latencia, resultado_latencia = latencia
    archivo_latencia, commit_latencia = _LATENCIA_REAL_HISTORICA
    if (
        ruta_latencia.name != archivo_latencia
        or str(resultado_latencia.get("commit", "")) != commit_latencia
    ):
        return []
    return [
        "Condiciones conocidas de la sesión de ejecución local de las corridas antiguas "
        "de `tool_calling` y `memoria` (no grabadas en sus JSON): Windows 11 10.0.26300 "
        "x64, AMD64 Family 23 Model 104 (16 hilos), Python 3.13.0 y PostgreSQL con "
        "pgvector en `localhost:5433` (base de pruebas local); coinciden con las "
        "condiciones registradas por la corrida real de `latencia` de la misma sesión, "
        "pero no están grabadas en esos dos JSON.",
        "",
    ]


def _maquina_so(condiciones: object) -> str:
    if not isinstance(condiciones, Mapping) or not condiciones:
        return _SIN_CONDICIONES
    partes: list[str] = []
    sistema = condiciones.get("sistema_operativo") or condiciones.get("plataforma")
    if sistema:
        partes.append(str(sistema))
    cpu = condiciones.get("cpu")
    if cpu:
        partes.append(str(cpu).strip())
    nucleos = condiciones.get("nucleos")
    if isinstance(nucleos, int) and not isinstance(nucleos, bool):
        partes.append(f"{nucleos} hilos")
    memoria = condiciones.get("memoria_gb")
    if isinstance(memoria, int | float) and not isinstance(memoria, bool):
        partes.append(f"{memoria} GB RAM")
    if condiciones.get("navegador"):
        partes.append(str(condiciones["navegador"]))
    if condiciones.get("node"):
        partes.append(f"Node {condiciones['node']}")
    if condiciones.get("python"):
        partes.append(f"Python {condiciones['python']}")
    red = condiciones.get("red")
    if isinstance(red, Mapping):
        piezas_red = [
            str(valor) for valor in red.values() if isinstance(valor, str) and valor.strip()
        ]
        if piezas_red:
            partes.append("red: " + ", ".join(piezas_red))
    if isinstance(red, str) and red.strip():
        partes.append(f"red: {red.strip()}")
    return "; ".join(partes) if partes else _SIN_CONDICIONES


def _base_datos(condiciones: object) -> str:
    if not isinstance(condiciones, Mapping) or not condiciones:
        return _SIN_CONDICIONES
    base = condiciones.get("base_datos")
    if isinstance(base, str) and base.strip():
        return base.strip()
    if isinstance(base, Mapping):
        motor = base.get("motor") or base.get("driver") or "PostgreSQL"
        host = base.get("host")
        puerto = base.get("puerto")
        nombre = base.get("base")
        destino = ""
        if host:
            destino = f" ({host}:{_v(puerto)}/{_v(nombre)})"
        return f"{motor}{destino}"
    return _SIN_CONDICIONES


def _seccion_bancos(
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
    bancos_dir: Path,
) -> list[str]:
    lineas = [
        "## Bancos",
        "",
        "Bancos versionados y manifiesto SHA-256 canónico actual; si una corrida "
        "histórica registró otro hash, se indica en su bloque. Cualquier cambio en un "
        "banco invalida su hash hasta correr `python -m evals manifest`; el validador "
        "offline (`python -m evals validar`) comprueba esquema, expectativas y hash.",
        "",
        "| Banco | Versión | SHA-256 | N casos | Categorías |",
        "|---|---|---|---:|---|",
    ]
    por_banco: dict[str, Mapping[str, Any]] = {}
    for (banco_id, _modo), (_, resultado) in seleccionados.items():
        banco = resultado.get("banco")
        if banco_id not in por_banco and isinstance(banco, Mapping):
            por_banco[banco_id] = banco
    for banco_id in sorted(por_banco, key=lambda item: _clave_orden(item, "fake")):
        info = por_banco[banco_id]
        archivo = bancos_dir / f"{banco_id}.json"
        actual = _fila_actual_banco(banco_id, bancos_dir)
        version: object
        sha_mostrado: object
        n_mostrado: object
        categorias: str
        if actual is not None:
            version, sha_mostrado, n_mostrado, categorias = actual
        else:
            version = info.get("version")
            sha_mostrado = info.get("sha256")
            n_mostrado = info.get("n")
            categorias = "—"
        nombre = (
            f"[`{banco_id}`](../backend/evals/bancos/{banco_id}.json)"
            if archivo.exists()
            else f"`{banco_id}`"
        )
        lineas.append(
            f"| {nombre} | {_v(version)} | `{_v(sha_mostrado)}` | {_v(n_mostrado)} | {categorias} |"
        )
    return lineas


def _fila_actual_banco(banco_id: str, bancos_dir: Path) -> tuple[int, str, int, str] | None:
    """Metadatos consistentes del banco actual, o ``None`` para usar todo el histórico."""
    archivo = bancos_dir / f"{banco_id}.json"
    if not archivo.exists():
        return None
    try:
        banco_json: Any = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(banco_json, Mapping):
        return None
    manifiesto = banco_json.get("manifiesto")
    if not isinstance(manifiesto, Mapping):
        return None
    version = banco_json.get("version")
    sha = manifiesto.get("sha256")
    categorias = manifiesto.get("categorias")
    n_casos = manifiesto.get("n_casos", banco_json.get("n"))
    if not isinstance(version, int) or isinstance(version, bool):
        return None
    if not isinstance(sha, str):
        return None
    if not isinstance(categorias, list):
        return None
    if not isinstance(n_casos, int) or isinstance(n_casos, bool):
        return None
    return version, sha, n_casos, ", ".join(str(item) for item in categorias)


def _sha_actual_banco(banco_id: str, bancos_dir: Path) -> str | None:
    archivo = bancos_dir / f"{banco_id}.json"
    if not archivo.exists():
        return None
    try:
        banco_json: Any = json.loads(archivo.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(banco_json, Mapping):
        return None
    manifiesto = banco_json.get("manifiesto")
    if not isinstance(manifiesto, Mapping):
        return None
    sha = manifiesto.get("sha256")
    return sha if isinstance(sha, str) else None


def _hash_historico_banco(
    banco_id: str, resultado: Mapping[str, Any], bancos_dir: Path
) -> tuple[str, str] | None:
    banco = resultado.get("banco")
    sha_corrida = banco.get("sha256") if isinstance(banco, Mapping) else None
    sha_actual = _sha_actual_banco(banco_id, bancos_dir)
    if not isinstance(sha_corrida, str) or not isinstance(sha_actual, str):
        return None
    if sha_corrida == sha_actual:
        return None
    return sha_corrida, sha_actual


_MANIFIESTO_INTERRUPCION_CRLF_HISTORICO = (
    "896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c"
)


def _linea_sha_historico(
    banco_id: str, resultado: Mapping[str, Any], bancos_dir: Path
) -> list[str]:
    hashes = _hash_historico_banco(banco_id, resultado, bancos_dir)
    if hashes is None:
        return []
    sha_corrida, sha_actual = hashes
    return [
        f"- **SHA-256 histórico del banco en esta corrida:** `{sha_corrida}` "
        f"(el banco actual `{banco_id}.json` tiene manifiesto `{sha_actual}`; "
        "el resultado crudo conserva el hash con el que se ejecutó)."
    ]


def _linea_reproducir_interrupcion_historica(
    resultado: Mapping[str, Any], sha_corrida: str, sha_actual: str
) -> str:
    commit = resultado.get("commit")
    if isinstance(commit, str) and commit.strip():
        worktree = (
            f"En un worktree/checkout aislado en el commit de la corrida `{commit}` "
            "(por ejemplo `git worktree add --detach ../vox-interrupcion-historico "
            f"{commit}`), comprobá que `backend/evals/bancos/interrupcion.json` tenga "
            f"manifiesto `{sha_corrida}`; si el commit no está en tu clon o el archivo no "
            "coincide, restaurá en ese checkout aislado la revisión del banco con ese "
            f"manifiesto (el banco actual tiene `{sha_actual}`). "
        )
    else:
        worktree = (
            "En un worktree/checkout aislado, restaurá `backend/evals/bancos/"
            f"interrupcion.json` a la revisión cuyo manifiesto sea `{sha_corrida}` "
            f"(el banco actual tiene `{sha_actual}`). "
        )
    conversion = (
        'python -c "from pathlib import Path; '
        "[p.write_bytes(p.read_bytes().replace(b'\\r\\n', b'\\n')"
        ".replace(b'\\n', b'\\r\\n')) "
        "for p in sorted(Path('frontend/e2e/fixtures').rglob('*.etiquetas.json'))]\""
    )
    return (
        "- **Para reproducir la corrida histórica de `interrupcion` (bytes CRLF de las "
        "etiquetas):** "
        + worktree
        + "Dentro de ese worktree, el banco histórico espera los 6 `.etiquetas.json` en "
        "CRLF; convertilos con `"
        + conversion
        + "` y luego, desde `backend/` de ese worktree, corré "
        "`python -m evals validar --banco interrupcion`: debe terminar OK e imprimir "
        f"`sha256={sha_corrida}` (verifica los SHA-256 CRLF de las 6 etiquetas declarados "
        "por el banco histórico) antes de ejecutar el comando de la corrida histórica. "
        "No modifiques las etiquetas del checkout LF principal."
    )


def _mismo_directorio(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve()
    except OSError:
        return a == b


def _banco_para_comando(banco_id: str, bancos_dir: Path) -> str:
    if _mismo_directorio(bancos_dir, BANCOS_DIR):
        return banco_id
    ruta = bancos_dir / f"{banco_id}.json"
    if not ruta.exists():
        return banco_id
    texto = str(ruta)
    if any(character.isspace() for character in texto):
        return f'"{texto}"'
    return texto


def _nota_banco_custom_ausente(banco_id: str, bancos_dir: Path) -> str | None:
    if banco_id == "interrupcion":
        return None
    if _mismo_directorio(bancos_dir, BANCOS_DIR):
        return None
    if (bancos_dir / f"{banco_id}.json").exists():
        return None
    return (
        f"el directorio `--bancos` seleccionado ({bancos_dir}) no contiene "
        f"`{banco_id}.json`; el comando usa el banco estándar resuelto por el CLI en "
        f"`BANCOS_DIR` (`backend/evals/bancos/{banco_id}.json`), que puede no coincidir "
        "con la revisión histórica mostrada"
    )


def _linea_reproducir_corrida_historica(
    banco_id: str,
    resultado: Mapping[str, Any],
    sha_corrida: str,
    sha_actual: str,
    *,
    comando_historico: bool = True,
) -> str:
    commit = resultado.get("commit")
    if isinstance(commit, str) and commit.strip():
        worktree = (
            f"creá un worktree/checkout aislado en el commit de la corrida `{commit}` "
            f"(por ejemplo `git worktree add --detach ../vox-{banco_id}-historico "
            f"{commit}`); ahí el banco y el runner coinciden con la corrida. "
            f"Comprobá que `backend/evals/bancos/{banco_id}.json` tenga manifiesto "
            f"`{sha_corrida}` (el banco actual tiene `{sha_actual}`). "
        )
    else:
        worktree = (
            "creá un worktree/checkout aislado de la revisión registrada; "
            f"comprobá que `backend/evals/bancos/{banco_id}.json` tenga manifiesto "
            f"`{sha_corrida}` (el banco actual tiene `{sha_actual}`). "
        )
    return (
        "- **Para reproducir la corrida histórica:** "
        + worktree
        + "Si el commit no está en tu clon o la revisión no coincide, restaurá en ese "
        "checkout aislado el banco y sus fixtures de la revisión registrada, verificá el "
        "SHA-256 de cada archivo y usá el runner de esa revisión (no corras el arnés "
        "actual sobre un banco viejo). Desde `backend/` de ese worktree, verificá que "
        f"`python -m evals validar --banco {banco_id}` termine OK e imprima "
        f"`sha256={sha_corrida}` antes de ejecutar el comando de la corrida histórica"
        + (" en ese mismo checkout." if comando_historico else ".")
    )


def _linea_reproducir_interrupcion_historica_otro(
    resultado: Mapping[str, Any], sha_corrida: str, sha_actual: str
) -> str:
    commit = resultado.get("commit")
    if isinstance(commit, str) and commit.strip():
        return (
            "- **Para reproducir la corrida histórica de `interrupcion`:** creá un "
            f"worktree/checkout aislado en el commit de la corrida `{commit}` (por ejemplo "
            f"`git worktree add --detach ../vox-interrupcion-historico {commit}`); ahí el "
            "banco y los fixtures (WAV y `.etiquetas.json`) coinciden con la corrida. "
            "Comprobá que `backend/evals/bancos/interrupcion.json` tenga manifiesto "
            f"`{sha_corrida}` (el banco actual tiene `{sha_actual}`) y que los fixtures "
            "coincidan con los hashes declarados por ese banco; luego, desde `backend/` de "
            "ese worktree, corré `python -m evals validar --banco interrupcion`: debe "
            f"terminar OK e imprimir `sha256={sha_corrida}` antes de ejecutar el comando "
            "de la corrida histórica. Si el commit no está en tu clon, restaurá en un "
            "checkout aislado el banco y los fixtures (WAV y etiquetas) de la revisión "
            f"registrada cuyo manifiesto sea `{sha_corrida}` y verificá el SHA-256 de cada "
            "archivo antes de validar. No modifiques el checkout actual."
        )
    return (
        "- **Para reproducir la corrida histórica de `interrupcion`:** en un "
        "worktree/checkout aislado, restaurá el banco `backend/evals/bancos/"
        "interrupcion.json` y sus fixtures (WAV y `.etiquetas.json`) de la revisión "
        f"registrada cuyo manifiesto sea `{sha_corrida}` (el banco actual tiene "
        f"`{sha_actual}`) y verificá el SHA-256 de cada archivo; luego, desde `backend/` "
        "de ese checkout, corré `python -m evals validar --banco interrupcion`: debe "
        f"terminar OK e imprimir `sha256={sha_corrida}` antes de ejecutar el comando de "
        "la corrida histórica."
    )


def _lineas_comando_reproducible(
    banco_id: str,
    resultado: Mapping[str, Any],
    bancos_dir: Path,
    comando: str,
    sufijo: str = "",
    *,
    etiqueta_banco: str | None = None,
) -> list[str]:
    hashes = _hash_historico_banco(banco_id, resultado, bancos_dir)
    nota_ausente = _nota_banco_custom_ausente(banco_id, bancos_dir)
    if hashes is None:
        lineas = [f"- **Comando reproducible:** `{comando}`{sufijo}"]
        if nota_ausente is not None:
            lineas.append(f"- **Banco seleccionado no disponible:** {nota_ausente}.")
        return lineas
    sha_corrida, sha_actual = hashes
    if etiqueta_banco is not None:
        descripcion = etiqueta_banco
    elif nota_ausente is not None:
        descripcion = (
            "rerun con el banco estándar del CLI (`BANCOS_DIR`), no con el banco "
            "seleccionado en `--bancos`"
        )
    else:
        descripcion = "rerun con el banco actual, no con la revisión histórica"
    linea_comando = f"- **Comando reproducible ({descripcion}):** `{comando}`{sufijo}"
    if banco_id == "interrupcion":
        if sha_corrida == _MANIFIESTO_INTERRUPCION_CRLF_HISTORICO:
            lineas = [
                linea_comando,
                _linea_reproducir_interrupcion_historica(resultado, sha_corrida, sha_actual),
            ]
        else:
            lineas = [
                linea_comando,
                _linea_reproducir_interrupcion_historica_otro(resultado, sha_corrida, sha_actual),
            ]
    else:
        lineas = [
            linea_comando,
            _linea_reproducir_corrida_historica(banco_id, resultado, sha_corrida, sha_actual),
        ]
    if nota_ausente is not None:
        lineas.append(f"- **Banco seleccionado no disponible:** {nota_ausente}.")
    return lineas


def _seccion_condiciones(
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
) -> list[str]:
    lineas = [
        "## Condiciones por corrida",
        "",
        "Cada fila corresponde a la corrida cruda seleccionada (la más reciente por banco "
        "y modo). Los campos se leen del propio JSON; las corridas nuevas registran "
        "`condiciones` (SO/plataforma, CPU/núcleos, versión de Python y host de base de "
        "datos sin credenciales) además de fecha, commit, modelos, N y presupuesto. Los "
        "resultados que no traen `condiciones` (p. ej. los JSON versionados anteriores al "
        "campo de `tool_calling` y `memoria`) se muestran como «no registrada en el crudo "
        "(corrida anterior al campo)» sin inventar ni completar el dato.",
        "",
        *_nota_condiciones_historicas(seleccionados),
        "| Suite | Modo | Fecha (UTC) | Commit | Modelos | N | Configuración | Máquina / SO "
        "| Base de datos |",
        "|---|---|---|---|---|---:|---|---|---|",
    ]
    for (banco_id, modo), (_, resultado) in seleccionados.items():
        stats = _resumen_stats(resultado)
        banco = resultado.get("banco")
        version = banco.get("version") if isinstance(banco, Mapping) else None
        condiciones = resultado.get("condiciones")
        celdas = [
            f"{banco_id} v{_v(version)}",
            _etiqueta_modo(modo),
            _v(resultado.get("fecha")),
            f"`{_v(resultado.get('commit'))}`",
            _modelos_texto(resultado.get("modelos")),
            _v(stats.get("n")),
            _configuracion_texto(resultado.get("configuracion")),
            _maquina_so(condiciones),
            _base_datos(condiciones),
        ]
        lineas.append("| " + " | ".join(celdas) + " |")
    return lineas


def _texto_corrida(ruta: Path, resultado: Mapping[str, Any], banco_id: str) -> str:
    stats = _resumen_stats(resultado)
    banco = resultado.get("banco")
    version = banco.get("version") if isinstance(banco, Mapping) else None
    return (
        f"Corrida: [`{ruta.name}`](../backend/evals/resultados/{ruta.name}) · fecha "
        f"`{_v(resultado.get('fecha'))}` · commit `{_v(resultado.get('commit'))}` · "
        f"banco `{banco_id}` v{_v(version)} · N={_v(stats.get('n'))} · modelos: "
        f"{_modelos_texto(resultado.get('modelos'))} · configuración: "
        f"{_configuracion_texto(resultado.get('configuracion'))}."
    )


def _comando_reproduccion(
    banco_id: str,
    resultado: Mapping[str, Any],
    bancos_dir: Path = BANCOS_DIR,
) -> str:
    """Comando reproducible con la configuración real registrada en el JSON."""
    modo = str(resultado.get("modo", "fake"))
    configuracion = resultado.get("configuracion")
    config: Mapping[str, Any] = configuracion if isinstance(configuracion, Mapping) else {}
    partes = [
        "python -m evals run",
        f"--banco {_banco_para_comando(banco_id, bancos_dir)}",
        f"--modo {modo}",
    ]
    repeticiones = config.get("repeticiones")
    if isinstance(repeticiones, int) and not isinstance(repeticiones, bool):
        partes.append(f"--repeticiones {repeticiones}")
    semilla = config.get("semilla")
    if isinstance(semilla, int) and not isinstance(semilla, bool) and semilla != 0:
        partes.append(f"--semilla {semilla}")
    max_casos = config.get("max_casos")
    if isinstance(max_casos, int) and not isinstance(max_casos, bool):
        partes.append(f"--max-casos {max_casos}")
    presupuesto = config.get("presupuesto_max_usd")
    if isinstance(presupuesto, int | float) and not isinstance(presupuesto, bool):
        partes.append(f"--presupuesto-max-usd {presupuesto}")
    if modo != "fake":
        modelos = resultado.get("modelos")
        if isinstance(modelos, Mapping):
            chat = modelos.get("chat")
            if isinstance(chat, str) and chat.strip() and chat != "fake-model":
                partes.append(f"--modelo-chat {chat.strip()}")
            embeddings = modelos.get("embeddings")
            if isinstance(embeddings, str) and embeddings.strip():
                partes.append(f"--modelo-embeddings {embeddings.strip()}")
    return " ".join(partes)


def _que_prueba_suite(banco_id: str, modo: str, resultado: Mapping[str, Any]) -> str:
    if modo == "fake":
        if banco_id == "latencia":
            return (
                "Mide el overhead propio del pipeline (STT, contexto/recuperación de "
                "Memoria, primer delta, TTS, primer audio y total) con el Proveedor falso "
                "guionizado; verifica el arnés y la instrumentación, no la latencia de un "
                "modelo real."
            )
        if banco_id == "memoria":
            return (
                "Verifica el contrato de Memoria (guardar, actualizar, contradecir, olvidar, "
                "aislar Perfiles y fallback sin embeddings) contra PostgreSQL con pgvector, "
                "el prompt recibido por el Proveedor falso y la API real; las respuestas "
                "están guionizadas y no mide la calidad de un modelo."
            )
        return (
            "Verifica el arnés, el contrato WebSocket/REST, la ejecución de las Herramientas, "
            "la persistencia y el grader determinista con llamadas guionizadas del Proveedor "
            "falso; no mide la calidad de selección de Herramientas de un modelo."
        )
    if modo == "opencode-go":
        if banco_id == "latencia":
            texto = (
                "Mide la latencia real del pipeline con chat y embeddings reales contra "
                "OpenCode Go (incluye red y modelo) y STT/TTS simulados de forma determinista; "
                "los escenarios normales y el de Memoria usan el modelo real, `interrumpido` "
                "envía `cancel` real al recibir el primer audio/delta y `fallido` inyecta un "
                "500 del puente en `/v1/chat/completions`; no prueba audio real."
            )
            configuracion = resultado.get("configuracion")
            if isinstance(configuracion, Mapping):
                excluidos = configuracion.get("escenarios_excluidos")
                if isinstance(excluidos, list) and excluidos:
                    texto += " Escenarios excluidos: " + ", ".join(
                        f"`{item}`" for item in excluidos
                    )
            return texto
        return (
            "Chat y embeddings reales contra OpenCode Go con STT/TTS simulados de forma "
            "determinista: mide la calidad del modelo real en la tarea del banco y su "
            "latencia de red/modelo; no prueba audio real."
        )
    if modo == "opencode-console":
        return (
            "Modo previsto para audio real (STT/TTS), chat, embeddings y búsqueda web con "
            "OpenCode Console cuando haya créditos; pendiente de créditos y no implementado "
            "en Fase B (ticket 14), por lo que no hay corridas versionadas."
        )
    return "Corrida en modo personalizado; ver el resultado crudo."


def _bloque_grader_real(resultado: Mapping[str, Any]) -> list[str]:
    grader = resultado.get("grader_real")
    if not isinstance(grader, Mapping):
        return []
    lineas = ["", f"- **Grader real**: {_v(grader.get('criterio'))}."]
    regla = grader.get("regla")
    if isinstance(regla, str) and regla.strip():
        lineas.append(f"  Regla: {regla.strip()}")
    aciertos = grader.get("aciertos")
    literal = grader.get("aciertos_literal")
    n = grader.get("n")
    if aciertos is not None or literal is not None:
        lineas.append(
            f"  Aciertos con equivalencia: {_v(aciertos)}/{_v(n)}; grader literal: "
            f"{_v(literal)}/{_v(n)}."
        )
    return lineas


def _bloque_suite(
    *,
    banco_id: str,
    ruta: Path,
    resultado: Mapping[str, Any],
    bancos_dir: Path = BANCOS_DIR,
) -> list[str]:
    modo = str(resultado.get("modo", ""))
    titulo = _TITULOS_SUITE[banco_id]
    lineas = [
        f"### {titulo} — {_etiqueta_modo(modo)}",
        "",
        f"- {_texto_corrida(ruta, resultado, banco_id)}",
        *_linea_sha_historico(banco_id, resultado, bancos_dir),
        *_lineas_comando_reproducible(
            banco_id,
            resultado,
            bancos_dir,
            _comando_reproduccion(banco_id, resultado, bancos_dir),
        ),
        f"- **Qué prueba:** {_que_prueba_suite(banco_id, modo, resultado)}",
        *_bloque_grader_real(resultado),
        "",
        tablas_markdown(resultado),
        "",
    ]
    return lineas


def _seccion_suite(
    *,
    banco_id: str,
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
    intro: str,
    pendiente_real: str,
    comando_real: str,
    bancos_dir: Path = BANCOS_DIR,
) -> list[str]:
    titulo = _TITULOS_SUITE[banco_id]
    lineas = [f"## {titulo}", "", intro, ""]
    resultados = [
        (ruta, resultado)
        for (banco, _modo), (ruta, resultado) in seleccionados.items()
        if banco == banco_id
    ]
    if not resultados:
        lineas.extend(
            [
                "Sin resultados versionados para este banco en `backend/evals/resultados/`.",
                "",
            ]
        )
    for ruta, resultado in resultados:
        lineas.extend(
            _bloque_suite(banco_id=banco_id, ruta=ruta, resultado=resultado, bancos_dir=bancos_dir)
        )
    hay_real = any(
        isinstance(resultado.get("modo"), str) and resultado.get("modo") != "fake"
        for _, resultado in resultados
    )
    if not hay_real:
        lineas.extend(
            [
                f"### {titulo} — corrida real",
                "",
                f"**Estado:** {pendiente_real}",
                "",
                f"Comando reproducible: `{comando_real}`.",
                "",
            ]
        )
    return lineas


def _bloque_tiempo(bloque: object) -> str:
    if not isinstance(bloque, Mapping):
        return "N=—, p50=— ms, p95=— ms"
    return (
        f"N={_v(bloque.get('n'))}, p50={_v(bloque.get('p50'))} ms, p95={_v(bloque.get('p95'))} ms"
    )


def _lectura_interrupcion(resultado: Mapping[str, Any]) -> list[str]:
    stats = _resumen_stats(resultado)
    vad = stats.get("vad")
    datos_vad: Mapping[str, Any] = vad if isinstance(vad, Mapping) else {}
    interrupcion = stats.get("interrupcion")
    datos_inter: Mapping[str, Any] = interrupcion if isinstance(interrupcion, Mapping) else {}
    tiempos = stats.get("tiempos_ms")
    datos_tiempos: Mapping[str, Any] = tiempos if isinstance(tiempos, Mapping) else {}

    lineas = ["**Lectura derivada del JSON.**", ""]
    lineas.append(
        f"- **VAD**: FP {_v(datos_vad.get('falsos_positivos'))} en "
        f"{_v(datos_vad.get('n_escenarios_sin_voz'))} escenarios sin voz "
        f"({_v(datos_vad.get('activaciones_en_sin_voz'))} activaciones, "
        f"{_v(datos_vad.get('envios_en_sin_voz'))} envíos); FN total "
        f"{_v(datos_vad.get('falsos_negativos'))} "
        f"({_v(datos_vad.get('falsos_negativos_documentados'))} documentados, "
        f"{_v(datos_vad.get('falsos_negativos_voz_valida'))} en voz válida); "
        f"{_v(datos_vad.get('activaciones_voz_valida_detectadas'))}/"
        f"{_v(datos_vad.get('activaciones_voz_valida_esperadas'))} activaciones de voz "
        "válida detectadas."
    )
    lineas.append(
        f"- **Detección de inicio** (`deteccion_inicio_ms`): "
        f"{_bloque_tiempo(datos_tiempos.get('deteccion_inicio_ms'))}."
    )
    por_cierre = datos_tiempos.get("envio_fin_voz_por_silencio_cierre_ms")
    if isinstance(por_cierre, Mapping):
        detalle = "; ".join(
            f"cierre {cierre} ms → {_bloque_tiempo(por_cierre[cierre])}"
            for cierre in sorted(por_cierre, key=lambda valor: str(valor))
        )
        lineas.append(
            f"- **Envío tras fin de voz** (`envio_fin_voz_ms`): "
            f"{_bloque_tiempo(datos_tiempos.get('envio_fin_voz_ms'))}. Por Silencio de "
            f"cierre: {detalle}."
        )
    else:
        lineas.append(
            f"- **Envío tras fin de voz** (`envio_fin_voz_ms`): "
            f"{_bloque_tiempo(datos_tiempos.get('envio_fin_voz_ms'))}."
        )
    lineas.append(
        f"- **Interrupción**: {_v(datos_inter.get('n'))} escenarios "
        f"({_v(datos_inter.get('n_hablando'))} hablando, "
        f"{_v(datos_inter.get('n_pensando'))} pensando); disparadas "
        f"{_v(datos_inter.get('interrupciones_disparadas'))}; audio detenido "
        f"{_v(datos_inter.get('audio_detenido'))}/"
        f"{_v(datos_inter.get('interrupciones_con_audio_sonando'))} "
        f"({_pct(datos_inter.get('porcentaje_audio_detenido'))}); persistidas como "
        f"interrumpido {_v(datos_inter.get('persistidas_interrumpido'))}/"
        f"{_v(datos_inter.get('n'))} "
        f"({_pct(datos_inter.get('porcentaje_persistido_interrumpido'))}); contexto "
        f"conservado {_v(datos_inter.get('contexto_conservado'))}/"
        f"{_v(datos_inter.get('n'))} "
        f"({_pct(datos_inter.get('porcentaje_contexto_conservado'))})."
    )
    excluidas = {"deteccion_inicio_ms", "envio_fin_voz_ms", "envio_fin_voz_por_silencio_cierre_ms"}
    restantes = [clave for clave in datos_tiempos if clave not in excluidas]
    if restantes:
        detalle_tiempos = "; ".join(
            f"`{clave}`: {_bloque_tiempo(datos_tiempos[clave])}" for clave in restantes
        )
        lineas.append(f"- **Tiempos de interrupción (ms, nearest-rank)**: {detalle_tiempos}")
    negativos: list[str] = []
    for clave in (
        "interrupcion_escuchando_a_parada_cliente_ms",
        "interrupcion_escuchando_a_cancel_enviado_ms",
    ):
        bloque = datos_tiempos.get(clave)
        if not isinstance(bloque, Mapping):
            continue
        p50 = bloque.get("p50")
        if isinstance(p50, int | float) and not isinstance(p50, bool) and p50 < 0:
            negativos.append(f"`{clave}` = {p50:g} ms")
    if negativos:
        lineas.append(
            f"- **Nota sobre tiempos negativos**: {'; '.join(negativos)} son un artefacto "
            "del anclaje RMS a tramas de 32 ms del WAV (el `stop`/`cancel` ocurre en el "
            "callback del VAD antes del commit del observador de fase en el microtask), no "
            "un tiempo físico negativo; las métricas desde el inicio de voz etiquetado "
            "(`interrupcion_inicio_voz_a_*`) son positivas. Se publican los valores crudos "
            "sin recortar."
        )
    lineas.append(
        "- En modo `fake` la respuesta del Turno siguiente es guionizada: se verifica que el "
        "prompt lleva el contexto del Turno interrumpido y que la continuación se persiste; "
        "no evalúa la calidad de un modelo."
    )
    return lineas


def _lectura_latencia(resultado: Mapping[str, Any]) -> list[str]:
    stats = _resumen_stats(resultado)
    modo = str(resultado.get("modo", ""))
    estados = stats.get("estados")
    estados_texto = (
        ", ".join(
            f"{estado} {cantidad}"
            for estado, cantidad in estados.items()
            if isinstance(cantidad, int) and cantidad > 0
        )
        if isinstance(estados, Mapping)
        else "—"
    )
    etapas = stats.get("etapas_ms")
    datos_etapas: Mapping[str, Any] = etapas if isinstance(etapas, Mapping) else {}
    tokens = stats.get("tokens")
    datos_tokens: Mapping[str, Any] = tokens if isinstance(tokens, Mapping) else {}
    calentamiento = (
        (resultado.get("configuracion") or {}).get("calentamiento")
        if isinstance(resultado.get("configuracion"), Mapping)
        else None
    )
    if modo == "fake":
        condicion = (
            "Modo `fake`: mide el overhead propio del pipeline (backend real, PostgreSQL, "
            "Proveedor falso local y `TestClient`), sin red externa ni modelo real; no "
            "representa la latencia de producción de un LLM real."
        )
    elif modo == "opencode-go":
        condicion = (
            "Modo `opencode-go`: chat y embeddings reales contra OpenCode Go (incluye red y "
            "modelo); STT/TTS simulados de forma determinista (audio falso local); "
            "`interrumpido` envía `cancel` real al recibir el primer `assistant.audio`/delta "
            "y `fallido` inyecta un 500 del puente en `/v1/chat/completions`."
        )
    else:
        condicion = f"Modo `{modo}`: condiciones registradas en el resultado crudo."
    lineas = [
        "**Lectura derivada del JSON.**",
        "",
        f"- **Condición**: {condicion}",
        f"- **Intentos y estados**: N={_v(stats.get('n'))}; {estados_texto or '—'}; "
        f"tasa de error {_pct(stats.get('tasa_error'))} "
        f"(IC 95 % {_ic_texto(stats.get('tasa_error_ic95_wilson'))}); interrupciones "
        f"{_v(stats.get('interrupciones'))}; calentamiento: {_v(calentamiento)} Turno(s) "
        "no medido(s).",
        f"- **Tiempo a primer audio**: {_bloque_tiempo(stats.get('primer_audio_ms'))}.",
    ]
    for etapa in ("stt_ms", "contexto_ms", "primer_delta_ms", "tts_ms", "total_ms"):
        lineas.append(f"- **`{etapa}`**: {_bloque_tiempo(datos_etapas.get(etapa))}.")
    if datos_tokens.get("disponible") is True:
        lineas.append(
            f"- **Tokens**: entrada={_v(datos_tokens.get('entrada'))}, "
            f"salida={_v(datos_tokens.get('salida'))}, total={_v(datos_tokens.get('total'))}."
        )
    else:
        lineas.append("- **Tokens**: no disponible (el Proveedor no reportó uso).")
    costo = stats.get("costo_usd")
    if isinstance(costo, int | float) and not isinstance(costo, bool):
        tabla = resultado.get("tabla_precios")
        detalle_tabla = ""
        if isinstance(tabla, Mapping):
            detalle_tabla = (
                f" Tabla de precios: fecha {_v(tabla.get('fecha'))}, fuente "
                f"{_v(tabla.get('fuente'))}, modelo {_v(tabla.get('modelo_chat'))}."
            )
            base_calculo = tabla.get("base_calculo")
            if isinstance(base_calculo, str) and base_calculo.strip():
                detalle_tabla += f" Base de cálculo: {base_calculo.strip()}."
        lineas.append(
            f"- **Costo**: total {costo:.4f} USD; medio por Turno "
            f"{float(stats.get('costo_medio_usd') or 0.0):.6f} USD.{detalle_tabla}"
        )
    else:
        lineas.append(
            "- **Costo**: no disponible (sin tabla de precios verificada para los modelos "
            "de esta corrida o sin uso reportado; no se estiman tarifas aproximadas)."
        )
    uso_proveedor = resultado.get("uso_proveedor")
    if isinstance(uso_proveedor, Mapping):
        totales = uso_proveedor.get("totales")
        if isinstance(totales, Mapping):
            lineas.append(
                f"- **Uso del Proveedor (`usage.opencode`)**: "
                f"{_v(totales.get('llamadas'))} llamadas "
                f"({_v(totales.get('llamadas_upstream'))} upstream, "
                f"{_v(totales.get('llamadas_locales'))} locales); "
                f"`list_cost_usd`={_v(totales.get('list_cost_usd'))}, "
                f"`costo_usd`={_v(totales.get('costo_usd'))}, "
                f"`billing_source`={_v(totales.get('billing_source'))}. El costo de "
                "`resumen` suma los Turnos medidos; `uso_proveedor.totales` incluye además el "
                "calentamiento y la precarga de Memoria no medidos."
            )
    configuracion = resultado.get("configuracion")
    if isinstance(configuracion, Mapping):
        excluidos = configuracion.get("escenarios_excluidos")
        if isinstance(excluidos, list) and excluidos:
            motivos = configuracion.get("motivos_exclusion")
            motivos_map: Mapping[str, Any] = motivos if isinstance(motivos, Mapping) else {}
            detalle = "; ".join(
                f"`{item}`" + (f": {motivos_map[item]}" if item in motivos_map else "")
                for item in excluidos
            )
            lineas.append(f"- **Escenarios excluidos**: {detalle}.")
    por_escenario = resultado.get("por_escenario")
    if isinstance(por_escenario, Mapping):
        con_fallidos = [
            nombre
            for nombre, escenario in por_escenario.items()
            if isinstance(escenario, Mapping) and (escenario.get("fallidos") or 0) > 0
        ]
        if con_fallidos:
            lineas.append(
                "- **Escenarios con Turnos fallidos**: "
                + ", ".join(f"`{nombre}`" for nombre in con_fallidos)
                + ". El escenario `fallido` inyecta un fallo del Proveedor por diseño "
                "(Proveedor falso en `fake`; el puente responde 500 en "
                "`/v1/chat/completions` en `opencode-go`): sus Turnos cuentan en la tasa de "
                "error y no son fallos del arnés."
            )
    return lineas


def _seccion_interrupcion(
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
    *,
    bancos_dir: Path = BANCOS_DIR,
) -> list[str]:
    lineas = [
        "## Interrupción y Manos libres",
        "",
        "**Qué mide.** El comportamiento real de **Manos libres** y la **Interrupción** en "
        "Chromium headless con la app compilada, el backend real con PostgreSQL y el "
        "Proveedor falso guionizado, reproduciendo WAV etiquetados por el micrófono falso. "
        "Mide falsos positivos/negativos del VAD, el tiempo de detección de inicio y de "
        "envío tras el fin de voz con distintos **Silencio de cierre**, si el audio se "
        "detiene y en cuánto tiempo, cuándo el backend recibe `cancel` y persiste el Turno "
        "como `interrumpido`, y si el Turno siguiente conserva el contexto. La línea de "
        "tiempo se ancla al WAV por correlación de la envolvente RMS con los tramos de voz "
        "etiquetados (resolución de trama de 32 ms).",
        "",
    ]
    resultados = [
        (ruta, resultado)
        for (banco, _modo), (ruta, resultado) in seleccionados.items()
        if banco == "interrupcion"
    ]
    if not resultados:
        lineas.extend(
            [
                "Sin resultados versionados del banco `interrupcion`. Correr el arnés de "
                "navegador con `npm run eval:interrupcion` en `frontend/`.",
                "",
            ]
        )
    for ruta, resultado in resultados:
        modo = str(resultado.get("modo", ""))
        sufijo_comando = f" (resultado crudo `{ruta.name}`)"
        etiqueta_banco: str | None = None
        if not _mismo_directorio(bancos_dir, BANCOS_DIR):
            ruta_banco_obj = bancos_dir / "interrupcion.json"
            if ruta_banco_obj.exists():
                nota_arnes = (
                    "el arnés de navegador usa la ruta fija "
                    "`backend/evals/bancos/interrupcion.json`, no el banco seleccionado por "
                    f"`--bancos` (`{ruta_banco_obj}`); copiá o restaurá el banco deseado en "
                    "esa ruta fija antes de correr"
                )
            else:
                nota_arnes = (
                    "el directorio `--bancos` seleccionado no contiene `interrupcion.json`; "
                    "el arnés de navegador usa la ruta fija "
                    "`backend/evals/bancos/interrupcion.json` (copiá o restaurá ahí el banco "
                    "deseado si querés evaluarlo)"
                )
            sufijo_comando += f" — {nota_arnes}"
            etiqueta_banco = (
                "el arnés de navegador usa la ruta fija, no el banco seleccionado por `--bancos`"
            )
        lineas.extend(
            [
                f"### Interrupción y Manos libres — {_etiqueta_modo(modo)}",
                "",
                f"- {_texto_corrida(ruta, resultado, 'interrupcion')}",
                *_linea_sha_historico("interrupcion", resultado, bancos_dir),
                *_lineas_comando_reproducible(
                    "interrupcion",
                    resultado,
                    bancos_dir,
                    "(cd frontend && npm run eval:interrupcion)",
                    sufijo_comando,
                    etiqueta_banco=etiqueta_banco,
                ),
                "- **Qué prueba:** VAD real en Chromium headless, cierre por silencio, "
                "interrupción con parada de audio y `cancel` por WebSocket, persistencia del "
                "Turno interrumpido y contexto del Turno siguiente con audio WAV fijo. No "
                "prueba micrófonos reales, acentos ni modelos de audio reales.",
                "",
                tablas_markdown(resultado),
                "",
                *_lectura_interrupcion(resultado),
                "",
            ]
        )
    return lineas


def _seccion_latencia(
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
    *,
    latencia_fake_n: int,
    bancos_dir: Path = BANCOS_DIR,
) -> list[str]:
    intro = (
        "**Qué mide.** Tiempo a primer audio y p50/p95 por etapa (`stt_ms`, `contexto_ms` "
        "—incluye recuperación e inyección de Memoria—, `primer_delta_ms`, `tts_ms` y "
        "`total_ms`), distribución de estados, tokens y costo por Turno sobre el conjunto "
        "fijo de Turnos del banco `latencia` v1 (sin Herramienta, una Herramienta, varias "
        "frases TTS, interrumpido, fallido y con inyección de Memoria). La tasa de error "
        "es Turnos fallidos / intentos con IC 95 % de Wilson; las interrupciones son estado "
        "propio y no cuentan como error."
    )
    lineas = ["## Latencia y costo", "", intro, ""]
    resultados = [
        (ruta, resultado)
        for (banco, _modo), (ruta, resultado) in seleccionados.items()
        if banco == "latencia"
    ]
    if not resultados:
        lineas.extend(
            [
                "Sin resultados versionados del banco `latencia`.",
                "",
                "Comando de la corrida determinista: "
                "`python -m evals run --banco latencia --modo fake --repeticiones "
                f"{latencia_fake_n}`.",
                "",
            ]
        )
    for ruta, resultado in resultados:
        modo = str(resultado.get("modo", ""))
        lineas.extend(
            [
                f"### Latencia y costo — {_etiqueta_modo(modo)}",
                "",
                f"- {_texto_corrida(ruta, resultado, 'latencia')}",
                *_linea_sha_historico("latencia", resultado, bancos_dir),
                *_lineas_comando_reproducible(
                    "latencia",
                    resultado,
                    bancos_dir,
                    _comando_reproduccion("latencia", resultado, bancos_dir),
                ),
                f"- **Qué prueba:** {_que_prueba_suite('latencia', modo, resultado)}",
                "",
                tablas_markdown(resultado),
                "",
                *_lectura_latencia(resultado),
                "",
            ]
        )
    hay_real = any(
        isinstance(resultado.get("modo"), str) and resultado.get("modo") != "fake"
        for _, resultado in resultados
    )
    if not hay_real:
        lineas.extend(
            [
                "### Latencia y costo — corrida real",
                "",
                "**Estado:** pendiente de la corrida real (ticket 06). El modo "
                "`opencode-go` (chat y embeddings reales contra OpenCode Go con audio "
                "simulado determinista) y la corrida real con presupuesto se agregan en el "
                "ticket 06; cuando exista el resultado "
                "`backend/evals/resultados/*-latencia-opencode-go.json`, regenerar este "
                "informe con `python -m evals reporte`.",
                "",
                "Comando reproducible (con tope de presupuesto): "
                "`python -m evals run --banco latencia --modo opencode-go --repeticiones 5 "
                "--presupuesto-max-usd 0.5`.",
                "",
            ]
        )
    return lineas


def _seccion_modos(seleccionados: Mapping[tuple[str, str], dict[str, Any]]) -> list[str]:
    hay_go = any(modo == "opencode-go" for (_, modo) in seleccionados)
    hay_console = any(modo == "opencode-console" for (_, modo) in seleccionados)
    lineas = [
        "## Qué prueba y qué NO prueba cada modo",
        "",
        "| Modo | Qué prueba | Qué NO prueba |",
        "|---|---|---|",
        "| `fake` (determinista) | Arnés, contrato WebSocket/REST, ejecución de "
        "Herramientas, persistencia, grader determinista, métricas por etapa, "
        "interrupción/VAD con WAV etiquetados y overhead propio del pipeline sin red. | "
        "Calidad de un modelo, red externa, STT/TTS reales y latencia de un LLM real; el "
        "costo de modelos falsos no está disponible. |",
        "| `opencode-go` | Chat y embeddings reales contra OpenCode Go (selección de "
        "Herramientas, Memoria, latencia del LLM y red del proveedor); STT/TTS simulados "
        "de forma determinista. | STT/TTS reales, red de audio y calidad de la voz; "
        "depende de la clave y del presupuesto de la corrida. |",
        "| `opencode-console` (previsto, no implementado) | Audio real (STT/TTS), chat, "
        "embeddings y búsqueda web cuando el propietario cargue créditos. | Comparación "
        "entre proveedores o modelos (fuera de alcance); pendiente de créditos OpenCode "
        "Console y no implementado en Fase B (ticket 14). |",
        "",
    ]
    if not hay_go:
        lineas.extend(
            [
                "**Estado de las corridas reales con OpenCode Go:** pendiente de clave "
                "OpenCode Go (ticket 06). Comandos reproducibles:",
                "",
                "```bash",
                "python -m evals run --banco tool_calling --modo opencode-go "
                "--presupuesto-max-usd 0.5",
                "python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5",
                "python -m evals run --banco latencia --modo opencode-go --repeticiones 5 "
                "--presupuesto-max-usd 0.5",
                "```",
                "",
            ]
        )
    if not hay_console:
        lineas.extend(
            [
                "**Audio real (OpenCode Console, modo previsto `opencode-console`):** "
                "pendiente de créditos OpenCode Console y no implementado en Fase B (ticket "
                "14). El CLI reconoce `--modo opencode-console` y devuelve código 1 con un "
                "mensaje claro sin tocar la base ni la red; no es todavía un comando "
                "ejecutable de corrida.",
                "",
            ]
        )
    return lineas


def _lineas_fallos_suite(resultado: Mapping[str, Any], banco_id: str, modo: str) -> list[str]:
    stats = _resumen_stats(resultado)
    banco = resultado.get("banco")
    version = banco.get("version") if isinstance(banco, Mapping) else None
    etiqueta = f"`{banco_id}` v{_v(version)} — {_etiqueta_modo(modo)}"
    lineas: list[str] = []
    if banco_id in {"tool_calling", "memoria"}:
        casos = resultado.get("casos")
        casos_lista = (
            [caso for caso in casos if isinstance(caso, Mapping)] if isinstance(casos, list) else []
        )
        fallidos = [caso for caso in casos_lista if caso.get("passed") is not True]
        if not fallidos:
            lineas.append(
                f"- {etiqueta}: sin fallos de expectativa ni errores de ejecución "
                f"(aciertos {_v(stats.get('aciertos'))}/{_v(stats.get('n'))}; tasa de error "
                f"{_pct(stats.get('tasa_error'))})."
            )
            return lineas
        lineas.append(
            f"- {etiqueta}: {len(fallidos)} caso(s) sin pasar de {_v(stats.get('n'))}; "
            f"tasa de error {_pct(stats.get('tasa_error'))} "
            f"(IC 95 % {_ic_texto(stats.get('ic95_wilson'))})."
        )
        for caso in fallidos[:20]:
            error = caso.get("error")
            errores = caso.get("errores")
            lineas.append(
                f"  - `{_v(caso.get('id'))}`: estado={_v(caso.get('estado'))}; "
                f"error={_json_texto(error)}; errores={_json_texto(errores)}"
            )
        if len(fallidos) > 20:
            lineas.append(f"  - … y {len(fallidos) - 20} caso(s) más en el JSON crudo.")
        return lineas
    if banco_id == "latencia":
        lineas.append(
            f"- {etiqueta}: tasa de error {_pct(stats.get('tasa_error'))} "
            f"({_v(stats.get('fallidos'))}/{_v(stats.get('intentos'))} Turnos fallidos; "
            f"IC 95 % {_ic_texto(stats.get('tasa_error_ic95_wilson'))}); errores del arnés: "
            f"{_v(stats.get('errores'))}."
        )
        por_escenario = resultado.get("por_escenario")
        if isinstance(por_escenario, Mapping):
            con_fallidos = [
                nombre
                for nombre, escenario in por_escenario.items()
                if isinstance(escenario, Mapping) and (escenario.get("fallidos") or 0) > 0
            ]
            if con_fallidos:
                inyeccion = (
                    "el puente responde 500 en `/v1/chat/completions`"
                    if modo == "opencode-go"
                    else "el Proveedor falso responde 500 en `/v1/chat/completions`"
                )
                lineas.append(
                    "  - Escenarios con Turnos fallidos: "
                    + ", ".join(f"`{nombre}`" for nombre in con_fallidos)
                    + f" (fallo del Proveedor inyectado por diseño en `fallido`: {inyeccion}; "
                    "cuenta en la tasa de error y no es un fallo del arnés)."
                )
        casos = resultado.get("casos")
        casos_lista = (
            [caso for caso in casos if isinstance(caso, Mapping)] if isinstance(casos, list) else []
        )
        no_pasados = [caso for caso in casos_lista if caso.get("passed") is not True]
        for caso in no_pasados[:20]:
            lineas.append(
                f"  - `{_v(caso.get('id'))}` (repetición {_v(caso.get('repeticion'))}): "
                f"estado={_v(caso.get('estado'))}; error={_json_texto(caso.get('error'))}; "
                f"errores={_json_texto(caso.get('errores'))}"
            )
        if not no_pasados and not (stats.get("errores") or 0):
            lineas.append("  - Sin fallos de expectativa ni errores del arnés.")
        return lineas
    if banco_id == "interrupcion":
        fallidos_n = stats.get("fallidos")
        if not fallidos_n:
            lineas.append(
                f"- {etiqueta}: sin fallos ({_v(stats.get('passed'))}/{_v(stats.get('n'))} "
                "escenarios OK)."
            )
            return lineas
        lineas.append(
            f"- {etiqueta}: {_v(fallidos_n)} escenario(s) fallido(s) de {_v(stats.get('n'))}."
        )
        escenarios = resultado.get("escenarios")
        if isinstance(escenarios, list):
            for escenario in escenarios:
                if not isinstance(escenario, Mapping) or escenario.get("passed") is True:
                    continue
                lineas.append(
                    f"  - `{_v(escenario.get('id'))}`: {_json_texto(escenario.get('errores'))}"
                )
        return lineas
    return lineas


def _hay_fallos_reales(resultado: Mapping[str, Any], banco_id: str) -> bool:
    stats = _resumen_stats(resultado)
    if banco_id in {"tool_calling", "memoria"}:
        casos = resultado.get("casos")
        if isinstance(casos, list):
            return any(
                isinstance(caso, Mapping) and caso.get("passed") is not True for caso in casos
            )
        return bool(stats.get("errores") or stats.get("fallidos"))
    if banco_id == "interrupcion":
        return bool(stats.get("fallidos"))
    if banco_id == "latencia":
        casos = resultado.get("casos")
        if isinstance(casos, list) and any(
            isinstance(caso, Mapping) and caso.get("passed") is not True for caso in casos
        ):
            return True
        return bool(stats.get("errores"))
    return False


def _seccion_fallos(
    seleccionados: Mapping[tuple[str, str], tuple[Path, dict[str, Any]]],
) -> list[str]:
    lineas = [
        "## Análisis de fallos",
        "",
        "Fallos y errores de ejecución leídos de cada resultado crudo (los fallos de "
        "expectativa se separan de los errores del Proveedor o del arnés).",
        "",
    ]
    hay_fallos = False
    for (banco_id, modo), (_, resultado) in seleccionados.items():
        lineas.extend(_lineas_fallos_suite(resultado, banco_id, modo))
        if _hay_fallos_reales(resultado, banco_id):
            hay_fallos = True
    if not hay_fallos:
        lineas.append(
            "- No hay fallos de expectativa ni errores del arnés en las corridas seleccionadas."
        )
    lineas.append("")
    return lineas


def _seccion_limites(seleccionados: Mapping[tuple[str, str], dict[str, Any]]) -> list[str]:
    muestras: list[str] = []
    min_max_interrupcion: tuple[int, int] | None = None
    for (banco_id, modo), resultado in seleccionados.items():
        stats = _resumen_stats(resultado)
        muestras.append(f"{banco_id} ({modo}) N={_v(stats.get('n'))}")
        if banco_id == "interrupcion":
            tiempos = stats.get("tiempos_ms")
            if isinstance(tiempos, Mapping):
                ns: list[int] = []
                for bloque in tiempos.values():
                    if isinstance(bloque, Mapping):
                        valor_n = bloque.get("n")
                        if isinstance(valor_n, int) and not isinstance(valor_n, bool):
                            ns.append(valor_n)
                if ns:
                    min_max_interrupcion = (min(ns), max(ns))
    lineas = [
        "## Límites",
        "",
        "- **Fake vs real**: en modo `fake` el Proveedor falso emite las llamadas y "
        "respuestas guionizadas: verifica el arnés, el contrato WebSocket/REST, el grader y "
        "la persistencia, pero **no** mide la calidad de un modelo, ni red externa, ni "
        "STT/TTS reales. `opencode-go` = LLM/embeddings reales con audio simulado "
        "determinista; `opencode-console` = modo previsto de audio real pendiente de "
        "créditos OpenCode Console (no implementado en Fase B, ticket 14).",
        "- **Audio simulado vs real**: la eval de Interrupción usa WAV sintetizados "
        "(voces SAPI locales y ruido pseudoaleatorio) reproducidos por el micrófono falso "
        "de Chromium; no cubre micrófonos reales, acentos, ruido de sala ni modelos de "
        "audio reales.",
        "- **Overhead propio vs red**: las latencias fake incluyen el overhead del "
        "`TestClient`, PostgreSQL y el Proveedor falso locales; no representan latencia "
        "de producción ni de un modelo real. Las corridas reales incluyen la red y el "
        "modelo del proveedor, pero no red de audio mientras STT/TTS sean simulados.",
        "- **Tamaños de muestra**: "
        + ("; ".join(muestras) if muestras else "sin corridas")
        + "."
        + (
            f" En Interrupción las métricas de tiempos tienen entre {min_max_interrupcion[0]} "
            f"y {min_max_interrupcion[1]} muestras, así que p95 con N<5 es el máximo observado "
            "y no una cola estable."
            if min_max_interrupcion is not None
            else ""
        )
        + _nota_muestra_latencia_real(seleccionados),
        "- **Estadística**: proporciones con IC 95 % de Wilson; latencias con percentiles "
        "nearest-rank. No se hacen tests de significancia ni comparaciones que los datos "
        "no soporten.",
        "- **Costo**: solo se calcula con uso reportado y una tabla de precios versionada "
        "con fecha y fuente; si falta alguno, `costo_usd` es `null` y las tablas muestran "
        "`no disponible`. En modo fake los modelos falsos no tienen tarifa. En "
        "`opencode-go` el costo real sale de `usage.opencode.list_cost` por llamada; "
        "`resumen.costo_usd` suma los Turnos medidos y `uso_proveedor.totales` incluye "
        "además el calentamiento y la precarga de Memoria no medidos.",
        "- **Fecha y commit**: cada corrida registra su fecha UTC y el commit del worktree; "
        "los resultados no se reescriben. Una corrida real no ejecutada se publica como "
        "pendiente con su comando y sin cifras simuladas.",
        "- **Privacidad**: los resultados crudos no contienen PII real, claves, "
        "cabeceras `Authorization`, audio ni vectores, pero sí incluyen los textos "
        "sintéticos de los escenarios (enunciados, guiones y expectativas), las "
        "respuestas y argumentos del modelo y los Recuerdos de prueba necesarios para "
        "auditar fallos (p. ej. `prompt_recuerdos`, `recuerdos_finales`, "
        "`turnos_persistidos`). Los logs de producción (`turn`/`turn_metrics`) y las "
        "trazas OTel no llevan contenido de conversación, Recuerdos, audio, vectores ni "
        "Clave.",
        "",
    ]
    return lineas


def _seccion_reproduccion(latencia_fake_n: int) -> list[str]:
    return [
        "## Reproducción",
        "",
        "Desde `backend/` (con PostgreSQL y pgvector migrados; `DATABASE_URL` apunta a la "
        "base de pruebas; sin red externa en modo fake):",
        "",
        "```bash",
        "python -m evals validar",
        "python -m evals run --banco tool_calling --modo fake",
        "python -m evals run --banco memoria --modo fake",
        f"python -m evals run --banco latencia --modo fake --repeticiones {latencia_fake_n}",
        "python -m evals tablas",
        "python -m evals reporte",
        "python -m evals reporte --verificar",
        "```",
        "",
        "Interrupción y Manos libres (arnés de navegador; stack levantado según "
        "[`backend/evals/README.md`](../backend/evals/README.md#banco-interrupcion-v1-y-arnés-de-navegador)):",
        "",
        "```bash",
        "cd frontend",
        "npm run eval:interrupcion",
        "```",
        "",
        "Corridas reales opcionales (requieren `OPENCODE_API_KEY`; consumen "
        "presupuesto y leen el tope de `--presupuesto-max-usd`):",
        "",
        "```bash",
        "python -m evals run --banco tool_calling --modo opencode-go --presupuesto-max-usd 0.5",
        "python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5",
        "python -m evals run --banco latencia --modo opencode-go --repeticiones 5 "
        "--presupuesto-max-usd 0.5",
        "```",
        "",
        "El modo previsto `opencode-console` (audio real con OpenCode Console) está pendiente "
        "de créditos y no implementado en Fase B (ticket 14): `--modo opencode-console` se "
        "acepta en el CLI pero devuelve código 1 con un mensaje claro sin ejecutar corrida.",
        "",
    ]


def _nota_muestra_latencia_real(
    seleccionados: Mapping[tuple[str, str], dict[str, Any]],
) -> str:
    resultado = seleccionados.get(("latencia", "opencode-go"))
    if not isinstance(resultado, Mapping):
        return ""
    configuracion = resultado.get("configuracion")
    if not isinstance(configuracion, Mapping):
        return ""
    repeticiones = configuracion.get("repeticiones")
    if not isinstance(repeticiones, int) or isinstance(repeticiones, bool):
        return ""
    return (
        f" En Latencia `opencode-go` hay {repeticiones} repeticiones por escenario: los p95 "
        "por escenario se calculan con esa muestra chica (con N<5 son el máximo observado) y "
        "los tiempos incluyen la red y el modelo del proveedor con audio simulado."
    )


def _latencia_fake_repeticiones(seleccionados: Mapping[tuple[str, str], dict[str, Any]]) -> int:
    resultado = seleccionados.get(("latencia", "fake"))
    if isinstance(resultado, Mapping):
        configuracion = resultado.get("configuracion")
        if isinstance(configuracion, Mapping):
            repeticiones = configuracion.get("repeticiones")
            if (
                isinstance(repeticiones, int)
                and not isinstance(repeticiones, bool)
                and repeticiones >= 1
            ):
                return repeticiones
    return 20


def generar_reporte(
    resultados_dir: Path = RESULTADOS_DIR,
    bancos_dir: Path = BANCOS_DIR,
) -> str:
    """Genera el informe consolidado Markdown a partir de los JSON crudos."""
    con_rutas = _seleccionar_con_rutas(resultados_dir)
    seleccionados = {clave: datos for clave, (_, datos) in con_rutas.items()}
    latencia_n = _latencia_fake_repeticiones(seleccionados)

    lineas: list[str] = [
        "# Evaluación de voz de Vox",
        "",
        "> Informe generado automáticamente desde los resultados crudos JSON de "
        "`backend/evals/resultados/` con `python -m evals reporte`. No editar a mano: "
        "cualquier cambio en los JSON o en los bancos se refleja al regenerar, y "
        "`python -m evals reporte --verificar` (y la suite de pruebas) falla si queda "
        "desincronizado. Metodología y comandos detallados en "
        "[`backend/evals/README.md`](../backend/evals/README.md) y en el "
        "[ADR 0008](adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).",
        "",
        "## Problema",
        "",
        "Un asistente de voz no se evalúa con afirmaciones cualitativas: importa cuánto "
        "tarda en sonar la primera frase, cuánto cuesta un Turno, cuánto acierta al elegir "
        "y ejecutar Herramientas, si la Memoria guarda, actualiza, olvida y aísla Perfiles "
        "sin fugas, y si la Interrupción corta a tiempo. Este informe consolida la evidencia "
        "medible de Vox 1.1 a partir de corridas reproducibles con fecha, commit, banco y "
        "hash.",
        "",
        "## Método",
        "",
        "- **Arnés de backend** (`python -m evals`): recorre el backend real (WebSocket "
        "`/ws/conversation`, API REST y PostgreSQL con pgvector) con el Proveedor falso en "
        "proceso o, en modo real, con un Proveedor puente hacia OpenCode Go; cada caso "
        "estrena Perfil y Conversación con UUID.",
        "- **Arnés de navegador** (Playwright + Chromium headless): reproduce WAV "
        "etiquetados por el micrófono falso contra la app compilada, el backend real y el "
        "Proveedor falso para Interrupción y Manos libres.",
        "- **Bancos versionados** con manifiesto SHA-256 canónico y validador offline; "
        "graders deterministas sin juez LLM; resultados crudos JSON versionados en "
        "`backend/evals/resultados/`.",
        "- **Estadística**: proporciones con IC 95 % de Wilson "
        "(`z = 1.959963984540054`); latencias con p50/p95 nearest-rank "
        "(`rango = ceil(p/100 · n)`); tasa de error = Turnos fallidos / intentos (las "
        "interrupciones son estado propio, no error). Costo solo con uso reportado y tabla "
        "de precios versionada; si falta, `no disponible`.",
        "- **Modos**: `fake` (determinista, Proveedor falso, sin red externa), "
        "`opencode-go` (chat y embeddings reales contra OpenCode Go; STT/TTS simulados de "
        "forma determinista) y `opencode-console` (previsto: audio real, pendiente de "
        "créditos y no implementado en Fase B, ticket 14).",
        "",
        *_seccion_bancos(con_rutas, bancos_dir),
        "",
        *_seccion_condiciones(con_rutas),
        "",
        *_seccion_suite(
            banco_id="tool_calling",
            seleccionados=con_rutas,
            intro=(
                "**Qué mide.** El contrato de tool calling de las Herramientas de Vox con "
                "un banco de 50 casos en español e inglés (una y varias Herramientas, sin "
                "Herramienta, argumentos inválidos, errores estructurados, búsqueda web "
                "desactivada y límite de iteraciones). El grader verifica estado, "
                "Herramientas y orden, argumentos contra esquema, resultado, pasos, texto "
                "y efectos observables (eventos, API, logs)."
            ),
            pendiente_real=(
                "pendiente de clave OpenCode Go (corrida real del ticket 06). Cuando exista "
                "el resultado `backend/evals/resultados/*-tool_calling-opencode-go.json`, "
                "regenerar con `python -m evals reporte`."
            ),
            comando_real=(
                "python -m evals run --banco tool_calling --modo opencode-go "
                "--presupuesto-max-usd 0.5"
            ),
            bancos_dir=bancos_dir,
        ),
        "",
        *_seccion_suite(
            banco_id="memoria",
            seleccionados=con_rutas,
            intro=(
                "**Qué mide.** El ciclo de vida de la Memoria de Vox en 30 escenarios y "
                "siete categorías (guardar explícito y automático, actualizar preferencia, "
                "contradecir, olvidar, aislar Perfiles y fallback sin embeddings). Verifica "
                "los Recuerdos en PostgreSQL, la API `/api/memories`, el bloque inyectado en "
                "el prompt recibido por el Proveedor falso y `turn_metrics`, con contadores "
                "de contaminación entre Perfiles y duplicados residuales."
            ),
            pendiente_real=(
                "pendiente de clave OpenCode Go (corrida real del ticket 06). Cuando exista "
                "el resultado `backend/evals/resultados/*-memoria-opencode-go.json`, "
                "regenerar con `python -m evals reporte`."
            ),
            comando_real=(
                "python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5"
            ),
            bancos_dir=bancos_dir,
        ),
        "",
        *_seccion_interrupcion(con_rutas, bancos_dir=bancos_dir),
        "",
        *_seccion_latencia(con_rutas, latencia_fake_n=latencia_n, bancos_dir=bancos_dir),
        "",
        *_seccion_modos(seleccionados),
        "",
        *_seccion_fallos(con_rutas),
        "",
        *_seccion_limites(seleccionados),
        "",
        *_seccion_reproduccion(latencia_n),
    ]
    return "\n".join(lineas).rstrip() + "\n"


__all__ = ["generar_reporte", "seleccionar_resultados"]
