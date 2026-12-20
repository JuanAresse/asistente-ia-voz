import type { Grabacion } from "./audio";
import {
  BufferPcm,
  MUESTRAS_POR_FRAME_VAD,
  TASA_MUESTREO_VAD,
  codificarWavPcm16,
} from "./pcm";

export type ConfigVad = {
  silencioCierreMs: number;
  hablaMinimaMs: number;
  prerollMs: number;
  umbralProbabilidad: number;
};

export const CONFIG_VAD_POR_DEFECTO: ConfigVad = {
  silencioCierreMs: 900,
  hablaMinimaMs: 250,
  prerollMs: 300,
  umbralProbabilidad: 0.5,
};

export type EstadoVad = {
  hablando: boolean;
  inicioCandidatoMs: number | null;
  inicioHablaMs: number | null;
  ultimaVozMs: number | null;
};

export type EventoVad =
  | { tipo: "inicio_habla"; inicioMs: number }
  | { tipo: "fin_habla"; inicioMs: number; finMs: number };

export type EventoDetectorVad =
  | { tipo: "inicio_habla"; inicioMs: number }
  | { tipo: "fin_habla"; inicioMs: number; finMs: number; grabacion: Grabacion };

export function crearEstadoVad(): EstadoVad {
  return {
    hablando: false,
    inicioCandidatoMs: null,
    inicioHablaMs: null,
    ultimaVozMs: null,
  };
}

/**
 * Máquina pura del VAD de Silero: consume una probabilidad de habla por frame.
 * `ahoraMs` es el instante del frame (en ms) y determina el habla mínima, el
 * **Silencio de cierre** y el inicio real de la voz para el pre-roll.
 */
export function evaluarVad(
  estado: EstadoVad,
  probabilidad: number,
  ahoraMs: number,
  config: ConfigVad = CONFIG_VAD_POR_DEFECTO,
): { evento: EventoVad | null; estado: EstadoVad } {
  const hayVoz = probabilidad >= config.umbralProbabilidad;
  let { hablando, inicioCandidatoMs, inicioHablaMs, ultimaVozMs } = estado;
  let evento: EventoVad | null = null;

  if (!hablando) {
    if (hayVoz) {
      inicioCandidatoMs ??= ahoraMs;
      if (ahoraMs - inicioCandidatoMs >= config.hablaMinimaMs) {
        hablando = true;
        inicioHablaMs = inicioCandidatoMs;
        ultimaVozMs = ahoraMs;
        inicioCandidatoMs = null;
        evento = { tipo: "inicio_habla", inicioMs: inicioHablaMs };
      }
    } else {
      inicioCandidatoMs = null;
    }
  } else {
    if (hayVoz) {
      ultimaVozMs = ahoraMs;
    }
    if (ultimaVozMs !== null && ahoraMs - ultimaVozMs >= config.silencioCierreMs) {
      evento = {
        tipo: "fin_habla",
        inicioMs: inicioHablaMs ?? ultimaVozMs,
        finMs: ultimaVozMs,
      };
      hablando = false;
      inicioCandidatoMs = null;
      inicioHablaMs = null;
      ultimaVozMs = null;
    }
  }

  return {
    evento,
    estado: { hablando, inicioCandidatoMs, inicioHablaMs, ultimaVozMs },
  };
}

/**
 * Integra la máquina del VAD con el buffer PCM de 16 kHz: conserva el audio
 * reciente para recortar el **Turno** con el pre-roll configurado sin cortar la
 * primera sílaba.
 */
export class DetectorVad {
  readonly buffer: BufferPcm;
  private estado = crearEstadoVad();
  private readonly config: ConfigVad;

  constructor(config: Partial<ConfigVad> = {}) {
    this.config = { ...CONFIG_VAD_POR_DEFECTO, ...config };
    this.buffer = new BufferPcm();
  }

  get estadoActual(): EstadoVad {
    return this.estado;
  }

  agregarFrame(muestras: Float32Array): void {
    this.buffer.agregar(muestras);
  }

  evaluar(probabilidad: number, indiceFrame: number): EventoDetectorVad | null {
    const ahoraMs = (((indiceFrame + 1) * MUESTRAS_POR_FRAME_VAD) / TASA_MUESTREO_VAD) * 1000;
    const { evento, estado } = evaluarVad(this.estado, probabilidad, ahoraMs, this.config);
    this.estado = estado;
    if (evento === null) {
      return null;
    }
    if (evento.tipo === "inicio_habla") {
      return evento;
    }
    const muestras = this.buffer.extraerConPreroll(evento.inicioMs, this.config.prerollMs);
    return {
      ...evento,
      grabacion: {
        blob: new Blob([codificarWavPcm16(muestras)], { type: "audio/wav" }),
        mime: "audio/wav",
      },
    };
  }
}
