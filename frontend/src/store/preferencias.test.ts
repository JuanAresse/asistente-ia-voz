import { beforeEach, describe, expect, it } from "vitest";

import {
  CLAVE_PREFERENCIAS_VOZ,
  SILENCIO_CIERRE_MAX_MS,
  SILENCIO_CIERRE_MIN_MS,
  SILENCIO_CIERRE_POR_DEFECTO_MS,
  usePreferenciasStore,
} from "./preferencias";

describe("usePreferenciasStore", () => {
  beforeEach(() => {
    window.localStorage.clear();
    usePreferenciasStore.setState({
      modo: "pulsar_para_hablar",
      silencioCierreMs: SILENCIO_CIERRE_POR_DEFECTO_MS,
    });
  });

  it("starts with push-to-talk and a 900 ms closing silence", () => {
    const estado = usePreferenciasStore.getState();

    expect(estado.modo).toBe("pulsar_para_hablar");
    expect(estado.silencioCierreMs).toBe(900);
  });

  it("persists the chosen conversation mode", () => {
    usePreferenciasStore.getState().cambiarModo("manos_libres");

    expect(usePreferenciasStore.getState().modo).toBe("manos_libres");
    expect(JSON.parse(window.localStorage.getItem(CLAVE_PREFERENCIAS_VOZ) ?? "{}")).toEqual({
      modo: "manos_libres",
      silencioCierreMs: 900,
    });
  });

  it("clamps the closing silence between 500 and 2000 ms and persists it", () => {
    usePreferenciasStore.getState().cambiarSilencioCierre(200);
    expect(usePreferenciasStore.getState().silencioCierreMs).toBe(SILENCIO_CIERRE_MIN_MS);

    usePreferenciasStore.getState().cambiarSilencioCierre(5000);
    expect(usePreferenciasStore.getState().silencioCierreMs).toBe(SILENCIO_CIERRE_MAX_MS);

    usePreferenciasStore.getState().cambiarSilencioCierre(1200);
    expect(JSON.parse(window.localStorage.getItem(CLAVE_PREFERENCIAS_VOZ) ?? "{}")).toEqual({
      modo: "pulsar_para_hablar",
      silencioCierreMs: 1200,
    });
  });

  it("hydrates saved preferences and ignores corrupted values", () => {
    window.localStorage.setItem(
      CLAVE_PREFERENCIAS_VOZ,
      JSON.stringify({ modo: "manos_libres", silencioCierreMs: 99999 }),
    );
    usePreferenciasStore.getState().cargar();
    expect(usePreferenciasStore.getState().modo).toBe("manos_libres");
    expect(usePreferenciasStore.getState().silencioCierreMs).toBe(SILENCIO_CIERRE_MAX_MS);

    window.localStorage.setItem(CLAVE_PREFERENCIAS_VOZ, "{roto");
    usePreferenciasStore.getState().cargar();
    expect(usePreferenciasStore.getState().modo).toBe("manos_libres");
  });
});
