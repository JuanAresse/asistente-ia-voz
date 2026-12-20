import { MUESTRAS_POR_FRAME_VAD } from "./pcm";

export const TAMANO_FRAME_VAD = MUESTRAS_POR_FRAME_VAD;

export type WasmPathsVad = { wasm: string; mjs: string };

export type MensajeInicioVad = {
  type: "iniciar";
  modelUrl: string;
  wasmPaths: WasmPathsVad;
};

export type MensajeProcesarVad = {
  type: "procesar";
  muestras: Float32Array;
  secuencia: number;
};

export type MensajeReiniciarVad = { type: "reiniciar" };

export type MensajeEntradaVad =
  | MensajeInicioVad
  | MensajeProcesarVad
  | MensajeReiniciarVad;

export type MensajeSalidaVad =
  | { type: "listo" }
  | { type: "probabilidad"; probabilidad: number; secuencia: number }
  | { type: "error"; mensaje: string };
