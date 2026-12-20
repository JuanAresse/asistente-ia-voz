import { expect, test, type Page } from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";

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

test("añade un elemento a una Lista por voz y se ve en el panel", async ({ page, request }) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["añade leche a la lista de la compra"],
      chat_replies: [
        {
          tool_calls: [
            {
              id: "call_crear_lista",
              name: "listas",
              arguments: { accion: "crear", nombre: "Lista de la compra" },
            },
            {
              id: "call_anadir_leche",
              name: "listas",
              arguments: {
                accion: "anadir",
                nombre: "Lista de la compra",
                texto: "leche",
              },
            },
          ],
        },
        { texto: "Añadido a la lista de la compra." },
      ],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();

  await hablar(page, "Añadido a la lista de la compra.");

  await page.getByRole("button", { name: "Panel de memoria" }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();
  await panel.getByRole("tab", { name: "Listas" }).click();

  const listas = panel.getByRole("list", { name: "Listas del Perfil" });
  await expect(
    listas.getByRole("heading", { name: "Lista de la compra" }),
  ).toBeVisible({ timeout: 15_000 });
  await expect(listas.getByText("leche")).toBeVisible();
  await expect(
    listas.getByRole("checkbox", { name: "Marcar «leche» como hecho" }),
  ).not.toBeChecked();
});
