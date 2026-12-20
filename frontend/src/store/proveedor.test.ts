import { beforeEach, describe, expect, it } from "vitest";

import type { ProveedorConfig } from "../lib/proveedor";
import {
  CLAVE_PROVEEDOR_CONFIG,
  CLAVE_PROVEEDOR_PERSISTENCIA,
  useProveedorStore,
} from "./proveedor";

const config: ProveedorConfig = {
  preset: "openai",
  base_url: null,
  api_key: "sk-test-123",
  modelos: {
    chat: "gpt-4o-mini",
    stt: "gpt-4o-mini-transcribe",
    tts: "gpt-4o-mini-tts",
    embeddings: "text-embedding-3-small",
  },
  voces: { es: "nova", en: "alloy" },
  usar_busqueda_web_nativa: true,
};

describe("useProveedorStore", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    useProveedorStore.setState({ hidratado: false, config: null, persistencia: "pestana" });
  });

  it("stores the configuration only in the tab when persistence is 'pestana'", () => {
    useProveedorStore.getState().guardar(config, "pestana");

    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBe(JSON.stringify(config));
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBe("pestana");
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBeNull();
  });

  it("stores the configuration in the browser and clears the tab when persistence is 'navegador'", () => {
    useProveedorStore.getState().guardar(config, "pestana");

    useProveedorStore.getState().guardar({ ...config, api_key: "sk-browser" }, "navegador");

    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toContain("sk-browser");
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBe("navegador");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBeNull();
  });

  it("hydrates the saved configuration from the tab on load", () => {
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config));
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_PERSISTENCIA, "pestana");

    useProveedorStore.getState().cargar();

    expect(useProveedorStore.getState().hidratado).toBe(true);
    expect(useProveedorStore.getState().config).toEqual(config);
    expect(useProveedorStore.getState().persistencia).toBe("pestana");
  });

  it("hydrates from the browser when the tab has no configuration", () => {
    window.localStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config));
    window.localStorage.setItem(CLAVE_PROVEEDOR_PERSISTENCIA, "navegador");

    useProveedorStore.getState().cargar();

    expect(useProveedorStore.getState().config).toEqual(config);
    expect(useProveedorStore.getState().persistencia).toBe("navegador");
  });

  it("ignores a corrupted stored configuration", () => {
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, "{no-es-json");

    useProveedorStore.getState().cargar();

    expect(useProveedorStore.getState().hidratado).toBe(true);
    expect(useProveedorStore.getState().config).toBeNull();
  });

  it("removes the configuration from both storages on limpiar", () => {
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config));
    window.localStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config));

    useProveedorStore.getState().limpiar();

    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(useProveedorStore.getState().config).toBeNull();
  });
});
