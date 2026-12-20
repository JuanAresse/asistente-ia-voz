import * as ort from "onnxruntime-web/wasm";

import {
  TAMANO_FRAME_VAD,
  type MensajeEntradaVad,
  type MensajeSalidaVad,
  type WasmPathsVad,
} from "../lib/vadProtocol";

// Silero VAD v5/v6 a 16 kHz: frame de 512 muestras más 64 de contexto previo.
const CONTEXTO_MUESTRAS = 64;
const LARGO_ENTRADA = TAMANO_FRAME_VAD + CONTEXTO_MUESTRAS;

const ambito = self as unknown as {
  postMessage: (mensaje: MensajeSalidaVad) => void;
  onmessage: ((evento: MessageEvent<MensajeEntradaVad>) => void) | null;
};

let sesion: ort.InferenceSession | null = null;
let estado: ort.Tensor | null = null;
let tensorSr: ort.Tensor | null = null;
let contexto = new Float32Array(CONTEXTO_MUESTRAS);
let iniciado = false;
let cola: Promise<void> = Promise.resolve();

function publicar(mensaje: MensajeSalidaVad): void {
  ambito.postMessage(mensaje);
}

async function iniciar(modelUrl: string, wasmPaths: WasmPathsVad): Promise<void> {
  if (iniciado) {
    return;
  }
  ort.env.logLevel = "error";
  ort.env.wasm.numThreads = 1;
  ort.env.wasm.wasmPaths = { wasm: wasmPaths.wasm, mjs: wasmPaths.mjs };
  const respuesta = await fetch(modelUrl);
  if (!respuesta.ok) {
    throw new Error(`No se pudo cargar el modelo Silero VAD (${respuesta.status})`);
  }
  const modelo = await respuesta.arrayBuffer();
  sesion = await ort.InferenceSession.create(modelo, { executionProviders: ["wasm"] });
  estado = new ort.Tensor("float32", new Float32Array(2 * 128), [2, 1, 128]);
  tensorSr = new ort.Tensor("int64", [16000n]);
  iniciado = true;
}

function reiniciarModelo(): void {
  estado = new ort.Tensor("float32", new Float32Array(2 * 128), [2, 1, 128]);
  contexto = new Float32Array(CONTEXTO_MUESTRAS);
}

async function procesar(muestras: Float32Array, secuencia: number): Promise<void> {
  if (sesion === null || estado === null || tensorSr === null) {
    throw new Error("Silero VAD no está inicializado");
  }
  if (muestras.length !== TAMANO_FRAME_VAD) {
    throw new Error(
      `Se esperaban ${TAMANO_FRAME_VAD} muestras de audio y llegaron ${muestras.length}`,
    );
  }
  const conContexto = new Float32Array(LARGO_ENTRADA);
  conContexto.set(contexto, 0);
  conContexto.set(muestras, CONTEXTO_MUESTRAS);
  contexto = muestras.slice(-CONTEXTO_MUESTRAS);
  const entrada = new ort.Tensor("float32", conContexto, [1, LARGO_ENTRADA]);
  const salida = await sesion.run({ input: entrada, state: estado, sr: tensorSr });
  const estadoNuevo = salida.stateN;
  const resultado = salida.output;
  if (estadoNuevo === undefined || resultado === undefined) {
    throw new Error("Salida inesperada del modelo Silero VAD");
  }
  estado = estadoNuevo;
  const datos = resultado.data as Float32Array;
  const probabilidad = Number(datos[0] ?? 0);
  publicar({ type: "probabilidad", probabilidad, secuencia });
}

function encolar(tarea: () => Promise<void>): void {
  cola = cola.then(tarea).catch((error: unknown) => {
    publicar({
      type: "error",
      mensaje: error instanceof Error ? error.message : "Error en el worker de Silero VAD",
    });
  });
}

ambito.onmessage = (evento) => {
  const mensaje = evento.data;
  if (mensaje.type === "iniciar") {
    encolar(async () => {
      await iniciar(mensaje.modelUrl, mensaje.wasmPaths);
      publicar({ type: "listo" });
    });
    return;
  }
  if (mensaje.type === "procesar") {
    encolar(() => procesar(mensaje.muestras, mensaje.secuencia));
    return;
  }
  if (mensaje.type === "reiniciar") {
    encolar(async () => {
      reiniciarModelo();
    });
  }
};
