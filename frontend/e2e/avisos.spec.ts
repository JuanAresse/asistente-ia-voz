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

type EstadisticasAudio = {
  decodificados: number;
  fuentesIniciadas: number;
  osciladores: number;
};

declare global {
  interface Window {
    __voxAudio?: EstadisticasAudio;
  }
}

test("un Temporizador reproduce audio, muestra un toast y queda entregado en el panel", async ({
  page,
  request,
}) => {
  const guion = await request.post(`${FAKE_PROVIDER_URL}/__script`, {
    data: {
      transcriptions: ["pon un temporizador de cuatro segundos"],
      chat_replies: [
        {
          tool_calls: [
            {
              id: "call_temporizador",
              name: "temporizador",
              arguments: {
                accion: "crear",
                duracion_segundos: 4,
                etiqueta: "Pasta",
              },
            },
          ],
        },
        { texto: "Temporizador de cuatro segundos en marcha." },
      ],
      extraction_replies: [{ operaciones: [] }],
    },
  });
  expect(guion.ok()).toBe(true);

  await page.addInitScript(() => {
    const estadisticas: EstadisticasAudio = {
      decodificados: 0,
      fuentesIniciadas: 0,
      osciladores: 0,
    };
    window.__voxAudio = estadisticas;
    const proto = window.AudioContext?.prototype;
    if (proto === undefined) {
      return;
    }
    const decodificarOriginal = proto.decodeAudioData;
    proto.decodeAudioData = function (
      this: AudioContext,
      ...argumentos: Parameters<AudioContext["decodeAudioData"]>
    ) {
      const resultado = decodificarOriginal.apply(this, argumentos);
      return resultado.then((buffer: AudioBuffer) => {
        estadisticas.decodificados += 1;
        return buffer;
      });
    };
    const crearFuenteOriginal = proto.createBufferSource;
    proto.createBufferSource = function (this: AudioContext) {
      const fuente = crearFuenteOriginal.call(this);
      const iniciarOriginal = fuente.start.bind(fuente);
      fuente.start = (...argumentos: Parameters<AudioBufferSourceNode["start"]>) => {
        estadisticas.fuentesIniciadas += 1;
        iniciarOriginal(...argumentos);
      };
      return fuente;
    };
    const crearOsciladorOriginal = proto.createOscillator;
    proto.createOscillator = function (this: AudioContext) {
      const oscilador = crearOsciladorOriginal.call(this);
      const iniciarOriginal = oscilador.start.bind(oscilador);
      oscilador.start = (...argumentos: Parameters<OscillatorNode["start"]>) => {
        estadisticas.osciladores += 1;
        iniciarOriginal(...argumentos);
      };
      return oscilador;
    };
  });

  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Vox" })).toBeVisible();

  await hablar(page, "Temporizador de cuatro segundos en marcha.");

  const toast = page.getByRole("alert").filter({ hasText: "Pasta" });
  await expect(toast).toBeVisible({ timeout: 15_000 });
  await expect(toast.getByText("Temporizador")).toBeVisible();

  await expect
    .poll(async () => page.evaluate(() => window.__voxAudio?.fuentesIniciadas ?? 0))
    .toBeGreaterThanOrEqual(2);
  const estadisticas = await page.evaluate(() => window.__voxAudio);
  expect(estadisticas?.decodificados ?? 0).toBeGreaterThanOrEqual(2);
  expect(estadisticas?.osciladores ?? 0).toBe(0);

  await page.getByRole("button", { name: "Panel de memoria" }).click();
  const panel = page.getByRole("dialog", { name: "Panel de memoria" });
  await expect(panel).toBeVisible();
  await panel.getByRole("tab", { name: "Avisos" }).click();

  const entregados = panel.getByRole("list", { name: "Avisos entregados" });
  await expect(entregados.getByText("Pasta")).toBeVisible({ timeout: 15_000 });
  await expect(entregados.getByText("Entregado", { exact: true })).toBeVisible();
  const pendientes = panel.getByRole("list", { name: "Avisos pendientes" });
  await expect(pendientes.getByText("Pasta")).toHaveCount(0);
});
