import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState, type ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import i18n from "../i18n";
import type { ElementoLista, Lista, Nota } from "../lib/notasListas";
import { jsonResponse } from "../test/fixtures";
import { PanelMemoria, type PestanaMemoria } from "./PanelMemoria";

type Llamada = { url: string; init?: RequestInit };

const PERFIL_ID = "7c1c0e1e-2a55-4d0e-9e6a-0d1f2b3c4d5e";
const MOMENTO = "2026-12-20T10:00:00Z";

function nota(id: string, contenido: string): Nota {
  return {
    id,
    perfil_id: PERFIL_ID,
    contenido,
    creado_en: MOMENTO,
    actualizado_en: MOMENTO,
  };
}

function elemento(
  id: string,
  listaId: string,
  texto: string,
  posicion: number,
  hecho = false,
): ElementoLista {
  return { id, lista_id: listaId, texto, hecho, posicion };
}

function lista(id: string, nombre: string, elementos: ElementoLista[] = []): Lista {
  return { id, perfil_id: PERFIL_ID, nombre, creada_en: MOMENTO, elementos };
}

type OpcionesBackend = {
  notas?: Nota[];
  listas?: Lista[];
};

function montarBackend(opciones: OpcionesBackend = {}) {
  const notas = [...(opciones.notas ?? [])];
  const listas = [...(opciones.listas ?? [])];
  const calls: Llamada[] = [];
  let secuenciaNota = 0;
  let secuenciaLista = 0;
  let secuenciaElemento = 0;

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
    if (url === "/api/notes") {
      if (metodo === "GET") {
        return jsonResponse(notas);
      }
      if (metodo === "POST") {
        const cuerpo = JSON.parse(String(init?.body)) as { contenido: string };
        secuenciaNota += 1;
        const nueva = nota(`nota-nueva-${secuenciaNota}`, cuerpo.contenido);
        notas.unshift(nueva);
        return jsonResponse(nueva, 201);
      }
    }
    if (url.startsWith("/api/notes/")) {
      const id = url.slice("/api/notes/".length);
      const indice = notas.findIndex((item) => item.id === id);
      const actual = indice >= 0 ? notas[indice] : undefined;
      if (actual === undefined) {
        return jsonResponse(
          { error: { code: "nota_no_encontrada", message: "No existe" } },
          404,
        );
      }
      if (metodo === "DELETE") {
        notas.splice(indice, 1);
        return new Response(null, { status: 204 });
      }
      if (metodo === "PATCH") {
        const cuerpo = JSON.parse(String(init?.body)) as { contenido: string };
        const actualizada: Nota = {
          ...actual,
          contenido: cuerpo.contenido,
          actualizado_en: "2026-12-20T12:30:00Z",
        };
        notas[indice] = actualizada;
        return jsonResponse(actualizada);
      }
    }
    if (url === "/api/lists") {
      if (metodo === "GET") {
        return jsonResponse(listas);
      }
      if (metodo === "POST") {
        const cuerpo = JSON.parse(String(init?.body)) as { nombre: string };
        const duplicada = listas.some(
          (item) => item.nombre.toLowerCase() === cuerpo.nombre.toLowerCase(),
        );
        if (duplicada) {
          return jsonResponse(
            { error: { code: "lista_duplicada", message: "Duplicada" } },
            409,
          );
        }
        secuenciaLista += 1;
        const nueva = lista(`lista-nueva-${secuenciaLista}`, cuerpo.nombre);
        listas.unshift(nueva);
        return jsonResponse(nueva, 201);
      }
    }
    if (url.startsWith("/api/lists/")) {
      const resto = url.slice("/api/lists/".length);
      const [listaId, recurso, itemId] = resto.split("/");
      const indiceLista = listas.findIndex((item) => item.id === listaId);
      const actualLista = indiceLista >= 0 ? listas[indiceLista] : undefined;
      if (actualLista === undefined) {
        return jsonResponse(
          { error: { code: "lista_no_encontrada", message: "No existe" } },
          404,
        );
      }
      if (recurso === "items" && itemId === undefined && metodo === "POST") {
        const cuerpo = JSON.parse(String(init?.body)) as { texto: string };
        secuenciaElemento += 1;
        const nuevoElemento = elemento(
          `elemento-nuevo-${secuenciaElemento}`,
          actualLista.id,
          cuerpo.texto,
          actualLista.elementos.length + 1,
        );
        actualLista.elementos.push(nuevoElemento);
        return jsonResponse(nuevoElemento, 201);
      }
      if (recurso === "items" && itemId !== undefined) {
        const indiceElemento = actualLista.elementos.findIndex((item) => item.id === itemId);
        const actualElemento =
          indiceElemento >= 0 ? actualLista.elementos[indiceElemento] : undefined;
        if (actualElemento === undefined) {
          return jsonResponse(
            { error: { code: "elemento_no_encontrado", message: "No existe" } },
            404,
          );
        }
        if (metodo === "PATCH") {
          const cuerpo = JSON.parse(String(init?.body)) as {
            texto?: string;
            hecho?: boolean;
          };
          const actualizado: ElementoLista = {
            ...actualElemento,
            ...(cuerpo.texto !== undefined ? { texto: cuerpo.texto } : {}),
            ...(cuerpo.hecho !== undefined ? { hecho: cuerpo.hecho } : {}),
          };
          actualLista.elementos[indiceElemento] = actualizado;
          return jsonResponse(actualizado);
        }
        if (metodo === "DELETE") {
          actualLista.elementos.splice(indiceElemento, 1);
          return new Response(null, { status: 204 });
        }
      }
      if (recurso === undefined && itemId === undefined) {
        if (metodo === "PATCH") {
          const cuerpo = JSON.parse(String(init?.body)) as { nombre: string };
          const duplicada = listas.some(
            (item) =>
              item.id !== actualLista.id &&
              item.nombre.toLowerCase() === cuerpo.nombre.toLowerCase(),
          );
          if (duplicada) {
            return jsonResponse(
              { error: { code: "lista_duplicada", message: "Duplicada" } },
              409,
            );
          }
          const actualizada: Lista = { ...actualLista, nombre: cuerpo.nombre };
          listas[indiceLista] = actualizada;
          return jsonResponse(actualizada);
        }
        if (metodo === "DELETE") {
          listas.splice(indiceLista, 1);
          return new Response(null, { status: 204 });
        }
      }
    }
    throw new Error(`URL inesperada en la prueba: ${metodo} ${url}`);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, notas, listas };
}

type Overrides = Partial<ComponentProps<typeof PanelMemoria>>;

function renderPanel(overrides: Overrides = {}) {
  function Contenedor() {
    const [pestana, setPestana] = useState<PestanaMemoria>(overrides.pestana ?? "notas");
    return (
      <PanelMemoria
        perfilId={PERFIL_ID}
        conversacionActivaId={null}
        revision={0}
        proveedor={null}
        onSeleccionar={vi.fn()}
        onRestaurarPerfil={vi.fn()}
        onMemoriaBorrada={vi.fn()}
        onCerrar={vi.fn()}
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
}

beforeEach(async () => {
  await i18n.changeLanguage("es");
});

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

function llamadas(calls: Llamada[], url: string, metodo = "GET"): Llamada[] {
  return calls.filter(
    (call) => call.url === url && (call.init?.method ?? "GET") === metodo,
  );
}

describe("PanelMemoria: Notas y Listas", () => {
  it("lists, creates, edits and deletes Notas from the Notas tab", async () => {
    const usuario = userEvent.setup();
    const { calls } = montarBackend({ notas: [nota("nota-1", "La wifi es casa-123")] });
    renderPanel({ pestana: "notas" });

    const listado = await screen.findByRole("list", { name: "Notas del Perfil" });
    expect(within(listado).getByText("La wifi es casa-123")).toBeInTheDocument();

    const campoNuevo = screen.getByLabelText("Nueva Nota");
    await usuario.type(campoNuevo, "Comprar pan");
    await usuario.click(screen.getByRole("button", { name: "Añadir Nota" }));

    expect(await within(listado).findByText("Comprar pan")).toBeInTheDocument();
    expect(campoNuevo).toHaveValue("");
    const creacion = llamadas(calls, "/api/notes", "POST");
    expect(creacion).toHaveLength(1);
    expect(new Headers(creacion[0]?.init?.headers).get("X-Vox-Profile")).toBe(PERFIL_ID);
    expect(JSON.parse(String(creacion[0]?.init?.body))).toEqual({
      contenido: "Comprar pan",
    });

    await usuario.click(
      within(listado).getByRole("button", { name: "Editar Nota «La wifi es casa-123»" }),
    );
    const campoEdicion = within(listado).getByLabelText("Contenido de la Nota");
    expect(campoEdicion).toHaveValue("La wifi es casa-123");
    await usuario.clear(campoEdicion);
    await usuario.type(campoEdicion, "La wifi es casa-999");
    await usuario.click(within(listado).getByRole("button", { name: "Guardar" }));

    expect(await within(listado).findByText("La wifi es casa-999")).toBeInTheDocument();
    const edicion = llamadas(calls, "/api/notes/nota-1", "PATCH");
    expect(edicion).toHaveLength(1);
    expect(JSON.parse(String(edicion[0]?.init?.body))).toEqual({
      contenido: "La wifi es casa-999",
    });

    await usuario.click(
      within(listado).getByRole("button", { name: "Borrar Nota «La wifi es casa-999»" }),
    );
    expect(within(listado).getByText("¿Borrar esta Nota?")).toBeInTheDocument();
    expect(llamadas(calls, "/api/notes/nota-1", "DELETE")).toHaveLength(0);

    await usuario.click(within(listado).getByRole("button", { name: "Sí, borrar" }));
    await waitFor(() =>
      expect(within(listado).queryByText("La wifi es casa-999")).not.toBeInTheDocument(),
    );
    expect(within(listado).getByText("Comprar pan")).toBeInTheDocument();
    expect(llamadas(calls, "/api/notes/nota-1", "DELETE")).toHaveLength(1);
  });

  it("creates and manages Listas, items, marks, edits and deletions from the Listas tab", async () => {
    const usuario = userEvent.setup();
    const { calls } = montarBackend();
    renderPanel({ pestana: "listas" });

    expect(await screen.findByText(/Aún no hay Listas/)).toBeInTheDocument();

    const campoLista = screen.getByLabelText("Nueva Lista");
    await usuario.type(campoLista, "Lista de la compra");
    await usuario.click(screen.getByRole("button", { name: "Crear Lista" }));

    expect(await screen.findByText("Lista de la compra")).toBeInTheDocument();
    expect(campoLista).toHaveValue("");
    const crearLista = llamadas(calls, "/api/lists", "POST");
    expect(crearLista).toHaveLength(1);
    expect(new Headers(crearLista[0]?.init?.headers).get("X-Vox-Profile")).toBe(PERFIL_ID);
    expect(JSON.parse(String(crearLista[0]?.init?.body))).toEqual({
      nombre: "Lista de la compra",
    });

    await usuario.type(campoLista, "LISTA DE LA COMPRA");
    await usuario.click(screen.getByRole("button", { name: "Crear Lista" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Ya existe una Lista con ese nombre.",
    );
    expect(llamadas(calls, "/api/lists", "POST")).toHaveLength(2);

    const campoElemento = screen.getByLabelText("Añadir elemento a «Lista de la compra»");
    await usuario.type(campoElemento, "leche");
    await usuario.click(screen.getByRole("button", { name: "Añadir" }));
    expect(await screen.findByText("leche")).toBeInTheDocument();
    expect(campoElemento).toHaveValue("");
    const itemUrl = "/api/lists/lista-nueva-1/items/elemento-nuevo-1";

    const checkbox = screen.getByRole("checkbox", { name: "Marcar «leche» como hecho" });
    await usuario.click(checkbox);
    await waitFor(() => expect(checkbox).toBeChecked());
    expect(llamadas(calls, itemUrl, "PATCH")).toHaveLength(1);
    expect(JSON.parse(String(llamadas(calls, itemUrl, "PATCH")[0]?.init?.body))).toEqual({
      hecho: true,
    });

    await usuario.click(screen.getByRole("button", { name: "Editar elemento «leche»" }));
    const campoEdicion = screen.getByLabelText("Texto del elemento");
    expect(campoEdicion).toHaveValue("leche");
    await usuario.clear(campoEdicion);
    await usuario.type(campoEdicion, "leche entera");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("leche entera")).toBeInTheDocument();
    expect(llamadas(calls, itemUrl, "PATCH")).toHaveLength(2);
    expect(JSON.parse(String(llamadas(calls, itemUrl, "PATCH")[1]?.init?.body))).toEqual({
      texto: "leche entera",
    });

    await usuario.click(
      screen.getByRole("button", { name: "Borrar elemento «leche entera»" }),
    );
    await waitFor(() => expect(screen.queryByText("leche entera")).not.toBeInTheDocument());
    expect(llamadas(calls, itemUrl, "DELETE")).toHaveLength(1);

    await usuario.click(
      screen.getByRole("button", { name: "Renombrar Lista «Lista de la compra»" }),
    );
    const campoNombre = screen.getByLabelText("Nombre de la Lista");
    await usuario.clear(campoNombre);
    await usuario.type(campoNombre, "Compra semanal");
    await usuario.click(screen.getByRole("button", { name: "Guardar" }));
    expect(await screen.findByText("Compra semanal")).toBeInTheDocument();
    const listaUrl = "/api/lists/lista-nueva-1";
    expect(llamadas(calls, listaUrl, "PATCH")).toHaveLength(1);
    expect(JSON.parse(String(llamadas(calls, listaUrl, "PATCH")[0]?.init?.body))).toEqual({
      nombre: "Compra semanal",
    });

    await usuario.click(screen.getByRole("button", { name: "Borrar Lista «Compra semanal»" }));
    expect(screen.getByText("¿Borrar esta Lista y todos sus elementos?")).toBeInTheDocument();
    await usuario.click(screen.getByRole("button", { name: "Sí, borrar" }));
    expect(await screen.findByText(/Aún no hay Listas/)).toBeInTheDocument();
    expect(llamadas(calls, listaUrl, "DELETE")).toHaveLength(1);
  });

  it("refreshes Notas and Listas when the panel refresh button is pressed", async () => {
    const usuario = userEvent.setup();
    const { calls, notas, listas } = montarBackend();
    renderPanel({ pestana: "notas" });

    expect(await screen.findByText(/Aún no hay Notas/)).toBeInTheDocument();
    notas.push(nota("nota-voz", "Nota creada por voz"));
    const antesNotas = llamadas(calls, "/api/notes").length;
    await usuario.click(screen.getByRole("button", { name: "Actualizar" }));
    expect(await screen.findByText("Nota creada por voz")).toBeInTheDocument();
    await waitFor(() => expect(llamadas(calls, "/api/notes").length).toBeGreaterThan(antesNotas));

    await usuario.click(screen.getByRole("tab", { name: "Listas" }));
    expect(await screen.findByText(/Aún no hay Listas/)).toBeInTheDocument();
    listas.push(lista("lista-voz", "Lista creada por voz", []));
    const antesListas = llamadas(calls, "/api/lists").length;
    await usuario.click(screen.getByRole("button", { name: "Actualizar" }));
    expect(await screen.findByText("Lista creada por voz")).toBeInTheDocument();
    await waitFor(() => expect(llamadas(calls, "/api/lists").length).toBeGreaterThan(antesListas));
  });
});
