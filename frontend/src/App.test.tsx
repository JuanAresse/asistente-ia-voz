import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { App } from "./App";
import i18n, { CLAVE_IDIOMA } from "./i18n";
import es from "./locales/es.json";
import type { ConversacionDetalle, ConversacionResumen } from "./lib/conversaciones";
import { CLAVE_IDIOMA_CONVERSACION } from "./lib/idioma";
import type { Recuerdo } from "./lib/memoria";
import type { Lista, Nota } from "./lib/notasListas";
import { CLAVE_PERFIL } from "./lib/profile";
import type { ProveedorConfig, ProveedorDefaults } from "./lib/proveedor";
import { FakeWebSocket } from "./test/fakeWebSocket";
import {
  configGuardada,
  defaultsCliente,
  jsonResponse,
  perfil,
  validacionOk,
} from "./test/fixtures";
import { usePerfilStore } from "./store/perfil";
import {
  CLAVE_PREFERENCIAS_VOZ,
  SILENCIO_CIERRE_POR_DEFECTO_MS,
  usePreferenciasStore,
} from "./store/preferencias";
import {
  CLAVE_PROVEEDOR_CAPACIDADES,
  CLAVE_PROVEEDOR_CONFIG,
  CLAVE_PROVEEDOR_PERSISTENCIA,
  useProveedorStore,
} from "./store/proveedor";

type Llamada = { url: string; init?: RequestInit };

type BackendOptions = {
  defaults?: Partial<ProveedorDefaults>;
  validate?: () => Response;
  profile?: (perfilId: string) => Response;
  conversations?: ConversacionResumen[];
  detalles?: Record<string, ConversacionDetalle>;
  memories?: Recuerdo[];
  notes?: Nota[];
  lists?: Lista[];
  avisos?: unknown[];
};

function stubBackend(options: BackendOptions = {}) {
  const defaults: ProveedorDefaults = { ...defaultsCliente, ...options.defaults };
  const conversaciones = options.conversations ?? [];
  const detalles = options.detalles ?? {};
  const memories = options.memories ?? [];
  const notes = options.notes ?? [];
  const lists = options.lists ?? [];
  const avisos = options.avisos ?? [];
  const calls: Llamada[] = [];
  let idiomaPerfil = perfil.idioma_preferido;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    calls.push({ url, init });
    const perfilId = new Headers(init?.headers).get("X-Vox-Profile") ?? perfil.id;
    if (url === "/api/provider/defaults") {
      return jsonResponse(defaults);
    }
    if (url === "/api/provider/validate") {
      return options.validate ? options.validate() : jsonResponse(validacionOk);
    }
    if (url === "/api/profile") {
      if (init?.method === "PATCH") {
        const cuerpo = JSON.parse(String(init.body)) as { idioma_preferido: string };
        idiomaPerfil = cuerpo.idioma_preferido;
        return jsonResponse({ ...perfil, id: perfilId, idioma_preferido: idiomaPerfil });
      }
      return options.profile
        ? options.profile(perfilId)
        : jsonResponse({ ...perfil, id: perfilId, idioma_preferido: idiomaPerfil });
    }
    if (url === "/api/profile/export") {
      return jsonResponse({
        perfil: { ...perfil, id: perfilId },
        exportado_en: "2026-12-20T12:00:00Z",
        conversaciones: conversaciones.map((conversacion) => ({
          ...conversacion,
          turnos: detalles[conversacion.id]?.turnos ?? [],
        })),
        recuerdos: memories,
        notas: notes,
        listas: lists,
        avisos,
      });
    }
    if (url === "/api/profile/memory" && init?.method === "DELETE") {
      conversaciones.splice(0, conversaciones.length);
      memories.splice(0, memories.length);
      notes.splice(0, notes.length);
      lists.splice(0, lists.length);
      return new Response(null, { status: 204 });
    }
    if (url === "/api/memories") {
      return jsonResponse(memories);
    }
    if (url === "/api/notes") {
      return jsonResponse(notes);
    }
    if (url === "/api/lists") {
      return jsonResponse(lists);
    }
    if (url === "/api/avisos") {
      return jsonResponse(avisos);
    }
    if (url.startsWith("/api/memories/")) {
      const id = url.slice("/api/memories/".length);
      const indice = memories.findIndex((recuerdo) => recuerdo.id === id);
      if (indice < 0) {
        return jsonResponse(
          { error: { code: "recuerdo_no_encontrado", message: "No existe" } },
          404,
        );
      }
      if (init?.method === "DELETE") {
        memories.splice(indice, 1);
        return new Response(null, { status: 204 });
      }
      const actual = memories[indice];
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
        memories[indice] = actualizado;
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
        const indice = conversaciones.findIndex((conversacion) => conversacion.id === id);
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
  return { fetchMock, calls, defaults, memories, notes, lists };
}

function llamadasA(calls: Llamada[], url: string): Llamada[] {
  return calls.filter((call) => call.url === url);
}

function cuerpoDeValidacion(calls: Llamada[]): ProveedorConfig {
  const [validateCall] = llamadasA(calls, "/api/provider/validate");
  return JSON.parse(String(validateCall?.init?.body)) as ProveedorConfig;
}

function guardarEnPestana(config: ProveedorConfig = configGuardada): void {
  window.sessionStorage.setItem(CLAVE_PROVEEDOR_CONFIG, JSON.stringify(config));
  window.sessionStorage.setItem(CLAVE_PROVEEDOR_PERSISTENCIA, "pestana");
}

beforeEach(async () => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  useProveedorStore.setState({
    hidratado: false,
    config: null,
    capacidades: null,
    persistencia: "pestana",
  });
  usePerfilStore.setState({ perfilId: null });
  usePreferenciasStore.setState({
    modo: "pulsar_para_hablar",
    silencioCierreMs: SILENCIO_CIERRE_POR_DEFECTO_MS,
  });
  FakeWebSocket.instancias = [];
  FakeWebSocket.fallarSiguienteConexion = false;
  vi.stubGlobal("WebSocket", FakeWebSocket);
  await i18n.changeLanguage("es");
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("cockpit", () => {
  it("shows the cockpit in the idle state with the Vox brand when the server has a key", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Vox" })).toBeInTheDocument();
    expect(screen.getByText("En espera")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Orbe de Vox" })).toBeInTheDocument();
    expect(screen.getByTestId("provider-summary")).toHaveTextContent("Clave del servidor");
    expect(document.documentElement.lang).toBe("es");
  });

  it("registers the anonymous Perfil with the backend using the profile header", async () => {
    const { calls } = stubBackend({ defaults: { clave_origen: "servidor" } });
    render(<App />);

    await waitFor(() =>
      expect(screen.getByTestId("connection-status")).toHaveTextContent("Conectado"),
    );
    const [firstCall] = llamadasA(calls, "/api/profile");
    const headers = new Headers(firstCall?.init?.headers);
    expect(headers.get("X-Vox-Profile")).toMatch(/^[0-9a-f-]{36}$/);
  });

  it("shows a connection error when the backend cannot load the Perfil", async () => {
    stubBackend({
      defaults: { clave_origen: "servidor" },
      profile: () => jsonResponse({ error: { code: "error_interno", message: "x" } }, 500),
    });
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
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await user.click(screen.getByRole("button", { name: "Cambiar a inglés" }));

    expect(screen.getByText("Idle")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
    expect(window.localStorage.getItem(CLAVE_IDIOMA)).toBe("en");
  });

  it("changes the conversation language independently, persists it and updates the Perfil", async () => {
    const { calls } = stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Conversación en inglés" }));

    expect(screen.getByRole("button", { name: "Conversación en inglés" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByText("En espera")).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("es");
    expect(window.localStorage.getItem(CLAVE_IDIOMA_CONVERSACION)).toBe("en");
    const patch = calls.find(
      (call) => call.url === "/api/profile" && call.init?.method === "PATCH",
    );
    expect(patch).toBeDefined();
    expect(new Headers(patch?.init?.headers).get("X-Vox-Profile")).toMatch(/^[0-9a-f-]{36}$/);
    expect(JSON.parse(String(patch?.init?.body))).toEqual({ idioma_preferido: "en" });
    await waitFor(() => {
      const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
      const init = JSON.parse(String(ultimoSocket?.enviados[0] ?? "{}")) as Record<
        string,
        unknown
      >;
      expect(init.idioma).toBe("en");
    });

    await user.click(screen.getByRole("button", { name: "Cambiar a inglés" }));
    expect(await screen.findByText("Idle")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Conversation in English" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("adopts the conversation language persisted in the Perfil when the browser has none", async () => {
    stubBackend({
      defaults: { clave_origen: "servidor" },
      profile: (perfilId) =>
        jsonResponse({ ...perfil, id: perfilId, idioma_preferido: "en" }),
    });
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await waitFor(() => {
      const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
      const init = JSON.parse(String(ultimoSocket?.enviados[0] ?? "{}")) as Record<
        string,
        unknown
      >;
      expect(init.idioma).toBe("en");
    });
    expect(screen.getByRole("button", { name: "Conversación en inglés" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(window.localStorage.getItem(CLAVE_IDIOMA_CONVERSACION)).toBe("en");
  });

  it("restores the conversation language from the browser even if the Perfil differs", async () => {
    window.localStorage.setItem(CLAVE_IDIOMA_CONVERSACION, "en");
    stubBackend({ defaults: { clave_origen: "servidor" } });
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await waitFor(() => {
      const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
      const init = JSON.parse(String(ultimoSocket?.enviados[0] ?? "{}")) as Record<
        string,
        unknown
      >;
      expect(init.idioma).toBe("en");
    });
    expect(screen.getByRole("button", { name: "Conversación en inglés" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("exposes live regions for transcript and state, and closes dialogs with Escape", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    const transcripcion = screen.getByRole("region", {
      name: "Transcripción de la Conversación",
    });
    expect(transcripcion).toHaveAttribute("aria-live", "polite");
    const estado = screen.getByText("En espera");
    expect(estado.closest("[role='status'][aria-live='polite']")).not.toBeNull();

    await user.click(screen.getByRole("button", { name: "Ajustes" }));
    expect(
      await screen.findByRole("dialog", { name: "Proveedor y Clave" }),
    ).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Proveedor y Clave" })).not.toBeInTheDocument(),
    );
  });

  it("uses space as push-to-talk outside text fields and dialogs", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Panel de memoria" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });
    const campo = within(panel).getByLabelText("Restaurar otro Perfil");
    fireEvent.keyDown(campo, { code: "Space" });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();

    await user.keyboard("{Escape}");
    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Panel de memoria" })).not.toBeInTheDocument(),
    );

    fireEvent.keyDown(window, { code: "Space" });
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se encontró ningún micrófono disponible.",
    );
    fireEvent.keyUp(window, { code: "Space" });
  });

  it("connects the voice session and shows a translated error when there is no microphone", async () => {
    const { calls } = stubBackend({ defaults: { clave_origen: "servidor" } });
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    const botonHablar = screen.getByRole("button", { name: "Hablar" });
    await waitFor(() => expect(botonHablar).toBeEnabled());

    const socket = FakeWebSocket.instancias[0];
    const init = JSON.parse(String(socket?.enviados[0])) as Record<string, unknown>;
    expect(init.type).toBe("session.init");
    expect(init.idioma).toBe("es");
    expect(init.proveedor).toBeNull();

    fireEvent.pointerDown(botonHablar);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se encontró ningún micrófono disponible.",
    );
    expect(screen.getByText("En espera")).toBeInTheDocument();
    expect(calls.some((call) => call.url === "/api/profile")).toBe(true);
  });

  it("switches to hands-free mode, persists it and shows the closing silence control", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Manos libres" }));

    expect(screen.getByRole("button", { name: "Manos libres" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.queryByRole("button", { name: "Hablar" })).not.toBeInTheDocument();
    expect(screen.getByLabelText("Silencio de cierre")).toHaveValue("900");
    expect(window.localStorage.getItem(CLAVE_PREFERENCIAS_VOZ)).toContain("manos_libres");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "No se encontró ningún micrófono disponible.",
    );
  });

  it("mutes and unmutes the microphone", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Silenciar micrófono" }));

    expect(screen.getByRole("button", { name: "Activar micrófono" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    expect(screen.getByRole("button", { name: "Hablar" })).toBeDisabled();
    expect(screen.getByText("Micrófono silenciado.")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Activar micrófono" }));
    expect(screen.getByRole("button", { name: "Silenciar micrófono" })).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
  });

  it("shows tool activity and a browser action card when the browser blocks the new tab", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const openSpy = vi.spyOn(window, "open").mockReturnValue(null);
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
    const socket = FakeWebSocket.instancias[0];

    act(() => {
      socket?.emitir({
        type: "tool.activity",
        turno_id: "turno-1",
        call_id: "call_1",
        tool: "abrir_web",
        phase: "start",
      });
    });
    expect(await screen.findByText("Abrir web")).toBeInTheDocument();
    expect(screen.getByText("En curso")).toBeInTheDocument();

    act(() => {
      socket?.emitir({
        type: "tool.activity",
        turno_id: "turno-1",
        call_id: "call_1",
        tool: "abrir_web",
        phase: "end",
        ok: true,
      });
      socket?.emitir({
        type: "browser.action",
        turno_id: "turno-1",
        call_id: "call_1",
        url: "https://www.youtube.com",
      });
    });

    expect(await screen.findByText("Hecho")).toBeInTheDocument();
    const tarjeta = screen.getByRole("region", { name: "Acción de navegador" });
    expect(
      within(tarjeta).getByText(/bloqueó la apertura automática/),
    ).toBeInTheDocument();
    const enlace = within(tarjeta).getByRole("link", { name: "https://www.youtube.com" });
    expect(enlace).toHaveAttribute("href", "https://www.youtube.com");
    expect(enlace).toHaveAttribute("target", "_blank");
    expect(openSpy).toHaveBeenCalledWith(
      "https://www.youtube.com",
      "_blank",
      "noopener,noreferrer",
    );
    openSpy.mockRestore();
  });

  it("shows cited sources and the localized web search tool activity", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
    const socket = FakeWebSocket.instancias[0];

    act(() => {
      socket?.emitir({
        type: "tool.activity",
        turno_id: "turno-web",
        call_id: "call_web",
        tool: "buscar_web",
        phase: "start",
      });
      socket?.emitir({
        type: "web.sources",
        turno_id: "turno-web",
        call_id: "call_web",
        fuentes: [
          { titulo: "Noticia de ejemplo", url: "https://example.com/noticia" },
          { titulo: "Otra fuente", url: "https://example.org/fuente" },
        ],
      });
      socket?.emitir({
        type: "tool.activity",
        turno_id: "turno-web",
        call_id: "call_web",
        tool: "buscar_web",
        phase: "end",
        ok: true,
      });
    });

    expect(await screen.findByText("Búsqueda web")).toBeInTheDocument();
    const region = screen.getByRole("region", { name: "Fuentes citadas" });
    const lista = within(region).getByRole("list", {
      name: "Fuentes citadas en la respuesta",
    });
    const enlace = within(lista).getByRole("link", { name: "Noticia de ejemplo" });
    expect(enlace).toHaveAttribute("href", "https://example.com/noticia");
    expect(enlace).toHaveAttribute("target", "_blank");
    expect(enlace).toHaveAttribute("rel", "noopener noreferrer");
    expect(within(lista).getByRole("link", { name: "Otra fuente" })).toHaveAttribute(
      "href",
      "https://example.org/fuente",
    );

    await user.click(screen.getByRole("button", { name: "Cambiar a inglés" }));
    expect(await screen.findByText("Web search")).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Cited sources" })).toBeInTheDocument();
  });

  it("shows the memory tool activity with its localized name", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
    const socket = FakeWebSocket.instancias[0];

    act(() => {
      socket?.emitir({
        type: "tool.activity",
        turno_id: "turno-1",
        call_id: "call_recuerdo",
        tool: "recuerdo",
        phase: "start",
      });
    });
    expect(await screen.findByText("Recuerdo")).toBeInTheDocument();
    expect(screen.getByText("En curso")).toBeInTheDocument();

    act(() => {
      socket?.emitir({
        type: "tool.activity",
        turno_id: "turno-1",
        call_id: "call_recuerdo",
        tool: "recuerdo",
        phase: "end",
        ok: true,
      });
    });
    expect(await screen.findByText("Hecho")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Cambiar a inglés" }));
    expect(await screen.findByText("Memory")).toBeInTheDocument();
  });

  it("shows a toast for an aviso.due event, deduplicates it and lets the user dismiss it", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
    const socket = FakeWebSocket.instancias[0];
    const aviso = {
      type: "aviso.due",
      aviso_id: "aviso-toast-1",
      tipo: "recordatorio",
      texto: "Llamar al dentista",
      due_at: "2026-12-20T12:00:00Z",
      estado: "entregado",
      entregado_en: "2026-12-20T12:00:00Z",
    };

    act(() => {
      socket?.emitir(aviso);
      socket?.emitir(aviso);
    });

    const toast = await screen.findByTestId("aviso-toast-aviso-toast-1");
    expect(screen.getAllByTestId("aviso-toast-aviso-toast-1")).toHaveLength(1);
    expect(toast).toHaveTextContent("Recordatorio");
    expect(toast).toHaveTextContent("Llamar al dentista");
    expect(screen.getByRole("region", { name: "Avisos vencidos" })).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Descartar aviso «Llamar al dentista»" }),
    );
    expect(screen.queryByTestId("aviso-toast-aviso-toast-1")).not.toBeInTheDocument();
  });

  it("shows translated provider errors and opens settings from an invalid key error", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
    const socket = FakeWebSocket.instancias[0];

    for (const [codigo, retryAfter] of [
      ["sin_saldo", null],
      ["limite_velocidad", 12],
      ["tiempo_agotado", null],
      ["proveedor_no_disponible", null],
      ["peticion_invalida", null],
    ] as const) {
      act(() => {
        socket?.emitir({
          type: "turn.failed",
          turno_id: `turno-${codigo}`,
          code: codigo,
          ...(retryAfter !== null ? { retry_after: retryAfter } : {}),
        });
      });
      const esperado =
        codigo === "limite_velocidad"
          ? es.provider.errors.limite_velocidad.replace("{{segundos}}", String(retryAfter))
          : es.provider.errors[codigo as keyof typeof es.provider.errors];
      expect(await screen.findByRole("alert")).toHaveTextContent(esperado);
    }

    act(() => {
      socket?.emitir({
        type: "turn.failed",
        turno_id: "turno-clave",
        code: "clave_invalida",
      });
    });
    const alerta = await screen.findByRole("alert");
    expect(alerta).toHaveTextContent(es.provider.errors.clave_invalida);
    await user.click(within(alerta).getByRole("button", { name: "Abrir Ajustes" }));
    expect(await screen.findByRole("dialog", { name: "Proveedor y Clave" })).toBeInTheDocument();
  });

  it("shows a visible reconnecting state and recovers the WebSocket automatically", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());
    const primerSocket = FakeWebSocket.instancias[0];

    act(() => {
      primerSocket?.simularCorte();
    });

    expect(await screen.findByTestId("connection-status")).toHaveTextContent("Reconectando…");
    await waitFor(
      () => {
        expect(FakeWebSocket.instancias.length).toBeGreaterThanOrEqual(2);
        expect(screen.getByTestId("connection-status")).toHaveTextContent("Conectado");
      },
      { timeout: 4000 },
    );
  });

  it("shows the server key notice and capabilities in settings without asking for a key", async () => {
    stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await user.click(screen.getByRole("button", { name: "Ajustes" }));

    const dialog = screen.getByRole("dialog", { name: "Proveedor y Clave" });
    expect(
      within(dialog).getByText(/Este servidor usa su propia Clave configurada en el entorno/),
    ).toBeInTheDocument();
    expect(within(dialog).queryByLabelText("Clave")).not.toBeInTheDocument();
    expect(
      within(dialog).getByRole("heading", { name: "Capacidades de tu Proveedor" }),
    ).toBeInTheDocument();
    expect(within(dialog).getByText("Búsqueda web nativa")).toBeInTheDocument();
  });
});

describe("onboarding BYOK", () => {
  it("asks for the key when no key is saved", async () => {
    stubBackend();
    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "Conecta tu Proveedor" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Clave")).toBeInTheDocument();
    expect(screen.getByLabelText("Chat")).toHaveValue("gpt-4o-mini");
    expect(screen.queryByText("En espera")).not.toBeInTheDocument();
  });

  it("speaks English in the onboarding when the interface language is English", async () => {
    stubBackend();
    await i18n.changeLanguage("en");
    render(<App />);

    expect(
      await screen.findByRole("heading", { name: "Connect your provider" }),
    ).toBeInTheDocument();
    expect(screen.getByLabelText("Key")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Validate and continue" })).toBeInTheDocument();
    expect(document.documentElement.lang).toBe("en");
  });

  it("validates the key, enters the cockpit and stores it only in the tab", async () => {
    const { calls } = stubBackend();
    const user = userEvent.setup();
    render(<App />);

    await user.type(await screen.findByLabelText("Clave"), "sk-nueva-123");
    await user.click(screen.getByRole("button", { name: "Validar y continuar" }));

    expect(await screen.findByRole("heading", { name: "Vox" })).toBeInTheDocument();
    expect(screen.getByText("En espera")).toBeInTheDocument();
    expect(screen.getByTestId("provider-summary")).toHaveTextContent("Tu Clave");

    const body = cuerpoDeValidacion(calls);
    expect(body.clave).toBe("sk-nueva-123");
    expect(body.preset).toBe("openai");
    expect(body.base_url).toBeNull();

    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toContain("sk-nueva-123");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBe("pestana");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CAPACIDADES)).not.toBeNull();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
  });

  it("shows the validated capabilities in settings after onboarding", async () => {
    stubBackend();
    const user = userEvent.setup();
    render(<App />);

    await user.type(await screen.findByLabelText("Clave"), "sk-nueva-123");
    await user.click(screen.getByRole("button", { name: "Validar y continuar" }));
    await screen.findByRole("heading", { name: "Vox" });
    await user.click(screen.getByRole("button", { name: "Ajustes" }));

    const dialog = screen.getByRole("dialog", { name: "Proveedor y Clave" });
    expect(
      within(dialog).getByRole("heading", { name: "Capacidades de tu Proveedor" }),
    ).toBeInTheDocument();
    expect(within(dialog).getAllByText("Disponible")).toHaveLength(5);
  });

  it("shows the indicated wait when the provider rate limits validation", async () => {
    stubBackend({
      validate: () =>
        jsonResponse(
          {
            error: {
              code: "limite_velocidad",
              message: "Espera 9 segundos",
              retry_after: 9,
            },
          },
          400,
        ),
    });
    const user = userEvent.setup();
    render(<App />);

    await user.type(await screen.findByLabelText("Clave"), "sk-limitada");
    await user.click(screen.getByRole("button", { name: "Validar y continuar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Se ha alcanzado el límite de velocidad. Espera 9 segundos e inténtalo de nuevo.",
    );
    expect(screen.getByRole("heading", { name: "Conecta tu Proveedor" })).toBeInTheDocument();
  });

  it("shows a translated error and stays on onboarding when the key is invalid", async () => {
    stubBackend({
      validate: () =>
        jsonResponse({ error: { code: "clave_invalida", message: "La Clave no es válida" } }, 400),
    });
    const user = userEvent.setup();
    render(<App />);

    await user.type(await screen.findByLabelText("Clave"), "sk-mala");
    await user.click(screen.getByRole("button", { name: "Validar y continuar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "La Clave no es válida o ha sido revocada.",
    );
    expect(screen.getByRole("heading", { name: "Conecta tu Proveedor" })).toBeInTheDocument();
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
  });

  it("lets the user configure a custom compatible provider with declared capabilities", async () => {
    const { calls } = stubBackend({
      validate: () => jsonResponse({ error: { code: "sin_saldo", message: "Sin saldo" } }, 400),
    });
    const user = userEvent.setup();
    render(<App />);

    await user.click(await screen.findByRole("button", { name: "Compatible con OpenAI" }));
    await user.type(screen.getByLabelText("URL base"), "https://mi-proveedor.example/v1/");
    await user.click(screen.getByLabelText("Voz a texto (STT)"));
    await user.click(screen.getByLabelText("Texto a voz (TTS)"));
    await user.type(screen.getByLabelText("Clave"), "sk-custom");
    await user.click(screen.getByRole("button", { name: "Validar y continuar" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "El Proveedor no tiene saldo disponible.",
    );
    const body = cuerpoDeValidacion(calls);
    expect(body.preset).toBe("custom");
    expect(body.base_url).toBe("https://mi-proveedor.example/v1/");
    expect(body.clave).toBe("sk-custom");
    expect(body.usar_busqueda_web_nativa).toBe(false);
    expect(body.capacidades_declaradas).toEqual({ stt: true, tts: true, embeddings: false });
  });

  it("remembers the key in the browser when the user chooses 'Este navegador'", async () => {
    stubBackend();
    const user = userEvent.setup();
    render(<App />);

    await user.type(await screen.findByLabelText("Clave"), "sk-en-navegador");
    await user.click(screen.getByLabelText("Este navegador"));
    await user.click(screen.getByRole("button", { name: "Validar y continuar" }));

    expect(await screen.findByRole("heading", { name: "Vox" })).toBeInTheDocument();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toContain("sk-en-navegador");
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_PERSISTENCIA)).toBe("navegador");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
  });

  it("enters directly into the cockpit when a key is already saved in this tab", async () => {
    guardarEnPestana();
    const { calls } = stubBackend();
    render(<App />);

    expect(await screen.findByRole("heading", { name: "Vox" })).toBeInTheDocument();
    expect(llamadasA(calls, "/api/provider/validate")).toHaveLength(0);
    expect(
      screen.queryByRole("heading", { name: "Conecta tu Proveedor" }),
    ).not.toBeInTheDocument();
  });
});

describe("conversations", () => {
  const momento = "2026-12-20T10:00:00Z";
  const conversacionGatos: ConversacionResumen = {
    id: "11111111-1111-4111-8111-111111111111",
    titulo: "Charla de gatos",
    idioma: "es",
    creada_en: momento,
    actualizada_en: momento,
  };
  const conversacionPaella: ConversacionResumen = {
    id: "22222222-2222-4222-8222-222222222222",
    titulo: "Receta de paella",
    idioma: "es",
    creada_en: momento,
    actualizada_en: "2026-12-20T11:00:00Z",
  };
  const detalleGatos: ConversacionDetalle = {
    ...conversacionGatos,
    turnos: [
      {
        id: "t1",
        orden: 1,
        texto_usuario: "háblame de gatos",
        texto_asistente: "Los gatos son felinos.",
        estado: "completado",
        herramientas: [],
        creado_en: momento,
      },
    ],
  };

  it("opens the conversations panel, resumes an old conversation and shows its last Turno", async () => {
    const { calls } = stubBackend({
      defaults: { clave_origen: "servidor" },
      conversations: [conversacionPaella, conversacionGatos],
      detalles: { [conversacionGatos.id]: detalleGatos },
    });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Conversaciones" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });
    expect(await within(panel).findByText("Charla de gatos")).toBeInTheDocument();
    expect(within(panel).getByText("Receta de paella")).toBeInTheDocument();

    await user.click(within(panel).getByRole("button", { name: /^Charla de gatos/ }));

    await waitFor(() =>
      expect(screen.queryByRole("dialog", { name: "Panel de memoria" })).not.toBeInTheDocument(),
    );
    expect(await screen.findByText("háblame de gatos")).toBeInTheDocument();
    expect(screen.getByText("Los gatos son felinos.")).toBeInTheDocument();
    const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
    const init = JSON.parse(String(ultimoSocket?.enviados[0])) as Record<string, unknown>;
    expect(init.conversacion_id).toBe(conversacionGatos.id);
    expect(
      calls.some((call) => call.url === `/api/conversations/${conversacionGatos.id}`),
    ).toBe(true);
  });

  it("starts a new conversation from the panel and clears the transcript", async () => {
    stubBackend({
      defaults: { clave_origen: "servidor" },
      conversations: [conversacionGatos],
      detalles: { [conversacionGatos.id]: detalleGatos },
    });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Conversaciones" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });
    await user.click(await within(panel).findByRole("button", { name: /^Charla de gatos/ }));
    expect(await screen.findByText("háblame de gatos")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Conversaciones" }));
    const panel2 = await screen.findByRole("dialog", { name: "Panel de memoria" });
    await user.click(within(panel2).getByRole("button", { name: "Nueva conversación" }));

    expect(await screen.findByText("Vox está listo para escucharte.")).toBeInTheDocument();
    expect(screen.queryByText("háblame de gatos")).not.toBeInTheDocument();
    const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
    const init = JSON.parse(String(ultimoSocket?.enviados[0])) as Record<string, unknown>;
    expect(init.conversacion_id).toBeNull();
  });

  it("deletes a conversation only after confirmation", async () => {
    const { calls } = stubBackend({
      defaults: { clave_origen: "servidor" },
      conversations: [conversacionPaella, conversacionGatos],
      detalles: { [conversacionGatos.id]: detalleGatos },
    });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Conversaciones" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });
    await within(panel).findByText("Receta de paella");
    await user.click(
      within(panel).getByRole("button", { name: "Borrar conversación «Receta de paella»" }),
    );

    expect(within(panel).getByText("¿Borrar esta conversación?")).toBeInTheDocument();
    expect(calls.some((call) => call.init?.method === "DELETE")).toBe(false);

    await user.click(within(panel).getByRole("button", { name: "Sí, borrar" }));

    await waitFor(() =>
      expect(within(panel).queryByText("Receta de paella")).not.toBeInTheDocument(),
    );
    expect(within(panel).getByText("Charla de gatos")).toBeInTheDocument();
    const borrado = calls.find((call) => call.init?.method === "DELETE");
    expect(borrado?.url).toBe(`/api/conversations/${conversacionPaella.id}`);
    expect(new Headers(borrado?.init?.headers).get("X-Vox-Profile")).toMatch(/^[0-9a-f-]{36}$/);
  });
});

describe("memory panel", () => {
  const momento = "2026-12-20T10:00:00Z";

  function recuerdoDePrueba(overrides: Partial<Recuerdo> = {}): Recuerdo {
    return {
      id: "44444444-4444-4444-8444-444444444444",
      perfil_id: perfil.id,
      contenido: "El Usuario se llama Ana",
      critico: true,
      origen_turno_id: null,
      creado_en: momento,
      actualizado_en: momento,
      ...overrides,
    };
  }

  it("reflects memories stored after voice activity when the panel refreshes", async () => {
    const { memories } = stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Panel de memoria" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });
    expect(await within(panel).findByText(/Aún no hay Recuerdos/)).toBeInTheDocument();

    memories.push(recuerdoDePrueba());
    const socket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
    act(() => {
      socket?.emitir({
        type: "assistant.done",
        turno_id: "turno-voz",
        text: "Lo recordaré.",
        status: "completado",
      });
    });

    expect(await within(panel).findByText("El Usuario se llama Ana")).toBeInTheDocument();
  });

  it("reflects Notes and Lists stored after voice activity when the panel is refreshed", async () => {
    const { notes, lists } = stubBackend({ defaults: { clave_origen: "servidor" } });
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await user.click(screen.getByRole("button", { name: "Panel de memoria" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });

    await user.click(within(panel).getByRole("tab", { name: "Notas" }));
    expect(await within(panel).findByText(/Aún no hay Notas/)).toBeInTheDocument();
    notes.push({
      id: "nota-voz",
      perfil_id: perfil.id,
      contenido: "La wifi es casa-123",
      creado_en: momento,
      actualizado_en: momento,
    });
    const socket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
    act(() => {
      socket?.emitir({
        type: "assistant.done",
        turno_id: "turno-nota",
        text: "Anotado.",
        status: "completado",
      });
    });
    expect(await within(panel).findByText("La wifi es casa-123")).toBeInTheDocument();

    await user.click(within(panel).getByRole("tab", { name: "Listas" }));
    expect(await within(panel).findByText(/Aún no hay Listas/)).toBeInTheDocument();
    lists.push({
      id: "lista-voz",
      perfil_id: perfil.id,
      nombre: "Lista de la compra",
      creada_en: momento,
      elementos: [
        {
          id: "elemento-voz",
          lista_id: "lista-voz",
          texto: "leche",
          hecho: false,
          posicion: 1,
        },
      ],
    });
    act(() => {
      socket?.emitir({
        type: "assistant.done",
        turno_id: "turno-lista",
        text: "Añadido.",
        status: "completado",
      });
    });
    expect(await within(panel).findByText("Lista de la compra")).toBeInTheDocument();
    expect(await within(panel).findByText("leche")).toBeInTheDocument();
  });

  it("copies the profile id and restores another profile loading its data", async () => {
    const perfilB = "22222222-2222-4222-8222-222222222222";
    const recuerdoB = recuerdoDePrueba({
      id: "55555555-5555-4555-8555-555555555555",
      perfil_id: perfilB,
      contenido: "Recuerdo del Perfil B",
    });
    const calls: Llamada[] = [];
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      calls.push({ url, init });
      const perfilId = new Headers(init?.headers).get("X-Vox-Profile") ?? "";
      if (url === "/api/provider/defaults") {
        return jsonResponse({ ...defaultsCliente, clave_origen: "servidor" });
      }
      if (url === "/api/profile") {
        return jsonResponse({ ...perfil, id: perfilId });
      }
      if (url === "/api/conversations") {
        return jsonResponse([]);
      }
      if (url === "/api/memories") {
        return jsonResponse(perfilId === perfilB ? [recuerdoB] : []);
      }
      throw new Error(`URL inesperada en la prueba: ${url}`);
    });
    vi.stubGlobal("fetch", fetchMock);
    const usuario = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });
    await waitFor(() => expect(screen.getByRole("button", { name: "Hablar" })).toBeEnabled());

    await usuario.click(screen.getByRole("button", { name: "Panel de memoria" }));
    const panel = await screen.findByRole("dialog", { name: "Panel de memoria" });
    expect(await within(panel).findByText(/Aún no hay Recuerdos/)).toBeInTheDocument();

    await usuario.type(within(panel).getByLabelText("Restaurar otro Perfil"), perfilB);
    await usuario.click(within(panel).getByRole("button", { name: "Restaurar" }));

    await waitFor(() => expect(screen.getByTestId("profile-id")).toHaveTextContent(perfilB));
    const panelRestaurado = screen.getByRole("dialog", { name: "Panel de memoria" });
    expect(await within(panelRestaurado).findByText("Recuerdo del Perfil B")).toBeInTheDocument();
    expect(window.localStorage.getItem(CLAVE_PERFIL)).toBe(perfilB);

    const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
    const init = JSON.parse(String(ultimoSocket?.enviados[0])) as Record<string, unknown>;
    expect(init.perfil_id).toBe(perfilB);
    expect(init.conversacion_id).toBeNull();
    expect(
      calls.some(
        (call) =>
          call.url === "/api/memories" &&
          new Headers(call.init?.headers).get("X-Vox-Profile") === perfilB,
      ),
    ).toBe(true);
  });
});

describe("settings", () => {
  it("lets the user update the key and persists the change", async () => {
    guardarEnPestana();
    const { calls } = stubBackend();
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await user.click(screen.getByRole("button", { name: "Ajustes" }));
    const dialog = screen.getByRole("dialog", { name: "Proveedor y Clave" });
    const keyInput = within(dialog).getByLabelText("Clave");
    expect(keyInput).toHaveValue("sk-guardada-123");
    await user.clear(keyInput);
    await user.type(keyInput, "sk-actualizada-456");
    await user.click(within(dialog).getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(cuerpoDeValidacion(calls).clave).toBe("sk-actualizada-456");
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toContain("sk-actualizada-456");
  });

  it("lets the user disable native web search and persists it in the provider configuration", async () => {
    guardarEnPestana();
    const { calls } = stubBackend();
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await user.click(screen.getByRole("button", { name: "Ajustes" }));
    const dialog = screen.getByRole("dialog", { name: "Proveedor y Clave" });
    const casilla = within(dialog).getByLabelText("Usar la búsqueda web nativa del Proveedor");
    expect(casilla).toBeChecked();
    await user.click(casilla);
    expect(casilla).not.toBeChecked();
    await user.click(within(dialog).getByRole("button", { name: "Guardar cambios" }));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(cuerpoDeValidacion(calls).usar_busqueda_web_nativa).toBe(false);
    const guardada = JSON.parse(
      window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG) ?? "{}",
    ) as ProveedorConfig;
    expect(guardada.usar_busqueda_web_nativa).toBe(false);
    await waitFor(() => {
      const ultimoSocket = FakeWebSocket.instancias[FakeWebSocket.instancias.length - 1];
      const init = JSON.parse(String(ultimoSocket?.enviados[0] ?? "{}")) as Record<
        string,
        unknown
      >;
      const proveedor = init.proveedor as Record<string, unknown> | null;
      expect(proveedor?.usar_busqueda_web_nativa).toBe(false);
    });

    await user.click(screen.getByRole("button", { name: "Ajustes" }));
    const dialogReabierto = await screen.findByRole("dialog", { name: "Proveedor y Clave" });
    expect(
      within(dialogReabierto).getByLabelText("Usar la búsqueda web nativa del Proveedor"),
    ).not.toBeChecked();
  });

  it("removes the key from the device and returns to onboarding", async () => {
    guardarEnPestana();
    stubBackend();
    const user = userEvent.setup();
    render(<App />);
    await screen.findByRole("heading", { name: "Vox" });

    await user.click(screen.getByRole("button", { name: "Ajustes" }));
    await user.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: "Eliminar mi Clave de este dispositivo",
      }),
    );

    expect(
      await screen.findByRole("heading", { name: "Conecta tu Proveedor" }),
    ).toBeInTheDocument();
    expect(window.sessionStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
    expect(window.localStorage.getItem(CLAVE_PROVEEDOR_CONFIG)).toBeNull();
  });
});
