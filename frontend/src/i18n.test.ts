import { describe, expect, it } from "vitest";

import en from "./locales/en.json";
import es from "./locales/es.json";

function claves(objeto: object, prefijo = ""): string[] {
  const resultado: string[] = [];
  for (const [clave, valor] of Object.entries(objeto)) {
    const ruta = prefijo === "" ? clave : `${prefijo}.${clave}`;
    if (typeof valor === "object" && valor !== null && !Array.isArray(valor)) {
      resultado.push(...claves(valor, ruta));
    } else {
      resultado.push(ruta);
    }
  }
  return resultado.sort();
}

describe("catálogos i18n", () => {
  it("mantienen las mismas claves en español e inglés", () => {
    expect(claves(en)).toEqual(claves(es));
  });
});
