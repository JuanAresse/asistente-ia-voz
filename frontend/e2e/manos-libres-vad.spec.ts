import { chromium, expect, test, type APIRequestContext, type Browser, type Page } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";
const E2E_URL = process.env.VOX_E2E_URL ?? "http://127.0.0.1:4173";
const FIXTURES_DIR = path.join(path.dirname(fileURLToPath(import.meta.url)), "fixtures");

async function guionizar(
  request: APIRequestContext,
  datos: Record<string, unknown>,
): Promise<void> {
  const respuesta = await request.post(`${FAKE_PROVIDER_URL}/__script`, { data: datos });
  expect(respuesta.ok()).toBe(true);
}

async function abrirConAudio(
  archivoWav: string,
): Promise<{ browser: Browser; page: Page }> {
  const rutaWav = path.join(FIXTURES_DIR, archivoWav);
  const browser = await chromium.launch({
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${rutaWav}%noloop`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
  const context = await browser.newContext({ locale: "es-ES" });
  const page = await context.newPage();
  return { browser, page };
}

async function abrirCabinaYActivarManosLibres(page: Page): Promise<void> {
  await page.goto(E2E_URL);
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();
  await expect(page.getByTestId("connection-status")).toContainText("Conectado", {
    timeout: 15_000,
  });
  await expect(page.getByText("En espera", { exact: true }).first()).toBeVisible();

  const botonManosLibres = page.getByRole("button", { name: "Manos libres", exact: true });
  await botonManosLibres.click();
  await expect(botonManosLibres).toHaveAttribute("aria-pressed", "true");
}

test.describe("Manos libres, Silero VAD e Interrupción con WAV real", () => {
  test.setTimeout(60_000);

  test("manos libres: detecta voz, espera el Silencio de cierre y envía el Turno automáticamente", async ({
    request,
  }) => {
    await guionizar(request, {
      transcriptions: ["hola manos libres"],
      chat_replies: [{ texto: "Hola desde manos libres." }],
      extraction_replies: [{ operaciones: [] }],
    });

    const { browser, page } = await abrirConAudio("manos-libres.wav");
    try {
      await abrirCabinaYActivarManosLibres(page);

      // El WAV tiene 0,6 s de silencio y ~3,3 s de voz real: el VAD de Silero
      // detecta el inicio tras el habla mínima y queda escuchando sin enviar aún.
      await expect(page.getByText("Escuchando", { exact: true }).first()).toBeVisible({
        timeout: 15_000,
      });
      await expect(page.getByText("hola manos libres")).toHaveCount(0);

      // El Turno solo se envía tras el Silencio de cierre (900 ms por defecto).
      await expect(page.getByText("hola manos libres").first()).toBeVisible({
        timeout: 20_000,
      });
      await expect(page.getByText("Hola desde manos libres.").first()).toBeVisible({
        timeout: 15_000,
      });
      await expect(page.getByText("En espera", { exact: true }).first()).toBeVisible({
        timeout: 15_000,
      });
    } finally {
      await browser.close();
    }
  });

  test("interrupción: hablar mientras Vox responde corta el audio y reprocesa el Turno nuevo", async ({
    request,
  }) => {
    await guionizar(request, {
      transcriptions: ["hola vox", "espera un momento"],
      chat_replies: [
        {
          texto: "Hola, soy Vox. Estoy aqui para ayudarte con lo que necesites hoy y siempre.",
          piezas: [
            "Hola, soy Vox. ",
            "Estoy aqui ",
            "para ayudarte ",
            "con lo que necesites ",
            "hoy ",
            "y siempre.",
          ],
          retraso: 1.2,
        },
        { texto: "Te escucho, dime." },
      ],
      extraction_replies: [{ operaciones: [] }, { operaciones: [] }, { operaciones: [] }],
      speech_seconds: 6,
    });

    const { browser, page } = await abrirConAudio("interrupcion.wav");
    try {
      await abrirCabinaYActivarManosLibres(page);

      // Primer Turno: Vox responde y está hablando con un TTS largo mientras el
      // backend sigue transmitiendo la respuesta.
      await expect(page.getByText("hola vox").first()).toBeVisible({ timeout: 20_000 });
      await expect(page.getByText("Hola, soy Vox.").first()).toBeVisible({
        timeout: 15_000,
      });
      await expect(page.locator('[role="status"]').filter({ hasText: "Hablando" })).toBeVisible({
        timeout: 15_000,
      });

      // El segundo tramo de voz del WAV llega mientras Vox habla: se dispara la
      // Interrupción (se detiene la reproducción y se cancela el Turno activo).
      await expect(page.getByText("Escuchando", { exact: true }).first()).toBeVisible({
        timeout: 15_000,
      });

      // El nuevo audio se procesa como Turno nuevo y Vox responde.
      await expect(page.getByText("espera un momento").first()).toBeVisible({
        timeout: 20_000,
      });
      await expect(page.getByText("Te escucho, dime.").first()).toBeVisible({
        timeout: 15_000,
      });

      const perfilId = await page.evaluate(() => window.localStorage.getItem("vox.perfil_id"));
      expect(perfilId).toMatch(/^[0-9a-f-]{36}$/);
      let turnos: Array<Record<string, unknown>> = [];
      await expect
        .poll(
          async () => {
            const headers = { "X-Vox-Profile": perfilId ?? "" };
            const listaResp = await request.get(`${E2E_URL}/api/conversations`, { headers });
            if (!listaResp.ok()) {
              return 0;
            }
            const lista = (await listaResp.json()) as Array<{ id: string }>;
            if (lista.length === 0) {
              return 0;
            }
            const detalleResp = await request.get(
              `${E2E_URL}/api/conversations/${lista[0]?.id ?? ""}`,
              { headers },
            );
            if (!detalleResp.ok()) {
              return 0;
            }
            const detalle = (await detalleResp.json()) as {
              turnos: Array<Record<string, unknown>>;
            };
            turnos = detalle.turnos;
            return turnos.length;
          },
          { timeout: 15_000 },
        )
        .toBe(2);

      const [primero, segundo] = turnos;
      expect(primero).toMatchObject({
        texto_usuario: "hola vox",
        estado: "interrumpido",
      });
      expect(String(primero?.texto_asistente ?? "")).toContain("Hola, soy Vox.");
      expect(segundo).toMatchObject({
        texto_usuario: "espera un momento",
        texto_asistente: "Te escucho, dime.",
        estado: "completado",
      });
    } finally {
      await browser.close();
    }
  });
});
