import { expect, test } from "@playwright/test";

test("pulsar para hablar: mantén pulsado, habla, suelta y escucha la respuesta", async ({
  page,
}) => {
  await page.goto("/");

  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  const botonHablar = page.getByRole("button", { name: "Hablar", exact: true });
  await expect(botonHablar).toBeEnabled({ timeout: 15_000 });
  await expect(page.getByText("En espera").first()).toBeVisible();

  const caja = await botonHablar.boundingBox();
  if (caja === null) {
    throw new Error("El botón Hablar no tiene caja visible");
  }
  await page.mouse.move(caja.x + caja.width / 2, caja.y + caja.height / 2);
  await page.mouse.down();
  await expect(page.getByText("Escuchando")).toBeVisible();
  await page.waitForTimeout(700);
  await page.mouse.up();

  await expect(page.getByText("Tú", { exact: true })).toBeVisible();
  await expect(page.getByText("hola vox")).toBeVisible();
  await expect(page.getByText("Hola, soy Vox.").first()).toBeVisible();
  await expect(page.getByText("En espera").first()).toBeVisible({ timeout: 15_000 });
});
