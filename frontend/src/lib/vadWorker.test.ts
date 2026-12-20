import { describe, expect, it, vi } from "vitest";

import type { MensajeEntradaVad, MensajeSalidaVad } from "./vadProtocol";
import { ClienteVadWorker } from "./vadWorker";

class FakeWorker {
  onmessage: ((evento: MessageEvent<MensajeSalidaVad>) => void) | null = null;
  onerror: ((evento: ErrorEvent) => void) | null = null;
  enviados: MensajeEntradaVad[] = [];
  terminado = false;
  fallarInicio = false;
  fallarProcesar = false;

  postMessage(mensaje: MensajeEntradaVad): void {
    this.enviados.push(mensaje);
    if (mensaje.type === "iniciar") {
      queueMicrotask(() => {
        if (this.fallarInicio) {
          this.responder({ type: "error", mensaje: "modelo no encontrado" });
          return;
        }
        this.responder({ type: "listo" });
      });
      return;
    }
    if (mensaje.type === "procesar") {
      queueMicrotask(() => {
        if (this.fallarProcesar) {
          this.responder({ type: "error", mensaje: "fallo de inferencia" });
          return;
        }
        this.responder({
          type: "probabilidad",
          probabilidad: mensaje.secuencia % 2 === 0 ? 0.9 : 0.1,
          secuencia: mensaje.secuencia,
        });
      });
    }
  }

  responder(mensaje: MensajeSalidaVad): void {
    this.onmessage?.(new MessageEvent("message", { data: mensaje }));
  }

  terminate(): void {
    this.terminado = true;
  }
}

async function vaciarMicrotareas(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
}

describe("ClienteVadWorker", () => {
  it("inicializa el worker con el modelo y devuelve frames de probabilidad sintéticos", async () => {
    const fake = new FakeWorker();
    const probabilidades: Array<{ probabilidad: number; secuencia: number }> = [];
    const cliente = new ClienteVadWorker(
      (probabilidad, secuencia) => probabilidades.push({ probabilidad, secuencia }),
      {
        crearWorker: () => fake as unknown as Worker,
        modelUrl: "http://127.0.0.1:4173/models/silero_vad.onnx",
        wasmPaths: {
          wasm: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.wasm",
          mjs: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.mjs",
        },
      },
    );

    await cliente.iniciar();
    expect(fake.enviados[0]).toEqual({
      type: "iniciar",
      modelUrl: "http://127.0.0.1:4173/models/silero_vad.onnx",
      wasmPaths: {
        wasm: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.wasm",
        mjs: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.mjs",
      },
    });

    cliente.procesar(new Float32Array(512), 0);
    cliente.procesar(new Float32Array(512), 1);
    await vaciarMicrotareas();

    expect(fake.enviados.filter((mensaje) => mensaje.type === "procesar")).toHaveLength(2);
    expect(probabilidades).toEqual([
      { probabilidad: 0.9, secuencia: 0 },
      { probabilidad: 0.1, secuencia: 1 },
    ]);

    cliente.reiniciar();
    expect(fake.enviados[fake.enviados.length - 1]).toEqual({ type: "reiniciar" });

    cliente.cerrar();
    expect(fake.terminado).toBe(true);
  });

  it("rejects iniciar when the worker reports an error loading the model", async () => {
    const fake = new FakeWorker();
    fake.fallarInicio = true;
    const cliente = new ClienteVadWorker(() => undefined, {
      crearWorker: () => fake as unknown as Worker,
      modelUrl: "http://127.0.0.1:4173/models/silero_vad.onnx",
      wasmPaths: {
        wasm: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.wasm",
        mjs: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.mjs",
      },
    });

    await expect(cliente.iniciar()).rejects.toThrow("modelo no encontrado");
  });

  it("notifies runtime errors after initialization and terminates cleanly", async () => {
    const fake = new FakeWorker();
    const alError = vi.fn();
    const cliente = new ClienteVadWorker(() => undefined, {
      crearWorker: () => fake as unknown as Worker,
      modelUrl: "http://127.0.0.1:4173/models/silero_vad.onnx",
      wasmPaths: {
        wasm: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.wasm",
        mjs: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.mjs",
      },
      alError,
    });
    await cliente.iniciar();
    fake.fallarProcesar = true;

    cliente.procesar(new Float32Array(512), 0);
    await vaciarMicrotareas();

    expect(alError).toHaveBeenCalledWith("fallo de inferencia");
    cliente.cerrar();
    expect(fake.terminado).toBe(true);
  });

  it("rejects a pending initialization when the client closes", async () => {
    const fake = new FakeWorker();
    const cliente = new ClienteVadWorker(() => undefined, {
      crearWorker: () => fake as unknown as Worker,
      modelUrl: "http://127.0.0.1:4173/models/silero_vad.onnx",
      wasmPaths: {
        wasm: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.wasm",
        mjs: "http://127.0.0.1:4173/ort/ort-wasm-simd-threaded.mjs",
      },
    });
    const inicio = cliente.iniciar();
    cliente.cerrar();

    await expect(inicio).rejects.toThrow("cerrado");
  });
});
