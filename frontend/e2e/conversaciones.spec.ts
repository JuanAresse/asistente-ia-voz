import { expect, test, type Page } from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";
const E2E_URL = process.env.VOX_E2E_URL ?? "http://127.0.0.1:4173";

async function hablar(
  page: Page,
  textoUsuario: string,
  textoEsperado: string,
): Promise<void> {
  const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
  await expect(botonHablar).toBeEnabled({ timeout: 15_000 });
  await expect(page.getByText("En espera", { exact: true }).first()).toBeVisible({
    timeout: 15_000,
  });
  await page.keyboard.down("Space");
  await expect(page.getByText("Escuchando", { exact: true }).first()).toBeVisible();
  await page.waitForTimeout(600);
  await page.keyboard.up("Space");
  await expect(page.getByText(textoUsuario, { exact: true }).first()).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText(textoEsperado, { exact: true }).first()).toBeVisible({
    timeout: 15_000,
  });
  await expect(page.getByText("En espera", { exact: true }).first()).toBeVisible({
    timeout: 15_000,
  });
}

test("abrir una Conversación anterior, cambiar entre Conversaciones y retomarla", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: [
        "hablemos de gatos",
        "hablemos de perros",
        "volvamos a los gatos",
      ],
      chat_replies: [
        { texto: "Me encantan los gatos." },
        { texto: "Los perros son geniales." },
        { texto: "Seguimos hablando de gatos." },
      ],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  await expect(page.getByTestId("connection-status")).toContainText("Conectado", {
    timeout: 15_000,
  });

  // Primer Turno: crea la Conversación A.
  await hablar(page, "hablemos de gatos", "Me encantan los gatos.");

  await page.getByRole("button", { name: "Conversaciones", exact: true }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();
  const items = panel.locator("#panel-conversaciones > ul > li");
  await expect(items).toHaveCount(1);
  await expect(items.first()).toContainText("hablemos de gatos");

  // Nueva Conversación y segundo Turno: crea la Conversación B.
  await panel.getByRole("button", { name: "Nueva conversación", exact: true }).click();
  await expect(panel).toHaveCount(0);
  await hablar(page, "hablemos de perros", "Los perros son geniales.");

  // Lista ordenada por actualización: B arriba, A debajo.
  await page.getByRole("button", { name: "Conversaciones", exact: true }).click();
  await expect(panel).toBeVisible();
  await expect(items).toHaveCount(2);
  await expect(items.nth(0)).toContainText("hablemos de perros");
  await expect(items.nth(1)).toContainText("hablemos de gatos");

  const itemGatos = items.filter({ hasText: "hablemos de gatos" });
  const itemPerros = items.filter({ hasText: "hablemos de perros" });

  // Abrir la Conversación anterior (A) desde su lista de Turnos.
  await itemGatos.getByRole("button", { name: "Ver Turnos" }).click();
  const turnosGatos = panel.getByRole("list", { name: "Turnos de «hablemos de gatos»" });
  await expect(turnosGatos.getByText("hablemos de gatos", { exact: true })).toBeVisible();
  await expect(turnosGatos.getByText("Me encantan los gatos.", { exact: true })).toBeVisible();
  await expect(turnosGatos.getByText("Completado", { exact: true })).toBeVisible();

  await itemGatos.locator("button").first().click();
  await expect(panel).toHaveCount(0);
  const transcripcion = page.getByRole("region", {
    name: "Transcripción de la Conversación",
  });
  await expect(transcripcion.getByText("hablemos de gatos", { exact: true })).toBeVisible();
  await expect(transcripcion.getByText("Me encantan los gatos.", { exact: true })).toBeVisible();
  await expect(transcripcion.getByText("hablemos de perros", { exact: true })).toHaveCount(0);

  // Cambiar a la otra Conversación (B) y comprobar que la UI muestra sus Turnos.
  await page.getByRole("button", { name: "Conversaciones", exact: true }).click();
  await expect(panel).toBeVisible();
  await itemPerros.locator("button").first().click();
  await expect(panel).toHaveCount(0);
  await expect(transcripcion.getByText("hablemos de perros", { exact: true })).toBeVisible();
  await expect(
    transcripcion.getByText("Los perros son geniales.", { exact: true }),
  ).toBeVisible();
  await expect(transcripcion.getByText("hablemos de gatos", { exact: true })).toHaveCount(0);

  // Retomar la Conversación anterior (A) y enviar un Turno nuevo por voz.
  await page.getByRole("button", { name: "Conversaciones", exact: true }).click();
  await expect(panel).toBeVisible();
  await expect(items).toHaveCount(2);
  await itemGatos.locator("button").first().click();
  await expect(panel).toHaveCount(0);
  await expect(transcripcion.getByText("hablemos de gatos", { exact: true })).toBeVisible();
  await expect(transcripcion.getByText("Me encantan los gatos.", { exact: true })).toBeVisible();

  await hablar(page, "volvamos a los gatos", "Seguimos hablando de gatos.");
  await expect(transcripcion.getByText("volvamos a los gatos", { exact: true })).toBeVisible();
  await expect(
    transcripcion.getByText("Seguimos hablando de gatos.", { exact: true }),
  ).toBeVisible();

  // Tras retomarla, A sube al principio de la lista y sigue siendo la Conversación activa.
  await page.getByRole("button", { name: "Conversaciones", exact: true }).click();
  await expect(panel).toBeVisible();
  await expect(items).toHaveCount(2);
  await expect(items.nth(0)).toContainText("hablemos de gatos");
  await expect(items.nth(0)).toContainText("Actual");
  await expect(items.nth(1)).toContainText("hablemos de perros");
  await expect(items.nth(1)).not.toContainText("Actual");

  await itemGatos.getByRole("button", { name: "Ver Turnos" }).click();
  const turnosGatosRetomada = panel.getByRole("list", {
    name: "Turnos de «hablemos de gatos»",
  });
  await expect(turnosGatosRetomada.getByRole("listitem")).toHaveCount(2);
  await expect(
    turnosGatosRetomada.getByText("hablemos de gatos", { exact: true }),
  ).toBeVisible();
  await expect(
    turnosGatosRetomada.getByText("volvamos a los gatos", { exact: true }),
  ).toBeVisible();
  await expect(
    turnosGatosRetomada.getByText("Seguimos hablando de gatos.", { exact: true }),
  ).toBeVisible();

  await itemPerros.getByRole("button", { name: "Ver Turnos" }).click();
  const turnosPerros = panel.getByRole("list", { name: "Turnos de «hablemos de perros»" });
  await expect(turnosPerros.getByRole("listitem")).toHaveCount(1);
  await expect(turnosPerros.getByText("hablemos de perros", { exact: true })).toBeVisible();
  await expect(turnosPerros.getByText("volvamos a los gatos", { exact: true })).toHaveCount(0);

  // El backend confirma que el Turno nuevo se añadió a A y que B no cambió.
  const perfilId = await page.evaluate(() => window.localStorage.getItem("vox.perfil_id"));
  expect(perfilId).toMatch(/^[0-9a-f-]{36}$/);
  const headers = { "X-Vox-Profile": perfilId ?? "" };
  const listaResp = await request.get(`${E2E_URL}/api/conversations`, { headers });
  expect(listaResp.ok()).toBe(true);
  const lista = (await listaResp.json()) as Array<{ id: string; titulo: string }>;
  expect(lista.map((conversacion) => conversacion.titulo)).toEqual([
    "hablemos de gatos",
    "hablemos de perros",
  ]);
  const detalleGatosResp = await request.get(
    `${E2E_URL}/api/conversations/${lista[0]?.id ?? ""}`,
    { headers },
  );
  expect(detalleGatosResp.ok()).toBe(true);
  const detalleGatos = (await detalleGatosResp.json()) as {
    turnos: Array<{
      orden: number;
      texto_usuario: string;
      texto_asistente: string;
      estado: string;
    }>;
  };
  expect(
    detalleGatos.turnos.map((turno) => ({
      orden: turno.orden,
      usuario: turno.texto_usuario,
      asistente: turno.texto_asistente,
      estado: turno.estado,
    })),
  ).toEqual([
    {
      orden: 1,
      usuario: "hablemos de gatos",
      asistente: "Me encantan los gatos.",
      estado: "completado",
    },
    {
      orden: 2,
      usuario: "volvamos a los gatos",
      asistente: "Seguimos hablando de gatos.",
      estado: "completado",
    },
  ]);
  const detallePerrosResp = await request.get(
    `${E2E_URL}/api/conversations/${lista[1]?.id ?? ""}`,
    { headers },
  );
  expect(detallePerrosResp.ok()).toBe(true);
  const detallePerros = (await detallePerrosResp.json()) as {
    turnos: Array<{ texto_usuario: string }>;
  };
  expect(detallePerros.turnos.map((turno) => turno.texto_usuario)).toEqual([
    "hablemos de perros",
  ]);
});
