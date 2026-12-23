# Configuración, desarrollo local y estructura del repositorio

Complemento de configuración del [README](../README.md). El comportamiento de cada funcionalidad está en [`docs/funcionalidades.md`](funcionalidades.md); los modos de proveedor (clave del servidor o BYOK) también se detallan allí.

## Variables de entorno

Todas las variables del backend están validadas al arrancar (`app/config.py`) y documentadas en [`.env.example`](../.env.example), que es la plantilla recomendada para local; producción usa [`.env.production.example`](../.env.production.example) (ver [`docs/deploy.md`](deploy.md)). `docker-compose.yml` pasa las variables al backend con valores por defecto; si defines `DATABASE_URL`, tiene prioridad sobre la cadena derivada de `POSTGRES_*`.

Las trazas OpenTelemetry son opcionales y están apagadas por defecto: instala el extra `pip install -e ".[otel]"` en el backend y define `OTEL_EXPORTER_OTLP_ENDPOINT` (o `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`). Sin endpoint o sin el extra, la instrumentación de Vox es no-op y no importa el SDK. Para correr los tests OTel y la traza de ejemplo se instala `pip install -e ".[dev,otel]"` (el CI lo hace); sin el extra los tests OTel se omiten con `importorskip` y `python -m evals.traza_ejemplo --help` sigue funcionando. Guía, árbol de spans, lista blanca de atributos, perfil local con Jaeger y traza de ejemplo en [`docs/observabilidad.md`](observabilidad.md).

| Variable | Por defecto | Uso |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `vox` | Credenciales de PostgreSQL |
| `POSTGRES_PORT` | `5432` en Compose (`.env.example` sugiere `5433`) | Puerto del host para PostgreSQL |
| `DATABASE_URL` | derivada de `POSTGRES_*` en Compose | Cadena del backend (`postgresql+asyncpg://…`); si se define, tiene prioridad |
| `BACKEND_PORT` | `8000` | Puerto del host para la API |
| `FRONTEND_PORT` | `8080` | Puerto del host para la app |
| `CORS_ORIGINS` | `http://localhost:8080` | Orígenes permitidos, separados por comas y con esquema `http(s)://` |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` o `CRITICAL`; se valida al arrancar |
| `OPENAI_API_KEY` | vacío | Modo demo pública: si se define (p. ej. clave `oc_sk_...` de OpenCode Console en `.env.production` del servidor DonWeb), la app usa la Clave del servidor y el visitante no introduce ninguna. Si está vacío, se activa el onboarding BYOK |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | URL base del Proveedor por defecto; en la demo con OpenCode Console: `https://opencode.ai/inference/openai/v1` |
| `DEFAULT_CHAT_MODEL`, `DEFAULT_STT_MODEL`, `DEFAULT_TTS_MODEL`, `DEFAULT_EMBEDDINGS_MODEL` | `gpt-4o-mini`, `gpt-4o-mini-transcribe`, `gpt-4o-mini-tts`, `text-embedding-3-small` | Modelos por defecto en modo servidor y propuestos en onboarding; para OpenCode Console: `deepseek-v4.1-flash`, `whisper-large-v3-turbo`, `kokoro-82m`, `text-embedding-3-small` |
| `DEFAULT_TTS_VOICE_ES`, `DEFAULT_TTS_VOICE_EN` | `nova`, `alloy` | Voces por defecto para español e inglés; con Kokoro en OpenCode Console: `ef_dora`, `af_heart` |
| `PROVIDER_TIMEOUT_SECONDS` | `20` | Tiempo máximo de espera de la validación del Proveedor (1–120) |
| `WEB_SEARCH_PROVIDER` | `openai` | Búsqueda web del modo servidor: `openai` (Responses nativa), `opencode` (API HTTP de OpenCode Console) o `none` |
| `OPENCODE_WEB_SEARCH_URL` | `https://opencode.ai/console/api/websearch` | URL de la API HTTP de búsqueda web de OpenCode Console |
| `OPEN_METEO_GEOCODING_URL` | `https://geocoding-api.open-meteo.com/v1/search` | Geocodificación de Open-Meteo para la Herramienta `clima` (configurable para pruebas) |
| `OPEN_METEO_FORECAST_URL` | `https://api.open-meteo.com/v1/forecast` | Previsión actual de Open-Meteo para la Herramienta `clima` (configurable para pruebas) |
| `EMBEDDINGS_DIMENSION` | `1536` | Dimensión de los embeddings de Recuerdos (se pasa al Proveedor) |
| `MEMORY_SIMILARITY_THRESHOLD` | `0.85` | Umbral de similitud coseno (0–1) para deduplicar y fusionar Recuerdos |
| `MEMORY_TOP_K` | `8` | Número de Recuerdos relevantes recuperados por Turno (además de los críticos) |
| `MEMORY_CONTEXT_TOKEN_BUDGET` | `600` | Presupuesto de tokens al usar Recuerdos recientes si fallan los embeddings |
| `AVISOS_SCHEDULER_INTERVAL_SECONDS` | `0.25` | Cada cuánto revisa el planificador los Avisos vencidos (0–60 s) |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Ventana deslizante en segundos del límite de tasa por IP (1–3600) |
| `RATE_LIMIT_WS_CONNECTIONS` | `60` | Conexiones WebSocket permitidas por IP y ventana (0 desactiva el límite) |
| `RATE_LIMIT_TURNS` | `120` | Turnos nuevos permitidos por IP y ventana (0 desactiva el límite) |
| `OTEL_SERVICE_NAME` | `vox-backend` | Trazas OpenTelemetry opcionales (extra `[otel]`): nombre del servicio en el resource OTel |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | vacío | Endpoint base OTLP HTTP/protobuf (p. ej. `http://localhost:4318`); vacío deja las trazas en no-op. Se le agrega `/v1/traces` |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | vacío | Endpoint completo de trazas OTLP (tiene prioridad sobre el base) |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` | Protocolo OTLP; solo se admite `http/protobuf` |
| `OTEL_SDK_DISABLED` | `false` | `true` desactiva por completo la instrumentación OTel (no-op) |
| `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` | `NO_CONTENT` | Privacidad: único valor soportado; la captura de contenido GenAI no está implementada |
| `VITE_API_URL` | vacío (URL relativa por proxy) | URL pública de la API para el build de producción del frontend |
| `VITE_WS_URL` | vacío (mismo origen) | URL pública del WebSocket (`wss://…`) para el build de producción |

## Desarrollo sin Docker

**Backend** (requiere PostgreSQL con pgvector escuchando en `localhost:5432` o `DATABASE_URL`):

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"      # Linux/macOS: .venv/bin/python
set DATABASE_URL=postgresql+asyncpg://vox:vox@localhost:5432/vox   # PowerShell: $env:DATABASE_URL="..."
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --reload
```

**Frontend** (Vite hace proxy de `/api` y `/ws` a `http://localhost:8000`):

```bash
cd frontend
npm install
npm run dev
```

## Estructura del repositorio

```text
├── backend/                 API FastAPI, dominio y adaptadores
│   ├── app/                 aplicación (config, db, modelos, routers, tools, servicios, providers, observabilidad)
│   ├── alembic/             migraciones de base de datos (0001–0006)
│   ├── evals/               arnés de evals: bancos JSON, resultados crudos, tablas, reporte y tabla de resultados
│   ├── tests/               costura 1 (API/WS + Proveedor falso), costura 4 y documentación
│   └── Dockerfile
├── frontend/                SPA React + Vite + TypeScript
│   ├── src/                 aplicación, audio, VAD, i18n, cliente de API, estado y componentes
│   ├── public/              modelo Silero VAD local, AudioWorklet y WASM de ORT (/ort generado)
│   ├── e2e/                 pruebas Playwright (bilingües, axe, panel, avisos, red, WAV reales, eval de interrupción)
│   ├── scripts/             copia local de WASM de ORT, grabación del vídeo y renderizado de la traza
│   ├── nginx.conf           servidor estático + proxy /api y /ws
│   └── Dockerfile
├── docs/
│   ├── adr/                 decisiones de arquitectura (0001–0009)
│   ├── demo/                guion, portada/arquitectura y vídeo de muestra con subtítulos
│   ├── observabilidad/      traza de ejemplo sanitizada (OTLP JSON + PNG)
│   ├── agents/              configuración de skills de ingeniería
│   ├── configuracion.md     variables de entorno, desarrollo sin Docker y estructura
│   ├── funcionalidades.md   catálogo detallado de funcionalidades
│   ├── deploy.md            guía de despliegue público y checklist de activación
│   ├── evaluacion-voz.md    informe consolidado de evals (generado desde los JSON crudos)
│   ├── observabilidad.md    trazas OTel GenAI, privacidad, perfil local y traza de ejemplo
│   └── portafolio.md        descripción corta para CV/LinkedIn
├── scripts/                 demo con servicios falsos y smoke_produccion.py (smoke de producción)
├── deploy/donweb/           Caddyfile de producción para DonWeb (HTTPS automático)
├── deploy/smoke/            override de Compose para el smoke local de producción
├── deploy/observabilidad/   perfil Compose opcional con colector OTel + Jaeger
├── .scratch/asistente-voz/  especificación y tickets del producto
├── .scratch/vox-evals/      especificación y tickets de evals y observabilidad
├── .github/workflows/       CI y CD (deploy por SSH a DonWeb)
├── .env.example             plantilla de variables de entorno para local
├── .env.production.example  plantilla de variables para producción en DonWeb
├── docker-compose.yml       PostgreSQL + backend + frontend para local
├── docker-compose.prod.yml  PostgreSQL + backend + frontend + Caddy para DonWeb
├── LICENSE                  licencia MIT
├── GLOSSARY.md              vocabulario canónico del dominio
├── README.md                portada en español
├── README.en.md             portada en inglés
└── AGENTS.md
```
