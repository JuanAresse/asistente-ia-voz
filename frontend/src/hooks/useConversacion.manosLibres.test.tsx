import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { FakeWebSocket } from "../test/fakeWebSocket";
import { defaultsCliente } from "../test/fixtures";

type CapturaFalsa = {
  alRecibirFrame: ((muestras: Float32Array, indice: number) => void) | null;
  emitir(muestras: Float32Array, indice: number): void;
};

type ClienteVadFalso = {
  emitir(probabilidad: number, secuencia: number): void;
};

const entorno = vi.hoisted(() => ({
  captura: null as CapturaFalsa | null,
  clienteVad: null as ClienteVadFalso | null,
  probabilidades: [] as number[],
  detencionesReproductor: 0,
}));

vi.mock("../lib/audio", () => {
  class CapturaMicrofono {
    grabando = true;
    escuchandoContinuo = true;
    alRecibirFrame: ((muestras: Float32Array, indice: number) => void) | null = null;

    constructor() {
      entorno.captura = this;
    }

    async iniciarEscuchaContinua(
      alRecibirFrame?: (muestras: Float32Array, indice: number) => void,
    ): Promise<void> {
      this.alRecibirFrame = alRecibirFrame ?? null;
    }

    async detenerEscuchaContinua(): Promise<void> {
      this.alRecibirFrame = null;
    }

    async cancelarGrabacion(): Promise<void> {
      // No hay grabación PTT en esta prueba.
    }

    nivel(): number {
      return 0;
    }

    emitir(muestras: Float32Array, indice: number): void {
      this.alRecibirFrame?.(muestras, indice);
    }
  }

  class ReproductorAudio {
    configurar(): void {
      // La prueba controla los eventos de audio desde el WebSocket falso.
    }

    async encolar(): Promise<void> {
      // El audio simulado no se decodifica.
    }

    detener(): void {
      entorno.detencionesReproductor += 1;
    }
  }

  class ErrorMicrofono extends Error {
    readonly codigo = "microfono_no_disponible";
  }

  return { CapturaMicrofono, ReproductorAudio, ErrorMicrofono };
});

vi.mock("../lib/vadWorker", () => {
  class ClienteVadWorker {
    private readonly alProbabilidad: (probabilidad: number, secuencia: number) => void;

    constructor(alProbabilidad: (probabilidad: number, secuencia: number) => void) {
      this.alProbabilidad = alProbabilidad;
      entorno.clienteVad = this as unknown as ClienteVadFalso;
    }

    iniciar(): Promise<void> {
      return Promise.resolve();
    }

    procesar(_muestras: Float32Array, secuencia: number): void {
      const probabilidad = entorno.probabilidades[secuencia] ?? 0.1;
      queueMicrotask(() => {
        this.alProbabilidad(probabilidad, secuencia);
      });
    }

    cerrar(): void {
      // Sin recursos que liberar en la prueba.
    }

    emitir(probabilidad: number, secuencia: number): void {
      this.alProbabilidad(probabilidad, secuencia);
    }
  }

  return { ClienteVadWorker };
});

import { useConversacion } from "./useConversacion";

const PERFIL = "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e";

async function vaciarMicrotareas(): Promise<void> {
  await act(async () => {
    for (let paso = 0; paso < 8; paso += 1) {
      await Promise.resolve();
    }
  });
}

function probabilidadesConDosTurnos(): number[] {
  return Array.from({ length: 130 }, (_, indice) => {
    if (indice >= 10 && indice <= 29) {
      return 0.9;
    }
    if (indice >= 70 && indice <= 89) {
      return 0.9;
    }
    return 0.1;
  });
}

describe("useConversacion: Manos libres con Silero VAD (worker y captura simulados)", () => {
  beforeEach(() => {
    FakeWebSocket.instancias = [];
    FakeWebSocket.fallarSiguienteConexion = false;
    vi.stubGlobal("WebSocket", FakeWebSocket);
    entorno.captura = null;
    entorno.clienteVad = null;
    entorno.probabilidades = probabilidadesConDosTurnos();
    entorno.detencionesReproductor = 0;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("envía el Turno tras el Silencio de cierre y detiene/reprocesa en la Interrupción", async () => {
    const { result, unmount } = renderHook(() =>
      useConversacion({
        perfilId: PERFIL,
        idioma: "es",
        defaults: defaultsCliente,
        config: null,
        activo: true,
        modo: "manos_libres",
        silencioCierreMs: 900,
      }),
    );

    await vaciarMicrotareas();
    expect(result.current.conexion).toBe("lista");
    expect(entorno.captura).not.toBeNull();
    expect(entorno.clienteVad).not.toBeNull();
    const captura = entorno.captura;
    const socket = FakeWebSocket.instancias[0];
    if (captura === null || socket === undefined) {
      throw new Error("Faltan la captura o el socket falsos");
    }

    const emitirFrames = async (desde: number, hasta: number) => {
      await act(async () => {
        for (let indice = desde; indice <= hasta; indice += 1) {
          captura.emitir(
            new Float32Array(512).fill(((indice % 10) + 1) / 100),
            indice,
          );
        }
        for (let paso = 0; paso < 10; paso += 1) {
          await Promise.resolve();
        }
      });
    };

    // Frames 0..35: silencio y habla sostenida -> inicio_habla, sin enviar aún.
    await emitirFrames(0, 35);
    expect(result.current.estado.fase).toBe("escuchando");
    expect(
      socket.enviados.filter((dato) => typeof dato === "string" && dato.includes('"utterance"')),
    ).toHaveLength(0);

    // Frames 36..61: silencio de cierre de 900 ms -> se envía el Turno como WAV.
    await emitirFrames(36, 61);
    const utterance = socket.enviados.find(
      (dato) => typeof dato === "string" && dato.includes('"utterance"'),
    );
    expect(JSON.parse(String(utterance))).toMatchObject({
      type: "utterance",
      mime: "audio/wav",
      modo: "manos_libres",
    });
    const audio = socket.enviados.find((dato) => dato instanceof ArrayBuffer);
    expect(audio).toBeInstanceOf(ArrayBuffer);
    const bytesAudio = new Uint8Array(audio as ArrayBuffer);
    expect(String.fromCharCode(...bytesAudio.subarray(0, 4))).toBe("RIFF");
    expect(result.current.estado.fase).toBe("pensando");

    // Vox responde y está hablando (audio en cola).
    act(() => {
      socket.emitir({
        type: "turn.accepted",
        turno_id: "turno-1",
        conversacion_id: "22222222-2222-4222-8222-222222222222",
      });
      socket.emitir({ type: "transcript.user", text: "hola vox" });
      socket.emitir({ type: "assistant.delta", delta: "Hola, soy Vox." });
      socket.emitir({ type: "assistant.audio", turno_id: "turno-1", seq: 0, audio_b64: "eA==" });
    });
    expect(result.current.estado.fase).toBe("hablando");

    // Frames 62..85: nueva voz mientras Vox habla -> Interrupción.
    await emitirFrames(62, 85);
    expect(entorno.detencionesReproductor).toBe(1);
    expect(
      socket.enviados.some((dato) => typeof dato === "string" && dato.includes('"cancel"')),
    ).toBe(true);
    expect(result.current.estado.fase).toBe("escuchando");
    expect(result.current.estado.textoAsistente).toBe("");

    // Frames 86..118: silencio de cierre del nuevo Turno -> segundo utterance.
    await emitirFrames(86, 118);
    const utterances = socket.enviados.filter(
      (dato) => typeof dato === "string" && dato.includes('"utterance"'),
    );
    expect(utterances).toHaveLength(2);
    expect(result.current.estado.fase).toBe("pensando");

    // Un assistant.done atrasado del Turno interrumpido no cierra el Turno nuevo.
    act(() => {
      socket.emitir({
        type: "turn.accepted",
        turno_id: "turno-2",
        conversacion_id: "22222222-2222-4222-8222-222222222222",
      });
      socket.emitir({
        type: "assistant.done",
        turno_id: "turno-1",
        text: "Hola, soy Vox.",
        status: "interrumpido",
      });
    });
    expect(result.current.estado.fase).toBe("pensando");

    act(() => {
      socket.emitir({ type: "transcript.user", text: "espera un momento" });
      socket.emitir({ type: "assistant.delta", delta: "Te escucho, dime." });
      socket.emitir({
        type: "assistant.done",
        turno_id: "turno-2",
        text: "Te escucho, dime.",
        status: "completado",
      });
    });
    expect(result.current.estado.fase).toBe("en_espera");
    expect(result.current.estado.transcripcionUsuario).toBe("espera un momento");
    expect(result.current.estado.textoAsistente).toBe("Te escucho, dime.");

    unmount();
  });
});
