import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import i18n, { CLAVE_IDIOMA } from "./i18n";

const perfil = {
  id: "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e",
  idioma_preferido: "es",
  creado_en: "2026-12-19T00:00:00Z",
};

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("App", () => {
  beforeEach(async () => {
    window.localStorage.clear();
    await i18n.changeLanguage("es");
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(perfil)));
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("shows the cockpit in the idle state with the Vox brand", () => {
    render(<App />);

    expect(screen.getByRole("heading", { name: "Vox" })).toBeInTheDocument();
    expect(screen.getByText("En espera")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Orbe de Vox" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("es");
  });

  it("registers the anonymous Perfil with the backend using the profile header", async () => {
    render(<App />);

    await waitFor(() =>
      expect(screen.getByTestId("connection-status")).toHaveTextContent("Conectado"),
    );
    const fetchMock = vi.mocked(fetch);
    const [url, init] = fetchMock.mock.calls[0] ?? [];
    expect(String(url)).toBe("/api/profile");
    const headers = new Headers((init as RequestInit | undefined)?.headers);
    expect(headers.get("X-Vox-Profile")).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("shows a connection error when the backend is unreachable", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    render(<App />);

    await waitFor(
      () =>
        expect(screen.getByTestId("connection-status")).toHaveTextContent(
          "Sin conexión con el servidor",
        ),
      { timeout: 4000 },
    );
  });

  it("switches the interface language to English, updates the document and remembers it", async () => {
    const user = userEvent.setup();
    render(<App />);

    await user.click(screen.getByRole("button", { name: "Cambiar a inglés" }));

    expect(screen.getByText("Idle")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem(CLAVE_IDIOMA)).toBe("en");
  });
});
