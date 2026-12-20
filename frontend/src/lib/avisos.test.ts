import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ReproductorAvisos } from "./audio";

class GainNodeFalso {
  gain = {
    setValueAtTime: vi.fn(),
    exponentialRampToValueAtTime: vi.fn(),
  };
  connect = vi.fn();
}

class OsciladorFalso {
  type = "sine";
  frequency = { value: 0 };
  connect = vi.fn();
  start = vi.fn();
  stop = vi.fn();
}

class FuenteFalsa {
  buffer: AudioBuffer | null = null;
  connect = vi.fn();
  start = vi.fn();
  stop = vi.fn();
}

class AudioContextFalso {
  static ultimo: AudioContextFalso | null = null;
  static rechazarDecodificacion = false;
  state = "running";
  currentTime = 0;
  destination = {};
  osciladores: OsciladorFalso[] = [];
  fuentes: FuenteFalsa[] = [];
  decodeAudioData = vi.fn(async () => {
    if (AudioContextFalso.rechazarDecodificacion) {
      throw new Error("audio corrupto");
    }
    return {} as AudioBuffer;
  });
  resume = vi.fn(async () => undefined);
  close = vi.fn(async () => undefined);

  constructor() {
    AudioContextFalso.ultimo = this;
  }

  createOscillator(): OsciladorFalso {
    const oscilador = new OsciladorFalso();
    this.osciladores.push(oscilador);
    return oscilador;
  }

  createGain(): GainNodeFalso {
    return new GainNodeFalso();
  }

  createBufferSource(): FuenteFalsa {
    const fuente = new FuenteFalsa();
    this.fuentes.push(fuente);
    return fuente;
  }
}

const descriptorAudioContext = Object.getOwnPropertyDescriptor(window, "AudioContext");
const descriptorWebkitAudioContext = Object.getOwnPropertyDescriptor(
  window,
  "webkitAudioContext",
);

function instalarAudioContext(valor: unknown): void {
  Object.defineProperty(window, "AudioContext", {
    value: valor,
    configurable: true,
    writable: true,
  });
}

beforeEach(() => {
  AudioContextFalso.ultimo = null;
  AudioContextFalso.rechazarDecodificacion = false;
  instalarAudioContext(AudioContextFalso);
  Object.defineProperty(window, "webkitAudioContext", {
    value: undefined,
    configurable: true,
    writable: true,
  });
});

afterEach(() => {
  vi.restoreAllMocks();
  if (descriptorAudioContext === undefined) {
    Reflect.deleteProperty(window, "AudioContext");
  } else {
    Object.defineProperty(window, "AudioContext", descriptorAudioContext);
  }
  if (descriptorWebkitAudioContext === undefined) {
    Reflect.deleteProperty(window, "webkitAudioContext");
  } else {
    Object.defineProperty(window, "webkitAudioContext", descriptorWebkitAudioContext);
  }
});

describe("ReproductorAvisos", () => {
  it("reproduce el audio recibido cuando se puede decodificar", async () => {
    const reproductor = new ReproductorAvisos();
    const resultado = await reproductor.reproducir(new Uint8Array([1, 2, 3]).buffer);

    expect(resultado).toBe("audio");
    const contexto = AudioContextFalso.ultimo;
    expect(contexto).not.toBeNull();
    expect(contexto?.decodeAudioData).toHaveBeenCalledTimes(1);
    expect(contexto?.fuentes).toHaveLength(1);
    expect(contexto?.fuentes[0]?.start).toHaveBeenCalledTimes(1);
    expect(contexto?.osciladores).toHaveLength(0);
    reproductor.cerrar();
  });

  it("reproduce un tono cuando el evento llega sin audio", async () => {
    const reproductor = new ReproductorAvisos();
    const resultado = await reproductor.reproducir(null);

    expect(resultado).toBe("tono");
    const contexto = AudioContextFalso.ultimo;
    expect(contexto?.decodeAudioData).not.toHaveBeenCalled();
    expect(contexto?.osciladores).toHaveLength(2);
    expect(contexto?.osciladores.every((oscilador) => oscilador.start.mock.calls.length === 1)).toBe(
      true,
    );
    expect(contexto?.osciladores.every((oscilador) => oscilador.stop.mock.calls.length === 1)).toBe(
      true,
    );
    reproductor.cerrar();
  });

  it("cae al tono cuando el audio recibido no se puede decodificar", async () => {
    AudioContextFalso.rechazarDecodificacion = true;
    const reproductor = new ReproductorAvisos();
    const resultado = await reproductor.reproducir(new Uint8Array([9, 9]).buffer);

    expect(resultado).toBe("tono");
    const contexto = AudioContextFalso.ultimo;
    expect(contexto?.decodeAudioData).toHaveBeenCalledTimes(1);
    expect(contexto?.osciladores).toHaveLength(2);
    expect(contexto?.fuentes).toHaveLength(0);
    reproductor.cerrar();
  });

  it("no falla si Web Audio no está disponible", async () => {
    instalarAudioContext(undefined);
    const reproductor = new ReproductorAvisos();
    expect(await reproductor.reproducir(new ArrayBuffer(4))).toBe("sin_audio");
    expect(await reproductor.reproducir(null)).toBe("sin_audio");
    reproductor.cerrar();
  });
});
