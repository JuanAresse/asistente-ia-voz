import { readFileSync } from "node:fs";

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

test("panel de memoria: editar y borrar un Recuerdo, exportar y borrar todo", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["recuerda que me llamo Ana", "recuerda que me gusta el café"],
      chat_replies: [
        {
          tool_calls: [
            {
              id: "call_memoria_ana",
              name: "recuerdo",
              arguments: {
                accion: "guardar",
                contenido: "El Usuario se llama Ana",
              },
            },
          ],
        },
        { texto: "Lo recordaré." },
        {
          tool_calls: [
            {
              id: "call_memoria_cafe",
              name: "recuerdo",
              arguments: {
                accion: "guardar",
                contenido: "Le gusta el café",
              },
            },
          ],
        },
        { texto: "Anotado." },
      ],
      extraction_replies: [{ operaciones: [] }, { operaciones: [] }],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();

  await hablar(page, "Lo recordaré.");
  await hablar(page, "Anotado.");

  await page.getByRole("button", { name: "Panel de memoria" }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();

  const idPerfil = (await panel.getByTestId("profile-id").textContent())?.trim() ?? "";
  expect(idPerfil).toMatch(/^[0-9a-f-]{36}$/);
  const lista = panel.getByRole("list", { name: "Recuerdos del Perfil" });
  await expect(lista.getByText("El Usuario se llama Ana")).toBeVisible({ timeout: 15_000 });
  await expect(lista.getByText("Le gusta el café")).toBeVisible();

  await panel
    .getByRole("button", { name: "Editar Recuerdo «El Usuario se llama Ana»" })
    .click();
  const campo = panel.getByLabel("Contenido del Recuerdo");
  await campo.fill("El Usuario se llama Ana María");
  await panel.getByRole("button", { name: "Guardar" }).click();
  await expect(panel.getByLabel("Contenido del Recuerdo")).toHaveCount(0);
  await expect(lista.getByText("El Usuario se llama Ana María")).toBeVisible();

  const [descarga] = await Promise.all([
    page.waitForEvent("download"),
    panel.getByRole("button", { name: "Exportar JSON" }).click(),
  ]);
  expect(descarga.suggestedFilename()).toMatch(/^vox-memoria-[0-9a-f]{8}\.json$/);
  const ruta = await descarga.path();
  if (ruta === null) {
    throw new Error("La exportación no generó un archivo descargable");
  }
  const exportado = JSON.parse(readFileSync(ruta, "utf-8")) as {
    perfil: { id: string };
    recuerdos: { contenido: string }[];
    conversaciones: { turnos: { estado: string; herramientas: { nombre: string; ok: boolean }[] }[] }[];
  };
  expect(exportado.perfil.id).toBe(idPerfil);
  expect(exportado.recuerdos.map((recuerdo) => recuerdo.contenido)).toEqual(
    expect.arrayContaining(["El Usuario se llama Ana María", "Le gusta el café"]),
  );
  expect(exportado.conversaciones.length).toBeGreaterThanOrEqual(1);
  const turnos = exportado.conversaciones[0]?.turnos ?? [];
  expect(turnos.length).toBeGreaterThanOrEqual(2);
  expect(turnos.some((turno) => turno.estado === "completado")).toBe(true);
  expect(
    turnos.some((turno) =>
      turno.herramientas.some(
        (herramienta) => herramienta.nombre === "recuerdo" && herramienta.ok,
      ),
    ),
  ).toBe(true);

  await panel
    .getByRole("button", { name: "Borrar Recuerdo «El Usuario se llama Ana María»" })
    .click();
  await expect(panel.getByText("¿Borrar este Recuerdo?")).toBeVisible();
  await panel.getByRole("button", { name: "Sí, borrar" }).click();
  await expect(lista.getByText("El Usuario se llama Ana María")).toHaveCount(0);
  await expect(lista.getByText("Le gusta el café")).toBeVisible();

  await panel.getByRole("button", { name: "Borrar toda la memoria" }).click();
  const confirmacion = panel.getByRole("alertdialog", {
    name: "¿Borrar toda la Memoria de este Perfil?",
  });
  await expect(confirmacion).toBeVisible();
  await confirmacion.getByRole("button", { name: "Sí, borrar todo" }).click();
  await expect(panel.getByText(/Aún no hay Recuerdos/)).toBeVisible();
  expect(await panel.getByTestId("profile-id").textContent()).toBe(idPerfil);

  await panel.getByRole("tab", { name: "Conversaciones" }).click();
  await expect(panel.getByText(/Aún no hay conversaciones/)).toBeVisible();
});
