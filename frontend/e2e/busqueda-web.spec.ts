import { expect, test } from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";

test("la búsqueda web nativa muestra las fuentes citadas y las conserva en el Turno", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["busca la última hora del oro"],
      chat_replies: [
        {
          tool_calls: [
            {
              id: "call_buscar",
              name: "buscar_web",
              arguments: { consulta: "precio del oro hoy" },
            },
          ],
        },
        { texto: "Hoy el oro sube un uno por ciento." },
      ],
      responses_replies: [
        {
          texto: "El oro sube un 1 % hoy.",
          fuentes: [
            { titulo: "Precio del oro hoy", url: "https://example.com/oro" },
            { titulo: "Mercado de metales", url: "https://example.org/mercado" },
          ],
        },
      ],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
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

  await expect(page.getByText("busca la última hora del oro")).toBeVisible();
  const actividad = page.getByRole("list", { name: "Actividad de Herramientas" });
  await expect(actividad.getByText("Búsqueda web")).toBeVisible();
  await expect(actividad.getByText("Hecho")).toBeVisible();

  const region = page.getByRole("region", { name: "Fuentes citadas" });
  await expect(region).toBeVisible();
  const enlace = region.getByRole("link", { name: "Precio del oro hoy" });
  await expect(enlace).toHaveAttribute("href", "https://example.com/oro");
  await expect(enlace).toHaveAttribute("target", "_blank");
  await expect(region.getByRole("link", { name: "Mercado de metales" })).toHaveAttribute(
    "href",
    "https://example.org/mercado",
  );
  await expect(page.getByText("Hoy el oro sube un uno por ciento.").first()).toBeVisible();
  await expect(page.getByText("En espera").first()).toBeVisible({ timeout: 15_000 });

  await page.getByRole("button", { name: "Panel de memoria" }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();
  await panel.getByRole("tab", { name: "Conversaciones" }).click();
  await panel.getByRole("button", { name: "Ver Turnos" }).first().click();
  const turnos = panel.getByRole("list", { name: /Turnos de/ });
  await expect(turnos.getByText("Búsqueda web")).toBeVisible({ timeout: 15_000 });
  const fuentesPanel = turnos.getByRole("list", { name: "Fuentes citadas" });
  await expect(fuentesPanel.getByRole("link", { name: "Precio del oro hoy" })).toBeVisible();
});
