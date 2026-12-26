# Vox — Voice AI Assistant

**Vox** is a browser-based voice app where the **User** talks to an AI assistant that listens, thinks, answers out loud, uses **Tools** and remembers information across conversations; it is a portfolio project with a real backend, frontend, database, CI/CD, voice evals, OTel traces and a reproducible Docker deployment.

[Español](README.md) · English

![Version](https://img.shields.io/badge/version-v1.1-blue) ![License](https://img.shields.io/badge/license-MIT-green) ![CI](https://img.shields.io/badge/CI-GitHub%20Actions-yellow) ![Status](https://img.shields.io/badge/public%20demo-pending%20activation-orange)

[![Vox demo video](docs/demo/vox-demo-poster.png)](docs/demo/vox-demo.mp4)

▶️ **[Watch the demo video (MP4, 3:08)](docs/demo/vox-demo.mp4)** · [Script and storyboard (Spanish)](docs/demo/guion.md) · [WebVTT subtitles](docs/demo/vox-demo.es.vtt) · [CV/LinkedIn description (Spanish)](docs/portafolio.md)

> **About the video:** it is a real, reproducible recording of the app running locally with the bundled **Fake Provider** used for tests/E2E (no external credentials), with a synthesized Spanish voice, burned-in subtitles and a WebVTT track. It shows the **BYOK** flow (the **Key** is typed into the app); it does not pretend to be a session against a real provider or an active public demo. Procedure in [`docs/demo/guion.md`](docs/demo/guion.md) (Spanish).

## Evaluation results

Table generated from the versioned raw results in `backend/evals/resultados/` (latest run per bank and mode) and the example OTel trace by `python -m evals tabla-resultados`. Do not edit by hand: `python -m evals tabla-resultados --verificar` and `pytest` fail if the README and the JSON files drift apart. Methodology, full tables, hashes and failure analysis in [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md) (Spanish).

<!-- resultados:inicio -->
| Metric | Result | N | Mode and conditions |
|---|---|---|---|
| Tool calling | fake: 50/50 · 100.0 % [92.9, 100.0] · 2.20 steps<br>opencode-go (deepseek-v4.1-flash): 64/100 · 64.0 % [54.2, 72.7] · 2.00 steps · literal 22/100 | 50 (fake) · 100 (opencode-go) | fake: checks harness, contract and grader, not model quality; real: real chat + embeddings, simulated audio |
| Memory | fake: 30/30 · 100.0 % [88.7, 100.0] · cross-profile contamination 0 · duplicates 0<br>opencode-go (deepseek-v4.1-flash): 8/30 · 26.7 % [14.2, 44.5] · cross-profile contamination 0 · duplicates 3 · literal 2/30 | 30 (fake) · 30 (opencode-go) | fake: PostgreSQL + pgvector and fake-provider prompt, not model quality; real: real chat + embeddings, simulated audio |
| Interruption / VAD | fake: 9/9 OK · FP 0 · FN 1 (1 documented) · audio stopped 1/1 · persisted interrupted 2/2 · context kept 2/2 | 9 (fake) | fake: headless Chromium with Silero VAD and labelled WAVs; small N (with N<5, p95 = observed max) |
| Time to first audio p50 / p95 | fake: 2397.1 / 3038.5 ms<br>opencode-go (deepseek-v4.1-flash): 4985.3 / 10137.9 ms | 100 of 120 Turns (fake) · 25 of 30 Turns (opencode-go) | fake: in-process overhead without network or model; real: includes network and model, simulated audio; nearest-rank p50/p95 |
| Cost per Turn | fake: not available (fake models have no verified tariff)<br>opencode-go (deepseek-v4.1-flash): 0.000563 USD | 120 (fake) · 30 (opencode-go) | only with reported usage and a versioned price table; tariffs are not estimated; fake models have no tariff |
| Error rate | fake: 16.7 % [11.1, 24.4] (20/120 failed Turns)<br>opencode-go (deepseek-v4.1-flash): 16.7 % [7.3, 33.6] (5/30 failed Turns) | 120 (fake) · 30 (opencode-go) | failed Turns / attempts with Wilson 95 % CI; includes the `fallido` scenario injected by design |
| OTel trace | 14 spans · invoke_agent Vox | 1 Turn | opt-in and no-op by default; sanitized example of one Turn with fake provider, no content |
<!-- resultados:fin -->

### Three honest limits

1. **Public demo pending activation.** The DonWeb deployment (Cloud Server + domain + OpenCode Console service key with credits) is prepared in the repository but **not active**: there is no verified public URL and the deploy workflow is skipped while `DEPLOY_ENABLED` is not `true`. Guide and checklist in [`docs/deploy.md`](docs/deploy.md) (Spanish).
2. **`fake` mode does not measure model quality.** The `fake` figures use the deterministic **Fake Provider**: they measure the pipeline's own overhead without network or model and verify the harness, the WebSocket/REST contract, the **Tools**, persistence, the grader and Interruption/VAD with synthesized WAVs; they do **not** prove tool-selection quality, answer quality, real STT/TTS, network latency or cost (that is why cost reads "not available" in `fake`). The real `opencode-go` runs (real chat and embeddings, simulated audio) for tool calling (64/100 equivalence, 22/100 literal), Memory (8/30 and 2/30) and Latency (30/30 real expectations and 14/30 literal; 6 scenarios × 5 repetitions; time to first audio p50 4985.3 ms / p95 10137.9 ms; real cost USD 0.0169 over the 30 measured Turns and USD 0.0205 including warm-up and preload) are versioned with a total real cost of USD 0.1310 and published limits; only the planned real-audio mode (`opencode-console`, pending credits and not implemented in Phase B, ticket 14) is still pending. Details in [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md) and [ADR 0008](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).
3. **Interruption/VAD has a small N and runs in headless Chromium.** It uses a fake microphone with labelled WAVs and local Silero VAD; timings are bounds for the headless environment (not a phone, real microphone, accents or real network) and with N<5 the p95 is the observed maximum, not a stable tail. Full limits in [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md#límites) (Spanish).

## What Vox is

- **Bilingual voice:** **Push to talk** and **Hands-free** with **Silero VAD** (ONNX Runtime Web in a **Web Worker**) over 16 kHz PCM from an **AudioWorklet**, **Interruption**, live **Transcript** and streaming sentence-by-sentence TTS (STT → model → TTS behind OpenAI-compatible adapters).
- **Conversations and Memory:** per-**Profile** history, rolling summary, **Memories** with embeddings in PostgreSQL + pgvector, automatic extraction, **Notes**, **Lists**, **Reminders** (timers and reminders) and a **Memory panel** with JSON export and full wipe.
- **Tools:** `hora_fecha`, `clima` (Open-Meteo), `abrir_web` with URL validation, `temporizador`, `recordatorio`, `notas`, `listas`, `recuerdo` and `buscar_web` with cited sources; bounded tool-calling loop and Pydantic-validated arguments.
- **Provider and Key:** server mode with an OpenCode Console key (public demo) or **BYOK** (in-app onboarding; the **Key** is validated against the **Provider**, travels over HTTPS and is never stored in the database, files or logs).
- **Quality:** es/en bilingual UI with `Intl` and axe audits, keyboard accessibility, hardened errors/reconnection/rate limits/headers, JSON logs without secrets, CI/CD, deterministic evals and opt-in OTel GenAI observability.

Full feature catalogue in [`docs/funcionalidades.md`](docs/funcionalidades.md) (Spanish). Stack: Python 3.13 + FastAPI + SQLAlchemy/Alembic + PostgreSQL 17/pgvector; React 19 + TypeScript + Vite + Tailwind + Zustand + TanStack Query + i18next; pytest + Vitest + Playwright/axe; Docker Compose, GitHub Actions, Caddy; Ruff + strict mypy + ESLint + strict TypeScript.

## Demo

- Reproducible video (3:08, voice and subtitles): [`docs/demo/vox-demo.mp4`](docs/demo/vox-demo.mp4) · poster [`docs/demo/vox-demo-poster.png`](docs/demo/vox-demo-poster.png) · subtitles [`docs/demo/vox-demo.es.vtt`](docs/demo/vox-demo.es.vtt) and [`docs/demo/vox-demo.es.srt`](docs/demo/vox-demo.es.srt).
- **Public demo:** pending activation by the owner; no live URL has been invented. Once a verified URL exists it will be added here and in [`docs/portafolio.md`](docs/portafolio.md). CV placeholder: `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR`.

## How it is evaluated (and what it does NOT test)

Banks are versioned JSON files with a SHA-256 manifest; graders are deterministic (no LLM judge) and raw results are stored as JSON in `backend/evals/resultados/`. Full harness guide in [`backend/evals/README.md`](backend/evals/README.md) (Spanish) and decision in [ADR 0008](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).

| Bank | What it measures | N |
|---|---|---|
| `tool_calling` | Tool-calling contract of the 9 **Tools** in Spanish and English: single and multiple tools, no tool, invalid arguments, structured errors, disabled web search and iteration limit | 50 cases |
| `memoria` | **Memory** lifecycle in 7 categories: explicit and automatic saving, preference update, contradiction, forgetting, **Profile** isolation and fallback without embeddings | 30 scenarios |
| `interrupcion` | **Hands-free** and **Interruption** in headless Chromium with labelled WAVs and a fake microphone: VAD FP/FN, silence close, audio stop, `cancel`, persistence and next-turn context | 9 scenarios |
| `latencia` | Time to first audio and p50/p95 per stage (`stt`, `contexto`, `primer_delta`, `tts`, `total`), states, tokens, error rate and cost over 6 fixed scenarios × N repetitions | 6 × N |

| Mode | What it tests | What it does NOT test |
|---|---|---|
| `fake` (deterministic, default) | Harness, WebSocket/REST contract, **Tool** execution, persistence, grader, per-stage metrics and **Interruption**/VAD with labelled WAVs; in-process overhead without network | Model quality, external network, real STT/TTS, real LLM latency or cost (fake models have no tariff: "not available") |
| `opencode-go` (real, optional) | Real chat and embeddings against OpenCode Go: **Tool** selection, **Memory**, model and provider-network latency, under a maximum budget | Real STT/TTS, audio network and voice quality (deterministic simulated audio); depends on `OPENCODE_API_KEY` and budget |
| `opencode-console` (planned, not implemented) | Real audio (STT/TTS), chat, embeddings and web search once the owner tops up credits | Provider comparisons; not available today (pending OpenCode Console credits; planned mode, not implemented in Phase B, ticket 14) |

From `backend/` (with migrated PostgreSQL + pgvector and `DATABASE_URL`):

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake
python -m evals run --banco memoria --modo fake
python -m evals run --banco latencia --modo fake --repeticiones 20
python -m evals reporte --verificar
python -m evals tabla-resultados --verificar
```

The `interrupcion` run executes in the browser with `npm run eval:interrupcion` from `frontend/` (stack and steps in [`backend/evals/README.md`](backend/evals/README.md#banco-interrupcion-v1-y-arnés-de-navegador), Spanish). Real OpenCode Go runs are documented with their command and `--presupuesto-max-usd` cap; if the key or credits are missing they are published as pending, with no simulated figures.

## Architecture and decisions

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ Browser (React 19 + TypeScript · Vite)                                       │
│  AudioWorklet capture + Silero VAD (Web Worker) + Interruption · Web Audio   │
│  Web Audio playback queue · Transcript · es/en i18n · Accessibility          │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │ HTTPS /api/*   +   WSS /ws/conversation
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ Caddy (automatic HTTPS) → Nginx frontend · /api and /ws proxy → backend      │
└───────────────────────────────┬──────────────────────────────────────────────┘
                                │
                                ▼
┌──────────────────────────────────────────────────────────────────────────────┐
│ FastAPI (single process/worker)                                              │
│  REST /api/* + WebSocket /ws/conversation + Profile check                    │
│  Turn session: STT → streaming chat → sentence TTS + turn_metrics            │
│  Tool loop (max 5) · Memory · Reminder scheduler                             │
│  Opt-in OTel GenAI traces (no-op by default) · JSON logs without secrets     │
└───────────────┬───────────────────────────────────┬──────────────────────────┘
                │                                   │
                ▼                                   ▼
   PostgreSQL 17 + pgvector              OpenAI-compatible Provider
   (container on DonWeb)                 (OpenCode Console in the public demo)
   Profiles, Conversations, Turns,        Chat · STT · TTS · embeddings
   Memories, Notes, Lists, Reminders      + web search (OpenCode Console / OpenAI)
                                          ▲ Server key (demo) or BYOK, in memory only
                │
                ├──► Open-Meteo (`clima` Tool; URLs configurable for tests)
                └──► Evals: python -m evals (JSON banks → raw results →
                     docs/evaluacion-voz.md and the README results table)
```

- Domain vocabulary in [`GLOSSARY.md`](GLOSSARY.md); product spec in [`.scratch/asistente-voz/spec.md`](.scratch/asistente-voz/spec.md) and tickets in [`.scratch/asistente-voz/issues/`](.scratch/asistente-voz/issues/); evals and OTel spec in [`.scratch/vox-evals/spec.md`](.scratch/vox-evals/spec.md) (Spanish).
- Backend layers: pure domain (`app/domain`), application (`app/services`, `app/tools`), adapters (`app/providers`, SQLAlchemy models, WebSocket hub, `app/observability`) and HTTP/WebSocket edge (`app/api`). The frontend separates audio, pure conversation state machine, API/WebSocket client, stores, i18n and components.
- Architecture decisions (ADRs):
  - [0001 — Voice pipeline in the backend](docs/adr/0001-pipeline-de-voz-en-backend.md)
  - [0002 — No demo mode: BYOK](docs/adr/0002-sin-modo-demo-byok.md)
  - [0003 — Managed public deployment](docs/adr/0003-despliegue-publico-gestionado.md)
  - [0004 — FastAPI + React](docs/adr/0004-fastapi-react.md)
  - [0005 — Anonymous per-browser Profile](docs/adr/0005-perfil-anonimo-por-navegador.md)
  - [0006 — Public demo with a server-side OpenCode Console key](docs/adr/0006-demo-publica-clave-servidor-opencode.md)
  - [0007 — DonWeb deployment with Docker Compose and Caddy](docs/adr/0007-despliegue-donweb-docker.md)
  - [0008 — Voice evaluation with Fake Provider and real runs](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md)
  - [0009 — Opt-in OTel GenAI traces](docs/adr/0009-otel-genai-opt-in.md)

## Quick start (Docker Compose)

Requirements: Docker Desktop (or Docker Engine + Compose v2).

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

1. Copy `.env.example` to `.env` (no **Key** is needed to start).
2. `docker compose up --build` starts PostgreSQL 17 + pgvector with a healthcheck, applies Alembic migrations when the backend boots and serves the frontend through Nginx (proxying `/api` and `/ws`).
3. Open <http://localhost:8080> (or `FRONTEND_PORT`): without `OPENAI_API_KEY` the **BYOK** onboarding appears in Spanish and English; <http://localhost:8000/api/health>, <http://localhost:8000/api/ready> and <http://localhost:8000/docs> also respond.

Key variables (full table in [`docs/configuracion.md`](docs/configuracion.md) (Spanish) and [`.env.example`](.env.example)):

- `OPENAI_API_KEY`: empty ⇒ **BYOK** onboarding; set (e.g. an OpenCode Console `oc_sk_...` key) ⇒ server mode with that **Key**.
- `OPENAI_BASE_URL`, `DEFAULT_CHAT_MODEL`, `DEFAULT_STT_MODEL`, `DEFAULT_TTS_MODEL`, `DEFAULT_EMBEDDINGS_MODEL`, `DEFAULT_TTS_VOICE_ES`, `DEFAULT_TTS_VOICE_EN`: provider, models and voices.
- `WEB_SEARCH_PROVIDER` (`openai` | `opencode` | `none`), `OPENCODE_WEB_SEARCH_URL`: web search in server mode.
- `DATABASE_URL` (or `POSTGRES_*`), `BACKEND_PORT`, `FRONTEND_PORT`, `CORS_ORIGINS`, `LOG_LEVEL`: database, ports, origins and logs.
- `MEMORY_*`, `EMBEDDINGS_DIMENSION`, `AVISOS_SCHEDULER_INTERVAL_SECONDS`, `RATE_LIMIT_*`: **Memory**, **Reminders** and rate limits.
- `OTEL_*`: optional traces, off by default (see [Observability](#observability)).

Running without Docker (backend venv and Vite frontend) is documented in [`docs/configuracion.md`](docs/configuracion.md#desarrollo-sin-docker) (Spanish).

## Tests and CI

```bash
# Backend (requires DATABASE_URL pointing to a migrated PostgreSQL + pgvector database)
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

- `pytest -q` includes seam 1 (real API/WebSocket against PostgreSQL and the **Fake Provider**), seam 4 (pure domain), the evals harness, OTel observability and documentation tests: relative links in both READMEs and `docs/`, results table identical to the one generated from the JSON files (`test_tabla_resultados.py`), variable coverage and activation status.
- **E2E (Playwright):** Chromium with a fake microphone, **Fake Provider** (`python -m tests.fake_provider_server`), backend and built frontend; es/en flows, keyboard, responsive, axe, **Hands-free**/**Interruption** and **Conversations**:

```bash
cd frontend
npx playwright install chromium   # first time only
npm run test:e2e
```

  The stack they expect (backend with `OPENAI_API_KEY=sk-e2e` and `OPENAI_BASE_URL=http://127.0.0.1:8787/v1`, frontend at `http://127.0.0.1:4173`, migrated PostgreSQL) and `npm run eval:interrupcion` are described in [`backend/evals/README.md`](backend/evals/README.md).
- **Evals:** commands in [How it is evaluated](#how-it-is-evaluated-and-what-it-does-not-test) and in [`backend/evals/README.md`](backend/evals/README.md).
- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): jobs `backend` (Ruff, mypy, migrations, pytest and deterministic evals including `reporte --verificar` and `tabla-resultados --verificar`), `frontend` (ESLint, `tsc`, Vitest, build), `e2e` (Playwright with **Fake Provider** + PostgreSQL) and `docker` (image builds).
- **CD** ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)): SSH to DonWeb when `DEPLOY_ENABLED=true` and the `DONWEB_*` secrets exist; until then it is skipped without failing.

## Observability

Vox exports opt-in **OpenTelemetry GenAI** traces per **Turn**, with no sensitive content by default and no hard dependencies: without the `[otel]` extra or an OTLP endpoint instrumentation is a no-op. With `pip install -e ".[otel]"` and `OTEL_EXPORTER_OTLP_ENDPOINT` (HTTP/protobuf) it exports over OTLP and calls `force_flush()` on shutdown; the optional Compose profile [`deploy/observabilidad/docker-compose.otel.yml`](deploy/observabilidad/docker-compose.otel.yml) starts an OTel collector + Jaeger locally.

- Span tree (`invoke_agent Vox`, `vox.stt.transcribe`, `chat {modelo}`, `execute_tool {herramienta}`, `vox.tts.synthesize`, `search_memory`, `embeddings {modelo}`, `vox.memory.extract`), `gen_ai.*`/`vox.*` attributes, standard version and gaps in [ADR 0009](docs/adr/0009-otel-genai-opt-in.md) and [`docs/observabilidad.md`](docs/observabilidad.md).
- Sanitized example trace: [`docs/observabilidad/traza-ejemplo.json`](docs/observabilidad/traza-ejemplo.json) and [`docs/observabilidad/traza-ejemplo.png`](docs/observabilidad/traza-ejemplo.png); regenerate with `python -m evals.traza_ejemplo` from `backend/`.
- Privacy: conversation text, **Memories**, audio, vectors, the **Key** and exception messages are never recorded (`OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=NO_CONTENT`, content capture not implemented).

## Deployment (pending activation)

The public instance is prepared for a **DonWeb Cloud Server / Docker Hosting Cloud** with [`docker-compose.prod.yml`](docker-compose.prod.yml) (PostgreSQL + pgvector, backend, Nginx frontend and **Caddy** with automatic HTTPS) and a server-side **OpenCode Console Key** with credits: visitors open the URL without providing a **Key** (BYOK remains available when `OPENAI_API_KEY` is not set). See [ADR 0007](docs/adr/0007-despliegue-donweb-docker.md).

**Current status:** activation is **pending activation by the owner** (contracting the DonWeb Cloud Server and domain, OpenCode Console balance and service key, DNS and secrets). There is no configured or verified public URL; the deploy workflow stays disabled until `DEPLOY_ENABLED=true`, `PUBLIC_URL` and the `DONWEB_*` secrets are set. Step-by-step guide and checklist in [`docs/deploy.md`](docs/deploy.md) (Spanish), with [`deploy/donweb/Caddyfile`](deploy/donweb/Caddyfile), [`.env.production.example`](.env.production.example) and [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml).

The owner can walk through the human stages with the interactive wizard [`scripts/wizard_activacion_vox.sh`](scripts/wizard_activacion_vox.sh) (`bash scripts/wizard_activacion_vox.sh`), statically validated with `bash -n` and not executed in this phase.

Before activation, the production stack can be verified locally without real credentials with [`scripts/smoke_produccion.py`](scripts/smoke_produccion.py) and the [`deploy/smoke/docker-compose.smoke.yml`](deploy/smoke/docker-compose.smoke.yml) override: it validates the compose file, starts Caddy + Nginx + backend + PostgreSQL with the **Fake Provider** and checks the SPA, headers, health, server mode and a full **Turn** over WebSocket (result in [`docs/deploy.md`](docs/deploy.md#11-smoke-local-de-producción), Spanish).

## Limitations and next steps

- The public deployment is not active (it requires paid services and the owner's credentials); there is no public URL and no public smoke run yet.
- Real `opencode-go` tool calling, Memory and Latency runs are versioned (tool calling 64/100 equivalence / 22/100 literal; Memory 8/30 / 2/30; Latency 30/30 real / 14/30 literal, real cost USD 0.0169 over measured Turns / USD 0.0205 including warm-up and preload; total real cost USD 0.1310); only the planned real-audio `opencode-console` mode is still pending credits (not implemented in Phase B, ticket 14), and `fake` figures do not measure model quality or real latency (see [Three honest limits](#three-honest-limits) and [`docs/evaluacion-voz.md`](docs/evaluacion-voz.md)).
- The demo video is a reproducible recording with the **Fake Provider** and the BYOK flow; it was not re-recorded against a real provider.
- Next steps: activate DonWeb and the service key; the planned real-audio `opencode-console` evals (ticket 14) remain pending OpenCode Console credits (the owner decided not to run them for now on 2026-12-26); if resumed, regenerate `docs/evaluacion-voz.md` and the table with `python -m evals reporte` and `python -m evals tabla-resultados`.

## Documentation

- [Features (detail, Spanish)](docs/funcionalidades.md) · [Configuration, environment and structure (Spanish)](docs/configuracion.md)
- [Voice evaluation: method, tables, hashes and limits (Spanish)](docs/evaluacion-voz.md) · [Evals harness (Spanish)](backend/evals/README.md)
- [Write-up (published on LinkedIn on 2026-12-26): How I measured barge-in and latency in my voice assistant (Spanish)](docs/writeup-evals-voz.md)
- [Observability: OTel GenAI traces and example trace (Spanish)](docs/observabilidad.md)
- [Deployment guide and activation checklist (Spanish)](docs/deploy.md)
- [CV/LinkedIn description (Spanish)](docs/portafolio.md) · [Video script and subtitles (Spanish)](docs/demo/guion.md)
- [Domain glossary (Spanish)](GLOSSARY.md) · [Product spec](.scratch/asistente-voz/spec.md) · [Evals and OTel spec](.scratch/vox-evals/spec.md) · [Product tickets](.scratch/asistente-voz/issues/) · [Evals tickets](.scratch/vox-evals/issues/)
- ADRs: [0001](docs/adr/0001-pipeline-de-voz-en-backend.md) · [0002](docs/adr/0002-sin-modo-demo-byok.md) · [0003](docs/adr/0003-despliegue-publico-gestionado.md) · [0004](docs/adr/0004-fastapi-react.md) · [0005](docs/adr/0005-perfil-anonimo-por-navegador.md) · [0006](docs/adr/0006-demo-publica-clave-servidor-opencode.md) · [0007](docs/adr/0007-despliegue-donweb-docker.md) · [0008](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md) · [0009](docs/adr/0009-otel-genai-opt-in.md)

## License

This project is distributed under the [MIT](LICENSE) license.
