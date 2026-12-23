# Vox — Descripción para CV, LinkedIn y portafolio

- **Repositorio:** <https://github.com/JuanAresse/asistente-ia-voz>
- **README:** [español](../README.md) · [English](../README.en.md)
- **Vídeo de muestra (reproducible, 3:08 con voz y subtítulos):** [`docs/demo/vox-demo.mp4`](demo/vox-demo.mp4) · [guion](demo/guion.md)
- **Evaluación de voz (método, tablas, hashes y límites):** [`docs/evaluacion-voz.md`](evaluacion-voz.md) · [ADR 0008](adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md) · [ADR 0009 (OTel)](adr/0009-otel-genai-opt-in.md)
- **Demo pública:** pendiente de activación por el propietario (Cloud Server de DonWeb con Docker Compose + Caddy y clave del servidor en OpenCode Console; ver [`docs/deploy.md`](deploy.md)). Cuando exista una URL verificada, sustitúyela aquí y en los README; no se ha inventado ninguna URL.
  - Placeholder para el CV/LinkedIn: `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR`

## Resultados medidos (evals de voz, trazables a JSON crudos)

Cifras de las corridas deterministas versionadas en `backend/evals/resultados/` y de la traza OTel de ejemplo. En modo `fake` el **Proveedor falso** emite llamadas y audio guionizados: miden el arnés, el contrato y el overhead propio del pipeline (sin red ni modelo), **no** la calidad de un modelo; el costo de los modelos falsos no está disponible. Las corridas reales `opencode-go` (chat y embeddings reales con audio simulado) de tool calling (64/100 con criterio de equivalencia y 22/100 literal), Memoria (8/30 y 2/30; 0 contaminación y 3 duplicados residuales) y Latencia (30/30 expectativas reales y 14/30 literales; 6 escenarios × 5 repeticiones; primer audio p50 4985.3 ms / p95 10137.9 ms; costo real USD 0.0169 en los Turnos medidos y USD 0.0205 con calentamiento y precarga) están versionadas con un costo real total de USD 0.1310; solo el modo previsto de audio real (`opencode-console`, pendiente de créditos y no implementado en Fase B, ticket 14) sigue pendiente. Todo el detalle y las condiciones están en [`docs/evaluacion-voz.md`](evaluacion-voz.md).

- **Tool calling (fake):** 50/50 casos, 100.0 % de exactitud (IC 95 % [92.9, 100.0]), 50 casos en español e inglés; costo "no disponible".
- **Memoria (fake):** 30/30 escenarios, 100.0 % (IC 95 % [88.7, 100.0]), 0 contaminación entre Perfiles y 0 duplicados residuales; inyección p50 701.7 ms / p95 909.2 ms.
- **Interrupción y VAD (fake, Chromium headless):** 9/9 escenarios OK, FP VAD 0, FN 1 documentado, audio detenido 1/1, persistido interrumpido 2/2, contexto conservado 2/2; detección p50 630.6 ms / p95 961.9 ms y envío p50 966.5 ms / p95 2037.8 ms (N chico: p95 con N<5 es el máximo observado).
- **Latencia y costo (fake, N=20 por escenario, 120 Turnos):** primer audio p50 2397.1 ms / p95 3038.5 ms; total p50 2680.6 ms / p95 3570.6 ms (overhead propio sin red ni modelo); tasa de error 16.7 % [11.1, 24.4] (20/120, incluye el escenario `fallido` inyectado por diseño); costo por Turno "no disponible".
- **Latencia y costo (opencode-go, 6 escenarios × 5 repeticiones, 30 Turnos):** 30/30 expectativas reales (14/30 literales); 25 Turnos con audio (excluye 5 `fallido` inyectado), primer audio p50 4985.3 ms / p95 10137.9 ms; total p50 5704.6 ms / p95 10627.0 ms; tasa de error 16.7 % [7.3, 33.6] (5/30, incluye `fallido` inyectado); costo real USD 0.0169 en Turnos medidos (medio 0.000563 USD) y USD 0.0205 con calentamiento y precarga; incluye red y modelo, con STT/TTS simulados.
- **Observabilidad:** traza OTel GenAI de ejemplo sanitizada de 14 spans (`invoke_agent Vox` con STT, chat, herramientas, Memoria, TTS y extracción), opt-in y no-op por defecto; ver [`docs/observabilidad.md`](observabilidad.md).

## Descripción corta (una frase, español)

**Vox** es un asistente de IA por voz en el navegador, con conversación en tiempo real en español e inglés, interrupción, herramientas (clima, web, temporizadores, recordatorios, notas, listas, búsqueda web con fuentes), memoria persistente con PostgreSQL + pgvector y un panel para controlarla, evaluado con un arnés de evals determinista y trazas OTel GenAI opt-in; construido con FastAPI, React + TypeScript, Docker Compose, CI/CD y pruebas E2E con Playwright. La demo pública está preparada para funcionar con una clave del servidor en OpenCode Console (el visitante solo entra a la URL) y conserva BYOK como modo de autoalojamiento; su activación está pendiente.

## Descripción para LinkedIn (español)

> **Vox — asistente de IA por voz, de punta a punta** 🎙️
>
> He construido Vox, una app web para hablar con un asistente de IA que escucha, piensa, responde en voz alta, usa herramientas y recuerda información entre conversaciones. La demo pública está pensada para probarse con solo abrir la URL: el servidor usa una clave de OpenCode Console con créditos acotados y el visitante no introduce ninguna. También conserva el modo BYOK (la clave del visitante se valida en el navegador, viaja por HTTPS y nunca se guarda en el servidor, la base de datos ni los logs).
>
> Qué incluye:
> - Pipeline real de voz STT → LLM → TTS en streaming, **Pulsar para hablar**, **Manos libres** con detección de voz y **Interrupción**.
> - Herramientas: hora y fecha, clima con Open-Meteo, abrir webs de forma segura, temporizadores, recordatorios, notas, listas y búsqueda web nativa con fuentes citadas.
> - **Memoria** a largo plazo con extracción automática de recuerdos, embeddings en PostgreSQL + pgvector y **Panel de memoria** para ver, editar, exportar o borrar todo.
> - Interfaz bilingüe español/inglés, accesible con teclado y lector de pantalla, responsive y auditada con axe.
> - Un arnés de **evals de voz** reproducible (bancos JSON versionados con SHA-256, resultados crudos, informe y tabla del README generados desde los JSON): tool calling 50/50, Memoria 30/30 y Primer audio p50 2397.1 ms / p95 3038.5 ms en modo determinista con el Proveedor falso (overhead propio sin red ni modelo; el costo figura "no disponible"), con límites publicados; corridas reales etiquetadas `opencode-go` versionadas (tool calling 64/100 equivalencia y 22/100 literal; Memoria 8/30 y 2/30; Latencia 30/30 reales / 14/30 literales, primer audio p50 4985.3 ms / p95 10137.9 ms, costo real USD 0.0169 de Turnos medidos / USD 0.0205 con calentamiento y precarga; costo real total USD 0.1310), con solo audio real pendiente de créditos.
> - Observabilidad con trazas **OpenTelemetry GenAI** opt-in (sin contenido sensible por defecto), logs JSON sin secretos, Docker Compose, CI/CD en GitHub Actions, pruebas unitarias, de integración, de UI y E2E con Playwright.
>
> El vídeo de muestra (con voz y subtítulos), la arquitectura, los ADRs, los resultados de la evaluación y las instrucciones para ejecutarlo con Docker están en el repositorio: [README ES](https://github.com/JuanAresse/asistente-ia-voz/blob/main/README.md) · [README EN](https://github.com/JuanAresse/asistente-ia-voz/blob/main/README.en.md) · [evaluación de voz](https://github.com/JuanAresse/asistente-ia-voz/blob/main/docs/evaluacion-voz.md). La demo pública está preparada para desplegarse en un Cloud Server de DonWeb con Docker Compose + Caddy (HTTPS automático), clave del servidor en OpenCode Console (créditos) y búsqueda web por su API HTTP.
>
> 🔗 Código y vídeo: https://github.com/JuanAresse/asistente-ia-voz
> 🎬 Demo pública: pendiente de activación (se añadirá la URL aquí cuando esté verificada).

## Bullets para CV (español)

- **Vox — Asistente IA por voz full-stack (proyecto de portafolio).** Aplicación web de voz en tiempo real con FastAPI (Python 3.13), React 19 + TypeScript, PostgreSQL 17 + pgvector, Docker Compose y GitHub Actions; [README ES/EN](../README.md) y [vídeo de muestra de 3:08](demo/vox-demo.mp4).
- Diseñé e implementé el pipeline STT → LLM → TTS por WebSocket con streaming y TTS por frases, modos **Pulsar para hablar** y **Manos libres**, **Interrupción** con cancelación y persistencia del **Turno** interrumpido, reconexión automática y búsqueda web nativa.
- Implementé la demo pública con clave del servidor en OpenCode Console (créditos, API compatible con OpenAI y búsqueda web por HTTP) y el modo BYOK con **Clave** solo en memoria, redacción en logs/errores y validación contra el **Proveedor**; cabeceras de seguridad, CORS/`Origin`, validación estricta Pydantic, límites de tasa por IP y logs JSON con trazabilidad sin secretos.
- Construí la **Memoria** con extracción automática de **Recuerdos**, deduplicación/contradicciones por embeddings con pgvector, **Notas**, **Listas**, **Avisos** con planificador y reclamación atómica, y **Panel de memoria** con exportación JSON y borrado total por **Perfil**.
- Construí un arnés de **evals de voz** con bancos JSON versionados (50 casos de tool calling con 100.0 % de exactitud [92.9, 100.0], 30 escenarios de Memoria con 100.0 % [88.7, 100.0] y 0 contaminación, 9 escenarios de Interrupción/VAD, 6 × 20 Turnos de latencia con primer audio p50 2397.1 ms / p95 3038.5 ms), graders deterministas, intervalos de Wilson, costo "no disponible" sin tarifa verificada y límites publicados ([informe](evaluacion-voz.md)); corridas reales `opencode-go` versionadas con criterio de equivalencia y resultado literal (tool calling 64/100 / 22/100; Memoria 8/30 / 2/30; Latencia 30/30 / 14/30 con primer audio p50 4985.3 ms / p95 10137.9 ms; costo real USD 0.0169 de Turnos medidos / USD 0.0205 con calentamiento y precarga; total USD 0.1310) y solo corrida de audio real pendiente de créditos.
- Instrumenté trazas **OpenTelemetry GenAI** opt-in por Turno (14 spans de ejemplo sanitizados sin contenido ni claves, no-op por defecto) y documenté la brecha del estándar en un ADR.
- Cobertura en cuatro costuras: integración de API/WebSocket contra PostgreSQL y **Proveedor falso**, dominio puro, Vitest/Testing Library y E2E con Playwright (español/inglés, teclado, responsive y auditoría axe); CI con lint, tipos, pruebas, evals deterministas, E2E y build de imágenes Docker.
- Documentación de portafolio: README bilingüe con resultados y límites arriba, ADRs 0001–0009, glosario, especificación, guía de despliegue, checklist de activación y guion del vídeo.

## Short description (English)

**Vox** is a browser-based voice AI assistant prepared for a public demo backed by a server-side key on OpenCode Console credits (visitors just open the URL; BYOK remains available for self-hosting), with real-time bilingual (Spanish/English) voice conversations, interruption, tools (weather, safe web opening, timers, reminders, notes, lists, web search with sources), long-term memory backed by PostgreSQL + pgvector with a memory panel, a deterministic voice-evals harness (JSON banks with SHA-256 manifests, raw results, generated report) and opt-in OpenTelemetry GenAI traces, plus Docker Compose, CI/CD, accessibility and Playwright E2E tests (FastAPI + React + TypeScript).

Measured results (deterministic `fake` mode with the Fake Provider, so they verify the harness, contract and in-process pipeline overhead, **not** model quality; real `opencode-go` chat/embeddings runs with simulated audio are versioned: tool calling 64/100 equivalence / 22/100 literal, Memory 8/30 / 2/30, Latency 30/30 real / 14/30 literal with time to first audio p50 4985.3 ms / p95 10137.9 ms and real cost USD 0.0169 over measured Turns / USD 0.0205 including warm-up and preload, total real cost USD 0.1310; only the planned `opencode-console` real-audio mode is pending credits and not implemented in Phase B, ticket 14; fake cost "not available"):

- **Tool calling:** 50/50 cases, 100.0 % accuracy (95 % CI [92.9, 100.0]).
- **Memory:** 30/30 scenarios, 100.0 % (95 % CI [88.7, 100.0]), 0 cross-profile contamination, 0 residual duplicates.
- **Interruption/VAD (headless Chromium, small N):** 9/9 scenarios OK, 0 VAD false positives, 1 documented false negative, audio stopped 1/1, interrupted Turn persisted 2/2, context kept 2/2.
- **Latency:** time to first audio p50 2397.1 ms / p95 3038.5 ms; error rate 16.7 % [11.1, 24.4] (20/120, includes the `fallido` scenario injected by design); cost per Turn "not available".
- **Latency (opencode-go, real chat/embeddings, simulated audio):** 30/30 real expectations (14/30 literal), 25 Turns with audio, time to first audio p50 4985.3 ms / p95 10137.9 ms; total p50 5704.6 ms / p95 10627.0 ms; real cost USD 0.0169 over measured Turns (USD 0.0205 including warm-up and preload).
- **Observability:** 14-span sanitized OTel GenAI example trace (`invoke_agent Vox` with STT, chat, tools, Memory, TTS and extraction), opt-in and no-op by default.

- **Repository:** https://github.com/JuanAresse/asistente-ia-voz
- **README:** [English](../README.en.md) · [Español](../README.md) · **Evals report (Spanish):** [`docs/evaluacion-voz.md`](evaluacion-voz.md)
- **Demo video:** `docs/demo/vox-demo.mp4` (reproducible recording with the local fake provider, synthesized Spanish voiceover and subtitles)
- **Public demo:** pending activation by the owner on a DonWeb Cloud Server with Docker Compose + Caddy and a server-side OpenCode Console key; no live URL has been invented. See [`docs/deploy.md`](deploy.md).
