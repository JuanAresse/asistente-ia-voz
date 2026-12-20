import { expect, test } from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";

test("muestra la actividad de la Herramienta y la tarjeta de Acción de navegador bloqueada", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["abre youtube"],
      chat_replies: [
        {
          tool_calls: [
            {
              id: "call_abrir",
              name: "abrir_web",
              arguments: { url: "https://www.youtube.com" },
            },
          ],
        },
        { texto: "Abriendo YouTube." },
      ],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.addInitScript(() => {
    window.open = (() => null) as typeof window.open;
  });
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

  await expect(page.getByText("abre youtube")).toBeVisible();
  const actividad = page.getByRole("list", { name: "Actividad de Herramientas" });
  await expect(actividad.getByText("Abrir web")).toBeVisible();
  await expect(actividad.getByText("Hecho")).toBeVisible();

  const tarjeta = page.getByRole("region", { name: "Acción de navegador" });
  await expect(tarjeta).toBeVisible();
  await expect(tarjeta.getByText(/bloqueó la apertura automática/)).toBeVisible();
  await expect(tarjeta.getByRole("link", { name: "https://www.youtube.com" })).toHaveAttribute(
    "href",
    "https://www.youtube.com",
  );
  await expect(page.getByText("Abriendo YouTube.").first()).toBeVisible();
  await expect(page.getByText("En espera").first()).toBeVisible({ timeout: 15_000 });
});
