import { create } from "zustand";

import type { CapacidadesProveedor, ProveedorConfig } from "../lib/proveedor";
import { readStorage, removeStorage, writeStorage } from "../lib/storage";

export type PersistenciaProveedor = "pestana" | "navegador";

export const CLAVE_PROVEEDOR_CONFIG = "vox.proveedor.config";
export const CLAVE_PROVEEDOR_PERSISTENCIA = "vox.proveedor.persistencia";
export const CLAVE_PROVEEDOR_CAPACIDADES = "vox.proveedor.capacidades";

const PERSISTENCIAS: readonly PersistenciaProveedor[] = ["pestana", "navegador"];

function almacen(persistencia: PersistenciaProveedor): Storage {
  return persistencia === "pestana" ? window.sessionStorage : window.localStorage;
}

function esConfigValida(valor: unknown): valor is ProveedorConfig {
  if (typeof valor !== "object" || valor === null) {
    return false;
  }
  const config = valor as Partial<ProveedorConfig>;
  return (
    typeof config.clave === "string" &&
    config.clave.trim() !== "" &&
    (config.preset === "openai" || config.preset === "custom") &&
    typeof config.modelos === "object" &&
    config.modelos !== null &&
    typeof config.voces === "object" &&
    config.voces !== null
  );
}

function esCapacidadesValidas(valor: unknown): valor is CapacidadesProveedor {
  if (typeof valor !== "object" || valor === null) {
    return false;
  }
  const capacidades = valor as Partial<CapacidadesProveedor>;
  return (
    typeof capacidades.chat === "boolean" &&
    typeof capacidades.stt === "boolean" &&
    typeof capacidades.tts === "boolean" &&
    typeof capacidades.embeddings === "boolean" &&
    typeof capacidades.busqueda_web_nativa === "boolean"
  );
}

type ConfigGuardada = {
  config: ProveedorConfig;
  persistencia: PersistenciaProveedor;
  capacidades: CapacidadesProveedor | null;
};

function leerJson(raw: string | null): unknown {
  if (raw === null) {
    return null;
  }
  try {
    return JSON.parse(raw) as unknown;
  } catch {
    return null;
  }
}

function leerConfigGuardada(): ConfigGuardada | null {
  for (const persistencia of PERSISTENCIAS) {
    const storage = almacen(persistencia);
    const config = leerJson(readStorage(CLAVE_PROVEEDOR_CONFIG, storage));
    if (!esConfigValida(config)) {
      continue;
    }
    const capacidades = leerJson(readStorage(CLAVE_PROVEEDOR_CAPACIDADES, storage));
    return {
      config,
      persistencia,
      capacidades: esCapacidadesValidas(capacidades) ? capacidades : null,
    };
  }
  return null;
}

type EstadoProveedor = {
  hidratado: boolean;
  config: ProveedorConfig | null;
  capacidades: CapacidadesProveedor | null;
  persistencia: PersistenciaProveedor;
  cargar: () => void;
  guardar: (
    config: ProveedorConfig,
    persistencia: PersistenciaProveedor,
    capacidades: CapacidadesProveedor,
  ) => void;
  limpiar: () => void;
};

function borrarDe(storage: Storage): void {
  removeStorage(CLAVE_PROVEEDOR_CONFIG, storage);
  removeStorage(CLAVE_PROVEEDOR_PERSISTENCIA, storage);
  removeStorage(CLAVE_PROVEEDOR_CAPACIDADES, storage);
}

export const useProveedorStore = create<EstadoProveedor>((set) => ({
  hidratado: false,
  config: null,
  capacidades: null,
  persistencia: "pestana",
  cargar: () => {
    const guardada = leerConfigGuardada();
    set({
      hidratado: true,
      config: guardada?.config ?? null,
      capacidades: guardada?.capacidades ?? null,
      persistencia: guardada?.persistencia ?? "pestana",
    });
  },
  guardar: (config, persistencia, capacidades) => {
    for (const otra of PERSISTENCIAS) {
      if (otra !== persistencia) {
        borrarDe(almacen(otra));
      }
    }
    const storage = almacen(persistencia);
    writeStorage(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config), storage);
    writeStorage(CLAVE_PROVEEDOR_PERSISTENCIA, persistencia, storage);
    writeStorage(CLAVE_PROVEEDOR_CAPACIDADES, JSON.stringify(capacidades), storage);
    set({ hidratado: true, config, capacidades, persistencia });
  },
  limpiar: () => {
    borrarDe(window.sessionStorage);
    borrarDe(window.localStorage);
    set({ config: null, capacidades: null, persistencia: "pestana" });
  },
}));
