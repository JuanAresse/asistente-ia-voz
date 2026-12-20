import { create } from "zustand";

import { readStorage, writeStorage } from "../lib/storage";

export type ModoConversacion = "pulsar_para_hablar" | "manos_libres";

export const CLAVE_PREFERENCIAS_VOZ = "vox.preferencias.voz";
export const SILENCIO_CIERRE_MIN_MS = 500;
export const SILENCIO_CIERRE_MAX_MS = 2000;
export const SILENCIO_CIERRE_POR_DEFECTO_MS = 900;

type PreferenciasVoz = { modo: ModoConversacion; silencioCierreMs: number };

type EstadoPreferencias = PreferenciasVoz & {
  cargar: () => void;
  cambiarModo: (modo: ModoConversacion) => void;
  cambiarSilencioCierre: (ms: number) => void;
};

function limitarSilencio(ms: number): number {
  return Math.min(SILENCIO_CIERRE_MAX_MS, Math.max(SILENCIO_CIERRE_MIN_MS, Math.round(ms)));
}

function guardar(preferencias: PreferenciasVoz): void {
  writeStorage(CLAVE_PREFERENCIAS_VOZ, JSON.stringify(preferencias));
}

export const usePreferenciasStore = create<EstadoPreferencias>((set, get) => ({
  modo: "pulsar_para_hablar",
  silencioCierreMs: SILENCIO_CIERRE_POR_DEFECTO_MS,
  cargar: () => {
    const bruto = readStorage(CLAVE_PREFERENCIAS_VOZ);
    if (bruto === null) {
      return;
    }
    try {
      const datos = JSON.parse(bruto) as Partial<PreferenciasVoz>;
      const modo =
        datos.modo === "manos_libres" || datos.modo === "pulsar_para_hablar"
          ? datos.modo
          : "pulsar_para_hablar";
      const silencioCierreMs =
        typeof datos.silencioCierreMs === "number"
          ? limitarSilencio(datos.silencioCierreMs)
          : SILENCIO_CIERRE_POR_DEFECTO_MS;
      set({ modo, silencioCierreMs });
    } catch {
      // Preferencias corruptas: se mantienen las de por defecto.
    }
  },
  cambiarModo: (modo) => {
    set({ modo });
    guardar({ modo, silencioCierreMs: get().silencioCierreMs });
  },
  cambiarSilencioCierre: (ms) => {
    const silencioCierreMs = limitarSilencio(ms);
    set({ silencioCierreMs });
    guardar({ modo: get().modo, silencioCierreMs });
  },
}));
