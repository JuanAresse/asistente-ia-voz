import { describe, expect, it } from "vitest";

import { crearFormatoFecha, formatearNumero, localeDe } from "./formato";

describe("formato con Intl", () => {
  it("elige la locale según el idioma de interfaz", () => {
    expect(localeDe("es")).toBe("es-ES");
    expect(localeDe("en")).toBe("en-US");
    expect(localeDe(undefined)).toBe("es-ES");
  });

  it("formatea números con Intl según el idioma", () => {
    expect(formatearNumero(1.5, "es", { minimumFractionDigits: 1 })).toBe(
      new Intl.NumberFormat("es-ES", { minimumFractionDigits: 1 }).format(1.5),
    );
    expect(formatearNumero(1.5, "en", { minimumFractionDigits: 1 })).toBe(
      new Intl.NumberFormat("en-US", { minimumFractionDigits: 1 }).format(1.5),
    );
  });

  it("formatea fechas con Intl según el idioma", () => {
    const momento = new Date("2026-12-20T10:00:00Z");
    expect(crearFormatoFecha("es").format(momento)).toBe(
      new Intl.DateTimeFormat("es-ES", { dateStyle: "medium", timeStyle: "short" }).format(
        momento,
      ),
    );
    expect(crearFormatoFecha("en").format(momento)).toBe(
      new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" }).format(
        momento,
      ),
    );
  });
});
