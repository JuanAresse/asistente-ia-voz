import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";
const E2E_URL = process.env.VOX_E2E_URL ?? "http://127.0.0.1:4173";

async function auditar(page: Page, contexto: string): Promise<void> {
  const resultado = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze();
  const graves = resultado.violations.filter(
    (violacion) => violacion.impact === "critical" || violacion.impact === "serious",
  );
  expect(
    graves,
    `${contexto}: ${JSON.stringify(
      graves.map((violacion) => ({
        id: violacion.id,
        impact: violacion.impact,
        help: violacion.help,
        nodes: violacion.nodes.map((nodo) => nodo.target),
      })),
      null,
      2,
    )}`,
  ).toEqual([]);
}

test("español: conversación con teclado, regiones aria-live y Transcripción", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["hola por teclado"],
      chat_replies: [{ texto: "Hola desde el teclado." }],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
  await expect(botonHablar).toBeEnabled({ timeout: 15_000 });

  const transcripcion = page.getByRole("region", {
    name: "Transcripción de la Conversación",
  });
  await expect(transcripcion).toHaveAttribute("aria-live", "polite");
  await expect(page.locator('[role="status"][aria-live="polite"]').first()).toBeVisible();

  await page.keyboard.down("Space");
  await expect(page.getByText("Escuchando")).toBeVisible();
  await page.waitForTimeout(650);
  await page.keyboard.up("Space");

  await expect(page.getByText("hola por teclado")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Hola desde el teclado.").first()).toBeVisible();
  await expect(page.getByText("En espera").first()).toBeVisible({ timeout: 15_000 });
});

test("inglés: idioma de conversación independiente, persistido en Perfil y navegador", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["hello from voice"],
      chat_replies: [{ texto: "Hello, I am Vox." }],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Hablar", exact: true })).toBeEnabled({
    timeout: 15_000,
  });

  const selector = page.getByRole("group", { name: "Idioma de conversación" });
  await selector.getByRole("button", { name: "Conversación en inglés" }).click();
  await expect(
    selector.getByRole("button", { name: "Conversación en inglés" }),
  ).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByText("En espera").first()).toBeVisible();

  const perfilId = await page.evaluate(() => window.localStorage.getItem("vox.perfil_id"));
  expect(perfilId).toMatch(/^[0-9a-f-]{36}$/);
  await expect
    .poll(async () => {
      const respuesta = await request.get(`${E2E_URL}/api/profile`, {
        headers: { "X-Vox-Profile": perfilId ?? "" },
      });
      if (!respuesta.ok()) {
        return null;
      }
      const cuerpo = (await respuesta.json()) as { idioma_preferido: string };
      return cuerpo.idioma_preferido;
    })
    .toBe("en");

  const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
  await expect(botonHablar).toBeEnabled({ timeout: 15_000 });
  await page.keyboard.down("Space");
  await page.waitForTimeout(650);
  await page.keyboard.up("Space");

  await expect(page.getByText("hello from voice")).toBeVisible({ timeout: 15_000 });
  await expect(page.getByText("Hello, I am Vox.").first()).toBeVisible();
  await expect(page.getByText("En espera").first()).toBeVisible({ timeout: 15_000 });

  await page.reload();
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  await expect(
    page
      .getByRole("group", { name: "Idioma de conversación" })
      .getByRole("button", { name: "Conversación en inglés" }),
  ).toHaveAttribute("aria-pressed", "true");

  await page.getByRole("button", { name: "Cambiar a inglés" }).click();
  await expect(page.getByText("Idle").first()).toBeVisible();
  await expect(
    page
      .getByRole("group", { name: "Conversation language" })
      .getByRole("button", { name: "Conversation in English" }),
  ).toHaveAttribute("aria-pressed", "true");
});

test("auditoría automática axe sin violaciones críticas en español e inglés", async ({
  page,
}) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Hablar", exact: true })).toBeEnabled({
    timeout: 15_000,
  });

  await auditar(page, "cabina en español");

  await page.getByRole("button", { name: "Ajustes" }).click();
  const ajustes = page.getByRole("dialog", { name: "Proveedor y Clave" });
  await expect(ajustes).toBeVisible();
  await auditar(page, "diálogo de Ajustes en español");
  await page.keyboard.press("Escape");
  await expect(ajustes).toHaveCount(0);

  await page.getByRole("button", { name: "Panel de memoria" }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();
  await expect(panel.getByText(/Aún no hay Recuerdos/)).toBeVisible({ timeout: 15_000 });
  await auditar(page, "Panel de memoria: Recuerdos en español");

  for (const pestana of ["Conversaciones", "Notas", "Listas", "Avisos"]) {
    await panel.getByRole("tab", { name: pestana }).click();
    await expect(panel.getByRole("tab", { name: pestana })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    await auditar(page, `Panel de memoria: ${pestana} en español`);
  }
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);

  await page.getByRole("button", { name: "Cambiar a inglés" }).click();
  await expect(page.getByText("Idle").first()).toBeVisible();
  await auditar(page, "cabina en inglés");

  await page.getByRole("button", { name: "Settings" }).click();
  const ajustesEn = page.getByRole("dialog", { name: "Provider & key" });
  await expect(ajustesEn).toBeVisible();
  await auditar(page, "diálogo de Ajustes en inglés");
  await page.keyboard.press("Escape");
  await expect(ajustesEn).toHaveCount(0);
});

test("prefers-reduced-motion desactiva animaciones y la interfaz es usable en móvil", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.setViewportSize({ width: 375, height: 667 });
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  const orbe = page.getByRole("img", { name: "Orbe de Vox" });
  await expect(orbe).toBeVisible();
  expect(await orbe.evaluate((elemento) => getComputedStyle(elemento).animationName)).toBe(
    "none",
  );

  const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
  await expect(botonHablar).toBeVisible();
  await expect(botonHablar).toBeEnabled({ timeout: 15_000 });
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBe(true);

  await page.getByRole("button", { name: "Panel de memoria" }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(panel).toHaveCount(0);

  await page.getByRole("button", { name: "Ajustes" }).click();
  const ajustes = page.getByRole("dialog", { name: "Proveedor y Clave" });
  await expect(ajustes).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1),
  ).toBe(true);
  await page.keyboard.press("Escape");
  await expect(ajustes).toHaveCount(0);
});
