"""Deriva las etiquetas reales por intervalos de los WAV de la eval de interrupción.

El etiquetado se calcula desde el audio, no desde comentarios ni tiempos escritos a
mano: envolvente RMS con ventana de 20 ms, hop de 10 ms, umbral de -40 dBFS
(RMS 0,01), unión de huecos menores o iguales a 120 ms y descarte de tramos
activos menores a 40 ms. Los intervalos activos se etiquetan como `voz` (fixtures
de voz) o `ruido` (fixture de ruido); el complemento se etiqueta como `silencio`.
Los intervalos cubren exactamente [0, duracion_ms] y no se solapan.

Uso (desde la raíz, con Python del backend o cualquiera >= 3.11):

    python scripts/eval/etiquetar_wavs.py

Reescribe los JSON `*.etiquetas.json` junto a cada WAV.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import struct
import wave
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[2]
FIXTURES = RAIZ / "frontend" / "e2e" / "fixtures"

VENTANA_MS = 20
HOP_MS = 10
UMBRAL_RMS = 0.01
UMBRAL_DBFS = -40.0
HUECO_MIN_MS = 120
DURACION_MIN_MS = 40

FIXTURES_META: dict[str, dict[str, Any]] = {
    "manos-libres": {
        "wav": FIXTURES / "manos-libres.wav",
        "etiquetas": FIXTURES / "manos-libres.etiquetas.json",
        "tipo": "voz_es",
        "clase_activa": "voz",
        "descripcion": (
            "Dos ráfagas de voz sintetizada en español ('hola' y 'manos libres') "
            "separadas por una pausa y seguidas de silencio; fixture existente reutilizado."
        ),
        "texto": "hola, manos libres",
        "origen": "voz sintetizada es-ES (Microsoft Helena), fixture previo del repositorio",
        "pii": "sin PII: voz sintética con texto fijo",
    },
    "interrupcion": {
        "wav": FIXTURES / "interrupcion.wav",
        "etiquetas": FIXTURES / "interrupcion.etiquetas.json",
        "tipo": "voz_es",
        "clase_activa": "voz",
        "descripcion": (
            "Dos tramos de voz sintetizada en español ('hola vox' y 'espera un momento') "
            "separados por un silencio largo; el segundo tramo dispara la Interrupción "
            "mientras Vox responde; fixture existente reutilizado."
        ),
        "texto": "hola vox / espera un momento",
        "origen": "voz sintetizada es-ES (Microsoft Helena), fixture previo del repositorio",
        "pii": "sin PII: voz sintética con texto fijo",
    },
    "silencio": {
        "wav": FIXTURES / "eval" / "silencio.wav",
        "etiquetas": FIXTURES / "eval" / "silencio.etiquetas.json",
        "tipo": "silencio",
        "clase_activa": "silencio",
        "descripcion": "3,0 s de silencio digital puro (muestras en cero), sin voz.",
        "origen": "generado por scripts/eval/generar_fixtures_voz.py (silencio digital)",
        "pii": "sin PII: silencio digital",
    },
    "ruido": {
        "wav": FIXTURES / "eval" / "ruido.wav",
        "etiquetas": FIXTURES / "eval" / "ruido.etiquetas.json",
        "tipo": "ruido",
        "clase_activa": "ruido",
        "descripcion": (
            "3,5 s de ruido blanco pseudoaleatorio con semilla fija 20261221, "
            "sin voz; candidato a falso positivo del VAD."
        ),
        "origen": (
            "generado por scripts/eval/generar_fixtures_voz.py "
            "(random.Random(20261221), amplitud uniforme int16 [-3932, 3932])"
        ),
        "pii": "sin PII: ruido pseudoaleatorio",
    },
    "voz-corta": {
        "wav": FIXTURES / "eval" / "voz-corta.wav",
        "etiquetas": FIXTURES / "eval" / "voz-corta.etiquetas.json",
        "tipo": "voz_es_corta",
        "clase_activa": "voz",
        "descripcion": (
            "Voz sintetizada en español ('sí', Rate=3) de menos de 250 ms (habla mínima "
            "del VAD), con silencio antes y después; candidata a falso negativo documentado."
        ),
        "texto": "sí",
        "origen": (
            "generado por scripts/eval/generar_fixtures_voz.py "
            "(Microsoft Helena Desktop, Rate=3, padding a 3,0 s)"
        ),
        "pii": "sin PII: voz sintética con texto fijo",
    },
    "voz-ingles": {
        "wav": FIXTURES / "eval" / "voz-ingles.wav",
        "etiquetas": FIXTURES / "eval" / "voz-ingles.etiquetas.json",
        "tipo": "voz_en",
        "clase_activa": "voz",
        "descripcion": (
            "Voz sintetizada en inglés ('Hello Vox, what time is it?') con silencio "
            "inicial y final; escenario de manos libres en inglés."
        ),
        "texto": "Hello Vox, what time is it?",
        "origen": (
            "generado por scripts/eval/generar_fixtures_voz.py "
            "(Microsoft Zira Desktop, Rate=0, padding a 6,0 s)"
        ),
        "pii": "sin PII: voz sintética con texto fijo",
    },
}


def leer_wav_pcm16(ruta: Path) -> tuple[int, int, list[int]]:
    with wave.open(str(ruta), "rb") as entrada:
        canales = entrada.getnchannels()
        ancho = entrada.getsampwidth()
        tasa = entrada.getframerate()
        total = entrada.getnframes()
        crudo = entrada.readframes(total)
    if canales != 1 or ancho != 2:
        raise ValueError(f"{ruta}: se esperaba WAV mono de 16 bits")
    muestras = list(struct.unpack(f"<{total}h", crudo)) if total else []
    return tasa, canales, muestras


def _fusionar(intervalos: list[list[int]], hueco_max: int) -> list[list[int]]:
    fusionados: list[list[int]] = []
    for inicio, fin in intervalos:
        if fusionados and inicio - fusionados[-1][1] <= hueco_max:
            fusionados[-1][1] = max(fusionados[-1][1], fin)
        else:
            fusionados.append([inicio, fin])
    return fusionados


def etiquetar_muestras(
    muestras: list[int],
    tasa: int,
    *,
    clase_activa: str,
    duracion_ms: int | None = None,
) -> list[dict[str, Any]]:
    fin_audio_ms = (
        duracion_ms if duracion_ms is not None else round(len(muestras) / tasa * 1000)
    )
    ventana = max(1, round(tasa * VENTANA_MS / 1000))
    hop = max(1, round(tasa * HOP_MS / 1000))
    activos: list[list[int]] = []
    if len(muestras) >= ventana:
        for inicio in range(0, len(muestras) - ventana + 1, hop):
            tramo = muestras[inicio : inicio + ventana]
            rms = math.sqrt(sum((valor / 32768.0) ** 2 for valor in tramo) / ventana)
            if rms >= UMBRAL_RMS:
                inicio_ms = round(inicio / tasa * 1000)
                fin_ms = round((inicio + ventana) / tasa * 1000)
                activos.append([inicio_ms, fin_ms])
    fusionados = _fusionar(activos, HUECO_MIN_MS)
    activos_validos = [
        [inicio, fin] for inicio, fin in fusionados if fin - inicio >= DURACION_MIN_MS
    ]
    intervalos: list[dict[str, Any]] = []
    cursor = 0
    for inicio, fin in activos_validos:
        inicio = max(cursor, min(inicio, fin_audio_ms))
        fin = max(inicio, min(fin, fin_audio_ms))
        if inicio > cursor:
            intervalos.append({"tipo": "silencio", "inicio_ms": cursor, "fin_ms": inicio})
        if fin > inicio:
            intervalos.append({"tipo": clase_activa, "inicio_ms": inicio, "fin_ms": fin})
        cursor = fin
    if cursor < fin_audio_ms:
        intervalos.append({"tipo": "silencio", "inicio_ms": cursor, "fin_ms": fin_audio_ms})
    if not intervalos:
        intervalos.append({"tipo": "silencio", "inicio_ms": 0, "fin_ms": fin_audio_ms})
    return intervalos


def _sha256(ruta: Path) -> str:
    return hashlib.sha256(ruta.read_bytes()).hexdigest()


def etiquetar_fixture(nombre: str) -> dict[str, Any]:
    meta = FIXTURES_META[nombre]
    ruta_wav: Path = meta["wav"]
    ruta_etiquetas: Path = meta["etiquetas"]
    tasa, canales, muestras = leer_wav_pcm16(ruta_wav)
    duracion_ms = round(len(muestras) / tasa * 1000)
    intervalos = etiquetar_muestras(
        muestras, tasa, clase_activa=meta["clase_activa"], duracion_ms=duracion_ms
    )
    etiquetas: dict[str, Any] = {
        "schema_version": 1,
        "id": nombre,
        "archivo": ruta_wav.relative_to(FIXTURES).as_posix(),
        "tipo": meta["tipo"],
        "descripcion": meta["descripcion"],
        "texto": meta.get("texto"),
        "origen": meta["origen"],
        "pii": meta["pii"],
        "formato": {
            "tasa_hz": tasa,
            "canales": canales,
            "bits": 16,
            "duracion_ms": duracion_ms,
        },
        "wav_sha256": _sha256(ruta_wav),
        "etiquetado": {
            "metodo": "envolvente_rms",
            "ventana_ms": VENTANA_MS,
            "hop_ms": HOP_MS,
            "umbral_rms": UMBRAL_RMS,
            "umbral_dbfs": UMBRAL_DBFS,
            "hueco_min_ms": HUECO_MIN_MS,
            "duracion_min_ms": DURACION_MIN_MS,
            "script": "scripts/eval/etiquetar_wavs.py",
            "nota": (
                "Intervalos derivados del audio real mediante el script reproducible; "
                "no se usan tiempos de comentarios."
            ),
        },
        "intervalos": intervalos,
        "tramos_voz": [
            {"inicio_ms": item["inicio_ms"], "fin_ms": item["fin_ms"]}
            for item in intervalos
            if item["tipo"] == "voz"
        ],
    }
    ruta_etiquetas.parent.mkdir(parents=True, exist_ok=True)
    ruta_etiquetas.write_text(
        json.dumps(etiquetas, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return etiquetas


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "fixtures",
        nargs="*",
        choices=sorted(FIXTURES_META),
        help="Fixtures a etiquetar (por defecto, todos)",
    )
    args = parser.parse_args(argv)
    nombres = list(args.fixtures) or [
        "manos-libres",
        "interrupcion",
        "silencio",
        "ruido",
        "voz-corta",
        "voz-ingles",
    ]
    for nombre in nombres:
        etiquetas = etiquetar_fixture(nombre)
        voz = etiquetas["tramos_voz"]
        print(
            f"{nombre}: {etiquetas['formato']['duracion_ms']} ms, "
            f"voz={[(t['inicio_ms'], t['fin_ms']) for t in voz]}, "
            f"sha256_wav={etiquetas['wav_sha256'][:12]}…"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
