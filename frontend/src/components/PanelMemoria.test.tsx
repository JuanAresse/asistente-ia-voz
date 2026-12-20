import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../i18n";
import type { ConversacionDetalle, ConversacionResumen } from "../lib/conversaciones";
import type { ExportacionMemoria, Recuerdo } from "../lib/memoria";
import { configGuardada, jsonResponse, perfil } from "../test/fixtures";
import { PanelMemoria, type PestanaMemoria } from "./PanelMemoria";

type Llamada = { url: string; init?: RequestInit };

const PERFIL_ID = "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e";
const MOMENTO = "2026-12-20T10:00:00Z";

function recuerdo(overrides: Partial<Recuerdo> = {}): Recuerdo {
  return {
    id: "11111111-1111-4111-8111-111111111111",
    perfil_id: PERFIL_ID,
    contenido: "Le gusta el café",
    critico: false,
    origen_turno_id: null,
    creado_en: MOMENTO,
    actualizado_en: MOMENTO,
    ...overrides,
  };
}

const conversacion: ConversacionResumen = {
  id: "22222222-2222-4222-8222-222222222222",
  titulo: "Charla de gatos",
  idioma: "es",
  creada_en: MOMENTO,
  actualizada_en: MOMENTO,
};

type OpcionesBackend = {
  recuerdos?: Recuerdo[];
  conversaciones?: ConversacionResumen[];
  detalles?: Record<string, ConversacionDetalle>;
  exportacion?: ExportacionMemoria;
};

function montarBackend(opciones: OpcionesBackend = {}) {
  const recuerdos = [...(opciones.recuerdos ?? [])];
  const conversaciones = [...(opciones.conversaciones ?? [])];
  const detalles = opciones.detalles ?? {};
  const calls: Llamada[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    if (url === "/api/memories") {
      return jsonResponse(recuerdos);
    }
    if (url === "/api/profile/memory" && init?.method === "DELETE") {
      recuerdos.splice(0, recuerdos.length);
      conversaciones.splice(0, conversaciones.length);
      return new Response(null, { status: 204 });
    }
    if (url === "/api/profile/export") {
      return jsonResponse(
        opciones.exportacion ?? {
          perfil,
          exportado_en: "2026-12-20T12:00:00Z",
          conversaciones: [],
          recuerdos,
          notas: [],
          listas: [],
          avisos: [],
        },
      );
    }
    if (url.startsWith("/api/memories/")) {
      const id = url.slice("/api/memories/".length);
      const indice = recuerdos.findIndex((item) => item.id === id);
      if (indice < 0) {
        return jsonResponse(
          { error: { code: "recuerdo_no_encontrado", message: "No existe" } },
          404,
        );
      }
      if (init?.method === "DELETE") {
        recuerdos.splice(indice, 1);
        return new Response(null, { status: 204 });
      }
      const actual = recuerdos[indice];
      if (actual === undefined) {
        return jsonResponse(
          { error: { code: "recuerdo_no_encontrado", message: "No existe" } },
          404,
        );
      }
      if (init?.method === "PATCH") {
        const cuerpo = JSON.parse(String(init.body)) as { contenido: string };
        const actualizado: Recuerdo = {
          ...actual,
          contenido: cuerpo.contenido,
          actualizado_en: "2026-12-20T12:30:00Z",
        };
        recuerdos[indice] = actualizado;
        return jsonResponse(actualizado);
      }
      return jsonResponse(actual);
    }
    if (url === "/api/conversations") {
      return jsonResponse(conversaciones);
    }
    if (url.startsWith("/api/conversations/")) {
      const id = url.slice("/api/conversations/".length);
      if (init?.method === "DELETE") {
        const indice = conversaciones.findIndex((item) => item.id === id);
        if (indice >= 0) {
          conversaciones.splice(indice, 1);
        }
        return new Response(null, { status: 204 });
      }
      const detalle = detalles[id];
      if (detalle !== undefined) {
        return jsonResponse(detalle);
      }
      return jsonResponse(
        { error: { code: "conversacion_no_encontrada", message: "No existe" } },
        404,
      );
    }
    throw new Error(`URL inesperada en la prueba: ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, recuerdos };
}

type Overrides = Partial<ComponentProps<typeof PanelMemoria>>;

function renderPanel(overrides: Overrides = {}) {
  const onSeleccionar = vi.fn();
  const onRestaurarPerfil = vi.fn();
  const onMemoriaBorrada = vi.fn();
  const onCerrar = vi.fn();

  function Contenedor() {
    const [pestana, setPestana] = useState<PestanaMemoria>(overrides.pestana ?? "recuerdos");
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

const escritorioClipboard = Object.getOwnPropertyDescriptor(navigator, "clipboard");
const escritorioCreateObjectURL = Object.getOwnPropertyDescriptor(URL, "createObjectURL");
const escritorioRevokeObjectURL = Object.getOwnPropertyDescriptor(URL, "revokeObjectURL");

beforeEach(async () => {
  await i18n.changeLanguage("es");
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  if (escritorioClipboard === undefined) {
    Reflect.deleteProperty(navigator, "clipboard");
  } else {
    Object.defineProperty(navigator, "clipboard", escritorioClipboard);
  }
  if (escritorioCreateObjectURL === undefined) {
    Reflect.deleteProperty(URL, "createObjectURL");
  } else {
    Object.defineProperty(URL, "createObjectURL", escritorioCreateObjectURL);
  }
  if (escritorioRevokeObjectURL === undefined) {
    Reflect.deleteProperty(URL, "revokeObjectURL");
  } else {
    Object.defineProperty(URL, "revokeObjectURL", escritorioRevokeObjectURL);
  }
});

function todasLasLlamadas(calls: Llamada[], url: string, metodo = "GET"): Llamada[] {
  return calls.filter(
    (call) => call.url === url && (call.init?.method ?? "GET") === metodo,
  );
}

describe("PanelMemoria", () => {
  it("lists, edits and deletes a Recuerdo with confirmation and re-embedding config", async () => {
    const usuario = userEvent.setup();
    const { calls } = montarBackend({
      recuerdos: [
        recuerdo(),
        recuerdo({
          id: "33333333-3333-4333-8333-333333333333",
          contenido: "El Usuario se llama Ana",
          critico: true,
        }),
      ],
    });
    renderPanel({ proveedor: configGuardada });

    const lista = await screen.findByRole("list", { name: "Recuerdos del Perfil" });
    expect(within(lista).getByText("Le gusta el café")).toBeInTheDocument();
    expect(within(lista).getByText("Crítico")).toBeInTheDocument();

    await usuario.click(
      within(lista).getByRole("button", { name: "Editar Recuerdo «Le gusta el café»" }),
    );
    const campo = within(lista).getByLabelText("Contenido del Recuerdo");
    expect(campo).toHaveValue("Le gusta el café");
    await usuario.clear(campo);
    await usuario.type(campo, "Le gusta el té verde");
    await usuario.click(within(lista).getByRole("button", { name: "Guardar" }));

    expect(await within(lista).findByText("Le gusta el té verde")).toBeInTheDocument();
    const patch = todasLasLlamadas(
      calls,
      "/api/memories/11111111-1111-4111-8111-111111111111",
      "PATCH",
    );
    expect(patch).toHaveLength(1);
    expect(new Headers(patch[0]?.init?.headers).get("X-Vox-Profile")).toBe(PERFIL_ID);
    expect(JSON.parse(String(patch[0]?.init?.body))).toEqual({
      contenido: "Le gusta el té verde",
      proveedor: configGuardada,
    });

    await usuario.click(
      within(lista).getByRole("button", { name: "Borrar Recuerdo «Le gusta el té verde»" }),
    );
    expect(within(lista).getByText("¿Borrar este Recuerdo?")).toBeInTheDocument();
    expect(
      todasLasLlamadas(
        calls,
        "/api/memories/11111111-1111-4111-8111-111111111111",
        "DELETE",
      ),
    ).toHaveLength(0);

    await usuario.click(within(lista).getByRole("button", { name: "Sí, borrar" }));

    await waitFor(() =>
      expect(within(lista).queryByText("Le gusta el té verde")).not.toBeInTheDocument(),
    );
    expect(within(lista).getByText("El Usuario se llama Ana")).toBeInTheDocument();
    expect(
      todasLasLlamadas(
        calls,
        "/api/memories/11111111-1111-4111-8111-111111111111",
        "DELETE",
      ),
    ).toHaveLength(1);
  });

  it("exports the memory JSON and deletes all memory only after explicit confirmation", async () => {
    const usuario = userEvent.setup();
    const exportacion: ExportacionMemoria = {
      perfil: { ...perfil, id: PERFIL_ID },
      exportado_en: "2026-12-20T12:00:00Z",
      conversaciones: [],
      recuerdos: [recuerdo()],
      notas: [],
      listas: [],
      avisos: [],
    };
    const { calls } = montarBackend({ recuerdos: [recuerdo()], exportacion });
    const createObjectURL = vi.fn((blob: Blob) => `blob:${blob.type}`);
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", {
      configurable: true,
      value: createObjectURL,
    });
    Object.defineProperty(URL, "revokeObjectURL", {
      configurable: true,
      value: revokeObjectURL,
    });
    const descargas: { href: string; download: string }[] = [];
    vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      descargas.push({ href: this.href, download: this.download });
    });

    const { onMemoriaBorrada } = renderPanel();

    await screen.findByText("Le gusta el café");
    await usuario.click(screen.getByRole("button", { name: "Exportar JSON" }));

    await waitFor(() => expect(createObjectURL).toHaveBeenCalledTimes(1));
    expect(descargas).toEqual([
      {
        href: "blob:application/json",
        download: `vox-memoria-${PERFIL_ID.slice(0, 8)}.json`,
      },
    ]);
    expect(revokeObjectURL).toHaveBeenCalledWith("blob:application/json");
    const blob = createObjectURL.mock.calls[0]?.[0];
    if (blob === undefined) {
      throw new Error("No se pasó el Blob al navegador");
    }
    expect(JSON.parse(await blob.text()) as ExportacionMemoria).toEqual(exportacion);

    await usuario.click(screen.getByRole("button", { name: "Borrar toda la memoria" }));
    const dialogo = screen.getByRole("alertdialog", {
      name: "¿Borrar toda la Memoria de este Perfil?",
    });
    expect(dialogo).toHaveTextContent("El Perfil se conservará");
    expect(todasLasLlamadas(calls, "/api/profile/memory", "DELETE")).toHaveLength(0);

    await usuario.click(within(dialogo).getByRole("button", { name: "Sí, borrar todo" }));

    expect(await screen.findByText(/Aún no hay Recuerdos/)).toBeInTheDocument();
    expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument();
    expect(todasLasLlamadas(calls, "/api/profile/memory", "DELETE")).toHaveLength(1);
    expect(onMemoriaBorrada).toHaveBeenCalledTimes(1);
  });

  it("copies the profile identifier and validates before restoring another profile", async () => {
    const usuario = userEvent.setup();
    montarBackend();
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      configurable: true,
      value: { writeText },
    });
    const { onRestaurarPerfil } = renderPanel();

    expect(screen.getByTestId("profile-id")).toHaveTextContent(PERFIL_ID);
    await usuario.click(screen.getByRole("button", { name: "Copiar identificador de Perfil" }));
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(PERFIL_ID));
    expect(screen.getAllByText("Copiado").length).toBeGreaterThan(0);

    const campo = screen.getByLabelText("Restaurar otro Perfil");
    await usuario.type(campo, "no-es-un-uuid");
    await usuario.click(screen.getByRole("button", { name: "Restaurar" }));
    expect(screen.getByRole("alert")).toHaveTextContent(
      "El identificador de Perfil no es un UUID válido.",
    );
    expect(onRestaurarPerfil).not.toHaveBeenCalled();

    const nuevo = " 22222222-2222-4222-8222-222222222222 ";
    await usuario.clear(campo);
    await usuario.type(campo, nuevo);
    await usuario.click(screen.getByRole("button", { name: "Restaurar" }));
    expect(onRestaurarPerfil).toHaveBeenCalledWith("22222222-2222-4222-8222-222222222222");
    expect(campo).toHaveValue("");
  });

  it("shows cited sources persisted in a Turno with buscar_web", async () => {
    const usuario = userEvent.setup();
    const detalle: ConversacionDetalle = {
      ...conversacion,
      turnos: [
        {
          id: "t-web",
          orden: 1,
          texto_usuario: "¿cuánto cuesta el oro hoy?",
          texto_asistente: "El oro sube un uno por ciento.",
          estado: "completado",
          herramientas: [
            {
              nombre: "buscar_web",
              ok: true,
              fuentes: [
                {
                  titulo: "Precio del oro hoy",
                  url: "https://example.com/oro",
                },
              ],
            },
          ],
          creado_en: MOMENTO,
        },
      ],
    };
    montarBackend({
      conversaciones: [conversacion],
      detalles: { [conversacion.id]: detalle },
    });
    renderPanel({ pestana: "conversaciones" });

    expect(await screen.findByText("Charla de gatos")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Ver Turnos" }));

    const turnos = await screen.findByRole("list", { name: "Turnos de «Charla de gatos»" });
    expect(await within(turnos).findByText("Búsqueda web")).toBeInTheDocument();
    const fuentes = within(turnos).getByRole("list", { name: "Fuentes citadas" });
    const enlace = within(fuentes).getByRole("link", { name: "Precio del oro hoy" });
    expect(enlace).toHaveAttribute("href", "https://example.com/oro");
    expect(enlace).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("shows Conversations with their Turns, statuses and tools", async () => {
    const usuario = userEvent.setup();
    const detalle: ConversacionDetalle = {
      ...conversacion,
      turnos: [
        {
          id: "t1",
          orden: 1,
          texto_usuario: "¿qué hora es?",
          texto_asistente: "Son las diez.",
          estado: "completado",
          herramientas: [{ nombre: "hora_fecha", ok: true }],
          creado_en: MOMENTO,
        },
        {
          id: "t2",
          orden: 2,
          texto_usuario: "cuéntame un cuento largo",
          texto_asistente: "Había una vez…",
          estado: "interrumpido",
          herramientas: [],
          creado_en: MOMENTO,
        },
      ],
    };
    const { calls } = montarBackend({
      conversaciones: [conversacion],
      detalles: { [conversacion.id]: detalle },
    });
    renderPanel({ pestana: "conversaciones" });

    expect(await screen.findByText("Charla de gatos")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Ver Turnos" }));

    const turnos = await screen.findByRole("list", { name: "Turnos de «Charla de gatos»" });
    await waitFor(() =>
      expect(todasLasLlamadas(calls, `/api/conversations/${conversacion.id}`)).toHaveLength(1),
    );
    expect(within(turnos).getByText("¿qué hora es?")).toBeInTheDocument();
    expect(within(turnos).getByText("Son las diez.")).toBeInTheDocument();
    expect(within(turnos).getByText("Completado")).toBeInTheDocument();
    expect(within(turnos).getByText("Hora y fecha")).toBeInTheDocument();
    expect(within(turnos).getByText("Hecho")).toBeInTheDocument();
    expect(within(turnos).getByText("Interrumpido")).toBeInTheDocument();
    expect(within(turnos).getByText("Sin Herramientas")).toBeInTheDocument();

    await usuario.click(screen.getByRole("button", { name: "Ocultar Turnos" }));
    expect(
      screen.queryByRole("list", { name: "Turnos de «Charla de gatos»" }),
    ).not.toBeInTheDocument();
  });
});
