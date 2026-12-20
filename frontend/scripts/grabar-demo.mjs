/**
 * Graba el vídeo de muestra de Vox de forma reproducible, sin credenciales externas.
 *
 * Requisitos:
 * - Stack local levantado: Proveedor falso en 8787 (scripts/demo/fake_services.py),
 *   stub de Open-Meteo en 8788, backend sin OPENAI_API_KEY en 8000 y frontend
 *   compilado con `vite preview` en 127.0.0.1:4173.
 * - `frontend/node_modules` con @playwright/test y Chromium instalado.
 * - PowerShell con System.Speech (voz SAPI en español) para la locución.
 * - `FFMPEG_BIN` apuntando a un ffmpeg completo con libx264, AAC y libass.
 *
 * Uso:
 *   cd frontend
 *   FFMPEG_BIN=/ruta/a/ffmpeg node scripts/grabar-demo.mjs
 */

import { spawnSync } from "node:child_process";
import {
  copyFileSync,
  existsSync,
  mkdirSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

import { chromium } from "@playwright/test";

const PERFIL_SCRIPT = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(PERFIL_SCRIPT, "..", "..");
const DEMO_DIR = path.join(REPO_ROOT, "docs", "demo");
const VOZ_PS1 = path.join(REPO_ROOT, "scripts", "demo", "generar_voz.ps1");
const FRONTEND_URL = process.env.VOX_FRONTEND_URL ?? "http://127.0.0.1:4173";
const FAKE_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";
const FFMPEG = process.env.FFMPEG_BIN ?? "";

if (!existsSync(VOZ_PS1)) {
  throw new Error(`No existe ${VOZ_PS1}`);
}

const WORK_DIR = path.join(tmpdir(), "vox-demo-build");
const VIDEOS_DIR = path.join(WORK_DIR, "videos");
const VOZ_DIR = path.join(WORK_DIR, "voz");
rmSync(WORK_DIR, { recursive: true, force: true });
mkdirSync(VIDEOS_DIR, { recursive: true });
mkdirSync(VOZ_DIR, { recursive: true });
mkdirSync(DEMO_DIR, { recursive: true });

function requireFfmpeg() {
  if (FFMPEG === "" || !existsSync(FFMPEG)) {
    throw new Error(
      "Define FFMPEG_BIN con la ruta a un ffmpeg completo (libx264, AAC y libass).",
    );
  }
}

function run(comando, args, opciones = {}) {
  const resultado = spawnSync(comando, args, {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
    ...opciones,
  });
  if (resultado.status !== 0) {
    throw new Error(
      `Falló ${comando} ${args.join(" ")}\n${resultado.stdout ?? ""}\n${resultado.stderr ?? ""}`,
    );
  }
  return resultado;
}

function duracionWav(ruta) {
  const buffer = readFileSync(ruta);
  if (buffer.toString("ascii", 0, 4) !== "RIFF" || buffer.toString("ascii", 8, 12) !== "WAVE") {
    throw new Error(`WAV no válido: ${ruta}`);
  }
  let offset = 12;
  let byteRate = 0;
  let dataSize = 0;
  while (offset + 8 <= buffer.length) {
    const id = buffer.toString("ascii", offset, offset + 4);
    const size = buffer.readUInt32LE(offset + 4);
    if (id === "fmt ") {
      byteRate = buffer.readUInt32LE(offset + 16);
    } else if (id === "data") {
      dataSize = size;
      break;
    }
    offset += 8 + size + (size % 2);
  }
  if (byteRate <= 0 || dataSize <= 0) {
    throw new Error(`No se pudo leer la duración de ${ruta}`);
  }
  return dataSize / byteRate;
}

function duracionVideo(ruta) {
  const resultado = spawnSync(FFMPEG, ["-hide_banner", "-i", ruta], {
    encoding: "utf8",
    stdio: ["ignore", "pipe", "pipe"],
  });
  const salida = `${resultado.stdout ?? ""}\n${resultado.stderr ?? ""}`;
  const coincidencia = salida.match(/Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)/);
  if (coincidencia === null) {
    throw new Error(`No se pudo obtener la duración de ${ruta}\n${salida}`);
  }
  return (
    Number(coincidencia[1]) * 3600 + Number(coincidencia[2]) * 60 + Number(coincidencia[3])
  );
}

function sintetizarVoz(id, texto) {
  const textoPath = path.join(VOZ_DIR, `${id}.txt`);
  const wavPath = path.join(VOZ_DIR, `${id}.wav`);
  writeFileSync(textoPath, texto, "utf8");
  run("powershell.exe", [
    "-NoProfile",
    "-ExecutionPolicy",
    "Bypass",
    "-File",
    VOZ_PS1,
    "-TextoPath",
    textoPath,
    "-Salida",
    wavPath,
  ]);
  return { wavPath, duracion: duracionWav(wavPath) };
}

async function guionProveedor(datos) {
  const respuesta = await fetch(`${FAKE_URL}/__script`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(datos),
  });
  if (!respuesta.ok) {
    throw new Error(`POST /__script falló con ${respuesta.status}`);
  }
}

async function esperarBotonHabilitado(page, nombre) {
  const boton = page.getByRole("button", { name: nombre, exact: true });
  await boton.waitFor({ state: "visible", timeout: 20_000 });
  for (let intento = 0; intento < 100; intento += 1) {
    if (await boton.isEnabled()) {
      return boton;
    }
    await page.waitForTimeout(100);
  }
  throw new Error(`El botón «${nombre}» no se habilitó`);
}

async function pulsarParaHablar(page, nombreBoton = "Hablar", ms = 950) {
  const boton = await esperarBotonHabilitado(page, nombreBoton);
  await boton.scrollIntoViewIfNeeded();
  const caja = await boton.boundingBox();
  if (caja === null) {
    throw new Error("El botón de hablar no tiene caja visible");
  }
  await page.mouse.move(caja.x + caja.width / 2, caja.y + caja.height / 2);
  await page.mouse.down();
  await page.waitForTimeout(ms);
  await page.mouse.up();
}

async function esperarTexto(page, texto, timeout = 20_000) {
  await page.getByText(texto, { exact: false }).first().waitFor({ state: "visible", timeout });
}

async function esperarEnEspera(page, texto = "En espera") {
  await page.getByText(texto, { exact: true }).first().waitFor({ state: "visible", timeout: 20_000 });
}

async function esperarCabina(page) {
  await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Vox" }).waitFor({ state: "visible", timeout: 20_000 });
  const botonPulsar = page.getByRole("button", { name: "Pulsar para hablar", exact: true });
  if ((await botonPulsar.count()) > 0) {
    if ((await botonPulsar.getAttribute("aria-pressed")) !== "true") {
      await botonPulsar.click();
    }
  }
  await esperarBotonHabilitado(page, "Hablar");
  await page
    .getByTestId("connection-status")
    .filter({ hasText: "Conectado" })
    .waitFor({ state: "visible", timeout: 20_000 });
}

async function esperarHasta(page, inicio, ms) {
  const restante = inicio + ms - Date.now();
  if (restante > 0) {
    await page.waitForTimeout(restante);
  }
}

async function generarCapturaManosLibres() {
  const ruta = path.join(WORK_DIR, "captura-manos-libres.wav");
  const frases = [
    { texto: "Hola Vox, cuéntame algo interesante.", retrasoMs: 1500 },
    { texto: "Espera, mejor dime qué hora es.", retrasoMs: 8500 },
  ];
  const audios = frases.map((frase, indice) => {
    const textoPath = path.join(WORK_DIR, `captura-${indice}.txt`);
    const wavPath = path.join(WORK_DIR, `captura-${indice}.wav`);
    writeFileSync(textoPath, frase.texto, "utf8");
    run("powershell.exe", [
      "-NoProfile",
      "-ExecutionPolicy",
      "Bypass",
      "-File",
      VOZ_PS1,
      "-TextoPath",
      textoPath,
      "-Salida",
      wavPath,
    ]);
    return { wavPath, retrasoMs: frase.retrasoMs };
  });
  const filtros = audios
    .map(
      (audio, indice) =>
        `[${indice + 1}:a]aresample=16000,volume=3[a${indice}];[a${indice}]adelay=${audio.retrasoMs}[d${indice}]`,
    )
    .join(";");
  const entradas = audios.map((audio) => audio.wavPath);
  const mezcla = audios.map((_, indice) => `[d${indice}]`).join("");
  const salida = `[0:a]${mezcla}amix=inputs=${audios.length + 1}:duration=first:normalize=0[out]`;
  run(FFMPEG, [
    "-y",
    "-hide_banner",
    "-loglevel",
    "error",
    "-f",
    "lavfi",
    "-i",
    "anullsrc=r=16000:cl=mono:d=25",
    ...entradas.flatMap((audio) => ["-i", audio]),
    "-filter_complex",
    `${filtros};${salida}`,
    "-map",
    "[out]",
    "-c:a",
    "pcm_s16le",
    ruta,
  ]);
  return ruta;
}

const ESCENAS = [
  {
    id: "portada",
    narracion:
      "Vox: un asistente de inteligencia artificial por voz, hecho como sistema real de portafolio.",
    async ejecutar({ page }) {
      await page.goto(pathToFileURL(path.join(DEMO_DIR, "portada.html")).href);
      await page.waitForTimeout(500);
    },
  },
  {
    id: "clave",
    narracion:
      "Al entrar, Vox pide tu propia Clave. Es BYOK: la clave viaja por HTTPS, se valida contra el Proveedor y nunca se guarda en el servidor, la base de datos ni los logs. Podemos elegir OpenAI o un Proveedor compatible, ajustar modelos y voces, y decidir si la Clave se recuerda solo en esta pestaña o en el navegador. Escribimos la Clave, pulsamos Validar y continuar, y entramos en la cabina.",
    async ejecutar({ page, inicio }) {
      await page.goto(FRONTEND_URL, { waitUntil: "domcontentloaded" });
      await page
        .getByRole("heading", { name: "Conecta tu Proveedor" })
        .waitFor({ state: "visible", timeout: 20_000 });
      await esperarHasta(page, inicio, 11_500);
      await page.getByText("Modelos", { exact: true }).scrollIntoViewIfNeeded();
      await esperarHasta(page, inicio, 18_500);
      const campoClave = page.getByLabel("Clave", { exact: true });
      await campoClave.scrollIntoViewIfNeeded();
      await page.waitForTimeout(350);
      await campoClave.click();
      await campoClave.pressSequentially("sk-demo-vox", { delay: 75 });
      await page.waitForTimeout(250);
      await page.getByLabel("Este navegador").check();
      await esperarHasta(page, inicio, 22_000);
      await page.getByRole("button", { name: "Validar y continuar" }).click();
      await page.getByRole("heading", { name: "Vox" }).waitFor({ state: "visible", timeout: 20_000 });
      await esperarBotonHabilitado(page, "Hablar");
      await page
        .getByTestId("connection-status")
        .filter({ hasText: "Conectado" })
        .waitFor({ state: "visible", timeout: 20_000 });
    },
  },
  {
    id: "pulsar",
    poster: true,
    narracion:
      "En la cabina, mantenemos pulsado Hablar y preguntamos: ¿Qué hora es? Vox muestra la Transcripción, ejecuta la Herramienta Hora y fecha, piensa y responde en voz alta mientras el texto aparece en streaming. El pipeline completo —voz a texto, modelo de lenguaje y texto a voz— corre en el backend detrás de adaptadores compatibles con OpenAI.",
    async ejecutar({ page }) {
      await guionProveedor({
        transcriptions: ["¿Qué hora es?"],
        chat_replies: [
          {
            tool_calls: [{ id: "call_hora", name: "hora_fecha", arguments: {} }],
          },
          { texto: "Son las diez y media en tu zona horaria.", retraso: 0.08 },
        ],
        extraction_replies: [{ operaciones: [] }],
      });
      await esperarCabina(page);
      await page.waitForTimeout(900);
      await pulsarParaHablar(page, "Hablar", 1100);
      await esperarTexto(page, "¿Qué hora es?");
      const actividad = page.getByRole("list", { name: "Actividad de Herramientas" });
      await actividad.getByText("Hora y fecha").waitFor({ state: "visible", timeout: 20_000 });
      await actividad.getByText("Hecho").waitFor({ state: "visible", timeout: 20_000 });
      await esperarTexto(page, "Son las diez y media en tu zona horaria.");
      await esperarEnEspera(page);
    },
  },
  {
    id: "manos-libres",
    narracion:
      "Con Manos libres, el detector de voz sabe cuándo empezamos a hablar y cuándo terminamos, tras el Silencio de cierre, que podemos ajustar. Si hablamos mientras Vox responde, se activa la Interrupción: el audio se corta al instante, lo que Vox alcanzó a decir se guarda como Turno interrumpido y nuestra nueva frase se procesa como un Turno nuevo.",
    async ejecutar({ page }) {
      await guionProveedor({
        transcriptions: ["Cuéntame algo interesante", "Espera, dime qué hora es"],
        chat_replies: [
          {
            texto:
              "Claro que sí. Voy a contarte algo. Es una historia larga. Para que puedas interrumpirme.",
            retraso: 0.25,
          },
          { texto: "Claro, son las diez y media." },
        ],
        extraction_replies: [{ operaciones: [] }, { operaciones: [] }],
      });
      await esperarCabina(page);
      await page.waitForTimeout(500);
      await page.getByRole("button", { name: "Manos libres", exact: true }).click();
      await esperarTexto(page, "Cuéntame algo interesante", 25_000);
      await esperarTexto(page, "Espera, dime qué hora es", 25_000);
      await esperarTexto(page, "Claro, son las diez y media.", 25_000);
      await esperarEnEspera(page);
    },
  },
  {
    id: "herramientas",
    narracion:
      "Vox usa Herramientas reales: consulta el clima con Open-Meteo, abre una web en una pestaña nueva validando la URL, y crea Temporizadores o Recordatorios. En un mismo Turno el modelo puede encadenar varias llamadas; la interfaz muestra cada Herramienta en tiempo real, y cuando vence un Temporizador recibimos un toast y un aviso en voz alta.",
    async ejecutar({ page }) {
      await guionProveedor({
        transcriptions: [
          "¿Qué tiempo hace en Madrid? Abre ejemplo punto com",
          "Pon un temporizador de cinco segundos",
        ],
        chat_replies: [
          {
            tool_calls: [
              { id: "call_clima", name: "clima", arguments: { ciudad: "Madrid" } },
              {
                id: "call_abrir",
                name: "abrir_web",
                arguments: { url: "https://example.com" },
              },
            ],
          },
          {
            texto:
              "En Madrid hay 14,5 grados y está parcialmente nublado. He abierto el enlace.",
          },
          {
            tool_calls: [
              {
                id: "call_timer",
                name: "temporizador",
                arguments: { accion: "crear", duracion_segundos: 5, etiqueta: "Pasta" },
              },
            ],
          },
          { texto: "Temporizador de cinco segundos en marcha." },
        ],
        extraction_replies: [{ operaciones: [] }, { operaciones: [] }],
      });
      await esperarCabina(page);
      await page.waitForTimeout(700);
      await pulsarParaHablar(page, "Hablar", 1100);
      await esperarTexto(page, "¿Qué tiempo hace en Madrid? Abre ejemplo punto com");
      const actividad = page.getByRole("list", { name: "Actividad de Herramientas" });
      await actividad.getByText("Clima").waitFor({ state: "visible", timeout: 20_000 });
      await actividad.getByText("Abrir web").waitFor({ state: "visible", timeout: 20_000 });
      const tarjeta = page.getByRole("region", { name: "Acción de navegador" });
      await tarjeta.waitFor({ state: "visible", timeout: 20_000 });
      await esperarTexto(page, "En Madrid hay 14,5 grados y está parcialmente nublado.");
      await esperarEnEspera(page);
      await page.waitForTimeout(500);
      await pulsarParaHablar(page, "Hablar", 1000);
      await esperarTexto(page, "Pon un temporizador de cinco segundos");
      await esperarTexto(page, "Temporizador de cinco segundos en marcha.");
      await esperarEnEspera(page);
      const toast = page.getByRole("alert").filter({ hasText: "Pasta" });
      await toast.waitFor({ state: "visible", timeout: 20_000 });
      await page.waitForTimeout(1200);
    },
  },
  {
    id: "memoria",
    narracion:
      "La Memoria es por Perfil y sobrevive entre sesiones. Después de cada Turno, Vox extrae Recuerdos con embeddings en pgvector y los usa en conversaciones futuras; también guarda Notas y Listas. En el Panel de memoria vemos los Recuerdos, las Conversaciones con sus Turnos, las Notas, las Listas y los Avisos, y podemos editarlos, exportar toda la Memoria en JSON o borrarla con confirmación.",
    async ejecutar({ page }) {
      await guionProveedor({
        transcriptions: [
          "Recuerda que me llamo Ana, apunta que la wifi es Vox2026 y añade leche a la lista de la compra",
        ],
        chat_replies: [
          {
            tool_calls: [
              {
                id: "call_recuerdo",
                name: "recuerdo",
                arguments: { accion: "guardar", contenido: "El Usuario se llama Ana" },
              },
              {
                id: "call_nota",
                name: "notas",
                arguments: { accion: "crear", contenido: "La wifi es Vox2026" },
              },
              {
                id: "call_lista",
                name: "listas",
                arguments: { accion: "crear", nombre: "Lista de la compra" },
              },
              {
                id: "call_item",
                name: "listas",
                arguments: {
                  accion: "anadir",
                  nombre: "Lista de la compra",
                  texto: "leche",
                },
              },
            ],
          },
          { texto: "Lo recordaré y lo he apuntado todo." },
        ],
        extraction_replies: [{ operaciones: [] }],
      });
      await esperarCabina(page);
      await page.waitForTimeout(700);
      await pulsarParaHablar(page, "Hablar", 1100);
      await esperarTexto(page, "Lo recordaré y lo he apuntado todo.");
      await esperarEnEspera(page);
      await page.waitForTimeout(600);
      await page.getByRole("button", { name: "Panel de memoria" }).click();
      const panel = page.getByRole("dialog", { name: "Panel de memoria" });
      await panel.waitFor({ state: "visible", timeout: 20_000 });
      await panel
        .getByRole("list", { name: "Recuerdos del Perfil" })
        .getByText("El Usuario se llama Ana")
        .waitFor({ state: "visible", timeout: 20_000 });
      await page.waitForTimeout(900);
      await panel.getByRole("tab", { name: "Conversaciones" }).click();
      await panel.getByRole("button", { name: "Ver Turnos" }).first().click();
      await panel.getByRole("list", { name: /Turnos de/ }).first().waitFor({ state: "visible", timeout: 20_000 });
      await page.waitForTimeout(1200);
      await panel.getByRole("tab", { name: "Notas" }).click();
      await panel.getByText("La wifi es Vox2026").waitFor({ state: "visible", timeout: 20_000 });
      await page.waitForTimeout(900);
      await panel.getByRole("tab", { name: "Listas" }).click();
      await panel
        .getByRole("list", { name: "Listas del Perfil" })
        .getByText("leche")
        .waitFor({ state: "visible", timeout: 20_000 });
      await page.waitForTimeout(900);
      await panel.getByRole("tab", { name: "Avisos" }).click();
      await panel
        .getByRole("list", { name: "Avisos entregados" })
        .getByText("Pasta")
        .waitFor({ state: "visible", timeout: 20_000 });
      await page.waitForTimeout(1000);
      await panel.getByRole("tab", { name: "Recuerdos" }).click();
      await page.waitForTimeout(900);
    },
  },
  {
    id: "idioma",
    narracion:
      "El idioma de conversación es independiente del idioma de la interfaz. Cambiamos la interfaz a inglés y la conversación a inglés: Vox escuchará con el idioma correcto y responderá con la voz configurada para ese idioma.",
    async ejecutar({ page }) {
      await guionProveedor({
        transcriptions: ["Hello Vox"],
        chat_replies: [{ texto: "Hello! I am Vox." }],
        extraction_replies: [{ operaciones: [] }],
      });
      await esperarCabina(page);
      await page.waitForTimeout(600);
      await page
        .getByRole("group", { name: "Idioma de conversación" })
        .getByRole("button", { name: "Conversación en inglés" })
        .click();
      await page.waitForTimeout(600);
      await page.getByRole("button", { name: "Cambiar a inglés" }).click();
      await esperarEnEspera(page, "Idle");
      await page.waitForTimeout(700);
      await pulsarParaHablar(page, "Talk", 850);
      await esperarTexto(page, "Hello Vox");
      await esperarTexto(page, "Hello! I am Vox.");
      await esperarEnEspera(page, "Idle");
    },
  },
  {
    id: "arquitectura",
    narracion:
      "La arquitectura separa el frontend React y el backend FastAPI. El navegador captura el audio, detecta la Interrupción y reproduce la respuesta; el backend orquesta STT, modelo, Herramientas y TTS con la Clave del Usuario, guarda la Memoria en PostgreSQL con pgvector y nunca persiste la Clave. Docker Compose levanta todo en local, y GitHub Actions valida lint, tipos, pruebas, E2E y la build de imágenes en cada cambio. El código, el guion y este vídeo reproducible están en el repositorio.",
    async ejecutar({ page }) {
      await page.goto(pathToFileURL(path.join(DEMO_DIR, "arquitectura.html")).href);
      await page.waitForTimeout(500);
    },
  },
];

function partirEnFrases(texto) {
  return texto
    .split(/(?<=[.!?…])\s+/u)
    .map((frase) => frase.trim())
    .filter((frase) => frase !== "");
}

function envolverTexto(texto, maxCaracteres = 74) {
  const palabras = texto.split(/\s+/u);
  const lineas = [];
  let linea = "";
  for (const palabra of palabras) {
    const candidata = linea === "" ? palabra : `${linea} ${palabra}`;
    if (candidata.length > maxCaracteres && linea !== "") {
      lineas.push(linea);
      linea = palabra;
    } else {
      linea = candidata;
    }
  }
  if (linea !== "") {
    lineas.push(linea);
  }
  return lineas;
}

function dividirEnCues(texto, maxCaracteres = 150) {
  const cues = [];
  for (const frase of partirEnFrases(texto)) {
    if (frase.length <= maxCaracteres) {
      cues.push(frase);
      continue;
    }
    const palabras = frase.split(/\s+/u);
    const partes = Math.ceil(frase.length / maxCaracteres);
    const objetivo = Math.ceil(frase.length / partes);
    let actual = "";
    for (const palabra of palabras) {
      const candidata = actual === "" ? palabra : `${actual} ${palabra}`;
      if (actual !== "" && candidata.length > objetivo) {
        cues.push(actual);
        actual = palabra;
      } else {
        actual = candidata;
      }
    }
    if (actual !== "") {
      cues.push(actual);
    }
  }
  return cues;
}

function formatearTiempo(segundos, separadorMs) {
  const totalMs = Math.max(0, Math.round(segundos * 1000));
  const horas = Math.floor(totalMs / 3_600_000);
  const minutos = Math.floor((totalMs % 3_600_000) / 60_000);
  const segs = Math.floor((totalMs % 60_000) / 1000);
  const ms = totalMs % 1000;
  const dos = (valor) => String(valor).padStart(2, "0");
  const tres = (valor) => String(valor).padStart(3, "0");
  return `${dos(horas)}:${dos(minutos)}:${dos(segs)}${separadorMs}${tres(ms)}`;
}

function generarSubtitulos(timeline) {
  const cues = [];
  let inicioEscena = 0;
  for (const escena of timeline) {
    const cuesTexto = dividirEnCues(escena.narracion);
    const totalCaracteres = cuesTexto.reduce((total, cue) => total + cue.length, 0);
    const duracionNarracion = Math.min(
      escena.duracionVideo - 0.3,
      Math.max(1, escena.duracionNarracion + 0.35),
    );
    let cursor = 0;
    for (const cue of cuesTexto) {
      const inicio = inicioEscena + (cursor / totalCaracteres) * duracionNarracion;
      cursor += cue.length;
      const fin = inicioEscena + (cursor / totalCaracteres) * duracionNarracion;
      cues.push({ inicio, fin, texto: envolverTexto(cue).join("\n") });
    }
    inicioEscena += escena.duracionVideo;
  }
  return cues;
}

function escribirSrt(cues, ruta) {
  const bloques = cues.map((cue, indice) => {
    return `${indice + 1}\n${formatearTiempo(cue.inicio, ",")} --> ${formatearTiempo(cue.fin, ",")}\n${cue.texto}\n`;
  });
  writeFileSync(ruta, bloques.join("\n"), "utf8");
}

function escribirVtt(cues, ruta) {
  const bloques = cues.map((cue) => {
    return `${formatearTiempo(cue.inicio, ".")} --> ${formatearTiempo(cue.fin, ".")}\n${cue.texto}\n`;
  });
  writeFileSync(ruta, `WEBVTT\n\n${bloques.join("\n")}`, "utf8");
}

async function main() {
  requireFfmpeg();
  console.log("Generando locución con SAPI…");
  for (const escena of ESCENAS) {
    const { wavPath, duracion } = sintetizarVoz(escena.id, escena.narracion);
    escena.wavPath = wavPath;
    escena.duracionNarracion = duracion;
    console.log(`  ${escena.id}: ${duracion.toFixed(1)} s`);
  }

  const capturaManosLibres = await generarCapturaManosLibres();

  console.log("Grabando escenas con Playwright…");
  const browser = await chromium.launch({
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${capturaManosLibres}`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
  const context = await browser.newContext({
    viewport: { width: 1280, height: 720 },
    deviceScaleFactor: 1,
    locale: "es-ES",
    recordVideo: { dir: VIDEOS_DIR, size: { width: 1280, height: 720 } },
  });
  await context.addInitScript(() => {
    // Simula un navegador que bloquea la apertura automática para mostrar la tarjeta con enlace.
    window.open = () => null;
  });

  const timeline = [];
  try {
    for (const escena of ESCENAS) {
      console.log(`  Escena ${escena.id}…`);
      const page = await context.newPage();
      const video = page.video();
      const inicio = Date.now();
      await escena.ejecutar({ page, inicio });
      const minimoMs = Math.ceil(escena.duracionNarracion * 1000 + 1500);
      const transcurrido = Date.now() - inicio;
      if (transcurrido < minimoMs) {
        await page.waitForTimeout(minimoMs - transcurrido);
      }
      if (escena.poster === true) {
        await page.screenshot({
          path: path.join(DEMO_DIR, "vox-demo-poster.png"),
          fullPage: false,
        });
      }
      await page.close();
      const videoPath = await video.path();
      const duracionGrabada = duracionVideo(videoPath);
      console.log(`    vídeo ${duracionGrabada.toFixed(1)} s`);
      timeline.push({
        id: escena.id,
        videoPath,
        wavPath: escena.wavPath,
        narracion: escena.narracion,
        duracionNarracion: escena.duracionNarracion,
        duracionVideo: duracionGrabada,
      });
    }
  } finally {
    await context.close();
    await browser.close();
  }

  console.log("Montando vídeo con narración y subtítulos…");
  const escenasNormalizadas = [];
  for (const escena of timeline) {
    const extend = Math.max(0, escena.duracionNarracion + 0.5 - escena.duracionVideo);
    const duracionFinal = escena.duracionVideo + extend;
    const filtroVideo =
      extend > 0
        ? `[0:v]scale=1280:720:flags=lanczos,fps=25,format=yuv420p,tpad=stop_mode=clone:stop_duration=${extend.toFixed(3)}[v]`
        : "[0:v]scale=1280:720:flags=lanczos,fps=25,format=yuv420p[v]";
    const filtroAudio = "[1:a]aresample=48000,apad[a]";
    const salida = path.join(WORK_DIR, `escena-${escena.id}.mp4`);
    run(FFMPEG, [
      "-y",
      "-hide_banner",
      "-loglevel",
      "error",
      "-i",
      escena.videoPath,
      "-i",
      escena.wavPath,
      "-filter_complex",
      `${filtroVideo};${filtroAudio}`,
      "-map",
      "[v]",
      "-map",
      "[a]",
      "-t",
      duracionFinal.toFixed(3),
      "-c:v",
      "libx264",
      "-preset",
      "veryfast",
      "-crf",
      "26",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "aac",
      "-b:a",
      "128k",
      "-ar",
      "48000",
      "-ac",
      "1",
      salida,
    ]);
    escenasNormalizadas.push({ ...escena, salida, duracionVideo: duracionFinal });
  }

  const listaConcat = path.join(WORK_DIR, "lista.txt");
  writeFileSync(
    listaConcat,
    escenasNormalizadas.map((escena) => `file '${escena.salida.replaceAll("'", "'\\''")}'`).join("\n"),
    "utf8",
  );
  const unido = path.join(WORK_DIR, "unido.mp4");
  run(FFMPEG, [
    "-y",
    "-hide_banner",
    "-loglevel",
    "error",
    "-f",
    "concat",
    "-safe",
    "0",
    "-i",
    listaConcat,
    "-c",
    "copy",
    unido,
  ]);

  const cues = generarSubtitulos(escenasNormalizadas);
  const srtPath = path.join(DEMO_DIR, "vox-demo.es.srt");
  const vttPath = path.join(DEMO_DIR, "vox-demo.es.vtt");
  escribirSrt(cues, srtPath);
  escribirVtt(cues, vttPath);
  copyFileSync(srtPath, path.join(WORK_DIR, "subtitulos.srt"));

  const finalPath = path.join(DEMO_DIR, "vox-demo.mp4");
  run(
    FFMPEG,
    [
      "-y",
      "-hide_banner",
      "-loglevel",
      "error",
      "-i",
      unido,
      "-vf",
      "subtitles=subtitulos.srt:force_style='FontName=Segoe UI,FontSize=9,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BackColour=&H80000000,BorderStyle=3,Outline=0,Shadow=0,MarginV=9,Alignment=2,WrapStyle=0'",
      "-c:v",
      "libx264",
      "-preset",
      "medium",
      "-crf",
      "25",
      "-pix_fmt",
      "yuv420p",
      "-c:a",
      "copy",
      "-movflags",
      "+faststart",
      finalPath,
    ],
    { cwd: WORK_DIR },
  );

  const duracionFinal = duracionVideo(finalPath);
  const tamanoMb = (statSync(finalPath).size / (1024 * 1024)).toFixed(2);
  console.log(`Vídeo final: ${finalPath}`);
  console.log(`Duración: ${duracionFinal.toFixed(1)} s (${formatearTiempo(duracionFinal, ".")}), ${tamanoMb} MB`);
  console.log(`Subtítulos: ${vttPath} y ${srtPath}`);
  console.log(`Escenas: ${escenasNormalizadas.map((e) => `${e.id}=${e.duracionVideo.toFixed(1)}s`).join(", ")}`);
}

await main();
