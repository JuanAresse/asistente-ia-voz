"""Genera los WAV etiquetables nuevos para la eval de Interrupción y Manos libres.

Los dos WAV existentes (`manos-libres.wav` e `interrupcion.wav`) no se tocan.
Este script crea, una sola vez y de forma reproducible, los fixtures nuevos en
`frontend/e2e/fixtures/eval/`:

- `silencio.wav`: 3,0 s de silencio digital puro (muestras en cero).
- `ruido.wav`: 3,5 s de ruido blanco pseudoaleatorio con semilla fija (20261221),
  amplitud uniforme en [-3932, 3932] de int16 (RMS aprox. 0,069, -23 dBFS).
- `voz-corta.wav`: voz sintetizada en español ("sí", Microsoft Helena Desktop,
  Rate=3) de menos de 250 ms (habla mínima del VAD), con silencio alrededor.
- `voz-ingles.wav`: voz sintetizada en inglés ("Hello Vox, what time is it?",
  Microsoft Zira Desktop, Rate=0) con silencio inicial y final.

Los WAV se commitean y las pruebas/CI no los regeneran. Para volver a generarlos
en Windows con las voces SAPI instaladas:

    python scripts/eval/generar_fixtures_voz.py
    python scripts/eval/etiquetar_wavs.py

Sin PII: las voces son sintéticas y los textos son fijos.
"""

from __future__ import annotations

import argparse
import random
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DIR_FIXTURES = RAIZ / "frontend" / "e2e" / "fixtures" / "eval"

TASA_HZ = 22050
SEMILLA_RUIDO = 20261221
AMPLITUD_RUIDO_INT16 = 3932
VOZ_ES = "Microsoft Helena Desktop"
VOZ_EN = "Microsoft Zira Desktop"
TEXTO_VOZ_CORTA = "sí"
TEXTO_VOZ_INGLES = "Hello Vox, what time is it?"


def escribir_wav(ruta: Path, muestras: list[int], *, tasa: int = TASA_HZ) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(ruta), "wb") as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(tasa)
        salida.writeframes(struct.pack(f"<{len(muestras)}h", *muestras))


def leer_wav(ruta: Path) -> tuple[int, list[int]]:
    with wave.open(str(ruta), "rb") as entrada:
        if entrada.getnchannels() != 1 or entrada.getsampwidth() != 2:
            raise SystemExit(f"{ruta}: se esperaba WAV mono de 16 bits")
        tasa = entrada.getframerate()
        crudo = entrada.readframes(entrada.getnframes())
    cantidad = len(crudo) // 2
    return tasa, list(struct.unpack(f"<{cantidad}h", crudo))


def remuestrear(muestras: list[int], origen: int, destino: int) -> list[int]:
    if origen == destino:
        return list(muestras)
    if not muestras:
        return []
    total = max(1, round(len(muestras) * destino / origen))
    salida: list[int] = []
    for indice in range(total):
        posicion = indice * origen / destino
        base = int(posicion)
        fraccion = posicion - base
        actual = muestras[min(base, len(muestras) - 1)]
        siguiente = muestras[min(base + 1, len(muestras) - 1)]
        salida.append(round(actual + (siguiente - actual) * fraccion))
    return salida


def sintetizar(texto: str, voz: str, rate: int, salida: Path) -> None:
    if sys.platform != "win32":
        raise SystemExit(
            "La síntesis usa System.Speech (SAPI) de Windows; los WAV ya están "
            "commiteados en frontend/e2e/fixtures/eval/ y no hace falta regenerarlos."
        )
    with tempfile.NamedTemporaryFile(
        "w", suffix=".txt", delete=False, encoding="utf-8"
    ) as archivo_texto:
        archivo_texto.write(texto)
        ruta_texto = Path(archivo_texto.name)
    guion = f"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voces = @($s.GetInstalledVoices() | ForEach-Object {{ $_.VoiceInfo.Name }})
if ($voces -notcontains '{voz}') {{
  [Console]::Error.WriteLine("voz no instalada: {voz}; disponibles: " + ($voces -join ', '))
  exit 2
}}
$s.SelectVoice('{voz}')
$s.Rate = {rate}
$s.Volume = 100
$s.SetOutputToWaveFile('{salida}')
$s.Speak([System.IO.File]::ReadAllText('{ruta_texto}', [System.Text.Encoding]::UTF8))
$s.Dispose()
"""
    try:
        resultado = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", guion],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
    finally:
        ruta_texto.unlink(missing_ok=True)
    if resultado.returncode != 0:
        detalle = (resultado.stderr or resultado.stdout).strip()
        raise SystemExit(f"No se pudo sintetizar con {voz}: {detalle}")


def _con_padding(
    muestras: list[int],
    *,
    silencio_inicial_ms: int,
    duracion_total_ms: int,
    tasa: int = TASA_HZ,
) -> list[int]:
    inicial = [0] * round(tasa * silencio_inicial_ms / 1000)
    total = round(tasa * duracion_total_ms / 1000)
    cuerpo = [*inicial, *muestras]
    if len(cuerpo) < total:
        cuerpo.extend([0] * (total - len(cuerpo)))
    return cuerpo[:total]


def generar_voz_corta(salida: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        crudo = Path(tmp) / "voz-corta-cruda.wav"
        sintetizar(TEXTO_VOZ_CORTA, VOZ_ES, 3, crudo)
        tasa, muestras = leer_wav(crudo)
    muestras = remuestrear(muestras, tasa, TASA_HZ)
    escribir_wav(
        salida,
        _con_padding(muestras, silencio_inicial_ms=600, duracion_total_ms=3000),
    )


def generar_voz_ingles(salida: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        crudo = Path(tmp) / "voz-ingles-cruda.wav"
        sintetizar(TEXTO_VOZ_INGLES, VOZ_EN, 0, crudo)
        tasa, muestras = leer_wav(crudo)
    muestras = remuestrear(muestras, tasa, TASA_HZ)
    escribir_wav(
        salida,
        _con_padding(muestras, silencio_inicial_ms=300, duracion_total_ms=6000),
    )


def generar_silencio(salida: Path) -> None:
    escribir_wav(salida, [0] * round(TASA_HZ * 3.0))


def generar_ruido(salida: Path) -> None:
    generador = random.Random(SEMILLA_RUIDO)
    total = round(TASA_HZ * 3.5)
    muestras = [
        generador.randint(-AMPLITUD_RUIDO_INT16, AMPLITUD_RUIDO_INT16)
        for _ in range(total)
    ]
    escribir_wav(salida, muestras)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--salida",
        type=Path,
        default=DIR_FIXTURES,
        help="Directorio de salida (por defecto frontend/e2e/fixtures/eval)",
    )
    args = parser.parse_args(argv)
    destino: Path = args.salida
    generar_silencio(destino / "silencio.wav")
    generar_ruido(destino / "ruido.wav")
    generar_voz_corta(destino / "voz-corta.wav")
    generar_voz_ingles(destino / "voz-ingles.wav")
    print(f"Fixtures generados en {destino}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
