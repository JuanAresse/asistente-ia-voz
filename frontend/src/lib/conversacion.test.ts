import { describe, expect, it } from "vitest";

import { ESTADO_INICIAL, reducir } from "./conversacion";

describe("reducir (máquina de estados de la Conversación)", () => {
  it("starts idle and empty", () => {
    expect(ESTADO_INICIAL.fase).toBe("en_espera");
    expect(ESTADO_INICIAL.transcripcionUsuario).toBe("");
    expect(ESTADO_INICIAL.textoAsistente).toBe("");
  });

  it("moves to listening when the user presses talk and resets previous transcripts", () => {
    const anterior = {
      ...ESTADO_INICIAL,
      fase: "en_espera" as const,
      transcripcionUsuario: "viejo",
      textoAsistente: "respuesta vieja",
    };

    const estado = reducir(anterior, { tipo: "pulsar_hablar" });

    expect(estado).toMatchObject({
      fase: "escuchando",
      transcripcionUsuario: "",
      textoAsistente: "",
    });
  });

  it("moves from listening to thinking when the user releases", () => {
    const escuchando = reducir(ESTADO_INICIAL, { tipo: "pulsar_hablar" });

    expect(reducir(escuchando, { tipo: "soltar_hablar" }).fase).toBe("pensando");
  });

  it("ignores releasing when not listening", () => {
    expect(reducir(ESTADO_INICIAL, { tipo: "soltar_hablar" }).fase).toBe("en_espera");
  });

  it("records the user transcript and appends assistant deltas while thinking", () => {
    let estado = reducir(reducir(ESTADO_INICIAL, { tipo: "pulsar_hablar" }), {
      tipo: "soltar_hablar",
    });
    estado = reducir(estado, { tipo: "transcripcion_usuario", texto: "hola vox" });
    estado = reducir(estado, { tipo: "delta_asistente", delta: "Hola, " });
    estado = reducir(estado, { tipo: "delta_asistente", delta: "soy Vox." });

    expect(estado.fase).toBe("pensando");
    expect(estado.transcripcionUsuario).toBe("hola vox");
    expect(estado.textoAsistente).toBe("Hola, soy Vox.");
  });

  it("moves to speaking when audio chunks are ready", () => {
    let estado = reducir(ESTADO_INICIAL, { tipo: "audio_listo", seq: 0 });
    estado = reducir(estado, { tipo: "audio_listo", seq: 1 });

    expect(estado.fase).toBe("hablando");
    expect(estado.audioRecibido).toBe(2);
  });

  it("waits for pending audio before returning to idle after the turn finishes", () => {
    let estado = reducir(ESTADO_INICIAL, { tipo: "audio_listo", seq: 0 });
    estado = reducir(estado, { tipo: "audio_listo", seq: 1 });
    estado = reducir(estado, { tipo: "audio_reproducido", seq: 0 });
    estado = reducir(estado, { tipo: "turno_terminado" });

    expect(estado.fase).toBe("hablando");
    expect(estado.turnoTerminado).toBe(true);

    estado = reducir(estado, { tipo: "audio_reproducido", seq: 1 });
    expect(estado.fase).toBe("en_espera");
  });

  it("returns to idle when the turn finishes after all audio finished playing", () => {
    let estado = reducir(ESTADO_INICIAL, { tipo: "audio_listo", seq: 0 });
    estado = reducir(estado, { tipo: "audio_reproducido", seq: 0 });
    estado = reducir(estado, { tipo: "turno_terminado" });

    expect(estado.fase).toBe("en_espera");
  });

  it("returns to idle when the turn finishes without audio", () => {
    const estado = reducir(reducir(ESTADO_INICIAL, { tipo: "pulsar_hablar" }), {
      tipo: "turno_terminado",
    });

    expect(estado.fase).toBe("en_espera");
  });

  it("pressing talk while speaking interrupts and starts listening fresh", () => {
    let estado = reducir(ESTADO_INICIAL, { tipo: "audio_listo", seq: 0 });
    estado = reducir(estado, { tipo: "delta_asistente", delta: "hola" });

    estado = reducir(estado, { tipo: "pulsar_hablar" });

    expect(estado).toMatchObject({
      fase: "escuchando",
      textoAsistente: "",
      audioRecibido: 0,
      turnoTerminado: false,
    });
  });

  it("cancelling resets any active turn", () => {
    const pensando = {
      ...ESTADO_INICIAL,
      fase: "pensando" as const,
      transcripcionUsuario: "hola",
    };

    expect(reducir(pensando, { tipo: "cancelar" })).toEqual(ESTADO_INICIAL);
  });

  it("a failed turn returns to idle keeping what was shown", () => {
    const pensando = {
      ...ESTADO_INICIAL,
      fase: "pensando" as const,
      transcripcionUsuario: "hola",
      textoAsistente: "Hol",
    };

    const estado = reducir(pensando, { tipo: "turno_fallido" });

    expect(estado.fase).toBe("en_espera");
    expect(estado.textoAsistente).toBe("Hol");
  });

  it("a microphone error returns to idle", () => {
    const escuchando = reducir(ESTADO_INICIAL, { tipo: "pulsar_hablar" });

    expect(reducir(escuchando, { tipo: "microfono_error" }).fase).toBe("en_espera");
  });
});
