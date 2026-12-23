// Renderiza la traza OTLP JSON de ejemplo a HTML y la captura como PNG con
// Playwright/Chromium headless. Sin servicios externos ni recursos remotos.
//
// Uso: node frontend/scripts/renderizar-traza.cjs <traza.json> <salida.png>
"use strict";

const fs = require("node:fs");
const path = require("node:path");

function decodificarValor(valor) {
  if (!valor || typeof valor !== "object") {
    return "";
  }
  if (Object.prototype.hasOwnProperty.call(valor, "stringValue")) {
    return String(valor.stringValue);
  }
  if (Object.prototype.hasOwnProperty.call(valor, "intValue")) {
    return String(valor.intValue);
  }
  if (Object.prototype.hasOwnProperty.call(valor, "doubleValue")) {
    return String(valor.doubleValue);
  }
  if (Object.prototype.hasOwnProperty.call(valor, "boolValue")) {
    return valor.boolValue ? "true" : "false";
  }
  if (valor.arrayValue && Array.isArray(valor.arrayValue.values)) {
    return valor.arrayValue.values.map(decodificarValor).join(", ");
  }
  return "";
}

function atributosDe(span) {
  const salida = {};
  for (const atributo of span.attributes || []) {
    salida[atributo.key] = decodificarValor(atributo.value);
  }
  return salida;
}

function escaparHtml(texto) {
  return String(texto)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function categoriaDe(span, attrs) {
  const nombre = span.name || "";
  if (nombre === "invoke_agent Vox") return "raiz";
  if (attrs["gen_ai.operation.name"] === "embeddings" || nombre.startsWith("embeddings ")) {
    return "embeddings";
  }
  if (nombre === "search_memory" || nombre === "vox.memory.extract") return "memoria";
  if (nombre.startsWith("execute_tool ")) return "herramienta";
  if (nombre === "vox.stt.transcribe") return "stt";
  if (nombre === "vox.tts.synthesize") return "tts";
  if (attrs["gen_ai.operation.name"] === "chat" || nombre.startsWith("chat ")) return "llm";
  return "neutro";
}

const ETIQUETAS_KIND = {
  0: "UNSPECIFIED",
  1: "INTERNAL",
  2: "SERVER",
  3: "CLIENT",
  4: "PRODUCER",
  5: "CONSUMER",
};

function construirHtml(documento) {
  const recursos = documento.resourceSpans || [];
  const resource = recursos[0] || {};
  const scopeSpans = resource.scopeSpans || [];
  const scope = scopeSpans[0] || {};
  const spans = (scope.spans || []).map((span) => ({
    ...span,
    attrs: atributosDe(span),
  }));
  if (spans.length === 0) {
    throw new Error("El JSON OTLP no contiene spans");
  }

  const porId = new Map(spans.map((span) => [span.spanId, span]));
  const hijos = new Map();
  const raices = [];
  for (const span of spans) {
    if (span.parentSpanId && porId.has(span.parentSpanId)) {
      if (!hijos.has(span.parentSpanId)) hijos.set(span.parentSpanId, []);
      hijos.get(span.parentSpanId).push(span);
    } else {
      raices.push(span);
    }
  }
  for (const lista of hijos.values()) {
    lista.sort((a, b) => Number(a.startTimeUnixNano) - Number(b.startTimeUnixNano));
  }
  raices.sort((a, b) => Number(a.startTimeUnixNano) - Number(b.startTimeUnixNano));

  const ordenados = [];
  const visitar = (span, profundidad) => {
    ordenados.push({ span, profundidad });
    for (const hijo of hijos.get(span.spanId) || []) {
      visitar(hijo, profundidad + 1);
    }
  };
  for (const raiz of raices) visitar(raiz, 0);

  let inicio = Infinity;
  let fin = -Infinity;
  for (const span of spans) {
    inicio = Math.min(inicio, Number(span.startTimeUnixNano));
    fin = Math.max(fin, Number(span.endTimeUnixNano));
  }
  const totalNs = Math.max(1, fin - inicio);
  const totalMs = totalNs / 1e6;

  let entradaTokens = 0;
  let salidaTokens = 0;
  for (const span of spans) {
    const a = span.attrs || atributosDe(span);
    if (a["vox.llm.operacion"]) {
      entradaTokens += Number(a["gen_ai.usage.input_tokens"] || 0);
      salidaTokens += Number(a["gen_ai.usage.output_tokens"] || 0);
    }
  }
  const service = (resource.resource?.attributes || [])
    .map((a) => ({ key: a.key, value: decodificarValor(a.value) }))
    .filter((a) => a.key === "service.name" || a.key === "service.version");
  const serviceTexto = service.map((a) => `${a.key}=${a.value}`).join(" · ");

  const filas = ordenados
    .map(({ span, profundidad }) => {
      const attrs = span.attrs;
      const categoria = categoriaDe(span, attrs);
      const start = Number(span.startTimeUnixNano);
      const end = Number(span.endTimeUnixNano);
      const duracionMs = Math.max(0, (end - start) / 1e6);
      const izquierda = ((start - inicio) / totalNs) * 100;
      const ancho = Math.max((Math.max(0, end - start) / totalNs) * 100, 0.45);
      const esError = (span.status || {}).code === 2;
      const chips = Object.entries(attrs)
        .filter(([, valor]) => valor !== "")
        .map(([clave, valor]) => {
          const recortado = valor.length > 64 ? `${valor.slice(0, 61)}…` : valor;
          return `<span class="chip"><b>${escaparHtml(clave)}</b> ${escaparHtml(recortado)}</span>`;
        })
        .join("");
      const kind = ETIQUETAS_KIND[span.kind] || String(span.kind);
      const sangria = 10 + profundidad * 22;
      return `
        <div class="fila ${categoria}${esError ? " error" : ""}">
          <div class="izquierda" style="padding-left:${sangria}px">
            <div class="titulo">
              <span class="marca marca-${categoria}"></span>
              <span class="nombre">${escaparHtml(span.name)}</span>
              <span class="badge kind">${escaparHtml(kind)}</span>
              ${esError ? '<span class="badge error-badge">ERROR</span>' : ""}
            </div>
            <div class="chips">${chips}</div>
          </div>
          <div class="derecha">
            <div class="pista">
              <div class="barra barra-${categoria}${esError ? " barra-error" : ""}"
                   style="left:${izquierda.toFixed(3)}%;width:${ancho.toFixed(3)}%"></div>
              <span class="duracion">${duracionMs.toFixed(1)} ms</span>
            </div>
          </div>
        </div>`;
    })
    .join("");

  const traceId = spans[0].traceId || "";
  return `<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>Vox · Traza OTel de ejemplo</title>
<style>
  * { box-sizing: border-box; }
  html, body { margin: 0; padding: 0; background: #f3f5f9; color: #18202f; }
  body {
    font-family: "Segoe UI", system-ui, -apple-system, "Helvetica Neue", Arial, sans-serif;
    padding: 34px 40px 30px;
  }
  .cabecera {
    display: flex; justify-content: space-between; align-items: flex-end;
    gap: 24px; margin-bottom: 18px;
  }
  h1 { font-size: 27px; margin: 0 0 6px; letter-spacing: -0.3px; }
  .subtitulo { color: #4d5a70; font-size: 13.5px; }
  .meta { text-align: right; font-size: 12px; color: #435068; line-height: 1.65; }
  .meta code { font-family: "Cascadia Mono", Consolas, monospace; font-size: 11.5px; color: #1d2a44; }
  .resumen { display: flex; gap: 12px; margin: 16px 0 14px; flex-wrap: wrap; }
  .tarjeta {
    background: #ffffff; border: 1px solid #dce3ee; border-radius: 10px;
    padding: 10px 14px; min-width: 132px; box-shadow: 0 1px 2px rgba(20, 30, 50, 0.04);
  }
  .tarjeta .etiqueta { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.7px; color: #66748c; }
  .tarjeta .valor { font-size: 19px; font-weight: 650; margin-top: 2px; color: #16213a; }
  .leyenda { display: flex; gap: 14px; flex-wrap: wrap; margin: 4px 0 12px; font-size: 11.5px; color: #44516a; }
  .leyenda span { display: inline-flex; align-items: center; gap: 6px; }
  .punto { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
  .panel {
    background: #ffffff; border: 1px solid #dce3ee; border-radius: 12px;
    overflow: hidden; box-shadow: 0 2px 10px rgba(20, 30, 50, 0.06);
  }
  .panel-cabecera {
    display: flex; background: #eef2f8; border-bottom: 1px solid #dce3ee;
    font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.8px; color: #5b6981;
    font-weight: 650;
  }
  .panel-cabecera .izquierda, .panel-cabecera .derecha { padding: 9px 16px; }
  .panel-cabecera .izquierda { width: 57%; border-right: 1px solid #dce3ee; }
  .panel-cabecera .derecha { width: 43%; }
  .fila { display: flex; border-bottom: 1px solid #edf1f7; align-items: stretch; }
  .fila:last-child { border-bottom: none; }
  .fila.raiz { background: #f8fafd; }
  .fila.error { background: #fff7f7; }
  .izquierda { width: 57%; padding: 8px 16px 9px 10px; border-right: 1px solid #edf1f7; min-width: 0; }
  .derecha { width: 43%; padding: 10px 16px; display: flex; align-items: center; }
  .titulo { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
  .marca { width: 9px; height: 9px; border-radius: 50%; flex: none; }
  .nombre {
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 12.5px;
    font-weight: 650; color: #15203a;
  }
  .badge {
    font-size: 9.5px; padding: 1px 6px; border-radius: 999px; letter-spacing: 0.4px;
    border: 1px solid #cfd8e6; color: #4a5871; background: #f4f7fb; font-weight: 650;
  }
  .badge.error-badge { border-color: #f0a8a8; color: #a11c1c; background: #fdecec; }
  .chips { display: flex; flex-wrap: wrap; gap: 4px 5px; margin-top: 5px; }
  .chip {
    font-family: "Cascadia Mono", Consolas, monospace; font-size: 9.8px; line-height: 1.35;
    background: #f4f6fa; color: #33425c; border: 1px solid #e2e8f1; border-radius: 5px;
    padding: 1px 5px; white-space: nowrap; max-width: 100%; overflow: hidden; text-overflow: ellipsis;
  }
  .chip b { font-weight: 600; color: #5a6a86; }
  .pista {
    position: relative; height: 22px; width: 100%; background: #f1f4f9;
    border-radius: 6px; border: 1px solid #e4e9f2;
  }
  .barra { position: absolute; top: 3px; height: 14px; border-radius: 4px; min-width: 4px; }
  .duracion {
    position: absolute; right: 7px; top: 4px; font-size: 10px; color: #3f4c63;
    font-family: "Cascadia Mono", Consolas, monospace; background: rgba(255,255,255,0.78);
    padding: 0 3px; border-radius: 3px;
  }
  .raiz { --color: #334155; } .marca-raiz, .barra-raiz { background: #334155; }
  .llm { --color: #6d4bd1; } .marca-llm, .barra-llm { background: #6d4bd1; }
  .stt { --color: #1f7fca; } .marca-stt, .barra-stt { background: #1f7fca; }
  .tts { --color: #0f9488; } .marca-tts, .barra-tts { background: #0f9488; }
  .herramienta { --color: #c47a0a; } .marca-herramienta, .barra-herramienta { background: #c47a0a; }
  .memoria { --color: #2f8f4e; } .marca-memoria, .barra-memoria { background: #2f8f4e; }
  .embeddings { --color: #c23f86; } .marca-embeddings, .barra-embeddings { background: #c23f86; }
  .neutro { --color: #64748b; } .marca-neutro, .barra-neutro { background: #64748b; }
  .barra-error { background: #c62828 !important; }
  .pie {
    margin-top: 14px; display: flex; justify-content: space-between; gap: 16px;
    color: #5b6981; font-size: 11.5px;
  }
  .pie code { font-family: "Cascadia Mono", Consolas, monospace; font-size: 10.5px; }
</style>
</head>
<body>
  <div class="cabecera">
    <div>
      <h1>Vox · Traza OTel de ejemplo</h1>
      <div class="subtitulo">Turno con Herramienta y Memoria · Proveedor falso · semconv-genai v0.1.0</div>
    </div>
    <div class="meta">
      <div>${escaparHtml(serviceTexto)}</div>
      <div>trace_id <code>${escaparHtml(traceId)}</code></div>
      <div>scope <code>${escaparHtml(scope.name || "vox")} ${escaparHtml(scope.version || "")}</code></div>
    </div>
  </div>

  <div class="resumen">
    <div class="tarjeta"><div class="etiqueta">Spans</div><div class="valor">${spans.length}</div></div>
    <div class="tarjeta"><div class="etiqueta">Duración total</div><div class="valor">${totalMs.toFixed(0)} ms</div></div>
    <div class="tarjeta"><div class="etiqueta">Turno raíz</div><div class="valor">invoke_agent</div></div>
    <div class="tarjeta"><div class="etiqueta">Tokens LLM (in / out)</div><div class="valor">${entradaTokens} / ${salidaTokens}</div></div>
  </div>

  <div class="leyenda">
    <span><i class="punto" style="background:#334155"></i>Turno</span>
    <span><i class="punto" style="background:#1f7fca"></i>STT</span>
    <span><i class="punto" style="background:#6d4bd1"></i>LLM</span>
    <span><i class="punto" style="background:#c47a0a"></i>Herramienta</span>
    <span><i class="punto" style="background:#0f9488"></i>TTS</span>
    <span><i class="punto" style="background:#2f8f4e"></i>Memoria</span>
    <span><i class="punto" style="background:#c23f86"></i>Embeddings</span>
  </div>

  <div class="panel">
    <div class="panel-cabecera">
      <div class="izquierda">Árbol de spans y atributos</div>
      <div class="derecha">Línea de tiempo (${totalMs.toFixed(0)} ms)</div>
    </div>
    ${filas}
  </div>

  <div class="pie">
    <div>Sanitizada: sin texto de conversación, Recuerdos, audio, vectores ni Clave.</div>
    <div>Generada desde <code>docs/observabilidad/traza-ejemplo.json</code></div>
  </div>
</body>
</html>`;
}

async function main() {
  const [jsonPath, pngPath] = process.argv.slice(2);
  if (!jsonPath || !pngPath) {
    console.error("Uso: node renderizar-traza.cjs <traza.json> <salida.png>");
    process.exit(2);
  }
  const documento = JSON.parse(fs.readFileSync(jsonPath, "utf-8"));
  const html = construirHtml(documento);
  let chromium;
  try {
    ({ chromium } = require("playwright"));
  } catch (error) {
    console.error(
      "No se encontró el paquete 'playwright'. Ejecutá `npm ci` en frontend/ o definí NODE_PATH."
    );
    throw error;
  }
  const navegador = await chromium.launch({ headless: true });
  try {
    const pagina = await navegador.newPage({
      viewport: { width: 1440, height: 900 },
      deviceScaleFactor: 2,
    });
    await pagina.setContent(html, { waitUntil: "load" });
    fs.mkdirSync(path.dirname(pngPath), { recursive: true });
    await pagina.screenshot({ path: pngPath, fullPage: true, type: "png" });
  } finally {
    await navegador.close();
  }
  console.log(`PNG escrito en ${pngPath}`);
}

main().catch((error) => {
  console.error(error && error.stack ? error.stack : String(error));
  process.exit(1);
});
