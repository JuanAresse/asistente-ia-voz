import { beforeEach, describe, expect, it } from "vitest";

import { capacidadesCompletas, configGuardada } from "../test/fixtures";
import {
  CLAVE_PROVEEDOR_CAPACIDADES,
  CLAVE_PROVEEDOR_CONFIG,
  CLAVE_PROVEEDOR_PERSISTENCIA,
  useProveedorStore,
} from "./proveedor";

describe("useProveedorStore", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    window.localStorage.clear();
    useProveedorStore.setState({
      hidratado: false,
      config: null,
      capacidades: null,
      persistencia: "pestana",
    });
  });

  it("stores the configuration and capabilities only in the tab when persistence is 'pestana'", () => {
    useProveedorStore.getState().guardar(configGuardada, "pestana", capacidadesCompletas);

    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBe(
      JSON.stringify(configGuardada),
    );
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBe("pestana");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CAPACIDADES)).toBe(
      JSON.stringify(capacidadesCompletas),
    );
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
  });

  it("stores the configuration in the browser and clears the tab when persistence is 'navegador'", () => {
    useProveedorStore.getState().guardar(configGuardada, "pestana", capacidadesCompletas);

    useProveedorStore
      .getState()
      .guardar({ ...configGuardada, clave: "sk-browser" }, "navegador", capacidadesCompletas);

    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toContain("sk-browser");
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBe("navegador");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CAPACIDADES)).toBeNull();
  });

  it("hydrates the saved configuration and capabilities from the tab on load", () => {
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(configGuardada));
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_PERSISTENCIA, "pestana");
    window.sessionStorage.setItem(
      CLAVE_PROVEEDOR_CAPACIDADES,
      JSON.stringify(capacidadesCompletas),
    );

    useProveedorStore.getState().cargar();

    expect(useProveedorStore.getState().hidratado).toBe(true);
    expect(useProveedorStore.getState().config).toEqual(configGuardada);
    expect(useProveedorStore.getState().capacidades).toEqual(capacidadesCompletas);
    expect(useProveedorStore.getState().persistencia).toBe("pestana");
  });

  it("hydrates from the browser when the tab has no configuration", () => {
    window.localStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(configGuardada));
    window.localStorage.setItem(CLAVE_PROVEEDOR_PERSISTENCIA, "navegador");

    useProveedorStore.getState().cargar();

    expect(useProveedorStore.getState().config).toEqual(configGuardada);
    expect(useProveedorStore.getState().capacidades).toBeNull();
    expect(useProveedorStore.getState().persistencia).toBe("navegador");
  });

  it("ignores a corrupted stored configuration", () => {
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, "{no-es-json");

    useProveedorStore.getState().cargar();

    expect(useProveedorStore.getState().hidratado).toBe(true);
    expect(useProveedorStore.getState().config).toBeNull();
  });

  it("removes the configuration from both storages on limpiar", () => {
    window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(configGuardada));
    window.localStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(configGuardada));
    window.localStorage.setItem(
      CLAVE_PROVEEDOR_CAPACIDADES,
      JSON.stringify(capacidadesCompletas),
    );

    useProveedorStore.getState().limpiar();

    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CAPACIDADES)).toBeNull();
    expect(useProveedorStore.getState().config).toBeNull();
    expect(useProveedorStore.getState().capacidades).toBeNull();
  });
});
