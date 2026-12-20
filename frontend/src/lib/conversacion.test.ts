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

  it("switching conversations clears the displayed transcript and activity while idle", () => {
    const anterior = {
      ...ESTADO_INICIAL,
      fase: "en_espera" as const,
      transcripcionUsuario: "charla anterior",
      textoAsistente: "respuesta anterior",
      herramientas: [{ id: "call_1", nombre: "notas", estado: "ok" as const }],
    };

    expect(reducir(anterior, { tipo: "reiniciar_conversacion" })).toEqual(ESTADO_INICIAL);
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

  it("tracks tool activity from start to end", () => {
    let estado = reducir(ESTADO_INICIAL, {
      tipo: "herramienta_inicio",
      id: "call_1",
      nombre: "clima",
    });
    expect(estado.herramientas).toEqual([
      { id: "call_1", nombre: "clima", estado: "en_curso" },
    ]);

    estado = reducir(estado, {
      tipo: "herramienta_fin",
      id: "call_1",
      nombre: "clima",
      ok: true,
    });
    expect(estado.herramientas).toEqual([{ id: "call_1", nombre: "clima", estado: "ok" }]);

    estado = reducir(estado, {
      tipo: "herramienta_inicio",
      id: "call_2",
      nombre: "abrir_web",
    });
    estado = reducir(estado, {
      tipo: "herramienta_fin",
      id: "call_2",
      nombre: "abrir_web",
      ok: false,
    });
    expect(estado.herramientas[1]).toEqual({
      id: "call_2",
      nombre: "abrir_web",
      estado: "error",
    });
  });

  it("records a browser action once per call", () => {
    const evento = {
      tipo: "accion_navegador" as const,
      id: "call_web",
      url: "https://www.youtube.com",
      abierta: false,
    };
    const estado = reducir(ESTADO_INICIAL, evento);
    const repetido = reducir(estado, evento);

    expect(estado.accionesNavegador).toEqual([
      { id: "call_web", url: "https://www.youtube.com", abierta: false },
    ]);
    expect(repetido.accionesNavegador).toHaveLength(1);
  });

  it("accumulates cited sources once per URL and clears them on a new turn or cancel", () => {
    const estado = reducir(ESTADO_INICIAL, {
      tipo: "fuentes_web",
      fuentes: [
        { titulo: "Fuente A", url: "https://a.example/noticia" },
        { titulo: "Fuente B", url: "https://b.example/noticia" },
      ],
    });
    expect(estado.fuentes).toEqual([
      { titulo: "Fuente A", url: "https://a.example/noticia" },
      { titulo: "Fuente B", url: "https://b.example/noticia" },
    ]);

    const repetido = reducir(estado, {
      tipo: "fuentes_web",
      fuentes: [
        { titulo: "Fuente A repetida", url: "https://a.example/noticia" },
        { titulo: "Fuente C", url: "https://c.example/noticia" },
      ],
    });
    expect(repetido.fuentes.map((fuente) => fuente.url)).toEqual([
      "https://a.example/noticia",
      "https://b.example/noticia",
      "https://c.example/noticia",
    ]);
    expect(reducir(estado, { tipo: "fuentes_web", fuentes: [] })).toBe(estado);

    expect(reducir({ ...repetido, fase: "pensando" }, { tipo: "cancelar" }).fuentes).toEqual(
      [],
    );
    expect(reducir(repetido, { tipo: "pulsar_hablar" }).fuentes).toEqual([]);
  });

  it("ignores a stale turn completion from an interrupted Turn while listening or waiting for the new one", () => {
    const escuchando = reducir(ESTADO_INICIAL, { tipo: "pulsar_hablar" });
    const trasViejo = reducir(escuchando, {
      tipo: "turno_terminado",
      turnoId: "turno-viejo",
    });
    expect(trasViejo.fase).toBe("escuchando");

    const pensando = reducir(escuchando, { tipo: "soltar_hablar" });
    const conNuevo = reducir(pensando, { tipo: "turno_aceptado", turnoId: "turno-nuevo" });
    const ignorado = reducir(conNuevo, { tipo: "turno_terminado", turnoId: "turno-viejo" });
    expect(ignorado.fase).toBe("pensando");
    expect(ignorado.turnoTerminado).toBe(false);

    const aplicado = reducir(ignorado, { tipo: "turno_terminado", turnoId: "turno-nuevo" });
    expect(aplicado.fase).toBe("en_espera");
    expect(aplicado.turnoTerminado).toBe(true);
  });

  it("ignores a completion without an accepted Turn while thinking after an interruption", () => {
    const pensando = reducir(
      reducir(ESTADO_INICIAL, { tipo: "pulsar_hablar" }),
      { tipo: "soltar_hablar" },
    );

    const estado = reducir(pensando, { tipo: "turno_terminado", turnoId: "turno-viejo" });

    expect(estado.fase).toBe("pensando");
  });

  it("clears tool activity and browser actions when a new turn starts or the turn is cancelled", () => {
    let estado = reducir(ESTADO_INICIAL, {
      tipo: "herramienta_inicio",
      id: "call_1",
      nombre: "hora_fecha",
    });
    estado = reducir(estado, {
      tipo: "accion_navegador",
      id: "call_1",
      url: "https://example.com",
      abierta: true,
    });

    const nueva = reducir(estado, { tipo: "pulsar_hablar" });
    expect(nueva.herramientas).toEqual([]);
    expect(nueva.accionesNavegador).toEqual([]);

    const cancelada = reducir(
      { ...estado, fase: "pensando" },
      { tipo: "cancelar" },
    );
    expect(cancelada.herramientas).toEqual([]);
    expect(cancelada.accionesNavegador).toEqual([]);
  });
});
