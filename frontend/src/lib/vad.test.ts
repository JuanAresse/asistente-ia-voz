import { describe, expect, it } from "vitest";

import { CONFIG_VAD_POR_DEFECTO, crearEstadoVad, evaluarVad } from "./vad";

function simular(
  niveles: { nivel: number; enMs: number }[],
  config = CONFIG_VAD_POR_DEFECTO,
): string[] {
  let estado = crearEstadoVad();
  const eventos: string[] = [];
  for (const { nivel, enMs } of niveles) {
    const resultado = evaluarVad(estado, nivel, enMs, config);
    estado = resultado.estado;
    if (resultado.evento !== null) {
      eventos.push(`${resultado.evento}@${enMs}`);
    }
  }
  return eventos;
}

describe("evaluarVad", () => {
  it("stays silent on background noise below the threshold", () => {
    const niveles = Array.from({ length: 60 }, (_, indice) => ({
      nivel: 0.02,
      enMs: indice * 50,
    }));

    expect(simular(niveles)).toEqual([]);
  });

  it("detects speech start only after the minimum speech duration", () => {
    const niveles = Array.from({ length: 8 }, (_, indice) => ({
      nivel: 0.3,
      enMs: indice * 50,
    }));

    const eventos = simular(niveles);

    expect(eventos).toEqual(["inicio_habla@250"]);
  });

  it("ignores short bursts shorter than the minimum speech duration", () => {
    const niveles = [
      { nivel: 0.3, enMs: 0 },
      { nivel: 0.3, enMs: 50 },
      { nivel: 0.3, enMs: 100 },
      { nivel: 0.0, enMs: 150 },
      { nivel: 0.3, enMs: 200 },
      { nivel: 0.0, enMs: 250 },
    ];

    expect(simular(niveles)).toEqual([]);
  });

  it("ends the utterance after the closing silence", () => {
    const voz = Array.from({ length: 10 }, (_, indice) => ({
      nivel: 0.3,
      enMs: indice * 50,
    }));
    const silencio = Array.from({ length: 20 }, (_, indice) => ({
      nivel: 0.0,
      enMs: 500 + indice * 50,
    }));

    const eventos = simular([...voz, ...silencio]);

    expect(eventos).toEqual(["inicio_habla@250", "fin_habla@1350"]);
  });

  it("respects a custom closing silence", () => {
    const voz = Array.from({ length: 10 }, (_, indice) => ({
      nivel: 0.3,
      enMs: indice * 50,
    }));
    const silencio = Array.from({ length: 12 }, (_, indice) => ({
      nivel: 0.0,
      enMs: 500 + indice * 50,
    }));

    const eventos = simular([...voz, ...silencio], {
      ...CONFIG_VAD_POR_DEFECTO,
      silencioCierreMs: 500,
    });

    expect(eventos).toEqual(["inicio_habla@250", "fin_habla@950"]);
  });

  it("keeps the utterance open while the user keeps speaking", () => {
    const niveles = [
      ...Array.from({ length: 20 }, (_, indice) => ({ nivel: 0.3, enMs: indice * 50 })),
      ...Array.from({ length: 6 }, (_, indice) => ({ nivel: 0.0, enMs: 1000 + indice * 50 })),
      ...Array.from({ length: 4 }, (_, indice) => ({ nivel: 0.3, enMs: 1300 + indice * 50 })),
    ];

    const eventos = simular(niveles);

    expect(eventos).toEqual(["inicio_habla@250"]);
  });
});
