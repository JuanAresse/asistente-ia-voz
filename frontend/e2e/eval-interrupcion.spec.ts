import { execSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";

import {
  chromium,
  expect,
  test,
  type APIRequestContext,
  type Browser,
  type Page,
} from "@playwright/test";

const FAKE_PROVIDER_URL = process.env.VOX_FAKE_PROVIDER_URL ?? "http://127.0.0.1:8787";
const E2E_URL = process.env.VOX_E2E_URL ?? "http://127.0.0.1:4173";
const AQUI = path.dirname(fileURLToPath(import.meta.url));
const RAIZ_REPO = path.resolve(AQUI, "..", "..");
const RUTA_BANCO = path.join(RAIZ_REPO, "backend", "evals", "bancos", "interrupcion.json");
const MS_FRAME = 32;
const UMBRAL_RMS = 0.01;
const TOLERANCIA_CIERRE_MS = 200;
const FASES_VALIDAS = new Set(["En espera", "Escuchando", "Pensando", "Hablando"]);

type Intervalo = { tipo: string; inicio_ms: number; fin_ms: number };
type TramoVoz = { inicio_ms: number; fin_ms: number };
type Etiquetas = {
  id: string;
  formato: { duracion_ms: number };
  intervalos: Intervalo[];
  tramos_voz: TramoVoz[];
};
type FixtureBanco = {
  wav: string;
  etiquetas: string;
  wav_sha256: string;
  etiquetas_sha256: string;
};
type RespuestaChatGuion = {
  texto?: string;
  retraso?: number;
  piezas?: string[];
  tool_calls?: unknown[];
};
type GuionFake = {
  transcriptions?: string[];
  chat_replies?: RespuestaChatGuion[];
  extraction_replies?: unknown[];
  speech_seconds?: number;
  [clave: string]: unknown;
};
type UltimoTurnoEsperado = { texto_usuario: string; texto_asistente: string };
type ContextoSiguiente = {
  texto_usuario: string;
  texto_asistente: string;
  mensajes_previos_contienen: string[];
};
type TurnoInterrumpidoEsperado = {
  texto_usuario: string;
  texto_asistente_contiene?: string;
  texto_alcanzado_no_vacio: boolean;
};
type Esperado = {
  tipo: "manos_libres" | "voz_en_ingles" | "sin_voz" | "voz_corta" | "interrupcion";
  activaciones_vad: number;
  envios: number;
  envio_respeta_cierre?: boolean;
  turnos_completados_min?: number;
  turnos_completados_max?: number;
  ultimo_turno?: UltimoTurnoEsperado;
  fn_documentado?: boolean;
  fase_interrupcion?: "hablando" | "pensando";
  audio_iniciado?: boolean;
  audio_detenido?: boolean | null;
  persistido_interrumpido?: boolean;
  turno_interrumpido?: TurnoInterrumpidoEsperado;
  contexto_siguiente?: ContextoSiguiente;
};
type CasoBanco = {
  id: string;
  categoria: string;
  idioma?: "es" | "en";
  enunciado: string;
  fixture: string;
  modo: string;
  silencio_cierre_ms: number;
  guion_fake: GuionFake;
  esperado: Esperado;
  notas?: string;
};
type Banco = {
  schema_version: number;
  banco: string;
  version: number;
  n: number;
  descripcion: string;
  fixtures: Record<string, FixtureBanco>;
  casos: CasoBanco[];
  manifiesto: { algoritmo: string; sha256: string; n_casos: number; categorias: string[] };
};

type FrameEval = { i: number; t: number; rms: number };
type EventoFase = { t: number; texto: string };
type EventoFuente = { t: number; tipo: "start" | "stop"; id: number | null; dur: number | null };
type EventoWsSalida = { t: number; type: string; mime?: string; bytes?: number };
type EventoWsEntrada = {
  t: number;
  type: string;
  turno_id?: string;
  conversacion_id?: string;
  status?: string;
  text?: string;
  delta?: string;
  seq?: number;
  code?: string;
};
type RegistroEval = {
  inicio: number;
  frames: FrameEval[];
  wsOut: EventoWsSalida[];
  wsIn: EventoWsEntrada[];
  fases: EventoFase[];
  fuente: EventoFuente[];
  errores: string[];
};

type PeticionFake = {
  method?: string;
  path?: string;
  json?: unknown;
};
type TurnoApi = {
  id: string;
  orden: number;
  texto_usuario: string;
  texto_asistente: string;
  estado: string;
};
type ConversacionApi = {
  idioma: string;
  turnos: TurnoApi[];
};
type ConsultaConversacion = {
  conversaciones: Array<{ id: string }>;
  conversacion: ConversacionApi | null;
};

type ResultadoEscenario = {
  id: string;
  categoria: string;
  enunciado: string;
  fixture: string;
  silencio_cierre_ms: number;
  passed: boolean;
  errores: string[];
  observado: Record<string, unknown>;
  metricas: {
    deteccion_inicio_ms: number[];
    envio_fin_voz_ms: number[];
  };
};

type ResumenLatencia = { n: number; p50: number | null; p95: number | null };

function esObjeto(valor: unknown): valor is Record<string, unknown> {
  return valor !== null && typeof valor === "object" && !Array.isArray(valor);
}

function redondear(valor: number, decimales = 2): number {
  const factor = 10 ** decimales;
  return Math.round(valor * factor) / factor;
}

function leerJson<T>(ruta: string): T {
  return JSON.parse(fs.readFileSync(ruta, "utf8")) as T;
}

function ordenarClaves(valor: unknown): unknown {
  if (Array.isArray(valor)) {
    return valor.map(ordenarClaves);
  }
  if (esObjeto(valor)) {
    const salida: Record<string, unknown> = {};
    for (const clave of Object.keys(valor).sort()) {
      salida[clave] = ordenarClaves(valor[clave]);
    }
    return salida;
  }
  return valor;
}

function sha256Banco(banco: Banco): string {
  const sinManifiesto: Record<string, unknown> = { ...banco };
  delete sinManifiesto.manifiesto;
  const canonico = JSON.stringify(ordenarClaves(sinManifiesto));
  return createHash("sha256").update(canonico, "utf8").digest("hex");
}

function cargarBanco(): Banco {
  const banco = leerJson<Banco>(RUTA_BANCO);
  expect(banco.schema_version).toBe(1);
  expect(banco.banco).toBe("interrupcion");
  expect(banco.n).toBe(banco.casos.length);
  expect(banco.manifiesto.algoritmo).toBe("sha256");
  expect(sha256Banco(banco)).toBe(banco.manifiesto.sha256);
  expect(banco.manifiesto.n_casos).toBe(banco.casos.length);
  return banco;
}

function cargarEtiquetas(banco: Banco, caso: CasoBanco): Etiquetas {
  const fixture = banco.fixtures[caso.fixture];
  if (fixture === undefined) {
    throw new Error(`Fixture desconocido en el banco: ${caso.fixture}`);
  }
  return leerJson<Etiquetas>(path.join(RAIZ_REPO, fixture.etiquetas));
}

async function guionizar(request: APIRequestContext, guion: Record<string, unknown>): Promise<void> {
  const respuesta = await request.post(`${FAKE_PROVIDER_URL}/__script`, { data: guion });
  expect(respuesta.ok()).toBe(true);
}

async function vaciarPeticiones(request: APIRequestContext): Promise<void> {
  const respuesta = await request.post(`${FAKE_PROVIDER_URL}/__peticiones`, {
    data: { vaciar: true },
  });
  expect(respuesta.ok()).toBe(true);
}

async function obtenerPeticiones(
  request: APIRequestContext,
  ruta: string,
): Promise<PeticionFake[]> {
  const respuesta = await request.post(`${FAKE_PROVIDER_URL}/__peticiones`, {
    data: { ruta },
  });
  expect(respuesta.ok()).toBe(true);
  const cuerpo = (await respuesta.json()) as { peticiones?: PeticionFake[] };
  return cuerpo.peticiones ?? [];
}

async function consultarConversacion(
  request: APIRequestContext,
  perfilId: string,
): Promise<ConsultaConversacion> {
  const headers = { "X-Vox-Profile": perfilId };
  const listaResp = await request.get(`${E2E_URL}/api/conversations`, { headers });
  if (!listaResp.ok()) {
    return { conversaciones: [], conversacion: null };
  }
  const lista = (await listaResp.json()) as Array<{ id: string }>;
  const primera = lista[0];
  if (primera === undefined) {
    return { conversaciones: [], conversacion: null };
  }
  const detalleResp = await request.get(`${E2E_URL}/api/conversations/${primera.id}`, {
    headers,
  });
  if (!detalleResp.ok()) {
    return { conversaciones: lista, conversacion: null };
  }
  const detalle = (await detalleResp.json()) as ConversacionApi;
  return { conversaciones: lista, conversacion: detalle };
}

async function esperarConversacion(
  request: APIRequestContext,
  perfilId: string,
  predicado: (consulta: ConsultaConversacion) => boolean,
  timeoutMs = 6000,
): Promise<ConsultaConversacion> {
  const limite = Date.now() + timeoutMs;
  let ultima: ConsultaConversacion = { conversaciones: [], conversacion: null };
  while (Date.now() < limite) {
    ultima = await consultarConversacion(request, perfilId);
    if (predicado(ultima)) {
      return ultima;
    }
    await new Promise((resolver) => setTimeout(resolver, 100));
  }
  return ultima;
}

function instrumentar(cfg: { silencioCierreMs: number; idioma: string }): void {
  try {
    window.localStorage.setItem(
      "vox.preferencias.voz",
      JSON.stringify({ modo: "pulsar_para_hablar", silencioCierreMs: cfg.silencioCierreMs }),
    );
    window.localStorage.setItem("vox.idioma", "es");
    window.localStorage.setItem("vox.idioma_conversacion", cfg.idioma);
  } catch {
    // Sin almacenamiento disponible: el arnés fallará en la verificación de preferencias.
  }
  const registro: RegistroEval = {
    inicio: performance.now(),
    frames: [],
    wsOut: [],
    wsIn: [],
    fases: [],
    fuente: [],
    errores: [],
  };
  (window as unknown as { __voxEval: RegistroEval }).__voxEval = registro;

  try {
    const Original = window.AudioWorkletNode;
    const ProxyAWN = new Proxy(Original, {
      construct(target, args) {
        const nodo = Reflect.construct(target, args) as AudioWorkletNode;
        const puerto = nodo.port;
        const descriptor = Object.getOwnPropertyDescriptor(MessagePort.prototype, "onmessage");
        let manejador: ((evento: MessageEvent) => void) | null = null;
        Object.defineProperty(puerto, "onmessage", {
          configurable: true,
          get() {
            return manejador;
          },
          set(fn: ((evento: MessageEvent) => void) | null) {
            manejador = fn;
            if (descriptor?.set === undefined) {
              return;
            }
            descriptor.set.call(puerto, (evento: MessageEvent) => {
              const dato: unknown = evento.data;
              if (dato instanceof Float32Array) {
                let suma = 0;
                for (let k = 0; k < dato.length; k += 1) {
                  suma += dato[k] * dato[k];
                }
                const rms = Math.sqrt(suma / dato.length);
                registro.frames.push({
                  i: registro.frames.length,
                  t: performance.now(),
                  rms: Math.round(rms * 10000) / 10000,
                });
              }
              if (typeof manejador === "function") {
                manejador(evento);
              }
            });
          },
        });
        return nodo;
      },
    });
    (window as unknown as { AudioWorkletNode: typeof AudioWorkletNode }).AudioWorkletNode =
      ProxyAWN;
  } catch (error) {
    registro.errores.push(`audioworklet:${String(error)}`);
  }

  try {
    const OriginalWS = window.WebSocket;
    const parsear = (dato: unknown): Record<string, unknown> | null => {
      if (typeof dato !== "string") {
        return null;
      }
      try {
        const valor: unknown = JSON.parse(dato);
        return valor !== null && typeof valor === "object" && !Array.isArray(valor)
          ? (valor as Record<string, unknown>)
          : null;
      } catch {
        return null;
      }
    };
    class EvalWebSocket extends OriginalWS {
      constructor(url: string | URL, protocols?: string | string[]) {
        if (protocols === undefined) {
          super(url);
        } else {
          super(url, protocols);
        }
        this.addEventListener("message", (evento) => {
          if (typeof evento.data !== "string") {
            return;
          }
          const mensaje = parsear(evento.data);
          if (mensaje === null) {
            return;
          }
          const entrada: EventoWsEntrada = {
            t: performance.now(),
            type: typeof mensaje.type === "string" ? mensaje.type : "",
          };
          if (typeof mensaje.turno_id === "string") {
            entrada.turno_id = mensaje.turno_id;
          }
          if (typeof mensaje.conversacion_id === "string") {
            entrada.conversacion_id = mensaje.conversacion_id;
          }
          if (typeof mensaje.status === "string") {
            entrada.status = mensaje.status;
          }
          if (typeof mensaje.text === "string") {
            entrada.text = mensaje.text;
          }
          if (typeof mensaje.delta === "string") {
            entrada.delta = mensaje.delta;
          }
          if (typeof mensaje.seq === "number") {
            entrada.seq = mensaje.seq;
          }
          if (typeof mensaje.code === "string") {
            entrada.code = mensaje.code;
          }
          registro.wsIn.push(entrada);
        });
      }

      send(dato: string | ArrayBufferLike | Blob | ArrayBufferView): void {
        if (typeof dato === "string") {
          const mensaje = parsear(dato);
          const salida: EventoWsSalida = {
            t: performance.now(),
            type: typeof mensaje?.type === "string" ? mensaje.type : "texto",
          };
          if (typeof mensaje?.mime === "string") {
            salida.mime = mensaje.mime;
          }
          registro.wsOut.push(salida);
        } else {
          let bytes = 0;
          if (dato instanceof ArrayBuffer) {
            bytes = dato.byteLength;
          } else if (ArrayBuffer.isView(dato)) {
            bytes = dato.byteLength;
          } else if (typeof Blob !== "undefined" && dato instanceof Blob) {
            bytes = dato.size;
          }
          registro.wsOut.push({ t: performance.now(), type: "binario", bytes });
        }
        super.send(dato);
      }
    }
    (window as unknown as { WebSocket: typeof WebSocket }).WebSocket =
      EvalWebSocket as unknown as typeof WebSocket;
  } catch (error) {
    registro.errores.push(`websocket:${String(error)}`);
  }

  try {
    const proto = AudioBufferSourceNode.prototype;
    const startOriginal = proto.start;
    const stopOriginal = proto.stop;
    let secuencia = 0;
    proto.start = function (
      this: AudioBufferSourceNode,
      ...args: Parameters<AudioBufferSourceNode["start"]>
    ) {
      const nodo = this as AudioBufferSourceNode & { __voxEvalId?: number };
      const id = ++secuencia;
      nodo.__voxEvalId = id;
      registro.fuente.push({
        t: performance.now(),
        tipo: "start",
        id,
        dur: nodo.buffer?.duration ?? null,
      });
      return startOriginal.apply(this, args);
    } as typeof proto.start;
    proto.stop = function (
      this: AudioBufferSourceNode,
      ...args: Parameters<AudioBufferSourceNode["stop"]>
    ) {
      const nodo = this as AudioBufferSourceNode & { __voxEvalId?: number };
      registro.fuente.push({
        t: performance.now(),
        tipo: "stop",
        id: nodo.__voxEvalId ?? null,
        dur: null,
      });
      return stopOriginal.apply(this, args);
    } as typeof proto.stop;
  } catch (error) {
    registro.errores.push(`reproductor:${String(error)}`);
  }

  try {
    let ultimo = "";
    const leerFase = (): string =>
      document.querySelector('main [role="status"]')?.textContent?.trim() ?? "";
    const observador = new MutationObserver(() => {
      const texto = leerFase();
      if (texto !== "" && texto !== ultimo) {
        ultimo = texto;
        registro.fases.push({ t: performance.now(), texto });
      }
    });
    observador.observe(document, { childList: true, subtree: true, characterData: true });
  } catch (error) {
    registro.errores.push(`fases:${String(error)}`);
  }
}

async function precalentarCaptura(page: Page): Promise<void> {
  await page.evaluate(async () => {
    const recursos = [
      "/worklets/captura-pcm.worklet.js",
      "/models/silero_vad.onnx",
      "/ort/ort-wasm-simd-threaded.wasm",
      "/ort/ort-wasm-simd-threaded.mjs",
    ];
    for (const recurso of recursos) {
      try {
        await fetch(recurso);
      } catch {
        // El worker reportará el error de carga si falta algún recurso.
      }
    }
    try {
      const contexto = new AudioContext();
      if (contexto.state === "suspended") {
        await contexto.resume().catch(() => undefined);
      }
      await contexto.audioWorklet.addModule("/worklets/captura-pcm.worklet.js");
      await contexto.close().catch(() => undefined);
    } catch {
      // Sin precalentamiento de AudioWorklet: la app lo intentará al activar Manos libres.
    }
  });
}

async function abrirNavegador(rutaWav: string): Promise<Browser> {
  return chromium.launch({
    args: [
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--use-file-for-fake-audio-capture=${rutaWav}%noloop`,
      "--autoplay-policy=no-user-gesture-required",
    ],
  });
}

async function esperarFinEscenario(
  page: Page,
  caso: CasoBanco,
  etiquetas: Etiquetas,
): Promise<void> {
  const tipo = caso.esperado.tipo;
  if (tipo === "sin_voz" || tipo === "voz_corta") {
    const objetivoMs = etiquetas.formato.duracion_ms + 1000;
    await page.waitForFunction(
      (ms) => {
        const registro = (window as unknown as { __voxEval?: RegistroEval }).__voxEval;
        return registro !== undefined && registro.frames.length * 32 >= ms;
      },
      objetivoMs,
      { timeout: 20_000, polling: 50 },
    );
    await page.waitForTimeout(300);
    return;
  }
  if (tipo === "interrupcion") {
    await page.waitForFunction(
      () => {
        const registro = (window as unknown as { __voxEval?: RegistroEval }).__voxEval;
        if (registro === undefined) {
          return false;
        }
        const completados = registro.wsIn.filter(
          (m) => m.type === "assistant.done" && m.status === "completado",
        ).length;
        const interrumpidos = registro.wsIn.filter(
          (m) => m.type === "assistant.done" && m.status === "interrumpido",
        ).length;
        const envios = registro.wsOut.filter((m) => m.type === "utterance").length;
        return completados >= 1 && interrumpidos >= 1 && envios >= 2;
      },
      undefined,
      { timeout: 35_000, polling: 50 },
    );
    await page.waitForTimeout(300);
    return;
  }
  const minCompletados = caso.esperado.turnos_completados_min ?? 1;
  const enviosEsperados = caso.esperado.envios;
  await page.waitForFunction(
    ({ minimo, envios }) => {
      const registro = (window as unknown as { __voxEval?: RegistroEval }).__voxEval;
      if (registro === undefined) {
        return false;
      }
      const completados = registro.wsIn.filter(
        (m) => m.type === "assistant.done" && m.status === "completado",
      ).length;
      const enviados = registro.wsOut.filter((m) => m.type === "utterance").length;
      const ultimaFase =
        registro.fases.length > 0 ? registro.fases[registro.fases.length - 1]?.texto : "";
      return completados >= minimo && enviados >= envios && ultimaFase === "En espera";
    },
    { minimo: minCompletados, envios: enviosEsperados },
    { timeout: 30_000, polling: 50 },
  );
  await page.waitForTimeout(250);
}

function calibrarAnclaje(
  frames: FrameEval[],
  tramos: TramoVoz[],
): { offsetMs: number; f1: number } | null {
  if (frames.length === 0 || tramos.length === 0) {
    return null;
  }
  const observado = frames.map((frame) => frame.rms >= UMBRAL_RMS);
  let mejorScore = -1;
  let mejores: number[] = [];
  for (let offset = 0; offset <= 2000; offset += 1) {
    let tp = 0;
    let fp = 0;
    let fn = 0;
    for (let i = 0; i < observado.length; i += 1) {
      const inicio = offset + i * MS_FRAME;
      const fin = inicio + MS_FRAME;
      const predicho = tramos.some(
        (tramo) => tramo.inicio_ms < fin && tramo.fin_ms > inicio,
      );
      const activo = observado[i] === true;
      if (predicho && activo) {
        tp += 1;
      } else if (predicho && !activo) {
        fp += 1;
      } else if (!predicho && activo) {
        fn += 1;
      }
    }
    const denominador = 2 * tp + fp + fn;
    const f1 = denominador === 0 ? 0 : (2 * tp) / denominador;
    if (f1 > mejorScore + 1e-9) {
      mejorScore = f1;
      mejores = [offset];
    } else if (Math.abs(f1 - mejorScore) < 1e-9) {
      mejores.push(offset);
    }
  }
  if (mejores.length === 0) {
    return null;
  }
  const primero = mejores[0] ?? 0;
  const ultimo = mejores[mejores.length - 1] ?? primero;
  return { offsetMs: Math.round((primero + ultimo) / 2), f1: redondear(mejorScore, 4) };
}

function crearMapeoWav(
  frames: FrameEval[],
  offsetMs: number,
): (tiempoPaginaMs: number) => number {
  return (tiempoPaginaMs: number): number => {
    const primero = frames[0];
    if (primero === undefined || tiempoPaginaMs <= primero.t) {
      return offsetMs;
    }
    let bajo = 0;
    let alto = frames.length - 1;
    while (bajo < alto) {
      const medio = Math.floor((bajo + alto + 1) / 2);
      const frame = frames[medio];
      if (frame !== undefined && frame.t <= tiempoPaginaMs) {
        bajo = medio;
      } else {
        alto = medio - 1;
      }
    }
    const actual = frames[bajo];
    if (actual === undefined) {
      return offsetMs;
    }
    const siguiente = frames[bajo + 1];
    let posicion = bajo + 1;
    if (siguiente !== undefined && siguiente.t > actual.t) {
      const fraccion = Math.min(
        1,
        Math.max(0, (tiempoPaginaMs - actual.t) / (siguiente.t - actual.t)),
      );
      posicion += fraccion;
    }
    return offsetMs + posicion * MS_FRAME;
  };
}

function extraerMensajes(peticion: PeticionFake): Array<{ role: string; content: string }> | null {
  if (!esObjeto(peticion.json)) {
    return null;
  }
  const mensajes = peticion.json.messages;
  if (!Array.isArray(mensajes)) {
    return null;
  }
  const salida: Array<{ role: string; content: string }> = [];
  for (const mensaje of mensajes) {
    if (!esObjeto(mensaje)) {
      continue;
    }
    const role = typeof mensaje.role === "string" ? mensaje.role : "";
    let content = "";
    if (typeof mensaje.content === "string") {
      content = mensaje.content;
    } else if (mensaje.content !== null && mensaje.content !== undefined) {
      content = JSON.stringify(mensaje.content);
    }
    salida.push({ role, content });
  }
  return salida;
}

function analizarEscenario(
  banco: Banco,
  caso: CasoBanco,
  etiquetas: Etiquetas,
  registro: RegistroEval | null,
  peticionesChat: PeticionFake[],
  consulta: ConsultaConversacion,
  errorEjecucion: string | null,
): ResultadoEscenario {
  const errores: string[] = [];
  if (errorEjecucion !== null) {
    errores.push(`ejecucion: ${errorEjecucion}`);
  }
  const observado: Record<string, unknown> = {};
  const metricas: ResultadoEscenario["metricas"] = {
    deteccion_inicio_ms: [],
    envio_fin_voz_ms: [],
  };
  if (registro === null) {
    errores.push("sin registro de instrumentación de la página");
    return {
      id: caso.id,
      categoria: caso.categoria,
      enunciado: caso.enunciado,
      fixture: caso.fixture,
      silencio_cierre_ms: caso.silencio_cierre_ms,
      passed: false,
      errores,
      observado,
      metricas,
    };
  }
  for (const errorInstrumentacion of registro.errores) {
    errores.push(`instrumentacion: ${errorInstrumentacion}`);
  }
  const tramos = [...etiquetas.tramos_voz].sort((a, b) => a.inicio_ms - b.inicio_ms);
  const anclaje = calibrarAnclaje(registro.frames, tramos);
  if (tramos.length > 0 && (anclaje === null || anclaje.f1 < 0.5)) {
    errores.push(
      `anclaje de audio poco fiable (f1=${anclaje?.f1 ?? "sin datos"}, offset=${anclaje?.offsetMs ?? "?"} ms)`,
    );
  }
  const offsetMs = anclaje?.offsetMs ?? 0;
  const aWav = crearMapeoWav(registro.frames, offsetMs);
  const fases = registro.fases
    .filter((fase) => FASES_VALIDAS.has(fase.texto))
    .map((fase) => ({ t_wav_ms: redondear(aWav(fase.t), 2), texto: fase.texto }));
  const activaciones = registro.fases.filter((fase) => fase.texto === "Escuchando");
  const enviosFrames = registro.wsOut.filter((evento) => evento.type === "utterance");
  const cancelaciones = registro.wsOut.filter((evento) => evento.type === "cancel");
  const doneCompletados = registro.wsIn.filter(
    (evento) => evento.type === "assistant.done" && evento.status === "completado",
  );
  const doneInterrumpidos = registro.wsIn.filter(
    (evento) => evento.type === "assistant.done" && evento.status === "interrumpido",
  );
  const aceptados = registro.wsIn.filter((evento) => evento.type === "turn.accepted");
  const turnosPersistidos = consulta.conversacion?.turnos ?? [];
  const conversacionIdioma = consulta.conversacion?.idioma ?? null;

  observado.activaciones_vad = activaciones.length;
  observado.envios = enviosFrames.length;
  observado.turnos_completados = doneCompletados.length;
  observado.turnos_interrumpidos = doneInterrumpidos.length;
  observado.anclaje = {
    offset_ms: offsetMs,
    f1: anclaje?.f1 ?? null,
    frames: registro.frames.length,
  };
  observado.fases = fases;

  if (caso.esperado.activaciones_vad !== activaciones.length) {
    errores.push(
      `activaciones VAD: esperadas ${caso.esperado.activaciones_vad}, observadas ${activaciones.length}`,
    );
  }
  if (caso.esperado.envios !== enviosFrames.length) {
    errores.push(`envíos: esperados ${caso.esperado.envios}, observados ${enviosFrames.length}`);
  }

  const paresDeteccion: number[] = [];
  if (activaciones.length > 0 && tramos.length > 0) {
    if (caso.esperado.activaciones_vad === tramos.length) {
      for (let indice = 0; indice < Math.min(activaciones.length, tramos.length); indice += 1) {
        const activacion = activaciones[indice];
        const tramo = tramos[indice];
        if (activacion !== undefined && tramo !== undefined) {
          paresDeteccion.push(redondear(aWav(activacion.t) - tramo.inicio_ms, 2));
        }
      }
    } else {
      const activacion = activaciones[0];
      const tramo = tramos[0];
      if (activacion !== undefined && tramo !== undefined) {
        paresDeteccion.push(redondear(aWav(activacion.t) - tramo.inicio_ms, 2));
      }
    }
  }
  metricas.deteccion_inicio_ms = paresDeteccion;
  observado.deteccion_inicio_ms = paresDeteccion;

  const enviosDetalle: Array<{ t_wav_ms: number; fin_voz_ms: number; error_ms: number }> = [];
  for (const envio of enviosFrames) {
    const tWav = aWav(envio.t);
    const anterior = tramos.filter((tramo) => tramo.fin_ms <= tWav + 5).at(-1);
    if (anterior === undefined) {
      errores.push(`envío en ${redondear(tWav, 2)} ms sin fin de voz etiquetado previo`);
      continue;
    }
    const errorMs = redondear(tWav - anterior.fin_ms, 2);
    enviosDetalle.push({
      t_wav_ms: redondear(tWav, 2),
      fin_voz_ms: anterior.fin_ms,
      error_ms: errorMs,
    });
    metricas.envio_fin_voz_ms.push(errorMs);
  }
  observado.envios_detalle = enviosDetalle;
  if (caso.esperado.envio_respeta_cierre === true && enviosDetalle.length > 0) {
    const minimo = caso.silencio_cierre_ms - TOLERANCIA_CIERRE_MS;
    for (const envio of enviosDetalle) {
      if (envio.error_ms < minimo) {
        errores.push(
          `envío ${envio.error_ms} ms tras fin de voz: menor que el cierre ${caso.silencio_cierre_ms} ms - tolerancia ${TOLERANCIA_CIERRE_MS} ms`,
        );
      }
    }
  }
  observado.turnos_persistidos = turnosPersistidos.map((turno) => ({
    id: turno.id,
    orden: turno.orden,
    estado: turno.estado,
    texto_usuario: turno.texto_usuario,
    texto_asistente: turno.texto_asistente,
  }));
  observado.conversacion_idioma = conversacionIdioma;

  const tipo = caso.esperado.tipo;
  if (tipo === "sin_voz" || tipo === "voz_corta") {
    if (consulta.conversaciones.length > 0 || turnosPersistidos.length > 0) {
      errores.push("se creó una Conversación o Turno en un escenario sin envío");
    }
    if (tipo === "voz_corta") {
      observado.fn_documentado =
        etiquetas.tramos_voz.length > 0 && activaciones.length === 0 && enviosFrames.length === 0;
      if (observado.fn_documentado !== true) {
        errores.push("voz_corta no produjo el falso negativo documentado esperado");
      }
    }
    return construirResultado(caso, errores, observado, metricas);
  }

  if (tipo === "manos_libres" || tipo === "voz_en_ingles") {
    const minimo = caso.esperado.turnos_completados_min ?? 1;
    const maximo = caso.esperado.turnos_completados_max;
    const completadosPersistidos = turnosPersistidos.filter(
      (turno) => turno.estado === "completado",
    );
    if (completadosPersistidos.length < minimo) {
      errores.push(
        `Turnos completados persistidos: ${completadosPersistidos.length} < mínimo ${minimo}`,
      );
    }
    if (maximo !== undefined && completadosPersistidos.length > maximo) {
      errores.push(
        `Turnos completados persistidos: ${completadosPersistidos.length} > máximo ${maximo}`,
      );
    }
    if (doneCompletados.length !== completadosPersistidos.length) {
      errores.push(
        `assistant.done completados (${doneCompletados.length}) no coincide con Turnos persistidos (${completadosPersistidos.length})`,
      );
    }
    const ultimo = completadosPersistidos.at(-1);
    observado.ultimo_turno_persistido =
      ultimo === undefined
        ? null
        : {
            texto_usuario: ultimo.texto_usuario,
            texto_asistente: ultimo.texto_asistente,
            estado: ultimo.estado,
          };
    const esperadoUltimo = caso.esperado.ultimo_turno;
    if (esperadoUltimo !== undefined) {
      if (ultimo === undefined) {
        errores.push("no hay Turno completado persistido para comparar con ultimo_turno");
      } else {
        if (ultimo.texto_usuario !== esperadoUltimo.texto_usuario) {
          errores.push(
            `ultimo_turno.texto_usuario: esperado '${esperadoUltimo.texto_usuario}', persistido '${ultimo.texto_usuario}'`,
          );
        }
        if (ultimo.texto_asistente !== esperadoUltimo.texto_asistente) {
          errores.push(
            `ultimo_turno.texto_asistente: esperado '${esperadoUltimo.texto_asistente}', persistido '${ultimo.texto_asistente}'`,
          );
        }
      }
    }
    if (tipo === "voz_en_ingles" && conversacionIdioma !== "en") {
      errores.push(`idioma de la Conversación: esperado 'en', observado '${conversacionIdioma}'`);
    }
    return construirResultado(caso, errores, observado, metricas);
  }

  // Interrupción durante "hablando" o "pensando".
  const tramoInterrupcion = tramos[1];
  const segundaActivacion = activaciones[1];
  if (tramoInterrupcion === undefined || segundaActivacion === undefined) {
    errores.push("no se observaron el segundo tramo de voz y su activación del VAD");
    return construirResultado(caso, errores, observado, metricas);
  }
  const indiceActivacion = registro.fases.indexOf(segundaActivacion);
  const fasePrevia = indiceActivacion > 0 ? registro.fases[indiceActivacion - 1]?.texto : "";
  const faseEsperada =
    caso.esperado.fase_interrupcion === "hablando" ? "Hablando" : "Pensando";
  observado.fase_interrupcion_observada = fasePrevia;
  if (fasePrevia !== faseEsperada) {
    errores.push(
      `fase previa a la Interrupción: esperada '${faseEsperada}', observada '${fasePrevia}'`,
    );
  }
  const turno1Id = aceptados[0]?.turno_id;
  const turno2Id = aceptados[1]?.turno_id;
  if (turno1Id === undefined || turno2Id === undefined) {
    errores.push("no se observaron los dos turn.accepted de la Interrupción");
  }
  const doneInterrumpido = registro.wsIn.find(
    (evento) =>
      evento.type === "assistant.done" &&
      evento.status === "interrumpido" &&
      (turno1Id === undefined || evento.turno_id === turno1Id),
  );
  const doneCompletado2 = registro.wsIn.find(
    (evento) =>
      evento.type === "assistant.done" &&
      evento.status === "completado" &&
      (turno2Id === undefined || evento.turno_id === turno2Id),
  );
  if (doneInterrumpido === undefined) {
    errores.push("no se observó assistant.done interrumpido del Turno interrumpido");
  }
  if (doneCompletado2 === undefined) {
    errores.push("no se observó assistant.done completado del Turno siguiente");
  }
  const cancelacion = cancelaciones.find(
    (evento) => aWav(evento.t) >= tramoInterrupcion.inicio_ms - 100,
  );
  if (cancelacion === undefined) {
    errores.push("no se observó el envío WS de cancel tras el inicio del segundo tramo");
  }
  const textoAlcanzado = registro.wsIn
    .filter(
      (evento) =>
        evento.type === "assistant.delta" &&
        (turno1Id === undefined || evento.turno_id === turno1Id),
    )
    .map((evento) => evento.delta ?? "")
    .join("");
  observado.texto_alcanzado = textoAlcanzado;
  if (doneInterrumpido !== undefined && (doneInterrumpido.text ?? "") !== textoAlcanzado) {
    errores.push(
      `assistant.done interrumpido ('${doneInterrumpido.text ?? ""}') no coincide con los deltas recibidos ('${textoAlcanzado}')`,
    );
  }
  const tCancelWav = cancelacion === undefined ? null : aWav(cancelacion.t);
  const tDoneInterrumpidoWav =
    doneInterrumpido === undefined ? null : aWav(doneInterrumpido.t);
  const fuentesStart = registro.fuente.filter((evento) => evento.tipo === "start");
  const fuentesStop = registro.fuente.filter(
    (evento) => evento.tipo === "stop" && evento.id !== null,
  );
  const audioIniciado =
    tCancelWav !== null &&
    fuentesStart.some((evento) => aWav(evento.t) <= tCancelWav + 1);
  observado.audio_iniciado = audioIniciado;
  if (audioIniciado !== caso.esperado.audio_iniciado) {
    errores.push(
      `audio_iniciado: esperado ${String(caso.esperado.audio_iniciado)}, observado ${String(audioIniciado)}`,
    );
  }
  let paradaCliente: EventoFuente | undefined;
  let audioDetenido: boolean | null = null;
  if (audioIniciado) {
    paradaCliente = fuentesStop.find((evento) => {
      const tWav = aWav(evento.t);
      return (
        tCancelWav !== null &&
        tWav >= tramoInterrupcion.inicio_ms - 100 &&
        tWav >= tCancelWav - 1000 &&
        tWav <= (tDoneInterrumpidoWav ?? Number.POSITIVE_INFINITY) + 1000
      );
    });
    const reanudaciones =
      paradaCliente === undefined
        ? []
        : fuentesStart.filter((evento) => {
            const tWav = aWav(evento.t);
            return (
              evento.t > paradaCliente!.t &&
              tWav <= (tDoneInterrumpidoWav ?? Number.POSITIVE_INFINITY)
            );
          });
    audioDetenido = paradaCliente !== undefined && reanudaciones.length === 0;
    observado.reanudaciones_tras_parada = reanudaciones.length;
  }
  observado.audio_detenido = audioDetenido;
  if (audioIniciado) {
    if (audioDetenido !== true) {
      errores.push("el audio del Turno interrumpido no se detuvo en el cliente");
    }
  }
  if (audioIniciado !== true && caso.esperado.audio_detenido === true) {
    errores.push("se esperaba audio detenido pero el audio no había iniciado");
  }
  if (audioIniciado && caso.esperado.audio_detenido === null) {
    errores.push("se esperaba audio_detenido null pero el audio había iniciado");
  }

  const turno1Persistido =
    turnosPersistidos.find((turno) => turno.id === turno1Id) ?? turnosPersistidos[0];
  const turno2Persistido =
    turnosPersistidos.find((turno) => turno.id === turno2Id) ?? turnosPersistidos[1];
  const turnoEsperado = caso.esperado.turno_interrumpido;
  const contextoEsperado = caso.esperado.contexto_siguiente;
  let persistidoInterrumpido = false;
  if (turno1Persistido === undefined) {
    errores.push("no se encontró el Turno interrumpido en la API de Conversación");
  } else if (turnoEsperado !== undefined) {
    persistidoInterrumpido =
      turno1Persistido.estado === "interrumpido" &&
      turno1Persistido.texto_usuario === turnoEsperado.texto_usuario &&
      turno1Persistido.texto_asistente === textoAlcanzado &&
      (textoAlcanzado.trim() !== "") === turnoEsperado.texto_alcanzado_no_vacio &&
      (turnoEsperado.texto_asistente_contiene === undefined ||
        turno1Persistido.texto_asistente.includes(turnoEsperado.texto_asistente_contiene));
    if (!persistidoInterrumpido) {
      errores.push(
        `Turno interrumpido persistido inesperado: estado='${turno1Persistido.estado}', usuario='${turno1Persistido.texto_usuario}', asistente='${turno1Persistido.texto_asistente}'`,
      );
    }
    if (turnoEsperado.texto_asistente_contiene !== undefined) {
      if (!turno1Persistido.texto_asistente.includes(turnoEsperado.texto_asistente_contiene)) {
        errores.push(
          `el texto alcanzado persistido no contiene '${turnoEsperado.texto_asistente_contiene}'`,
        );
      }
    }
  }
  observado.persistido_interrumpido = persistidoInterrumpido;
  if (caso.esperado.persistido_interrumpido === true && !persistidoInterrumpido) {
    errores.push("el Turno interrumpido no quedó persistido como 'interrumpido' con el texto alcanzado");
  }
  let turnoSiguienteOk = false;
  if (
    turno2Persistido !== undefined &&
    contextoEsperado !== undefined &&
    turno2Persistido.estado === "completado" &&
    turno2Persistido.texto_usuario === contextoEsperado.texto_usuario &&
    turno2Persistido.texto_asistente === contextoEsperado.texto_asistente
  ) {
    turnoSiguienteOk = true;
  } else if (contextoEsperado !== undefined) {
    errores.push(
      `Turno siguiente persistido inesperado: ${JSON.stringify(turno2Persistido ?? null)}`,
    );
  }
  let promptContiene = false;
  let fragmentosPreviosOk = false;
  if (contextoEsperado !== undefined) {
    const candidatas = peticionesChat
      .filter((peticion) => esObjeto(peticion.json) && peticion.json.stream === true)
      .map((peticion) => ({ peticion, mensajes: extraerMensajes(peticion) }))
      .filter((entrada): entrada is { peticion: PeticionFake; mensajes: Array<{ role: string; content: string }> } => entrada.mensajes !== null)
      .filter((entrada) => {
        const ultimo = entrada.mensajes.at(-1);
        return (
          ultimo !== undefined &&
          ultimo.role === "user" &&
          ultimo.content === contextoEsperado.texto_usuario
        );
      });
    const peticionTurno2 = candidatas.at(-1);
    if (peticionTurno2 === undefined) {
      errores.push(
        `no se encontró la petición de chat del Turno siguiente con el texto '${contextoEsperado.texto_usuario}' en el Proveedor falso`,
      );
    } else {
      const mensajesPrevios = peticionTurno2.mensajes.slice(0, -1).filter((mensaje) =>
        ["user", "assistant"].includes(mensaje.role),
      );
      const usuarioInterrumpidoEsperado = turnoEsperado?.texto_usuario ?? "";
      const tieneUsuario = mensajesPrevios.some(
        (mensaje) => mensaje.role === "user" && mensaje.content === usuarioInterrumpidoEsperado,
      );
      const textoPersistido = turno1Persistido?.texto_asistente ?? textoAlcanzado;
      const tieneAsistente =
        textoPersistido === "" ||
        mensajesPrevios.some(
          (mensaje) => mensaje.role === "assistant" && mensaje.content === textoPersistido,
        );
      promptContiene = tieneUsuario && tieneAsistente;
      const textoPrevio = mensajesPrevios.map((mensaje) => mensaje.content).join("\n");
      fragmentosPreviosOk = contextoEsperado.mensajes_previos_contienen.every((fragmento) =>
        textoPrevio.includes(fragmento),
      );
      observado.prompt_turno2 = {
        contiene_turno_interrumpido: promptContiene,
        fragmentos_previos_ok: fragmentosPreviosOk,
        mensajes_previos: mensajesPrevios,
      };
      if (!promptContiene) {
        errores.push("el prompt del Turno siguiente no incluye el Turno interrumpido");
      }
      if (!fragmentosPreviosOk) {
        errores.push(
          "el prompt del Turno siguiente no contiene todos los fragmentos esperados del Turno interrumpido",
        );
      }
    }
  }
  const contextoConservado = promptContiene && fragmentosPreviosOk && turnoSiguienteOk;
  observado.contexto_conservado = contextoConservado;
  if (!contextoConservado) {
    errores.push("no se conservó el contexto del Turno interrumpido en el Turno siguiente");
  }

  const tiemposInterrupcion: Record<string, number | null> = {
    inicio_voz_a_parada_cliente_ms:
      paradaCliente === undefined
        ? null
        : redondear(aWav(paradaCliente.t) - tramoInterrupcion.inicio_ms, 2),
    inicio_voz_a_cancel_enviado_ms:
      tCancelWav === null
        ? null
        : redondear(tCancelWav - tramoInterrupcion.inicio_ms, 2),
    inicio_voz_a_persistido_ms:
      tDoneInterrumpidoWav === null
        ? null
        : redondear(tDoneInterrumpidoWav - tramoInterrupcion.inicio_ms, 2),
    escuchando_a_parada_cliente_ms:
      paradaCliente === undefined
        ? null
        : redondear(aWav(paradaCliente.t) - aWav(segundaActivacion.t), 2),
    escuchando_a_cancel_enviado_ms:
      cancelacion === undefined
        ? null
        : redondear(aWav(cancelacion.t) - aWav(segundaActivacion.t), 2),
    escuchando_a_persistido_ms:
      doneInterrumpido === undefined
        ? null
        : redondear(aWav(doneInterrumpido.t) - aWav(segundaActivacion.t), 2),
    cancel_enviado_a_persistido_ms:
      cancelacion === undefined || doneInterrumpido === undefined
        ? null
        : redondear(aWav(doneInterrumpido.t) - aWav(cancelacion.t), 2),
  };
  observado.tiempos_interrupcion_ms = tiemposInterrupcion;
  observado.cancel_enviado = cancelacion !== undefined;
  observado.done_interrumpido = doneInterrumpido !== undefined;
  observado.done_siguiente_completado = turnoSiguienteOk;

  return construirResultado(caso, errores, observado, metricas);
}

function construirResultado(
  caso: CasoBanco,
  errores: string[],
  observado: Record<string, unknown>,
  metricas: ResultadoEscenario["metricas"],
): ResultadoEscenario {
  return {
    id: caso.id,
    categoria: caso.categoria,
    enunciado: caso.enunciado,
    fixture: caso.fixture,
    silencio_cierre_ms: caso.silencio_cierre_ms,
    passed: errores.length === 0,
    errores,
    observado,
    metricas,
  };
}

function percentil(valores: number[], p: number): number | null {
  if (valores.length === 0) {
    return null;
  }
  const ordenados = [...valores].sort((a, b) => a - b);
  const rango = Math.ceil((p / 100) * ordenados.length);
  const indice = Math.min(Math.max(rango, 1), ordenados.length) - 1;
  const valor = ordenados[indice];
  return valor === undefined ? null : redondear(valor, 2);
}

function resumenLatencia(valores: number[]): ResumenLatencia {
  return {
    n: valores.length,
    p50: percentil(valores, 50),
    p95: percentil(valores, 95),
  };
}

function ejecutarGit(argumentos: string[]): string {
  try {
    return execSync(`git ${argumentos.join(" ")}`, {
      cwd: RAIZ_REPO,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    }).trim();
  } catch (error) {
    const detalle = error instanceof Error ? error.message : String(error);
    throw new Error(
      `No se pudo ejecutar \`git ${argumentos.join(" ")}\` en ${RAIZ_REPO}: ${detalle}. ` +
        "Definí VOX_EVAL_COMMIT con el SHA del commit o ejecutá desde un checkout git con HEAD válido.",
    );
  }
}

function commitActual(): string {
  const desdeEntorno = process.env.VOX_EVAL_COMMIT?.trim();
  if (desdeEntorno) {
    return desdeEntorno;
  }
  const commit = ejecutarGit(["rev-parse", "HEAD"]);
  if (!commit) {
    throw new Error(
      "`git rev-parse HEAD` devolvió un commit vacío. " +
        "Definí VOX_EVAL_COMMIT con el SHA del commit o ejecutá desde un checkout git con HEAD válido.",
    );
  }
  return commit;
}

function construirResumen(
  banco: Banco,
  escenarios: ResultadoEscenario[],
): Record<string, unknown> {
  const passed = escenarios.filter((escenario) => escenario.passed).length;
  const casosPorId = new Map(banco.casos.map((caso) => [caso.id, caso]));
  const sinVoz = escenarios.filter(
    (escenario) => casosPorId.get(escenario.id)?.esperado.tipo === "sin_voz",
  );
  const activacionesSinVoz = sinVoz.reduce(
    (total, escenario) => total + Number(escenario.observado.activaciones_vad ?? 0),
    0,
  );
  const enviosSinVoz = sinVoz.reduce(
    (total, escenario) => total + Number(escenario.observado.envios ?? 0),
    0,
  );
  const falsosPositivos = sinVoz.filter(
    (escenario) =>
      Number(escenario.observado.activaciones_vad ?? 0) > 0 ||
      Number(escenario.observado.envios ?? 0) > 0,
  ).length;
  const vozValida = escenarios.filter((escenario) => {
    const tipo = casosPorId.get(escenario.id)?.esperado.tipo;
    return tipo === "manos_libres" || tipo === "voz_en_ingles" || tipo === "interrupcion";
  });
  const activacionesEsperadas = vozValida.reduce(
    (total, escenario) => total + (casosPorId.get(escenario.id)?.esperado.activaciones_vad ?? 0),
    0,
  );
  const activacionesDetectadas = vozValida.reduce(
    (total, escenario) => total + Number(escenario.observado.activaciones_vad ?? 0),
    0,
  );
  const falsosNegativosVozValida = vozValida.reduce((total, escenario) => {
    const esperadas = casosPorId.get(escenario.id)?.esperado.activaciones_vad ?? 0;
    const observadas = Number(escenario.observado.activaciones_vad ?? 0);
    return total + Math.max(0, esperadas - observadas);
  }, 0);
  const falsosNegativosDocumentados = escenarios.filter((escenario) => {
    const tipo = casosPorId.get(escenario.id)?.esperado.tipo;
    return tipo === "voz_corta" && escenario.observado.fn_documentado === true;
  }).length;

  const interrupciones = escenarios.filter(
    (escenario) => casosPorId.get(escenario.id)?.esperado.tipo === "interrupcion",
  );
  const conAudio = interrupciones.filter(
    (escenario) => escenario.observado.audio_iniciado === true,
  );
  const audioDetenido = conAudio.filter(
    (escenario) => escenario.observado.audio_detenido === true,
  ).length;
  const persistidas = interrupciones.filter(
    (escenario) => escenario.observado.persistido_interrumpido === true,
  ).length;
  const contextoConservado = interrupciones.filter(
    (escenario) => escenario.observado.contexto_conservado === true,
  ).length;
  const proporcion = (parte: number, total: number): number =>
    total === 0 ? 0 : redondear(parte / total, 4);

  const deteccionInicio: number[] = [];
  const envioFinVoz: number[] = [];
  const envioPorCierre: Record<string, number[]> = {};
  const tiemposInterrupcion: Record<string, number[]> = {
    inicio_voz_a_parada_cliente_ms: [],
    inicio_voz_a_cancel_enviado_ms: [],
    inicio_voz_a_persistido_ms: [],
    escuchando_a_parada_cliente_ms: [],
    escuchando_a_cancel_enviado_ms: [],
    escuchando_a_persistido_ms: [],
    cancel_enviado_a_persistido_ms: [],
  };
  for (const escenario of escenarios) {
    deteccionInicio.push(...escenario.metricas.deteccion_inicio_ms);
    envioFinVoz.push(...escenario.metricas.envio_fin_voz_ms);
    const clave = String(escenario.silencio_cierre_ms);
    envioPorCierre[clave] = [...(envioPorCierre[clave] ?? []), ...escenario.metricas.envio_fin_voz_ms];
    const tiempos = escenario.observado.tiempos_interrupcion_ms;
    if (esObjeto(tiempos)) {
      for (const claveTiempo of Object.keys(tiemposInterrupcion)) {
        const valor = tiempos[claveTiempo];
        if (typeof valor === "number") {
          tiemposInterrupcion[claveTiempo]?.push(valor);
        }
      }
    }
  }
  const tiempos: Record<string, unknown> = {
    deteccion_inicio_ms: resumenLatencia(deteccionInicio),
    envio_fin_voz_ms: resumenLatencia(envioFinVoz),
    envio_fin_voz_por_silencio_cierre_ms: Object.fromEntries(
      Object.entries(envioPorCierre)
        .sort(([a], [b]) => Number(a) - Number(b))
        .map(([clave, valores]) => [clave, resumenLatencia(valores)]),
    ),
  };
  for (const [clave, valores] of Object.entries(tiemposInterrupcion)) {
    tiempos[`interrupcion_${clave}`] = resumenLatencia(valores);
  }

  const porCategoria: Record<string, { n: number; passed: number }> = {};
  for (const escenario of escenarios) {
    const actual = porCategoria[escenario.categoria] ?? { n: 0, passed: 0 };
    actual.n += 1;
    if (escenario.passed) {
      actual.passed += 1;
    }
    porCategoria[escenario.categoria] = actual;
  }

  return {
    n: escenarios.length,
    passed,
    fallidos: escenarios.length - passed,
    porcentaje_passed: proporcion(passed, escenarios.length),
    vad: {
      n_escenarios_sin_voz: sinVoz.length,
      falsos_positivos: falsosPositivos,
      activaciones_en_sin_voz: activacionesSinVoz,
      envios_en_sin_voz: enviosSinVoz,
      activaciones_voz_valida_esperadas: activacionesEsperadas,
      activaciones_voz_valida_detectadas: activacionesDetectadas,
      tasa_deteccion_voz_valida: proporcion(activacionesDetectadas, activacionesEsperadas),
      falsos_negativos_voz_valida: falsosNegativosVozValida,
      falsos_negativos_documentados: falsosNegativosDocumentados,
      falsos_negativos: falsosNegativosVozValida + falsosNegativosDocumentados,
    },
    interrupcion: {
      n: interrupciones.length,
      n_hablando: interrupciones.filter(
        (escenario) => casosPorId.get(escenario.id)?.esperado.fase_interrupcion === "hablando",
      ).length,
      n_pensando: interrupciones.filter(
        (escenario) => casosPorId.get(escenario.id)?.esperado.fase_interrupcion === "pensando",
      ).length,
      interrupciones_disparadas: interrupciones.filter(
        (escenario) => Number(escenario.observado.activaciones_vad ?? 0) >= 2,
      ).length,
      interrupciones_con_audio_sonando: conAudio.length,
      audio_detenido: audioDetenido,
      porcentaje_audio_detenido: proporcion(audioDetenido, conAudio.length),
      persistidas_interrumpido: persistidas,
      porcentaje_persistido_interrumpido: proporcion(persistidas, interrupciones.length),
      contexto_conservado: contextoConservado,
      porcentaje_contexto_conservado: proporcion(contextoConservado, interrupciones.length),
    },
    tiempos_ms: tiempos,
    por_categoria: porCategoria,
  };
}

function rutaSalidaResultado(): string {
  const configurada = process.env.VOX_EVAL_SALIDA;
  if (configurada !== undefined && configurada.trim() !== "") {
    return path.isAbsolute(configurada)
      ? configurada
      : path.resolve(RAIZ_REPO, configurada);
  }
  const marca = new Date().toISOString().replace(/[:.]/g, "-");
  return path.join(os.tmpdir(), "vox-eval-interrupcion", `interrupcion-${marca}.json`);
}

function condicionesEntorno(versionNavegador: string): Record<string, unknown> {
  const cpus = os.cpus();
  return {
    navegador: `Chromium headless ${versionNavegador} (Playwright)`,
    modo_grafico: "headless",
    plataforma: process.platform,
    sistema_operativo: `${os.type()} ${os.release()} ${os.arch()}`,
    cpu: cpus[0]?.model ?? "desconocido",
    nucleos: cpus.length,
    memoria_gb: redondear(os.totalmem() / 1024 ** 3, 1),
    node: process.version,
    entorno: process.env.CI ? "ci" : "local",
    url_app: E2E_URL,
    proveedor_falso: FAKE_PROVIDER_URL,
    audio:
      "WAV 22 050 Hz mono 16 bit reproducido por el micrófono falso de Chromium con --use-file-for-fake-audio-capture=<wav>%noloop",
    anclaje_tiempos:
      "Tiempos en ms sobre la línea de tiempo del WAV. Las tramas PCM de 16 kHz (32 ms) capturadas por el AudioWorklet se alinean con los tramos de voz etiquetados maximizando F1 de la máscara activa (RMS >= 0,01); un evento en tiempo de página T se mapea a offset + tramas_entregadas(T) * 32 ms con interpolación lineal entre tramas. Resolución de trama 32 ms; el arranque del pipeline de captura puede perder ~200-300 ms iniciales del WAV, absorbidos por el anclaje.",
    nota_tiempos:
      "Cotas del entorno headless: incluyen el overhead del navegador, React, el worker ONNX de Silero VAD, el backend y el Proveedor falso locales; no representan un dispositivo móvil ni red real.",
    tolerancia_cierre_ms: TOLERANCIA_CIERRE_MS,
    nota_respuesta_contexto:
      "En modo fake la respuesta del Turno siguiente es guionizada; 'usa el contexto' se verifica como: el prompt enviado al Proveedor falso contiene el Turno interrumpido (mensajes de Usuario y texto alcanzado) y la respuesta guionizada se persiste como Turno siguiente en la misma Conversación.",
  };
}

test.describe("Eval de Interrupción y Manos libres (banco interrupcion v1)", () => {
  test("corre los escenarios con WAV etiquetados, Proveedor falso y escribe el resultado crudo", async ({
    request,
  }) => {
    test.setTimeout(300_000);
    const banco = cargarBanco();
    const filtro = (process.env.VOX_EVAL_CASOS ?? "")
      .split(",")
      .map((valor) => valor.trim())
      .filter((valor) => valor !== "");
    const casos = filtro.length > 0
      ? banco.casos.filter((caso) => filtro.includes(caso.id))
      : banco.casos;
    expect(casos.length).toBeGreaterThan(0);
    const resultados: ResultadoEscenario[] = [];
    let versionNavegador = "desconocida";

    for (const caso of casos) {
      const fixture = banco.fixtures[caso.fixture];
      if (fixture === undefined) {
        throw new Error(`Fixture desconocido: ${caso.fixture}`);
      }
      const etiquetas = cargarEtiquetas(banco, caso);
      const rutaWav = path.join(RAIZ_REPO, fixture.wav);
      await vaciarPeticiones(request);
      await guionizar(request, caso.guion_fake as Record<string, unknown>);
      const browser = await abrirNavegador(rutaWav);
      versionNavegador = browser.version();
      const context = await browser.newContext({ locale: "es-ES" });
      await context.addInitScript(instrumentar, {
        silencioCierreMs: caso.silencio_cierre_ms,
        idioma: caso.idioma ?? "es",
      });
      const page = await context.newPage();
      let errorEjecucion: string | null = null;
      let registro: RegistroEval | null = null;
      let perfilId: string | null = null;
      try {
        await page.goto(E2E_URL);
        await expect(page.getByTestId("connection-status")).toContainText("Conectado", {
          timeout: 15_000,
        });
        await expect(page.locator('main [role="status"]')).toHaveText("En espera", {
          timeout: 15_000,
        });
        await precalentarCaptura(page);
        await page.getByRole("button", { name: "Manos libres", exact: true }).click();
        await expect(
          page.getByRole("button", { name: "Manos libres", exact: true }),
        ).toHaveAttribute("aria-pressed", "true");
        await expect(page.getByLabel("Silencio de cierre")).toHaveValue(
          String(caso.silencio_cierre_ms),
        );
        await esperarFinEscenario(page, caso, etiquetas);
        const ultimoTurno = caso.esperado.ultimo_turno;
        if (ultimoTurno !== undefined) {
          await expect(
            page.getByText(ultimoTurno.texto_asistente, { exact: false }).first(),
          ).toBeVisible({ timeout: 5000 });
        }
      } catch (error) {
        errorEjecucion = error instanceof Error ? error.message : String(error);
      }
      try {
        registro = await page.evaluate(
          () => (window as unknown as { __voxEval?: RegistroEval }).__voxEval ?? null,
        );
        perfilId = await page.evaluate(() => window.localStorage.getItem("vox.perfil_id"));
      } catch (error) {
        if (errorEjecucion === null) {
          errorEjecucion = error instanceof Error ? error.message : String(error);
        }
      }
      await browser.close();

      const peticionesChat = await obtenerPeticiones(request, "/v1/chat/completions");
      let consulta: ConsultaConversacion = { conversaciones: [], conversacion: null };
      if (perfilId !== null) {
        const tipo = caso.esperado.tipo;
        if (tipo === "interrupcion") {
          consulta = await esperarConversacion(
            request,
            perfilId,
            (actual) => {
              const turnos = actual.conversacion?.turnos ?? [];
              return (
                turnos.length >= 2 &&
                turnos.some((turno) => turno.estado === "interrumpido") &&
                turnos.some((turno) => turno.estado === "completado")
              );
            },
            6000,
          );
        } else if (tipo === "manos_libres" || tipo === "voz_en_ingles") {
          consulta = await esperarConversacion(
            request,
            perfilId,
            (actual) =>
              (actual.conversacion?.turnos ?? []).some(
                (turno) => turno.estado === "completado",
              ),
            6000,
          );
        } else {
          consulta = await consultarConversacion(request, perfilId);
        }
      }
      const resultado = analizarEscenario(
        banco,
        caso,
        etiquetas,
        registro,
        peticionesChat,
        consulta,
        errorEjecucion,
      );
      resultados.push(resultado);
      console.log(
        `[eval interrupcion] ${resultado.id}: ${resultado.passed ? "OK" : "FALLO"} ${JSON.stringify(resultado.errores)}`,
      );
    }

    const resumen = construirResumen(banco, resultados);
    const fecha = new Date().toISOString();
    const resultadoCrudo = {
      schema_version: 1,
      fecha,
      commit: commitActual(),
      modo: "fake",
      proveedor: "fake",
      modelos: {
        chat: "fake-model",
        stt: "fake-stt",
        tts: "fake-tts",
        embeddings: "fake-embeddings",
      },
      banco: {
        id: banco.banco,
        version: banco.version,
        sha256: banco.manifiesto.sha256,
        n: banco.n,
      },
      condiciones: condicionesEntorno(versionNavegador),
      resumen,
      por_categoria: resumen.por_categoria,
      escenarios: resultados,
    };
    const salida = rutaSalidaResultado();
    fs.mkdirSync(path.dirname(salida), { recursive: true });
    fs.writeFileSync(salida, `${JSON.stringify(resultadoCrudo, null, 2)}\n`, "utf8");
    console.log(`[eval interrupcion] resultado crudo: ${salida}`);
    console.log(
      `[eval interrupcion] resumen: ${JSON.stringify({
        n: resumen.n,
        passed: resumen.passed,
        vad: resumen.vad,
        interrupcion: resumen.interrupcion,
        tiempos_ms: resumen.tiempos_ms,
      })}`,
    );

    const fallidos = resultados.filter((resultado) => !resultado.passed);
    expect(
      fallidos.map((resultado) => `${resultado.id}: ${resultado.errores.join("; ")}`),
      "escenarios fallidos del banco interrupcion",
    ).toEqual([]);
  });
});
