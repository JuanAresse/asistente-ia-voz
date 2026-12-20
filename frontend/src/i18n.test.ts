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

function valorEn(objeto: object, ruta: string): unknown {
  return ruta.split(".").reduce<unknown>((actual, parte) => {
    if (typeof actual !== "object" || actual === null) {
      return undefined;
    }
    return (actual as Record<string, unknown>)[parte];
  }, objeto);
}

function interpolaciones(texto: string): string[] {
  return [...texto.matchAll(/\{\{\s*([^}]+?)\s*\}\}/g)]
    .map((coincidencia) => coincidencia[1]?.trim() ?? "")
    .sort();
}

describe("catálogos i18n", () => {
  it("mantienen las mismas claves en español e inglés", () => {
    expect(claves(en)).toEqual(claves(es));
  });

  it("no dejan traducciones vacías ni valores que no sean texto", () => {
    for (const [idioma, catalogo] of [
      ["es", es],
      ["en", en],
    ] as const) {
      for (const clave of claves(catalogo)) {
        const valor = valorEn(catalogo, clave);
        expect(typeof valor, `${idioma}:${clave}`).toBe("string");
        expect((valor as string).trim(), `${idioma}:${clave}`).not.toBe("");
      }
    }
  });

  it("conservan las mismas variables interpoladas en ambos idiomas", () => {
    const clavesEs = claves(es);
    for (const clave of clavesEs) {
      const esTexto = valorEn(es, clave) as string;
      const enTexto = valorEn(en, clave) as string;
      expect(interpolaciones(enTexto), clave).toEqual(interpolaciones(esTexto));
    }
  });
});
