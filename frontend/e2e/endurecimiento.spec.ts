import { expect, test, type Page } from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";
const E2E_URL = process.env.VOX_E2E_URL ?? "http://127.0.0.1:4173";

async function hablar(page: Page, textoEsperado: string): Promise<void> {
  const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
  await expect(botonHablar).toBeEnabled({ timeout: 15_000 });
  const caja = await botonHablar.boundingBox();
  if (caja === null) {
    throw new Error("El botón Hablar no tiene caja visible");
  }
  await page.mouse.move(caja.x + caja.width / 2, caja.y + caja.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(600);
  await page.mouse.up();
  await expect(page.getByText(textoEsperado).first()).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("En espera").first()).toBeVisible({ timeout: 15_000 });
}

test("se recupera de la caída del WebSocket: reconecta, reanuda la Conversación y entrega avisos pendientes", async ({
  page,
  request,
}) => {
  const primerGuion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["hola antes del corte"],
      chat_replies: [{ texto: "Respuesta antes del corte." }],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(primerGuion.ok()).toBe(true);

  await page.addInitScript(() => {
    const Original = window.WebSocket;
    const sockets: WebSocket[] = [];
    (window as unknown as { __voxSockets: WebSocket[] }).__voxSockets = sockets;
    const Envoltorio = function (
      this: unknown,
      url: string | URL,
      protocols?: string | string[],
    ) {
      const socket =
        protocols === undefined ? new Original(url) : new Original(url, protocols);
      sockets.push(socket);
      return socket;
    } as unknown as typeof WebSocket;
    Object.setPrototypeOf(Envoltorio, Original);
    Object.defineProperty(Envoltorio, "prototype", { value: Original.prototype });
    window.WebSocket = Envoltorio;
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  await expect(page.getByTestId("connection-status")).toContainText("Conectado", {
    timeout: 15_000,
  });

  await hablar(page, "Respuesta antes del corte.");

  const perfilId = await page.evaluate(() =>
    window.localStorage.getItem("vox.perfil_id"),
  );
  expect(perfilId).toMatch(/^[0-9a-f-]{36}$/);

  const creado = await request.post(`${E2E_URL}/api/avisos`, {
    headers: { "X-Vox-Profile": perfilId ?? "" },
    data: {
      tipo: "recordatorio",
      texto: "Aviso pendiente tras el corte",
      due_at: new Date(Date.now() + 700).toISOString(),
    },
  });
  expect(creado.status()).toBe(201);

  await page.evaluate(() => {
    const sockets =
      (window as unknown as { __voxSockets?: WebSocket[] }).__voxSockets ?? [];
    sockets[sockets.length - 1]?.close();
  });

  await expect(page.getByTestId("connection-status")).toContainText("Reconectando…", {
    timeout: 5_000,
  });
  await expect(page.getByTestId("connection-status")).toContainText("Conectado", {
    timeout: 10_000,
  });
  await expect(
    page.getByRole("alert").filter({ hasText: "Aviso pendiente tras el corte" }),
  ).toBeVisible({ timeout: 10_000 });
  expect(
    await page.evaluate(
      () =>
        (window as unknown as { __voxSockets?: WebSocket[] }).__voxSockets?.length ?? 0,
    ),
  ).toBeGreaterThanOrEqual(2);

  const segundoGuion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["hola después del corte"],
      chat_replies: [{ texto: "Respuesta tras reconectar." }],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(segundoGuion.ok()).toBe(true);
  await hablar(page, "Respuesta tras reconectar.");

  const conversaciones = await request.get(`${E2E_URL}/api/conversations`, {
    headers: { "X-Vox-Profile": perfilId ?? "" },
  });
  expect(conversaciones.ok()).toBe(true);
  const lista = (await conversaciones.json()) as { id: string }[];
  expect(lista).toHaveLength(1);
  const detalle = await request.get(`${E2E_URL}/api/conversations/${lista[0]?.id ?? ""}`, {
    headers: { "X-Vox-Profile": perfilId ?? "" },
  });
  expect(detalle.ok()).toBe(true);
  const cuerpo = (await detalle.json()) as {
    turnos: { texto_usuario: string; estado: string }[];
  };
  expect(cuerpo.turnos.map((turno) => turno.texto_usuario)).toEqual([
    "hola antes del corte",
    "hola después del corte",
  ]);
  expect(cuerpo.turnos.every((turno) => turno.estado === "completado")).toBe(true);
});

test("un error de clave inválida muestra el mensaje traducido y abre Ajustes", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: { mode: "401" },
  });
  expect(guion.ok()).toBe(true);
  try {
    await page.goto("/");
    await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Hablar", exact: true })).toBeEnabled({
      timeout: 15_000,
    });

    const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
    const caja = await botonHablar.boundingBox();
    if (caja === null) {
      throw new Error("El botón Hablar no tiene caja visible");
    }
    await page.mouse.move(caja.x + caja.width / 2, caja.y + caja.height / 2);
    await page.mouse.down();
    await page.waitForTimeout(600);
    await page.mouse.up();

    const alerta = page.getByRole("alert").filter({
      hasText: "La Clave no es válida o ha sido revocada.",
    });
    await expect(alerta).toBeVisible({ timeout: 15_000 });
    await alerta.getByRole("button", { name: "Abrir Ajustes" }).click();
    await expect(page.getByRole("dialog", { name: "Proveedor y Clave" })).toBeVisible();
  } finally {
    await request.post(`${FAKE_PROVIDER_URL}/__script`, { data: { mode: "ok" } });
  }
});
