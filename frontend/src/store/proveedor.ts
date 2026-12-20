import { create } from "zustand";

import type { ProveedorConfig } from "../lib/proveedor";
import { readStorage, removeStorage, writeStorage } from "../lib/storage";

export type PersistenciaProveedor = "pestana" | "navegador";

export const CLAVE_PROVEEDOR_CONFIG = "vox.proveedor.config";
export const CLAVE_PROVEEDOR_PERSISTENCIA = "vox.proveedor.persistencia";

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
    typeof config.api_key === "string" &&
    config.api_key.trim() !== "" &&
    (config.preset === "openai" || config.preset === "custom") &&
    typeof config.modelos === "object" &&
    config.modelos !== null &&
    typeof config.voces === "object" &&
    config.voces !== null
  );
}

type ConfigGuardada = { config: ProveedorConfig; persistencia: PersistenciaProveedor };

function leerConfigGuardada(): ConfigGuardada | null {
  for (const persistencia of PERSISTENCIAS) {
    const raw = readStorage(CLAVE_PROVEEDOR_CONFIG, almacen(persistencia));
    if (raw === null) {
      continue;
    }
    try {
      const parsed: unknown = JSON.parse(raw);
      if (esConfigValida(parsed)) {
        return { config: parsed, persistencia };
      }
    } catch {
      // Configuración corrupta: se ignora y se sigue con el siguiente almacén.
    }
  }
  return null;
}

type EstadoProveedor = {
  hidratado: boolean;
  config: ProveedorConfig | null;
  persistencia: PersistenciaProveedor;
  cargar: () => void;
  guardar: (config: ProveedorConfig, persistencia: PersistenciaProveedor) => void;
  limpiar: () => void;
};

function borrarDe(storage: Storage): void {
  removeStorage(CLAVE_PROVEEDOR_CONFIG, storage);
  removeStorage(CLAVE_PROVEEDOR_PERSISTENCIA, storage);
}

export const useProveedorStore = create<EstadoProveedor>((set) => ({
  hidratado: false,
  config: null,
  persistencia: "pestana",
  cargar: () => {
    const guardada = leerConfigGuardada();
    set({
      hidratado: true,
      config: guardada?.config ?? null,
      persistencia: guardada?.persistencia ?? "pestana",
    });
  },
  guardar: (config, persistencia) => {
    for (const otra of PERSISTENCIAS) {
      if (otra !== persistencia) {
        borrarDe(almacen(otra));
      }
    }
    const storage = almacen(persistencia);
    writeStorage(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config), storage);
    writeStorage(CLAVE_PROVEEDOR_PERSISTENCIA, persistencia, storage);
    set({ hidratado: true, config, persistencia });
  },
  limpiar: () => {
    borrarDe(window.sessionStorage);
    borrarDe(window.localStorage);
    set({ config: null, persistencia: "pestana" });
  },
}));
