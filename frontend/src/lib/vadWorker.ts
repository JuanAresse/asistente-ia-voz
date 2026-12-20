import type {
  MensajeEntradaVad,
  MensajeSalidaVad,
  WasmPathsVad,
} from "./vadProtocol";

export type OpcionesVadWorker = {
  crearWorker?: () => Worker;
  modelUrl?: string;
  wasmPaths?: WasmPathsVad;
  alError?: (mensaje: string) => void;
};

function basePublica(): string {
  const base = import.meta.env.BASE_URL || "/";
  const normalizada = base.endsWith("/") ? base : `${base}/`;
  return new URL(normalizada, window.location.origin).href;
}

function urlsPorDefecto(): { modelUrl: string; wasmPaths: WasmPathsVad } {
  const base = basePublica();
  return {
    modelUrl: `${base}models/silero_vad.onnx`,
    wasmPaths: {
      wasm: `${base}ort/ort-wasm-simd-threaded.wasm`,
      mjs: `${base}ort/ort-wasm-simd-threaded.mjs`,
    },
  };
}

/** Envoltorio del Web Worker de Silero VAD: inicio, cola de frames y cierre. */
export class ClienteVadWorker {
  private worker: Worker | null = null;
  private listoPromise: Promise<void> | null = null;
  private resolver: (() => void) | null = null;
  private rechazar: ((error: Error) => void) | null = null;
  private iniciado = false;
  private fallo: Error | null = null;
  private readonly alProbabilidad: (probabilidad: number, secuencia: number) => void;
  private readonly opciones: OpcionesVadWorker;

  constructor(
    alProbabilidad: (probabilidad: number, secuencia: number) => void,
    opciones: OpcionesVadWorker = {},
  ) {
    this.alProbabilidad = alProbabilidad;
    this.opciones = opciones;
  }

  iniciar(): Promise<void> {
    if (this.listoPromise !== null) {
      return this.listoPromise;
    }
    this.listoPromise = new Promise<void>((resolve, reject) => {
      this.resolver = resolve;
      this.rechazar = reject;
    });

    const crearWorker =
      this.opciones.crearWorker ??
      (() =>
        new Worker(new URL("../workers/vad.worker.ts", import.meta.url), {
          type: "module",
        }));
    let worker: Worker;
    try {
      worker = crearWorker();
    } catch (error) {
      const mensaje =
        error instanceof Error ? error.message : "No se pudo crear el worker del VAD";
      this.manejarError(mensaje);
      return this.listoPromise;
    }
    this.worker = worker;
    worker.onmessage = (evento: MessageEvent<MensajeSalidaVad>) => {
      this.manejarMensaje(evento.data);
    };
    worker.onerror = (evento) => {
      this.manejarError(evento.message || "Error en el worker del VAD");
    };

    const porDefecto = urlsPorDefecto();
    const modelUrl = this.opciones.modelUrl ?? porDefecto.modelUrl;
    const wasmPaths = this.opciones.wasmPaths ?? porDefecto.wasmPaths;
    const mensaje: MensajeEntradaVad = { type: "iniciar", modelUrl, wasmPaths };
    worker.postMessage(mensaje);
    return this.listoPromise;
  }

  procesar(muestras: Float32Array, secuencia: number): void {
    if (this.worker === null) {
      return;
    }
    const mensaje: MensajeEntradaVad = { type: "procesar", muestras, secuencia };
    this.worker.postMessage(mensaje);
  }

  reiniciar(): void {
    if (this.worker === null || !this.iniciado) {
      return;
    }
    const mensaje: MensajeEntradaVad = { type: "reiniciar" };
    this.worker.postMessage(mensaje);
  }

  cerrar(): void {
    const worker = this.worker;
    this.worker = null;
    this.iniciado = false;
    if (worker !== null) {
      worker.onmessage = null;
      worker.onerror = null;
      worker.terminate();
    }
    if (this.rechazar !== null) {
      const rechazar = this.rechazar;
      this.rechazar = null;
      this.resolver = null;
      rechazar(new Error("Worker de Silero VAD cerrado"));
    }
  }

  private manejarMensaje(mensaje: MensajeSalidaVad): void {
    if (mensaje.type === "listo") {
      this.iniciado = true;
      const resolver = this.resolver;
      this.resolver = null;
      this.rechazar = null;
      resolver?.();
      return;
    }
    if (mensaje.type === "probabilidad") {
      this.alProbabilidad(mensaje.probabilidad, mensaje.secuencia);
      return;
    }
    if (mensaje.type === "error") {
      this.manejarError(mensaje.mensaje);
    }
  }

  private manejarError(mensaje: string): void {
    if (this.fallo !== null) {
      return;
    }
    const fallo = new Error(mensaje);
    this.fallo = fallo;
    if (!this.iniciado && this.rechazar !== null) {
      const rechazar = this.rechazar;
      this.rechazar = null;
      this.resolver = null;
      rechazar(fallo);
      return;
    }
    this.opciones.alError?.(mensaje);
  }
}
