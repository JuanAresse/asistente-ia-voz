import { afterEach, describe, expect, it, vi } from "vitest";

import { abrirEnPestanaNueva, esUrlWebSegura, leerFuentesWeb } from "./herramientas";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("esUrlWebSegura", () => {
  it("accepts http and https URLs", () => {
    expect(esUrlWebSegura("http://example.com")).toBe(true);
    expect(esUrlWebSegura("https://example.com/ruta?q=1")).toBe(true);
  });

  it("rejects dangerous schemes and non-URLs", () => {
    expect(esUrlWebSegura("javascript:alert(1)")).toBe(false);
    expect(esUrlWebSegura("data:text/html,<script>alert(1)</script>")).toBe(false);
    expect(esUrlWebSegura("file:///etc/passwd")).toBe(false);
    expect(esUrlWebSegura("example.com")).toBe(false);
    expect(esUrlWebSegura("")).toBe(false);
  });
});

describe("leerFuentesWeb", () => {
  it("filters invalid and duplicate sources and falls back to the URL as title", () => {
    expect(
      leerFuentesWeb([
        { titulo: "Ejemplo", url: "https://example.com" },
        { titulo: "Duplicado", url: "https://example.com" },
        { titulo: "Malo", url: "javascript:alert(1)" },
        { titulo: 3, url: "https://example.org" },
        null,
        "texto",
      ]),
    ).toEqual([
      { titulo: "Ejemplo", url: "https://example.com" },
      { titulo: "https://example.org", url: "https://example.org" },
    ]);
    expect(leerFuentesWeb("no-es-array")).toEqual([]);
  });
});

describe("abrirEnPestanaNueva", () => {
  it("opens a valid URL in a new tab", () => {
    const open = vi.spyOn(window, "open").mockReturnValue({} as WindowProxy);

    expect(abrirEnPestanaNueva("https://www.youtube.com")).toBe(true);
    expect(open).toHaveBeenCalledWith(
      "https://www.youtube.com",
      "_blank",
      "noopener,noreferrer",
    );
  });

  it("returns false when the browser blocks the new tab", () => {
    vi.spyOn(window, "open").mockReturnValue(null);

    expect(abrirEnPestanaNueva("https://www.youtube.com")).toBe(false);
  });

  it("never tries to open a dangerous scheme", () => {
    const open = vi.spyOn(window, "open").mockReturnValue({} as WindowProxy);

    expect(abrirEnPestanaNueva("javascript:alert(1)")).toBe(false);
    expect(open).not.toHaveBeenCalled();
  });
});
