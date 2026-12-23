import { describe, expect, it } from "vitest";

import { BufferPcm, MUESTRAS_POR_FRAME_VAD, codificarWavPcm16 } from "./pcm";
import { CONFIG_VAD_POR_DEFECTO, DetectorVad, crearEstadoVad, evaluarVad } from "./vad";

const MS_FRAME = 32;

function tiempoFrame(indice: number): number {
  return (indice + 1) * MS_FRAME;
}

function simular(
  probabilidades: number[],
  config = CONFIG_VAD_POR_DEFECTO,
): string[] {
  let estado = crearEstadoVad();
  const eventos: string[] = [];
  probabilidades.forEach((probabilidad, indice) => {
    const ahoraMs = tiempoFrame(indice);
    const resultado = evaluarVad(estado, probabilidad, ahoraMs, config);
    estado = resultado.estado;
    if (resultado.evento !== null) {
      if (resultado.evento.tipo === "inicio_habla") {
        eventos.push(`inicio_habla@${ahoraMs}:${resultado.evento.inicioMs}`);
      } else {
        eventos.push(
          `fin_habla@${ahoraMs}:${resultado.evento.inicioMs}-${resultado.evento.finMs}`,
        );
      }
    }
  });
  return eventos;
}

function probabilidades(
  tramos: Array<{ valor: number; frames: number }>,
): number[] {
  return tramos.flatMap(({ valor, frames }) => Array.from({ length: frames }, () => valor));
}

describe("evaluarVad con frames de probabilidad sintéticos", () => {
  it("stays silent when Silero probability stays below the threshold", () => {
    const datos = Array.from({ length: 60 }, (_, indice) => (indice % 2 === 0 ? 0.1 : 0.49));

    expect(simular(datos)).toEqual([]);
  });

  it("uses a 0.5 speech probability threshold", () => {
    const datos = [
      ...Array.from({ length: 12 }, () => 0.49),
      ...Array.from({ length: 12 }, () => 0.5),
    ];

    expect(simular(datos)).toEqual(["inicio_habla@672:416"]);
  });

  it("requires at least 250 ms of speech before emitting inicio_habla", () => {
    const ochocientos = probabilidades([{ valor: 0.9, frames: 8 }]);
    expect(simular(ochocientos)).toEqual([]);

    const nueveFrames = probabilidades([{ valor: 0.9, frames: 9 }]);
    expect(simular(nueveFrames)).toEqual(["inicio_habla@288:32"]);
  });

  it("ignores short bursts and restarts the minimum speech window", () => {
    const datos = [
      ...Array.from({ length: 4 }, () => 0.9),
      0.1,
      ...Array.from({ length: 5 }, () => 0.9),
    ];

    expect(simular(datos)).toEqual([]);
  });

  it("ends the utterance after the default 900 ms closing silence measured from the last voiced frame", () => {
    const datos = probabilidades([
      { valor: 0.9, frames: 10 },
      { valor: 0.1, frames: 29 },
    ]);

    expect(simular(datos)).toEqual([
      "inicio_habla@288:32",
      "fin_habla@1248:32-320",
    ]);
  });

  it("respects a custom 500 ms closing silence", () => {
    const datos = probabilidades([
      { valor: 0.9, frames: 10 },
      { valor: 0.1, frames: 16 },
    ]);

    expect(
      simular(datos, { ...CONFIG_VAD_POR_DEFECTO, silencioCierreMs: 500 }),
    ).toEqual(["inicio_habla@288:32", "fin_habla@832:32-320"]);
  });

  it("respects a custom 2000 ms closing silence measured from the last voiced frame", () => {
    const datos = probabilidades([
      { valor: 0.9, frames: 10 },
      { valor: 0.1, frames: 63 },
    ]);

    // última voz en 320 ms; el cierre de 2000 ms se cumple recién en 2336 ms (73.º frame).
    expect(
      simular(datos, { ...CONFIG_VAD_POR_DEFECTO, silencioCierreMs: 2000 }),
    ).toEqual(["inicio_habla@288:32", "fin_habla@2336:32-320"]);
  });

  it("keeps the utterance open while speech resumes before the closing silence", () => {
    const datos = probabilidades([
      { valor: 0.9, frames: 20 },
      { valor: 0.1, frames: 11 },
      { valor: 0.9, frames: 4 },
      { valor: 0.1, frames: 15 },
    ]);

    expect(simular(datos)).toEqual(["inicio_habla@288:32"]);
  });

  it("does not close 32 ms before the closing silence and restarts the count from the resumed speech", () => {
    const datos = probabilidades([
      { valor: 0.9, frames: 10 }, // última voz 320 ms
      { valor: 0.1, frames: 28 }, // 896 ms de pausa: a 32 ms de cerrar
      { valor: 0.9, frames: 1 }, // reanuda en 1248 ms
      { valor: 0.1, frames: 28 }, // 896 ms de pausa otra vez
      { valor: 0.9, frames: 1 }, // reanuda en 2176 ms
      { valor: 0.1, frames: 29 }, // 928 ms: recién ahora cierra
    ]);

    expect(simular(datos)).toEqual([
      "inicio_habla@288:32",
      "fin_habla@3104:32-2176",
    ]);
  });
});

describe("pre-roll y preprocesado PCM", () => {
  function llenarSecuencia(totalFrames: number): BufferPcm {
    const buffer = new BufferPcm();
    for (let frame = 0; frame < totalFrames; frame += 1) {
      const muestras = Float32Array.from(
        { length: MUESTRAS_POR_FRAME_VAD },
        (_, indice) => frame * MUESTRAS_POR_FRAME_VAD + indice,
      );
      buffer.agregar(muestras);
    }
    return buffer;
  }

  it("extracts 300 ms of pre-roll before the speech onset without cutting the first syllable", () => {
    const buffer = llenarSecuencia(40);
    const inicioMs = 1000;
    const esperadoInicioMuestra = Math.round(((inicioMs - 300) / 1000) * 16_000);
    const esperadoFinMuestra = Math.round((inicioMs / 1000) * 16_000);

    const recorte = buffer.extraerConPreroll(inicioMs, 300, inicioMs);

    expect(esperadoInicioMuestra).toBe(11_200);
    expect(esperadoFinMuestra).toBe(16_000);
    expect(recorte).toHaveLength(esperadoFinMuestra - esperadoInicioMuestra);
    expect(recorte[0]).toBe(esperadoInicioMuestra);
    expect(recorte[recorte.length - 1]).toBe(esperadoFinMuestra - 1);
  });

  it("clamps the pre-roll to the start of the available audio", () => {
    const buffer = llenarSecuencia(10);

    const recorte = buffer.extraerConPreroll(100, 300, 100);

    expect(recorte).toHaveLength(1600);
    expect(recorte[0]).toBe(0);
    expect(recorte[recorte.length - 1]).toBe(1599);
  });

  it("keeps only the most recent audio when the PCM ring buffer reaches its limit", () => {
    const buffer = new BufferPcm(100);
    for (let frame = 0; frame < 10; frame += 1) {
      buffer.agregar(new Float32Array(MUESTRAS_POR_FRAME_VAD).fill(frame));
    }

    expect(buffer.total).toBe(10 * MUESTRAS_POR_FRAME_VAD);
    const reciente = buffer.extraer(buffer.total - 100, buffer.total);
    expect(reciente).toHaveLength(100);
    expect(reciente[0]).toBe(9);
  });

  it("encodes mono 16 kHz 16-bit WAV headers and samples", () => {
    const bytes = codificarWavPcm16(new Float32Array([0, 0.5, -0.5]));

    const vista = new DataView(bytes.buffer);
    const texto = (inicio: number, longitud: number) =>
      String.fromCharCode(...bytes.subarray(inicio, inicio + longitud));
    expect(texto(0, 4)).toBe("RIFF");
    expect(texto(8, 4)).toBe("WAVE");
    expect(texto(12, 4)).toBe("fmt ");
    expect(vista.getUint16(20, true)).toBe(1);
    expect(vista.getUint16(22, true)).toBe(1);
    expect(vista.getUint32(24, true)).toBe(16_000);
    expect(vista.getUint16(34, true)).toBe(16);
    expect(texto(36, 4)).toBe("data");
    expect(bytes).toHaveLength(44 + 6);
    expect(vista.getInt16(44, true)).toBe(0);
    expect(vista.getInt16(46, true)).toBe(Math.round(0.5 * 32767));
    expect(vista.getInt16(48, true)).toBe(Math.round(-0.5 * 32768));
  });

  it("cuts the Turn from the pre-roll before the detected speech onset through the last captured frame", async () => {
    const detector = new DetectorVad();
    const eventos: Array<{ tipo: string; inicioMs?: number; finMs?: number }> = [];

    for (let indice = 0; indice < 60; indice += 1) {
      const probabilidad =
        indice >= 10 && indice <= 29 ? 0.9 : indice > 29 ? 0.1 : 0.1;
      detector.agregarFrame(new Float32Array(MUESTRAS_POR_FRAME_VAD).fill(indice / 100));
      const evento = detector.evaluar(probabilidad, indice);
      if (evento !== null) {
        eventos.push(evento);
        if (evento.tipo === "fin_habla") {
          expect(evento.grabacion.mime).toBe("audio/wav");
          expect(evento.grabacion.blob.size).toBe(44 + (59 * 512 - 832) * 2);
          const bytes = new Uint8Array(await evento.grabacion.blob.arrayBuffer());
          const vista = new DataView(bytes.buffer);
          expect(String.fromCharCode(...bytes.subarray(0, 4))).toBe("RIFF");
          expect(vista.getUint32(24, true)).toBe(16_000);
          expect(vista.getInt16(44, true)).toBe(Math.round(0.01 * 32767));
        }
      }
    }

    expect(eventos).toEqual([
      { tipo: "inicio_habla", inicioMs: 352 },
      { tipo: "fin_habla", inicioMs: 352, finMs: 960, grabacion: expect.anything() },
    ]);
    const ultimo = eventos[eventos.length - 1];
    expect(ultimo?.finMs).toBe(960);
  });
});

describe("BufferPcm sin dependencias de audio", () => {
  it("does not mutate stored samples when the input frame changes later", () => {
    const buffer = new BufferPcm();
    const frame = new Float32Array([0.1, 0.2]);
    buffer.agregar(frame);
    frame[0] = 0.9;

    expect(buffer.extraer(0, 2)[0]).toBeCloseTo(0.1);
  });
});
