# Vox — Asistente IA por voz

**Vox** es una aplicación web de voz donde el **Usuario** conversa con un asistente de IA que escucha, piensa, responde en voz alta, usa **Herramientas** y recuerda información entre conversaciones; es un proyecto de portafolio con backend real, frontend, base de datos, CI/CD, evals de voz, trazas OTel y despliegue reproducible con Docker.

Español · [English](README.en.md)

![Versión](https://img.shields.io/badge/versión-v1.1-blue) ![Licencia](https://img.shields.io/badge/licencia-MIT-green) ![CI](https://img.shields.io/badge/CI-GitHub%20Actions-yellow) ![Estado](https://img.shields.io/badge/demo%20pública-pendiente%20de%20activación-orange)

[![Vídeo de muestra de Vox](docs/demo/vox-demo-poster.png)](docs/demo/vox-demo.mp4)

▶️ **[Ver vídeo de muestra (MP4, 3:08)](docs/demo/vox-demo.mp4)** · [Guion y storyboard](docs/demo/guion.md) · [Subtítulos WebVTT](docs/demo/vox-demo.es.vtt) · [Descripción para CV/LinkedIn](docs/portafolio.md)

> **Sobre el vídeo:** es una grabación real y reproducible de la app en local con el **Proveedor falso** incluido para pruebas/E2E (sin credenciales externas), voz sintetizada en español, subtítulos incrustados y pista WebVTT. Muestra el flujo **BYOK** (la **Clave** se escribe en la app); no aparenta ser una sesión contra un proveedor real ni una demo pública activa. Procedimiento en [`docs/demo/guion.md`](docs/demo/guion.md).

## Resultados de la evaluación

Tabla generada desde los resultados crudos versionados de `backend/evals/resultados/` (la corrida más reciente por banco y modo) y la traza OTel de ejemplo con `python -m evals tabla-resultados`. No editar a mano: `python -m evals tabla-resultados --verificar` y `pytest` fallan si el README y los JSON se desincronizan. Metodología, tablas completas, hashes y análisis de fallos en [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md).

<!-- resultados:inicio -->
| Métrica | Resultado | N | Modo y condiciones |
|---|---|---|---|
| Tool calling | fake: 50/50 · 100.0 % [92.9, 100.0] · 2.20 pasos<br>opencode-go (deepseek-v4.1-flash): 64/100 · 64.0 % [54.2, 72.7] · 2.00 pasos · literal 22/100 | 50 (fake) · 100 (opencode-go) | fake: verifica arnés, contrato y grader, no la calidad de un modelo; real: chat + embeddings reales, audio simulado |
| Memoria | fake: 30/30 · 100.0 % [88.7, 100.0] · contaminación 0 · duplicados 0<br>opencode-go (deepseek-v4.1-flash): 8/30 · 26.7 % [14.2, 44.5] · contaminación 0 · duplicados 3 · literal 2/30 | 30 (fake) · 30 (opencode-go) | fake: PostgreSQL + pgvector y prompt del Proveedor falso, no la calidad de un modelo; real: chat + embeddings reales, audio simulado |
| Interrupción / VAD | fake: 9/9 OK · FP 0 · FN 1 (1 doc.) · audio detenido 1/1 · persistido 2/2 · contexto conservado 2/2 | 9 (fake) | fake: Chromium headless con Silero VAD y WAV etiquetados; N chico (con N<5, p95 = máximo observado) |
| Primer audio p50 / p95 | fake: 2397.1 / 3038.5 ms<br>opencode-go (deepseek-v4.1-flash): 4985.3 / 10137.9 ms | 100 de 120 Turnos (fake) · 25 de 30 Turnos (opencode-go) | fake: overhead propio sin red ni modelo; real: incluye red y modelo, audio simulado; p50/p95 nearest-rank |
| Costo por Turno | fake: no disponible (modelos falsos sin tarifa verificada)<br>opencode-go (deepseek-v4.1-flash): 0.000563 USD | 120 (fake) · 30 (opencode-go) | solo con uso reportado y tabla de precios versionada; no se estiman tarifas; los modelos falsos no tienen tarifa |
| Tasa de error | fake: 16.7 % [11.1, 24.4] (20/120 Turnos fallidos)<br>opencode-go (deepseek-v4.1-flash): 16.7 % [7.3, 33.6] (5/30 Turnos fallidos) | 120 (fake) · 30 (opencode-go) | Turnos fallidos / intentos con IC 95 % Wilson; incluye el escenario `fallido` inyectado por diseño |
| Traza OTel | 14 spans · invoke_agent Vox | 1 Turno | opt-in y no-op por defecto; ejemplo sanitizado de un Turno con Proveedor falso, sin contenido |
<!-- resultados:fin -->

### Tres límites honestos

1. **Demo pública pendiente de activación.** El despliegue en DonWeb (Cloud Server + dominio + clave de servicio de OpenCode Console con créditos) está preparado en el repositorio pero **no activo**: no hay URL pública verificada y el workflow de deploy se omite mientras `DEPLOY_ENABLED` no sea `true`. Guía y checklist en [`docs/deploy.md`](docs/deploy.md).
2. **El modo `fake` no mide la calidad de un modelo.** Las cifras `fake` usan el **Proveedor falso** determinista: miden el overhead propio del pipeline sin red ni modelo y verifican el arnés, el contrato WebSocket/REST, las **Herramientas**, la persistencia, el grader y la Interrupción/VAD con WAV sintetizados; **no** prueban calidad de selección de Herramientas, respuestas, STT/TTS reales, latencia de red ni costo (por eso el costo figura "no disponible" en `fake`). Las corridas reales `opencode-go` (chat y embeddings reales, audio simulado) de tool calling (64/100 con equivalencia, 22/100 literal), Memoria (8/30 y 2/30) y Latencia (30/30 expectativas reales y 14/30 literales; 6 escenarios × 5 repeticiones; primer audio p50 4985.3 ms / p95 10137.9 ms; costo real USD 0.0169 en los 30 Turnos medidos y USD 0.0205 con calentamiento y precarga) ya están versionadas con un costo real total de USD 0.1310 y límites publicados; solo el modo previsto de audio real (`opencode-console`, pendiente de créditos y no implementado en Fase B, ticket 14) sigue pendiente. Detalle en [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md) y [ADR 0008](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).
3. **Interrupción/VAD tiene N chico y corre en Chromium headless.** Usa micrófono falso con WAV etiquetados y Silero VAD local; los tiempos son cotas del entorno headless (no de un móvil, micrófono real, acentos ni red real) y con N<5 el p95 es el máximo observado, no una cola estable. Límites completos en [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md#límites).

## Qué es Vox

- **Voz bilingüe:** **Pulsar para hablar** y **Manos libres** con **Silero VAD** (ONNX Runtime Web en un **Web Worker**) sobre PCM 16 kHz de **AudioWorklet**, **Interrupción**, **Transcripción** en vivo y TTS por frases en streaming (STT → modelo → TTS detrás de adaptadores compatibles con OpenAI).
- **Conversaciones y Memoria:** historial por **Perfil**, resumen rodante, **Recuerdos** con embeddings en PostgreSQL + pgvector, extracción automática, **Notas**, **Listas**, **Avisos** (temporizadores y recordatorios) y **Panel de memoria** con exportación JSON y borrado total.
- **Herramientas:** `hora_fecha`, `clima` (Open-Meteo), `abrir_web` con validación de URL, `temporizador`, `recordatorio`, `notas`, `listas`, `recuerdo` y `buscar_web` con fuentes citadas; bucle de tool calling acotado y argumentos validados con Pydantic.
- **Proveedor y Clave:** modo servidor con clave de OpenCode Console (demo pública) o **BYOK** (onboarding en la app; la **Clave** se valida contra el **Proveedor**, viaja por HTTPS y nunca se guarda en base de datos, ficheros ni logs).
- **Calidad:** bilingüe es/en con `Intl` y auditoría axe, accesible por teclado, endurecimiento de errores/reconexión/límites de tasa/cabeceras, logs JSON sin secretos, CI/CD, evals deterministas y observabilidad OTel GenAI opt-in.

Detalle completo de cada funcionalidad en [`docs/funcionalidades.md`](docs/funcionalidades.md) (español). Stack: Python 3.13 + FastAPI + SQLAlchemy/Alembic + PostgreSQL 17/pgvector; React 19 + TypeScript + Vite + Tailwind + Zustand + TanStack Query + i18next; pytest + Vitest + Playwright/axe; Docker Compose, GitHub Actions, Caddy; Ruff + mypy estricto + ESLint + TypeScript estricto.

## Demo

- Vídeo reproducible (3:08, con voz y subtítulos): [`docs/demo/vox-demo.mp4`](docs/demo/vox-demo.mp4) · póster [`docs/demo/vox-demo-poster.png`](docs/demo/vox-demo-poster.png) · subtítulos [`docs/demo/vox-demo.es.vtt`](docs/demo/vox-demo.es.vtt) y [`docs/demo/vox-demo.es.srt`](docs/demo/vox-demo.es.srt).
- **Demo pública:** pendiente de activación por el propietario; no se ha inventado ninguna URL. Cuando exista una URL verificada se añadirá aquí y en [`docs/portafolio.md`](docs/portafolio.md). Placeholder para CV: `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR`.

## Cómo se evalúa (y qué NO prueba)

Los bancos son JSON versionados con manifiesto SHA-256; los graders son deterministas (sin juez LLM) y los resultados crudos se guardan como JSON en `backend/evals/resultados/`. Guía completa del arnés en [`backend/evals/README.md`](backend/evals/README.md) y decisión en el [ADR 0008](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).

| Banco | Qué mide | N |
|---|---|---|
| `tool_calling` | Contrato de tool calling de las 9 **Herramientas** en español e inglés: una y varias Herramientas, sin Herramienta, argumentos inválidos, errores estructurados, búsqueda web desactivada y límite de iteraciones | 50 casos |
| `memoria` | Ciclo de vida de la **Memoria** en 7 categorías: guardar explícito y automático, actualizar preferencia, contradecir, olvidar, aislar **Perfiles** y fallback sin embeddings | 30 escenarios |
| `interrupcion` | **Manos libres** e **Interrupción** en Chromium headless con WAV etiquetados y micrófono falso: FP/FN del VAD, cierre por silencio, parada de audio, `cancel`, persistencia y contexto siguiente | 9 escenarios |
| `latencia` | Tiempo a primer audio y p50/p95 por etapa (`stt`, `contexto`, `primer_delta`, `tts`, `total`), estados, tokens, tasa de error y costo sobre 6 escenarios fijos × N repeticiones | 6 × N |

| Modo | Qué prueba | Qué NO prueba |
|---|---|---|
| `fake` (determinista, por defecto) | Arnés, contrato WebSocket/REST, ejecución de **Herramientas**, persistencia, grader, métricas por etapa e **Interrupción**/VAD con WAV etiquetados; overhead propio sin red | Calidad de un modelo, red externa, STT/TTS reales, latencia de un LLM real ni costo (modelos falsos sin tarifa: "no disponible") |
| `opencode-go` (real, opcional) | Chat y embeddings reales contra OpenCode Go: selección de **Herramientas**, **Memoria**, latencia del modelo y red del proveedor, con presupuesto máximo | STT/TTS reales, red de audio y calidad de voz (audio simulado determinista); depende de `OPENCODE_API_KEY` y presupuesto |
| `opencode-console` (previsto, no implementado) | Audio real (STT/TTS), chat, embeddings y búsqueda web cuando el propietario cargue créditos | Comparaciones entre proveedores; no disponible hoy (pendiente de créditos OpenCode Console; modo previsto, no implementado en Fase B, ticket 14) |

Desde `backend/` (con PostgreSQL + pgvector migrados y `DATABASE_URL`):

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake
python -m evals run --banco memoria --modo fake
python -m evals run --banco latencia --modo fake --repeticiones 20
python -m evals reporte --verificar
python -m evals tabla-resultados --verificar
```

La corrida de `interrupcion` se ejecuta en el navegador con `npm run eval:interrupcion` desde `frontend/` (stack y pasos en [`backend/evals/README.md`](backend/evals/README.md#banco-interrupcion-v1-y-arnés-de-navegador)). Las corridas reales con OpenCode Go se documentan con su comando y tope `--presupuesto-max-usd`; si falta la clave o los créditos se publican como pendientes, sin cifras simuladas.

## Arquitectura y decisiones

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Navegador (React 19 + TypeScript · Vite)                                     │
│  Captura AudioWorklet + Silero VAD (Web Worker) + Interrupción · Web Audio   │
│  Cola de reproducción Web Audio · Transcripción · i18n es/en · Accesibilidad │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │ HTTPS /api/*   +   WSS /ws/conversation
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ Caddy (HTTPS automático) → Nginx frontend · proxy /api y /ws → backend       │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ FastAPI (un solo proceso/worker)                                             │
│  REST /api/* + WebSocket /ws/conversation + comprobación de Perfil           │
│  Sesión de Turnos: STT → chat en streaming → TTS por frases + turn_metrics   │
│  Bucle de Herramientas (máx. 5) · Memoria · Planificador de Avisos           │
│  Trazas OTel GenAI opt-in (no-op por defecto) · Logs JSON sin secretos       │
└───────────────┬───────────────────────────────────┬──────────────────────────┘
                │                                   │
                ▼                                   ▼
   PostgreSQL 17 + pgvector              Proveedor compatible con OpenAI
   (contenedor en DonWeb)                (OpenCode Console en la demo pública)
   Perfiles, Conversaciones, Turnos,      Chat · STT · TTS · embeddings
   Recuerdos, Notas, Listas, Avisos       + búsqueda web (OpenCode Console / OpenAI)
                                          ▲ Clave del servidor (demo) o BYOK, solo en memoria
                │
                ├──► Open-Meteo (Herramienta clima; URL configurables para pruebas)
                └──► Evals: python -m evals (bancos JSON → resultados crudos →
                     docs/evaluacion-voz.md y tabla de resultados de los README)
```

- Vocabulario del dominio en [`GLOSSARY.md`](GLOSSARY.md); especificación del producto en [`.scratch/asistente-voz/spec.md`](.scratch/asistente-voz/spec.md) y tickets en [`.scratch/asistente-voz/issues/`](.scratch/asistente-voz/issues/); spec de evals y OTel en [`.scratch/vox-evals/spec.md`](.scratch/vox-evals/spec.md).
- Capas del backend: dominio puro (`app/domain`), aplicación (`app/services`, `app/tools`), adaptadores (`app/providers`, modelos SQLAlchemy, hub WebSocket, `app/observability`) y borde HTTP/WebSocket (`app/api`). El frontend separa audio, máquina de estados pura de conversación, cliente API/WebSocket, stores, i18n y componentes.
- Decisiones de arquitectura (ADRs):
  - [0001 — Pipeline de voz en backend](docs/adr/0001-pipeline-de-voz-en-backend.md)
  - [0002 — Sin modo demo: BYOK](docs/adr/0002-sin-modo-demo-byok.md)
  - [0003 — Despliegue público gestionado](docs/adr/0003-despliegue-publico-gestionado.md)
  - [0004 — FastAPI + React](docs/adr/0004-fastapi-react.md)
  - [0005 — Perfil anónimo por navegador](docs/adr/0005-perfil-anonimo-por-navegador.md)
  - [0006 — Demo pública con clave del servidor en OpenCode Console](docs/adr/0006-demo-publica-clave-servidor-opencode.md)
  - [0007 — Despliegue en DonWeb con Docker Compose y Caddy](docs/adr/0007-despliegue-donweb-docker.md)
  - [0008 — Evaluación de voz con Proveedor falso y corridas reales](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md)
  - [0009 — Trazas OTel GenAI opt-in](docs/adr/0009-otel-genai-opt-in.md)

## Quick start (Docker Compose)

Requisitos: Docker Desktop (o Docker Engine + Compose v2).

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

1. Copiá `.env.example` a `.env` (no hace falta ninguna **Clave** para arrancar).
2. `docker compose up --build` levanta PostgreSQL 17 + pgvector con healthcheck, aplica las migraciones Alembic al arrancar el backend y sirve el frontend con Nginx (proxy de `/api` y `/ws`).
3. Abrí <http://localhost:8080> (o `FRONTEND_PORT`): sin `OPENAI_API_KEY` se muestra el onboarding **BYOK** en español e inglés; también responden <http://localhost:8000/api/health>, <http://localhost:8000/api/ready> y <http://localhost:8000/docs>.

Variables clave (tabla completa en [`docs/configuracion.md`](docs/configuracion.md) y [`.env.example`](.env.example)):

- `OPENAI_API_KEY`: vacío ⇒ onboarding **BYOK**; definido (p. ej. clave `oc_sk_...` de OpenCode Console) ⇒ modo servidor con esa **Clave**.
- `OPENAI_BASE_URL`, `DEFAULT_CHAT_MODEL`, `DEFAULT_STT_MODEL`, `DEFAULT_TTS_MODEL`, `DEFAULT_EMBEDDINGS_MODEL`, `DEFAULT_TTS_VOICE_ES`, `DEFAULT_TTS_VOICE_EN`: proveedor, modelos y voces.
- `WEB_SEARCH_PROVIDER` (`openai` | `opencode` | `none`), `OPENCODE_WEB_SEARCH_URL`: búsqueda web del modo servidor.
- `DATABASE_URL` (o `POSTGRES_*`), `BACKEND_PORT`, `FRONTEND_PORT`, `CORS_ORIGINS`, `LOG_LEVEL`: base de datos, puertos, orígenes y logs.
- `MEMORY_*`, `EMBEDDINGS_DIMENSION`, `AVISOS_SCHEDULER_INTERVAL_SECONDS`, `RATE_LIMIT_*`: **Memoria**, **Avisos** y límites de tasa.
- `OTEL_*`: trazas opcionales apagadas por defecto (ver [Observabilidad](#observabilidad)).

Desarrollo sin Docker (backend con venv y frontend con Vite) en [`docs/configuracion.md`](docs/configuracion.md#desarrollo-sin-docker).

## Tests y CI

```bash
# Backend (requiere DATABASE_URL con PostgreSQL + pgvector migrado)
cd backend
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\mypy app evals tests alembic
.venv\Scripts\pytest -q

# Frontend
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

- `pytest -q` incluye costura 1 (API/WebSocket reales contra PostgreSQL y **Proveedor falso**), costura 4 (dominio puro), arnés de evals, observabilidad OTel y pruebas de documentación: enlaces relativos de ambos README y `docs/`, tabla de resultados idéntica a la generada desde los JSON (`test_tabla_resultados.py`), cobertura de variables y estado de activación.
- **E2E (Playwright):** Chromium con micrófono falso, **Proveedor falso** (`python -m tests.fake_provider_server`), backend y frontend compilado; flujos es/en, teclado, responsive, axe, **Manos libres**/**Interrupción** y **Conversaciones**:

```bash
cd frontend
npx playwright install chromium   # solo la primera vez
npm run test:e2e
```

  El stack que deben tener levantado (backend con `OPENAI_API_KEY=sk-e2e` y `OPENAI_BASE_URL=http://127.0.0.1:8787/v1`, frontend en `http://127.0.0.1:4173`, PostgreSQL migrado) y `npm run eval:interrupcion` están descritos en [`backend/evals/README.md`](backend/evals/README.md).
- **Evals:** comandos en [Cómo se evalúa](#cómo-se-evalúa-y-qué-no-prueba) y en [`backend/evals/README.md`](backend/evals/README.md).
- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): jobs `backend` (Ruff, mypy, migraciones, pytest y evals deterministas incluidos `reporte --verificar` y `tabla-resultados --verificar`), `frontend` (ESLint, `tsc`, Vitest, build), `e2e` (Playwright con **Proveedor falso** + PostgreSQL) y `docker` (build de imágenes).
- **CD** ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)): por SSH a DonWeb cuando `DEPLOY_ENABLED=true` y los secretos `DONWEB_*` existen; hasta entonces se omite sin fallar.

## Observabilidad

Vox exporta trazas **OpenTelemetry GenAI opt-in** por **Turno**, sin contenido sensible por defecto y sin dependencias duras: sin el extra `[otel]` o sin endpoint OTLP la instrumentación es no-op. Con `pip install -e ".[otel]"` y `OTEL_EXPORTER_OTLP_ENDPOINT` (HTTP/protobuf) exporta por OTLP y hace `force_flush()` al apagar; el perfil Compose opcional [`deploy/observabilidad/docker-compose.otel.yml`](deploy/observabilidad/docker-compose.otel.yml) levanta colector OTel + Jaeger en local.

- Árbol de spans (`invoke_agent Vox`, `vox.stt.transcribe`, `chat {modelo}`, `execute_tool {herramienta}`, `vox.tts.synthesize`, `search_memory`, `embeddings {modelo}`, `vox.memory.extract`), atributos `gen_ai.*`/`vox.*`, versión del estándar y huecos en [ADR 0009](docs/adr/0009-otel-genai-opt-in.md) y [`docs/observabilidad.md`](docs/observabilidad.md).
- Traza de ejemplo sanitizada: [`docs/observabilidad/traza-ejemplo.json`](docs/observabilidad/traza-ejemplo.json) y [`docs/observabilidad/traza-ejemplo.png`](docs/observabilidad/traza-ejemplo.png); se regenera con `python -m evals.traza_ejemplo` desde `backend/`.
- Privacidad: nunca se registran texto de conversación, **Recuerdos**, audio, vectores, **Clave** ni mensajes de excepciones (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=NO_CONTENT`, captura de contenido no implementada).

## Despliegue (pendiente de activación)

La instancia pública está preparada para un **Cloud Server / Docker Hosting Cloud de DonWeb** con [`docker-compose.prod.yml`](docker-compose.prod.yml) (PostgreSQL + pgvector, backend, frontend Nginx y **Caddy** con HTTPS automático) y una **Clave del servidor** de OpenCode Console con créditos: el visitante entra a la URL sin aportar **Clave** (BYOK sigue disponible si no se define `OPENAI_API_KEY`). Ver [ADR 0007](docs/adr/0007-despliegue-donweb-docker.md).

**Estado actual:** la activación sigue **pendiente de activación por el propietario** (contratar Cloud Server y dominio en DonWeb, saldo y clave de servicio de OpenCode Console, DNS y secretos). No hay URL pública configurada ni verificada; el workflow de deploy permanece desactivado hasta definir `DEPLOY_ENABLED=true`, `PUBLIC_URL` y los secretos `DONWEB_*`. Guía paso a paso y checklist en [`docs/deploy.md`](docs/deploy.md) (con [`deploy/donweb/Caddyfile`](deploy/donweb/Caddyfile), [`.env.production.example`](.env.production.example) y [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)).

El propietario puede recorrer las etapas humanas con el wizard interactivo [`scripts/wizard_activacion_vox.sh`](scripts/wizard_activacion_vox.sh) (`bash scripts/wizard_activacion_vox.sh`), validado estáticamente con `bash -n` y sin ejecutar en esta fase.

Antes de activar, el stack de producción se verifica en local sin credenciales reales con [`scripts/smoke_produccion.py`](scripts/smoke_produccion.py) y el override [`deploy/smoke/docker-compose.smoke.yml`](deploy/smoke/docker-compose.smoke.yml): valida el compose, levanta Caddy + Nginx + backend + PostgreSQL con el **Proveedor falso** y comprueba SPA, cabeceras, salud, modo servidor y un **Turno** por WebSocket (resultado en [`docs/deploy.md`](docs/deploy.md#11-smoke-local-de-producción)).

## Limitaciones y próximos pasos

- El despliegue público no está activo (requiere servicios pagos y credenciales del propietario); no hay URL pública ni smoke público ejecutado.
- Las corridas reales `opencode-go` de tool calling, Memoria y Latencia están versionadas (tool calling 64/100 equivalencia / 22/100 literal; Memoria 8/30 / 2/30; Latencia 30/30 real / 14/30 literal, costo real USD 0.0169 de Turnos medidos / USD 0.0205 con calentamiento y precarga; costo real total USD 0.1310); solo el modo previsto de audio real `opencode-console` sigue pendiente de créditos (no implementado en Fase B, ticket 14), y las cifras `fake` no miden calidad de modelo ni latencia real (ver [Tres límites honestos](#tres-límites-honestos) y [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md)).
- El vídeo de muestra es una grabación reproducible con **Proveedor falso** y flujo BYOK; no se re-grabó con proveedor real.
- Próximos pasos: activar DonWeb y la clave de servicio; el modo previsto de evals de audio real `opencode-console` (ticket 14) queda pendiente de créditos de OpenCode Console (el 26/12/2026 el propietario decidió no hacer la corrida por ahora); si se retoma, regenerar `docs/evaluacion-voz.md` y la tabla con `python -m evals reporte` y `python -m evals tabla-resultados`.

## Documentación

- [Funcionalidades (detalle)](docs/funcionalidades.md) · [Configuración, entorno y estructura](docs/configuracion.md)
- [Evaluación de voz: método, tablas, hashes y límites](docs/evaluacion-voz.md) · [Arnés de evals](backend/evals/README.md)
- [Write-up (publicado en LinkedIn el 26/12/2026): Cómo medí barge-in y latencia en mi asistente de voz](docs/writeup-evals-voz.md)
- [Observabilidad: trazas OTel GenAI y traza de ejemplo](docs/observabilidad.md)
- [Guía de despliegue y checklist de activación](docs/deploy.md)
- [Descripción para CV/LinkedIn](docs/portafolio.md) · [Guion y subtítulos del vídeo](docs/demo/guion.md)
- [Glosario del dominio](GLOSSARY.md) · [Especificación del sistema](.scratch/asistente-voz/spec.md) · [Spec de evals y OTel](.scratch/vox-evals/spec.md) · [Tickets del producto](.scratch/asistente-voz/issues/) · [Tickets de evals](.scratch/vox-evals/issues/)
- ADRs: [0001](docs/adr/0001-pipeline-de-voz-en-backend.md) · [0002](docs/adr/0002-sin-modo-demo-byok.md) · [0003](docs/adr/0003-despliegue-publico-gestionado.md) · [0004](docs/adr/0004-fastapi-react.md) · [0005](docs/adr/0005-perfil-anonimo-por-navegador.md) · [0006](docs/adr/0006-demo-publica-clave-servidor-opencode.md) · [0007](docs/adr/0007-despliegue-donweb-docker.md) · [0008](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md) · [0009](docs/adr/0009-otel-genai-opt-in.md)

## Licencia

Este proyecto se distribuye bajo la licencia [MIT](LICENSE).
