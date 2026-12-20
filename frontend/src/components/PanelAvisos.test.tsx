import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../i18n";
import type { Aviso, TipoAviso } from "../lib/avisos";
import { jsonResponse } from "../test/fixtures";
import { PanelMemoria, type PestanaMemoria } from "./PanelMemoria";

type Llamada = { url: string; init?: RequestInit };

const PERFIL_ID = "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e";
const MOMENTO = "2026-12-20T10:00:00Z";

function aviso(
  id: string,
  overrides: Partial<Aviso> & { tipo?: TipoAviso } = {},
): Aviso {
  return {
    id,
    perfil_id: PERFIL_ID,
    tipo: "recordatorio",
    texto: "Llamar al dentista",
    due_at: "2026-12-21T09:00:00Z",
    estado: "pendiente",
    entregado_en: null,
    creado_en: MOMENTO,
    ...overrides,
  };
}

function montarBackend(avisosIniciales: Aviso[]) {
  const avisos = [...avisosIniciales];
  const calls: Llamada[] = [];
  let secuencia = 0;

  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const metodo = init?.method ?? "GET";
    if (url === "/api/memories") {
      return jsonResponse([]);
    }
    if (url === "/api/conversations") {
      return jsonResponse([]);
    }
    if (url === "/api/avisos") {
      if (metodo === "GET") {
        return jsonResponse(avisos);
      }
      if (metodo === "POST") {
        const cuerpo = JSON.parse(String(init?.body)) as {
          tipo: TipoAviso;
          texto: string;
          due_at: string;
        };
        const fecha = new Date(cuerpo.due_at);
        if (fecha.getTime() <= Date.now()) {
          return jsonResponse(
            { error: { code: "fecha_pasada", message: "La fecha ya pasó" } },
            400,
          );
        }
        secuencia += 1;
        const nuevo = aviso(`aviso-nuevo-${secuencia}`, {
          tipo: cuerpo.tipo,
          texto: cuerpo.texto,
          due_at: cuerpo.due_at,
        });
        avisos.unshift(nuevo);
        return jsonResponse(nuevo, 201);
      }
    }
    if (url.startsWith("/api/avisos/")) {
      const id = url.slice("/api/avisos/".length);
      const indice = avisos.findIndex((item) => item.id === id);
      const actual = indice >= 0 ? avisos[indice] : undefined;
      if (actual === undefined) {
        return jsonResponse(
          { error: { code: "aviso_no_encontrado", message: "No existe" } },
          404,
        );
      }
      if (metodo === "DELETE") {
        const cancelado: Aviso = { ...actual, estado: "cancelado" };
        avisos[indice] = cancelado;
        return jsonResponse(cancelado);
      }
    }
    throw new Error(`URL inesperada en la prueba: ${metodo} ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, avisos };
}

type Overrides = Partial<ComponentProps<typeof PanelMemoria>>;

function renderPanel(overrides: Overrides = {}) {
  const onSeleccionar = vi.fn();
  const onRestaurarPerfil = vi.fn();
  const onMemoriaBorrada = vi.fn();
  const onCerrar = vi.fn();

  function Contenedor() {
    const [pestana, setPestana] = useState<PestanaMemoria>(overrides.pestana ?? "avisos");
    return (
      <PanelMemoria
        perfilId={PERFIL_ID}
        conversacionActivaId={null}
        revision={0}
        proveedor={null}
        onSeleccionar={onSeleccionar}
        onRestaurarPerfil={onRestaurarPerfil}
        onMemoriaBorrada={onMemoriaBorrada}
        onCerrar={onCerrar}
        {...overrides}
        pestana={pestana}
        onCambiarPestana={setPestana}
      />
    );
  }

  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={queryClient}>
      <Contenedor />
    </QueryClientProvider>,
  );
  return { onSeleccionar, onRestaurarPerfil, onMemoriaBorrada, onCerrar };
}

beforeEach(async () => {
  await i18n.changeLanguage("es");
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe("PanelMemoria: Avisos", () => {
  it("lists pending and delivered Avisos and cancels a pending one per profile", async () => {
    const { calls } = montarBackend([
      aviso("aviso-pendiente", {
        tipo: "recordatorio",
        texto: "Llamar al dentista",
        due_at: "2030-12-21T09:00:00Z",
      }),
      aviso("aviso-entregado", {
        tipo: "temporizador",
        texto: "Pasta",
        estado: "entregado",
        due_at: "2026-12-20T11:00:00Z",
        entregado_en: "2026-12-20T11:00:01Z",
      }),
      aviso("aviso-cancelado", {
        texto: "Viejo",
        estado: "cancelado",
      }),
    ]);
    const usuario = userEvent.setup();
    renderPanel();

    const dialogo = await screen.findByRole("dialog", { name: "Panel de memoria" });
    const pestana = within(dialogo).getByRole("tab", { name: "Avisos" });
    expect(pestana).toHaveAttribute("aria-selected", "true");

    const pendientes = await within(dialogo).findByRole("list", {
      name: "Avisos pendientes",
    });
    expect(within(pendientes).getByText("Llamar al dentista")).toBeInTheDocument();
    expect(within(pendientes).queryByText("Pasta")).not.toBeInTheDocument();

    const entregados = within(dialogo).getByRole("list", {
      name: "Avisos entregados",
    });
    expect(within(entregados).getByText("Pasta")).toBeInTheDocument();
    expect(within(entregados).getByText("Entregado")).toBeInTheDocument();
    expect(within(entregados).queryByText("Llamar al dentista")).not.toBeInTheDocument();
    expect(within(dialogo).queryByText("Viejo")).not.toBeInTheDocument();
    expect(
      within(entregados).queryByRole("button", { name: /Cancelar/ }),
    ).not.toBeInTheDocument();

    await usuario.click(
      within(dialogo).getByRole("button", {
        name: "Cancelar Recordatorio «Llamar al dentista»",
      }),
    );

    await waitFor(() =>
      expect(within(dialogo).getByText("No hay Avisos pendientes.")).toBeInTheDocument(),
    );
    const llamada = calls.find(
      (item) => item.url === "/api/avisos/aviso-pendiente" && item.init?.method === "DELETE",
    );
    expect(llamada).toBeDefined();
    expect(new Headers(llamada?.init?.headers).get("X-Vox-Profile")).toBe(PERFIL_ID);
    expect(within(entregados).getByText("Pasta")).toBeInTheDocument();
  });

  it("creates an Aviso from the panel and shows an error when the date is in the past", async () => {
    const { calls } = montarBackend([]);
    const usuario = userEvent.setup();
    renderPanel();

    const dialogo = await screen.findByRole("dialog", { name: "Panel de memoria" });
    expect(await within(dialogo).findByText("No hay Avisos pendientes.")).toBeInTheDocument();

    await usuario.selectOptions(within(dialogo).getByLabelText("Tipo de Aviso"), "temporizador");
    await usuario.type(within(dialogo).getByLabelText("Texto del Aviso"), "Sacar la comida");
    await usuario.type(
      within(dialogo).getByLabelText("Fecha y hora"),
      "2030-01-02T10:30",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Crear Aviso" }));

    await waitFor(() =>
      expect(
        within(within(dialogo).getByRole("list", { name: "Avisos pendientes" })).getByText(
          "Sacar la comida",
        ),
      ).toBeInTheDocument(),
    );
    const creacion = calls.find(
      (item) => item.url === "/api/avisos" && item.init?.method === "POST",
    );
    expect(creacion).toBeDefined();
    expect(new Headers(creacion?.init?.headers).get("X-Vox-Profile")).toBe(PERFIL_ID);
    const cuerpo = JSON.parse(String(creacion?.init?.body)) as {
      tipo: string;
      texto: string;
      due_at: string;
    };
    expect(cuerpo.tipo).toBe("temporizador");
    expect(cuerpo.texto).toBe("Sacar la comida");
    expect(cuerpo.due_at).toBe(new Date("2030-01-02T10:30").toISOString());

    await usuario.type(within(dialogo).getByLabelText("Texto del Aviso"), "Fecha pasada");
    await usuario.clear(within(dialogo).getByLabelText("Fecha y hora"));
    await usuario.type(
      within(dialogo).getByLabelText("Fecha y hora"),
      "2020-01-01T09:00",
    );
    await usuario.click(within(dialogo).getByRole("button", { name: "Crear Aviso" }));

    expect(
      await within(dialogo).findByText(
        "La fecha indicada ya ha pasado. Elige un momento futuro.",
      ),
    ).toBeInTheDocument();
  });

  it("translates the Avisos tab and headings into English", async () => {
    montarBackend([
      aviso("aviso-en", { texto: "Call the dentist", due_at: "2030-12-21T09:00:00Z" }),
    ]);
    await i18n.changeLanguage("en");
    renderPanel();

    const dialogo = await screen.findByRole("dialog", { name: "Memory panel" });
    const pestana = within(dialogo).getByRole("tab", { name: "Alerts" });
    expect(pestana).toHaveAttribute("aria-selected", "true");
    expect(
      await within(dialogo).findByRole("heading", { name: "Pending" }),
    ).toBeInTheDocument();
    expect(within(dialogo).getByRole("heading", { name: "Delivered" })).toBeInTheDocument();
    expect(
      within(dialogo).getByRole("button", { name: "Cancel Reminder “Call the dentist”" }),
    ).toBeInTheDocument();
    expect(within(dialogo).getByRole("button", { name: "Create Alert" })).toBeInTheDocument();
  });
});
