import { beforeEach, describe, expect, it } from "vitest";

import {
  CLAVE_IDIOMA,
  CLAVE_IDIOMA_CONVERSACION,
  idiomaInicialInterfaz,
  leerIdiomaConversacion,
  persistirIdiomaConversacion,
  persistirIdiomaInterfaz,
} from "./idioma";

describe("persistencia de idiomas", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("guarda y lee el idioma de conversación por separado del de interfaz", () => {
    persistirIdiomaInterfaz("es");
    persistirIdiomaConversacion("en");

    expect(window.localStorage.getItem(CLAVE_IDIOMA)).toBe("es");
    expect(window.localStorage.getItem(CLAVE_IDIOMA_CONVERSACION)).toBe("en");
    expect(idiomaInicialInterfaz()).toBe("es");
    expect(leerIdiomaConversacion()).toBe("en");
  });

  it("ignora valores guardados no válidos", () => {
    window.localStorage.setItem(CLAVE_IDIOMA, "fr");
    window.localStorage.setItem(CLAVE_IDIOMA_CONVERSACION, "de");

    expect(["es", "en"]).toContain(idiomaInicialInterfaz());
    expect(leerIdiomaConversacion()).toBeNull();
  });
});
