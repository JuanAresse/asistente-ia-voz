# Vox — Asistente IA por voz

**Vox** es una aplicación web de voz en la que el **Usuario** conversa con un asistente de IA que escucha, piensa, responde en voz alta, usa **Herramientas** y recuerda información entre conversaciones. Es un proyecto de portafolio construido como sistema final: arquitectura en capas, pruebas en cuatro costuras, CI/CD, seguridad de secretos, accesibilidad, documentación de decisiones y despliegue reproducible con Docker.

[![Vídeo de muestra de Vox](docs/demo/vox-demo-poster.png)](docs/demo/vox-demo.mp4)

▶️ **[Ver vídeo de muestra (MP4, ~3 min)](docs/demo/vox-demo.mp4)** · [Guion y storyboard](docs/demo/guion.md) · [Subtítulos WebVTT](docs/demo/vox-demo.es.vtt) · [Descripción para CV/LinkedIn](docs/portafolio.md)

> **Estado de la demo pública:** el despliegue público en un **Cloud Server / Docker Hosting Cloud de DonWeb** (Docker Compose + Caddy con HTTPS automático) está **pendiente de activación por el propietario** porque requiere contratar el servidor y el dominio y tener la cuenta de OpenCode Console con saldo y clave de servicio. El modo demo pública está preparado para funcionar con una **clave del servidor de OpenCode Console (créditos)** configurada en `.env.production` del servidor: el visitante solo entra a la URL y prueba Vox sin aportar ninguna **Clave** (ver [ADR 0006](docs/adr/0006-demo-publica-clave-servidor-opencode.md) y [ADR 0007](docs/adr/0007-despliegue-donweb-docker.md)). No hay todavía una URL pública verificada; los artefactos y la guía paso a paso están en [`docs/deploy.md`](docs/deploy.md), [`docker-compose.prod.yml`](docker-compose.prod.yml), [`deploy/donweb/Caddyfile`](deploy/donweb/Caddyfile), [`.env.production.example`](.env.production.example) y [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml).
>
> **Sobre el vídeo:** es una grabación real y reproducible de la aplicación ejecutándose en local con el **Proveedor falso** incluido para pruebas/E2E (sin credenciales externas), con voz sintetizada en español y subtítulos incrustados. Se usa para mostrar el producto y los flujos sin exponer una **Clave**; el guion, el storyboard y el procedimiento de grabación están en [`docs/demo/guion.md`](docs/demo/guion.md) y `frontend/scripts/grabar-demo.mjs`.

## Estado del proyecto

- **Tickets 01–15 completados y modo demo pública listo:** fundación ejecutable, **Turno** de voz en **Pulsar para hablar**, **Manos libres** con VAD e **Interrupción**, conversaciones con resumen rodante, **Herramientas** base, **Memoria** con pgvector, **Panel de memoria**, **Notas** y **Listas**, **Avisos** (Temporizadores y Recordatorios), búsqueda web, acabado bilingüe y accesible, y endurecimiento de errores, reconexión, seguridad y observabilidad. El cierre del ticket 04 incorpora **Silero VAD real** (modelo ONNX incluido localmente) en un **Web Worker** con **ONNX Runtime Web** sobre PCM 16 kHz de **AudioWorklet**, y E2E de **Manos libres** e **Interrupción** con un WAV de voz real y silencios. El cierre del ticket 06 añade el E2E Playwright de **Conversaciones**: abrir una anterior, cambiar entre **Conversaciones** y retomarla con un **Turno** nuevo por voz. Además, la demo pública queda preparada para usar una **clave del servidor de OpenCode Console (créditos)** con búsqueda web por su API HTTP: el visitante no aporta **Clave**; BYOK sigue disponible para autoalojamiento sin clave de servidor (ADR 0006).
- **Ticket 15 (portafolio):** documentación, guion y vídeo reproducible, `.env.example` verificado, licencia, descripción para CV/LinkedIn y checklist final completados; la activación pública y la verificación manual en la URL pública siguen **pendientes de credenciales del propietario** (ver [`docs/deploy.md`](docs/deploy.md) y el ticket [`.scratch/asistente-voz/issues/15-video-readme-cierre-portafolio.md`](.scratch/asistente-voz/issues/15-video-readme-cierre-portafolio.md)).
- **Límites conocidos y transparentes:** el despliegue público sigue pendiente de activación por el propietario (Cloud Server y dominio pagos en DonWeb, más saldo y clave de servicio de OpenCode Console). Todo lo demás, incluidos los E2E de **Conversaciones** (abrir, cambiar y retomar), **Manos libres** con Silero VAD/ONNX Runtime Web e **Interrupción**, está implementado y probado.

## Funcionalidades

- **Voz real y bilingüe:** captura de micrófono en el navegador con **AudioWorklet** a PCM mono 16 kHz y **Silero VAD** (ONNX Runtime Web) en un **Web Worker**, STT → modelo → TTS por frases en streaming detrás de adaptadores compatibles con la API de OpenAI; **Pulsar para hablar** (botón o barra espaciadora), **Manos libres** con **Silencio de cierre** configurable, **Interrupción**, **Transcripción** en vivo, estados En espera / Escuchando / Pensando / Hablando y reproducción fluida con Web Audio.
- **Conversaciones:** historial por **Perfil**, retomar o crear una nueva, título automático, contexto reciente y resumen rodante en conversaciones largas, persistencia de **Turnos** (incluidos interrumpidos y fallidos).
- **Proveedor y Clave (demo con clave del servidor o BYOK):** por defecto el backend puede funcionar con una **Clave del servidor** (`OPENAI_API_KEY` en `.env.production` o entorno) para que el visitante entre a la URL y pruebe sin configurar nada; la guía de despliegue usa **OpenCode Console (créditos)** como proveedor compatible con OpenAI. Si no hay clave de servidor, la app muestra el onboarding BYOK en español e inglés con OpenAI o cualquier **Proveedor** compatible, validación previa, modelos y voces configurables y persistencia de la **Clave** solo en la pestaña o en el navegador. La **Clave** nunca se persiste en base de datos, ficheros ni logs y se redacta en errores y trazas.
- **Herramientas:** `hora_fecha`, `clima` (Open-Meteo), `abrir_web` (**Acción de navegador** con validación `http`/`https`), `temporizador`, `recordatorio`, `notas`, `listas`, `recuerdo` y `buscar_web` (búsqueda web del **Proveedor** con fuentes citadas: nativa de OpenAI o API HTTP de OpenCode Console en modo servidor). Bucle de tool calling acotado a 5 iteraciones con argumentos validados con Pydantic y errores estructurados que no rompen el **Turno**.
- **Memoria:** extracción automática de **Recuerdos** tras cada **Turno** con salida estructurada, fusión/deduplicación por embeddings en pgvector, recuperación top-k más críticos, **Recuerdos** explícitos («recuerda que…» / «olvida que…»), **Notas**, **Listas** y **Avisos**.
- **Panel de memoria:** pestañas de **Recuerdos**, **Conversaciones** (con **Turnos**, estados, **Herramientas** y fuentes), **Notas**, **Listas** y **Avisos**; editar, borrar, crear/cancelar, copiar y restaurar el identificador de **Perfil**, exportar toda la **Memoria** en JSON y borrarla por completo con confirmación.
- **Avisos:** **Temporizadores** y **Recordatorios** persistidos, planificador de un solo proceso con reclamación atómica (`FOR UPDATE SKIP LOCKED`), entrega única vía `aviso.due` con audio TTS o tono de respaldo, toast accesible y entrega de pendientes al reconectar.
- **Búsqueda web:** `buscar_web` se ofrece solo si la capacidad `busqueda_web_nativa` está activa; con OpenAI usa la Responses API y la **Clave** del **Usuario**, y en el modo servidor con `WEB_SEARCH_PROVIDER=opencode` usa la API HTTP de OpenCode Console (`$0,01/búsqueda`) con la **Clave** del servidor. En ambos casos muestra las fuentes citadas y las conserva en el **Turno**; los errores de búsqueda vuelven al modelo como error estructurado sin romper el **Turno**.
- **Bilingüe y accesible:** interfaz y conversación en español e inglés con idioma de conversación independiente del de la interfaz, catálogos completos, `Intl`, navegación por teclado, `aria-live`, contraste AA, `prefers-reduced-motion`, diseño responsive y auditoría automática con axe.
- **Endurecimiento y observabilidad:** errores del **Proveedor** estables y traducidos, reconexión automática del WebSocket con espera exponencial y reanudación, límites de tasa por IP configurables, cabeceras de seguridad/CORS/`Origin`, validación estricta, logs JSON con `request_id` sin secretos ni texto completo, y `/api/health` + `/api/ready` con comprobación real de base de datos.
- **Operación:** Docker Compose para local y para producción en un Cloud Server de DonWeb (PostgreSQL + pgvector, backend con migraciones Alembic, frontend Nginx con proxy `/api` y `/ws`, y Caddy con HTTPS automático), CI en GitHub Actions con lint, tipos, pruebas unitarias/integración, E2E, build y build de imágenes, y CD preparado por SSH hacia DonWeb.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 17 + pgvector |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Zustand, TanStack Query, i18next |
| Voz y audio | AudioWorklet (PCM 16 kHz) + Silero VAD (ONNX Runtime Web en Web Worker) + Web Audio API, reproducción en cola |
| Pruebas | pytest + httpx/Starlette (backend), Vitest + Testing Library (frontend), Playwright + axe (E2E) |
| Operación | Docker multi-stage, Docker Compose, GitHub Actions, Cloud Server DonWeb + Caddy (listo para activar) |
| Calidad | Ruff, mypy (estricto), ESLint, TypeScript estricto, pruebas de documentación |

## Arquitectura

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
│  Sesión de Turnos: STT → chat en streaming → TTS por frases                  │
│  Bucle de Herramientas (máx. 5) · Memoria · Planificador de Avisos           │
│  Logs JSON con request_id/connection_id/turno_id, sin secretos               │
└───────────────┬───────────────────────────────────┬──────────────────────────┘
                │                                   │
                ▼                                   ▼
   PostgreSQL 17 + pgvector              Proveedor compatible con OpenAI
   (contenedor en DonWeb)                (OpenCode Console en la demo pública)
   Perfiles, Conversaciones, Turnos,      Chat · STT · TTS · embeddings
   Recuerdos, Notas, Listas, Avisos       + búsqueda web (OpenCode Console / OpenAI)
                                          ▲ Clave del servidor (demo) o BYOK, solo en memoria
                │
                └──► Open-Meteo (Herramienta clima; URL configurables para pruebas)
```

- Las decisiones y el vocabulario del dominio viven en [`GLOSSARY.md`](GLOSSARY.md) y [`docs/adr/`](docs/adr/).
- La especificación completa del sistema está en [`.scratch/asistente-voz/spec.md`](.scratch/asistente-voz/spec.md) y los tickets en [`.scratch/asistente-voz/issues/`](.scratch/asistente-voz/issues/).
- Capas del backend: dominio puro (`app/domain`), aplicación (`app/services`, `app/tools`), adaptadores (`app/providers`, modelos SQLAlchemy, hub WebSocket) y borde HTTP/WebSocket (`app/api`). El frontend separa audio, máquina de estados pura de conversación, cliente API/WebSocket, stores, i18n y componentes.

## Ejecutarlo en local con Docker

Requisitos: Docker Desktop (o Docker Engine + Compose v2).

```bash
cp .env.example .env          # PowerShell: Copy-Item .env.example .env
docker compose up --build
```

- App: <http://localhost:8080> (o `FRONTEND_PORT` si lo cambias en `.env`)
- Backend: <http://localhost:8000/api/health> y <http://localhost:8000/api/ready>
- Documentación interactiva de la API: <http://localhost:8000/docs>

`docker compose up` levanta PostgreSQL con pgvector (con volumen y healthcheck), espera a que la base esté sana, aplica las migraciones de Alembic al arrancar el backend y sirve el frontend con Nginx, que hace proxy de `/api` y `/ws` al backend. La primera vez descarga las imágenes base y las construye. Para un arranque limpio no hace falta ninguna **Clave**: al abrir la app se muestra el onboarding BYOK y puedes introducir la tuya. Si quieres el modo demo con **Clave del servidor** (el visitante no introduce ninguna), define `OPENAI_API_KEY` en `.env` (por ejemplo con una clave `oc_sk_...` de OpenCode Console) junto con `OPENAI_BASE_URL`, los modelos/voces y `WEB_SEARCH_PROVIDER=opencode`; la interfaz usará esa **Clave** del servidor.

### Variables de entorno

Todas las variables del backend están validadas al arrancar (`app/config.py`) y documentadas en [`.env.example`](.env.example), que es la plantilla recomendada. `docker-compose.yml` pasa las variables al backend con valores por defecto; si defines `DATABASE_URL`, tiene prioridad sobre la cadena derivada de `POSTGRES_*`.

Las trazas OpenTelemetry son opcionales y están apagadas por defecto: instala el extra `pip install -e ".[otel]"` en el backend y define `OTEL_EXPORTER_OTLP_ENDPOINT` (o `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`). Sin endpoint o sin el extra, la instrumentación de Vox es no-op y no importa el SDK. Guía, árbol de spans, perfil local con Jaeger y traza de ejemplo en [`docs/observabilidad.md`](docs/observabilidad.md).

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
| `WEB_SEARCH_PROVIDER` | `openai` | Búsqueda web del modo servidor: `openai` (Responses nativa), `opencode` (API HTTP de OpenCode Console) o `none` |
| `OPENCODE_WEB_SEARCH_URL` | `https://opencode.ai/console/api/websearch` | URL de la API HTTP de búsqueda web de OpenCode Console |
| `PROVIDER_TIMEOUT_SECONDS` | `20` | Tiempo máximo de espera de la validación del Proveedor (1–120) |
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

## Proveedor y Clave (demo con clave del servidor o BYOK)

La demo pública usa el **modo servidor**: el propietario configura una **Clave** en el entorno del servidor DonWeb (`OPENAI_API_KEY`, en la guía una clave de servicio de OpenCode Console con créditos) y el visitante solo abre la URL, da permiso al micrófono y habla; no necesita ninguna **Clave**. En ese modo **Ajustes** muestra el proveedor y las capacidades en solo lectura, y `POST /api/provider/validate` queda bloqueado para evitar validar otros proveedores desde un servidor público.

Si no hay `OPENAI_API_KEY` en el servidor (autoalojamiento o desarrollo local), Vox funciona en **BYOK**: no incluye ninguna **Clave** y, al abrir la app por primera vez, un asistente de configuración pide:

- **Proveedor**: OpenAI (por defecto) o uno compatible con OpenAI (URL base propia) con capacidades declaradas opcionales (STT, TTS, embeddings).
- **Clave**: se valida contra el Proveedor con una llamada mínima antes de continuar y se muestra un error traducido si falla (clave inválida, sin saldo, límite de velocidad, tiempo agotado, Proveedor no disponible, petición inválida).
- **Modelos y voces** por idioma, con valores por defecto razonables, y ajuste de búsqueda web nativa para OpenAI.
- **Persistencia**: guardar la Clave solo en esta pestaña (`sessionStorage`) o en este navegador (`localStorage`).

La Clave nunca se escribe en la base de datos ni en los logs: viaja por HTTPS en cada petición y el backend la usa solo en memoria. En modo BYOK, desde **Ajustes** se puede cambiar el Proveedor, los modelos o la Clave, o eliminarla del dispositivo. Si el servidor define `OPENAI_API_KEY`, la interfaz no pide Clave y usa la del servidor (y las peticiones del modo servidor llevan la cabecera `x-opencode-session` estable para OpenCode Console). La decisión de usar OpenCode Console (créditos, pago por uso) en lugar de BYOK para la demo pública está en el [ADR 0006](docs/adr/0006-demo-publica-clave-servidor-opencode.md).

## Voz y conversación

- **Pulsar para hablar**: botón o barra espaciadora (fuera de campos de texto y diálogos); al soltar se envía el **Turno**.
- **Manos libres**: un **AudioWorklet** convierte la captura a PCM mono 16 kHz y la entrega en frames de 512 muestras; **Silero VAD** corre en un **Web Worker** con **ONNX Runtime Web** y el modelo oficial incluido localmente (`frontend/public/models/silero_vad.onnx`, licencia MIT; los binarios WASM de ORT se sirven desde `/ort/` en Vite y Nginx/Docker, sin red en runtime). Con probabilidad de habla ≥ 0,5, habla mínima 250 ms y pre-roll 300 ms sobre el buffer PCM, el **Turno** se envía como WAV solo tras el **Silencio de cierre** configurable (500–2000 ms, por defecto 900 ms); la preferencia se guarda en el navegador. El VAD sigue activo mientras Vox piensa o habla para detectar la **Interrupción**.
- **Interrupción**: hablar mientras Vox está en `pensando` o `hablando` (o pulsar hablar en **Pulsar para hablar**) detiene la reproducción al instante, envía `cancel`, cancela las tareas del backend y persiste lo alcanzado como **Turno** `interrumpido`; el nuevo audio se procesa como **Turno** nuevo.
- **Estados y Transcripción**: En espera, Escuchando, Pensando y Hablando; tu Transcripción aparece al cerrar el **Turno** y la respuesta de Vox se muestra en streaming. El audio del **Usuario** y de Vox no se almacena.
- **Conversaciones**: el primer **Turno** crea una **Conversación** con título automático; el panel de **Conversaciones** permite retomar, crear una nueva y borrar con confirmación. Se usan los últimos 12 **Turnos** y un resumen rodante cuando la conversación crece.

## Herramientas y tool calling

Vox ejecuta un bucle de tool calling acotado (hasta 5 iteraciones) en el backend con un registro de **Herramientas** que expone esquemas JSON y valida los argumentos de forma estricta con Pydantic. Los errores de validación o de ejecución vuelven al modelo como resultado estructurado y no rompen el **Turno**. Cada llamada emite `tool.activity` (inicio/fin y `ok`) y se guarda en el **Turno**; la UI muestra la actividad en vivo.

- `hora_fecha`: fecha y hora actuales en la zona horaria IANA del **Usuario**.
- `clima`: geocodificación y tiempo actual con Open-Meteo (temperatura, sensación térmica, estado y viento); URLs configurables por entorno para pruebas.
- `abrir_web`: solo acepta URLs `http`/`https`, rechaza esquemas peligrosos como `javascript:` o `data:` y emite `browser.action`; el frontend intenta abrir una pestaña nueva y, si el navegador la bloquea, muestra una tarjeta con el enlace.
- `notas`: crear, listar, buscar y borrar **Notas** del **Perfil**.
- `listas`: crear, borrar y listar **Listas** (nombre único por **Perfil** sin distinguir mayúsculas) y añadir, quitar, marcar/desmarcar y listar elementos.
- `temporizador`: crear (duración en segundos y etiqueta opcional), listar y cancelar **Temporizadores**.
- `recordatorio`: crear (texto y fecha/hora absoluta ISO 8601 en la zona del **Usuario** o duración relativa), listar y cancelar **Recordatorios**; rechaza fechas pasadas con un error explicable.
- `buscar_web`: solo se registra y se ofrece al modelo si la capacidad `busqueda_web_nativa` del **Proveedor** está activa; en modo OpenAI usa la herramienta nativa de búsqueda web mediante la Responses API y en modo servidor con `WEB_SEARCH_PROVIDER=opencode` usa la API HTTP de OpenCode Console. Devuelve resultados y las fuentes citadas.

## Búsqueda web del Proveedor

- **Capacidad y ajuste**: `buscar_web` solo se registra y se expone al modelo cuando `busqueda_web_nativa` está activa. En modo BYOK con el preset OpenAI viene activa por defecto y puede activarse o desactivarse desde el formulario de **Proveedor** (onboarding y **Ajustes**), quedando persistida junto al resto de la configuración en la pestaña o el navegador; en proveedores personalizados queda desactivada y no se ofrece al modelo. En modo servidor se elige con `WEB_SEARCH_PROVIDER`: `openai` (Responses API nativa), `opencode` (API HTTP `POST {OPENCODE_WEB_SEARCH_URL}` con la **Clave** del servidor, `$0,01/búsqueda`, devuelve hasta 8 resultados con título, URL y extracto que se pasan al modelo para que responda citando las fuentes) o `none` (desactivada). La demo pública usa `opencode`.
- **Responses API con OpenAI o API HTTP de OpenCode Console**: con `WEB_SEARCH_PROVIDER=openai` (o en BYOK con preset OpenAI) el backend llama a `POST /v1/responses` con el modelo de chat configurado y la herramienta nativa `web_search`, autenticando con la **Clave** del **Usuario** o del servidor. Con `WEB_SEARCH_PROVIDER=opencode` el backend llama a `POST https://opencode.ai/console/api/websearch` con la **Clave** del servidor (`oc_sk_...`), un cuerpo `{"query": ...}` y la cabecera `x-opencode-session`, y pasa hasta 8 resultados (título, URL y extracto acotado a 1.000 caracteres) al modelo para que responda citando las fuentes. La petición convive con el resto de **Herramientas** de función del bucle de tool calling del **Turno**.
- **Fuentes citadas en la UI**: la respuesta se devuelve al modelo como resultado estructurado (`respuesta` y `fuentes`) y el backend emite el evento `web.sources` con los enlaces citados; además las fuentes se conservan en el campo `herramientas` del **Turno** sin migración ni ruptura de **Turnos** previos. La cabina y el Panel de memoria muestran las fuentes como enlaces accesibles en español e inglés.
- **Errores sin romper el Turno**: un fallo del **Proveedor** al buscar (`clave_invalida`, `sin_saldo`, `limite_velocidad`, `proveedor_no_disponible`, `tiempo_agotado`, `peticion_invalida`, también en la API HTTP de OpenCode con `401/402/403/429/5xx`), una respuesta vacía o argumentos inválidos vuelven al modelo como error estructurado de la **Herramienta**; el **Turno** se completa y Vox lo comunica con naturalidad. La **Clave** nunca se persiste ni aparece en logs, eventos o errores.
- **Proveedor falso**: implementa `/v1/responses` con respuestas guionizables (`responses_replies` con texto y fuentes), `/console/api/websearch` con resultados guionizables y errores inyectables (`responses_mode`, `mode_por_ruta`) para las pruebas de costura 1 y E2E.

## Bilingüe y accesible

- **Idioma de conversación independiente de la interfaz**: la cabina tiene un selector de **idioma de conversación** (español/inglés) separado del selector de idioma de la interfaz. Al cambiarlo se actualiza el estado local, se guarda en el navegador (`vox.idioma_conversacion`), se persiste en el **Perfil** con `PATCH /api/profile` (`idioma_preferido`) y se envía en `session.init.idioma` de la conexión WebSocket; el backend también deja constancia en el **Perfil** al iniciar la sesión. Ese idioma ajusta la transcripción (STT `language`), el prompt de sistema, el texto hablado de los **Avisos** y la voz TTS configurada para ese idioma (`voces.es` / `voces.en`). Al restaurar otro **Perfil** se adopta su idioma persistido.
- **Catálogos i18n completos**: todos los textos de interfaz, estados, errores, ajustes y paneles viven en `frontend/src/locales/es.json` y `en.json`; la prueba automática exige las mismas claves, valores no vacíos y las mismas variables interpoladas en ambos idiomas. Fechas y números se formatean con `Intl` (`DateTimeFormat` / `NumberFormat`).
- **Teclado y lector de pantalla**: toda la app es operable con teclado, con foco visible y orden lógico. La barra espaciadora actúa como **Pulsar para hablar** salvo en campos de texto o diálogos (y no interfiere en **Manos libres**). Los diálogos atrapan el foco, se cierran con Escape y devuelven el foco al disparador; las pestañas del **Panel de memoria** se recorren con flechas, Inicio y Fin. La **Transcripción** y el estado tienen regiones `aria-live="polite"`, los controles llevan etiquetas ARIA y los colores cumplen contraste AA.
- **Movimiento y responsive**: `prefers-reduced-motion` desactiva las animaciones del orbe y las transiciones no esenciales; la cabina, los paneles, los diálogos y los formularios se adaptan a escritorio y móvil sin desbordamiento horizontal.
- **E2E bilingüe y auditoría axe**: hay flujos Playwright en español e inglés (incluido teclado, persistencia del idioma de conversación y cambio de interfaz independiente) y una auditoría automática con `@axe-core/playwright` en la cabina y los diálogos en ambos idiomas, sin violaciones críticas ni serias, además de comprobar `prefers-reduced-motion` y el viewport móvil.

## Endurecimiento, seguridad y observabilidad

- **Errores del Proveedor estables y traducidos**: todos los fallos del **Proveedor** se mapean a `clave_invalida`, `sin_saldo`, `limite_velocidad` (con `retry_after` indicado en segundos), `tiempo_agotado`, `proveedor_no_disponible` o `peticion_invalida`. La interfaz muestra el mensaje traducido en español e inglés; con `clave_invalida` ofrece un botón directo **Abrir Ajustes**. Un error durante un **Turno** lo persiste como `fallido` (incluso si se corta la conexión a mitad del **Turno**) sin perder **Turnos** ni **Recuerdos** previos, y las respuestas, eventos y errores nunca exponen la **Clave** ni detalles internos del **Proveedor**.
- **Reconexión automática del WebSocket**: el cliente reconecta con espera exponencial (1 s, 2 s, 4 s, 8 s, hasta 15 s), muestra el estado `Reconectando…` en la cabecera, evita conexiones duplicadas y limpia los temporizadores al desmontar o cambiar de sesión. Al reconectar reenvía `session.init` con el **Perfil**, idioma y **Conversación** activa (incluida la creada en el primer **Turno**), y el backend entrega los **Avisos** pendientes una sola vez según el contrato existente. Los cortes a mitad de **Turno** lo dejan `fallido` en la **Conversación**.
- **Límite de tasa por IP configurable**: ventana deslizante en memoria por IP para conexiones WebSocket y **Turnos** nuevos (`RATE_LIMIT_WINDOW_SECONDS`, `RATE_LIMIT_WS_CONNECTIONS`, `RATE_LIMIT_TURNS`; `0` desactiva el cupo). Al superar el límite WebSocket se emite un evento `error` con código `limite_velocidad`, `retry_after` y cierre `1008`; al superar el de **Turnos** se emite `turn.failed` con `limite_velocidad` y `retry_after` sin crear el **Turno**. Respeta `X-Forwarded-For` detrás de proxy inverso.
- **Seguridad**: cabeceras habituales en backend y frontend (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `X-Permitted-Cross-Domain-Policies`, `Strict-Transport-Security`); CORS restringido a los orígenes configurados con métodos y cabeceras permitidas acotados (`GET/POST/PATCH/DELETE/OPTIONS`, `Accept`, `Content-Type`, `X-Vox-Profile`, `X-Request-ID`); comprobación de `Origin` en el WebSocket contra la lista de CORS; validación estricta Pydantic (`extra="forbid"`, tipos y límites) en REST, `session.init`, `utterance`, `cancel`, `ping` y configuración del **Proveedor**; `X-Request-ID` saneado o regenerado. En modo servidor (`OPENAI_API_KEY` definida) `POST /api/provider/validate` responde `403` para no validar otros proveedores desde un servidor público y los límites de tasa de `docker-compose.prod.yml` se endurecen para la demo.
- **Logs JSON y secretos**: cada evento de la aplicación es una línea JSON con `request_id`/`connection_id`, `turno_id`, `duration_ms`, herramientas (nombre, `ok` y código de error), estado y códigos de error; los campos sensibles se redactan y no se registran **Clave**, audio ni texto completo de **Conversaciones** (solo metadatos). Una prueba de costura 1 recorre validación, **Turnos** y errores inyectados y comprueba que la **Clave** no aparece en ninguna tabla de base de datos, en los logs capturados ni en respuestas/eventos de error.
- **Salud y preparación**: `GET /api/health` responde vivo con versión sin tocar la base de datos; `GET /api/ready` ejecuta una comprobación real (`SELECT 1`) y responde `200 {"status": "ready"}` o `503` con el sobre de error `base_de_datos_no_disponible` y cabeceras de seguridad.
- **Pruebas**: costura 1 para cada error del **Proveedor**, fallo de chat/TTS, corte de WebSocket a mitad de **Turno**, límites de tasa y expiración de ventana, reconexión con **Avisos** pendientes, validación estricta, CORS/Origin/cabeceras, logs sin secretos y health/ready; Vitest para mensajes traducidos, acceso a Ajustes, espera indicada, estado de reconexión, backoff exponencial, reanudación de sesión, deduplicación de avisos y limpieza de temporizadores; y E2E Playwright de caída y recuperación del WebSocket (reconexión visible, **Conversación** reanudada y aviso pendiente entregado) y de error de clave con apertura de Ajustes.

## Observabilidad (trazas OTel GenAI)

Vox exporta trazas OpenTelemetry GenAI **opt-in** por Turno, sin contenido sensible por defecto y sin sumar dependencias duras: sin el extra `[otel]` o sin endpoint OTLP la instrumentación es no-op. Con `OTEL_EXPORTER_OTLP_ENDPOINT` (HTTP/protobuf) y `OTEL_SERVICE_NAME` configurados, el backend exporta por OTLP y hace flush al apagar; el perfil Compose opcional [`deploy/observabilidad/docker-compose.otel.yml`](deploy/observabilidad/docker-compose.otel.yml) levanta colector OpenTelemetry + Jaeger en local (UI en `http://localhost:16686`).

- **Árbol de spans**: raíz `invoke_agent Vox` (`gen_ai.conversation.id`, `vox.turno_id`, `vox.turn.status`); hijos `vox.stt.transcribe`, `chat {modelo}` (`gen_ai.client.inference`), `execute_tool {herramienta}`, `vox.tts.synthesize`, `search_memory` (`gen_ai.memory.client`) con `embeddings {modelo}` (`gen_ai.client.embeddings`) como hijo, y `vox.memory.extract` (extracción en segundo plano enlazada al Turno que la originó, con la llamada estructurada y los embeddings como hijas). Atributos `gen_ai.*` de semconv-genai v0.1.0 (21/11/2026) y atributos propios `vox.*` documentados en el [ADR 0009](docs/adr/0009-otel-genai-opt-in.md), que también lista los huecos del estándar (STT, TTS, memoria, interrupción) como candidatos para P5.
- **Privacidad**: nunca se registran texto de conversación, **Recuerdos**, audio, vectores, **Clave** ni mensajes de excepciones; la captura de contenido GenAI es opt-in explícita y no está implementada (`NO_CONTENT`).
- **Traza de ejemplo sanitizada**: [`docs/observabilidad/traza-ejemplo.json`](docs/observabilidad/traza-ejemplo.json) (OTLP JSON) y [`docs/observabilidad/traza-ejemplo.png`](docs/observabilidad/traza-ejemplo.png) (captura del árbol/línea de tiempo). Se regenera con `python -m evals.traza_ejemplo` desde `backend/` con PostgreSQL migrado y el **Proveedor falso**, sin red externa ni credenciales; ver [`docs/observabilidad.md`](docs/observabilidad.md).
- **Variables**: `OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, `OTEL_EXPORTER_OTLP_PROTOCOL`, `OTEL_SDK_DISABLED` y `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` están documentadas en [`.env.example`](.env.example), [`.env.production.example`](.env.production.example) y [`docs/deploy.md`](docs/deploy.md), apagadas por defecto; el compose de producción las admite sin activarlas.

## Memoria (Recuerdos)

Vox recuerda hechos y preferencias estables del **Usuario** sin que tenga que pedirlo y los usa en **Turnos** posteriores, incluso en **Conversaciones** nuevas:

- **Extracción en segundo plano**: después de cada **Turno** completado o interrumpido, el **Proveedor** analiza el intercambio con salida estructurada (`response_format` `json_schema`) y propone altas, actualizaciones o bajas de **Recuerdos**. Un fallo de extracción se registra en los logs y nunca afecta al **Turno**.
- **Reglas de dominio puras** (`app/domain/recuerdos.py`): normalización de contenido, similitud coseno con umbral configurable, deduplicación y resolución de contradicciones actualizando el **Recuerdo** existente en lugar de duplicarlo. Los nombres y alergias se marcan como críticos.
- **Embeddings y recuperación**: cada **Recuerdo** se guarda por **Perfil** con su embedding en pgvector. Antes de responder se recuperan los `MEMORY_TOP_K` más relevantes (8 por defecto) más los críticos y se inyectan en el prompt de sistema. Si el **Proveedor** no ofrece embeddings o fallan, se usan los **Recuerdos** más recientes hasta el presupuesto de tokens.
- **Herramienta `recuerdo`**: «recuerda que…» guarda al momento y «olvida que…» elimina el **Recuerdo** correspondiente; el resultado estructurado incluye la confirmación para que Vox responda al **Usuario**.
- **API**: `GET /api/memories`, `GET/PATCH/DELETE /api/memories/{id}` (editar re-embebe con la configuración de **Proveedor** del cliente o la **Clave** del servidor), `GET /api/profile/export` (exportación JSON completa de la **Memoria**, incluidas **Notas**, **Listas** con sus elementos y **Avisos**) y `DELETE /api/profile/memory` (borra **Conversaciones**, **Recuerdos**, **Notas**, **Listas** y **Avisos** conservando el **Perfil**). Todo filtra siempre por **Perfil**; un **Recuerdo** borrado deja de influir en **Turnos** posteriores.
- **Panel de memoria**: accesible desde la cabecera, con pestañas de **Recuerdos**, **Conversaciones**, **Notas**, **Listas** y **Avisos**. Permite editar y borrar **Recuerdos**, ver los **Turnos** de cada **Conversación** con su estado y **Herramientas**, borrar **Conversaciones**, gestionar **Notas** y **Listas** (crear, editar, marcar y borrar), crear y cancelar **Avisos** y consultar pendientes y entregados, exportar toda la **Memoria** en JSON descargable, borrarla por completo con confirmación explícita, copiar el identificador de **Perfil** y restaurar otro. Los cambios hechos por voz se reflejan al abrir o refrescar el panel.

## Notas y Listas

- **Herramientas** `notas` (crear, listar, buscar y borrar) y `listas` (crear, borrar, listar y añadir, quitar, marcar/desmarcar o listar elementos) con validación Pydantic estricta; sus errores estructurados (`nota_no_encontrada`, `lista_no_encontrada`, `lista_duplicada`, `elemento_no_encontrado`) vuelven al modelo sin romper el **Turno**.
- **API REST por Perfil**: `GET/POST /api/notes`, `GET/PATCH/DELETE /api/notes/{id}`, `GET/POST /api/lists`, `GET/PATCH/DELETE /api/lists/{id}`, `POST /api/lists/{id}/items` y `GET/PATCH/DELETE /api/lists/{id}/items/{itemId}`. El nombre de **Lista** es único por **Perfil** sin distinguir mayúsculas y todas las rutas aíslan estrictamente por **Perfil** con códigos de error estables.
- **Panel de memoria**: pestañas de **Notas** y **Listas** con creación, edición, marcado/desmarcado y borrado sin usar la voz, traducidas en español e inglés; los datos se refrescan al abrir o actualizar el panel y tras cada **Turno** de voz.
- **Exportación y borrado total**: `GET /api/profile/export` incluye **Notas** y **Listas** con sus elementos y `DELETE /api/profile/memory` las elimina junto al resto de la **Memoria** del **Perfil** sin afectar a otros **Perfiles**.

## Avisos: Temporizadores y Recordatorios

- **Herramientas** `temporizador` y `recordatorio` (crear, listar y cancelar) con validación Pydantic estricta; el cálculo de `due_at` usa la zona horaria IANA y la fecha/hora actual inyectadas, admite fechas relativas (`en_segundos`, `en_minutos`, `en_horas`, `en_dias`) y absolutas ISO 8601 locales, y rechaza fechas pasadas con el error estructurado `fecha_pasada` sin romper el **Turno**.
- **Persistencia por Perfil**: tabla `avisos` (migración Alembic `0006_avisos`) con tipo (`temporizador|recordatorio`), texto, `due_at`, estado (`pendiente|entregado|cancelado`), `entregado_en` y `creado_en`, con índice por (`estado`, `due_at`). Las migraciones `0001`–`0006` crean el esquema completo; no hay migraciones nuevas en el ticket 15.
- **Planificador de un solo proceso**: cada `AVISOS_SCHEDULER_INTERVAL_SECONDS` reclama de forma atómica (`UPDATE … WHERE estado = 'pendiente' … FOR UPDATE SKIP LOCKED RETURNING`) los Avisos vencidos de **Perfiles** con conexión activa, de modo que cada Aviso se entrega una sola vez aunque coincidan el planificador y una reconexión. Sin conexión permanece `pendiente` y se entrega inmediatamente al reconectar.
- **Entrega en tiempo real**: emite `aviso.due` con los datos del Aviso y audio TTS sintetizado con la **Clave** de la conexión activa (el anuncio se localiza como «Recordatorio: …» / «Reminder: …» o «Temporizador: …» / «Timer: …»); si la síntesis falla o el **Proveedor** no declara TTS, el evento se emite igualmente sin audio. El cliente reproduce el audio o un tono de respaldo, muestra un toast accesible, deduplica por identificador de Aviso y refresca el panel.
- **API REST**: `GET /api/avisos` (con filtros opcionales `tipo` y `estado`), `POST /api/avisos` (crear desde el panel) y `DELETE /api/avisos/{id}` (cancelar); todas las rutas filtran por **Perfil** y usan códigos estables (`aviso_no_encontrado`, `aviso_no_pendiente`, `fecha_pasada`, `peticion_invalida`). `GET /api/profile/export` incluye los **Avisos** y `DELETE /api/profile/memory` los elimina junto al resto de la **Memoria**.
- **Panel de memoria**: pestaña **Avisos** con formulario de creación, listas de pendientes y entregados, y cancelación de pendientes; traducida en español e inglés.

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

## Pruebas y calidad

```bash
# Backend (necesita DATABASE_URL apuntando a un PostgreSQL con pgvector y migraciones aplicadas)
cd backend
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\mypy app tests alembic
.venv\Scripts\pytest -q

# Frontend
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

`pytest -q` incluye pruebas de costura 1 (API/WebSocket reales contra PostgreSQL y **Proveedor falso**), costura 4 (dominio puro), una prueba de documentación (`backend/tests/test_documentacion.py`) que comprueba que los enlaces relativos de README/docs, los ADRs, `GLOSSARY.md`, la especificación, `LICENSE`, los assets del vídeo y la cobertura de variables de `.env.example`/`docker-compose.yml`/`.env.production.example` son válidos, y validaciones estáticas del smoke de producción (`backend/tests/test_smoke_produccion.py`) que no levantan el stack. El smoke completo del stack de producción se ejecuta con el comando documentado en [`docs/deploy.md`](docs/deploy.md#8-smoke-local-de-producción).

### Pruebas E2E (Playwright)

Las pruebas E2E usan Chromium con micrófono falso, el **Proveedor falso** (`python -m tests.fake_provider_server`, puerto 8787), el backend con `OPENAI_API_KEY=sk-e2e` y `OPENAI_BASE_URL=http://127.0.0.1:8787/v1`, y el frontend compilado con `npx vite preview --host 127.0.0.1 --port 4173`. Incluyen flujos en español e inglés, comprobaciones de teclado y responsive, una auditoría automática de accesibilidad con `@axe-core/playwright`, los E2E de **Manos libres** e **Interrupción** (`frontend/e2e/manos-libres-vad.spec.ts`) y el E2E de **Conversaciones** (`frontend/e2e/conversaciones.spec.ts`): Chromium recibe WAVs reales con voz en español y silencios mediante `--use-file-for-fake-audio-capture=<wav>%noloop`; el **Proveedor falso** admite `speech_seconds` en `POST /__script` para un TTS largo que permite interrumpir mientras Vox habla. El E2E de **Conversaciones** crea dos **Conversaciones** con **Turnos** de voz guionizados, comprueba el orden de la lista, abre y revisa los **Turnos**/**Transcripción** de una anterior, cambia a la otra y la retoma con un **Turno** nuevo que se añade a la **Conversación** correcta y la sube al principio de la lista, verificándolo en la UI y en la API. Con ese stack levantado y la base de datos migrada (y `CORS_ORIGINS=http://127.0.0.1:4173` en el backend):

```bash
cd frontend
npx playwright install chromium   # solo la primera vez
npm run test:e2e
```

Para reproducir el vídeo de muestra con el **Proveedor falso** local sin credenciales externas, consulta [`docs/demo/guion.md`](docs/demo/guion.md).

## CI/CD

- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)): en cada push y pull request ejecuta cuatro jobs: `backend` (Ruff, `ruff format --check`, mypy estricto, migraciones Alembic y pytest contra PostgreSQL con pgvector), `frontend` (ESLint, `tsc`, Vitest y build de Vite), `e2e` (stack real con **Proveedor falso** + PostgreSQL y Playwright, subiendo el informe si falla) y `docker` (build de las imágenes del backend y del frontend).
- **CD** ([`.github/workflows/deploy.yml`](.github/workflows/deploy.yml)): en cada push a `main` y manualmente, cuando la variable `DEPLOY_ENABLED=true` y los secretos de DonWeb están configurados, entra por SSH al Cloud Server (`DONWEB_HOST`, `DONWEB_PORT`, `DONWEB_USER`, `DONWEB_SSH_PRIVATE_KEY`), hace `git pull --ff-only` en `/opt/vox`, reconstruye y levanta `docker-compose.prod.yml` (Caddy, frontend, backend con migraciones `alembic upgrade head` al arrancar y PostgreSQL), reinicia `frontend` para refrescar la resolución interna y ejecuta un smoke test público contra `PUBLIC_URL`, `/api/health` y `/api/ready`. Mientras `DEPLOY_ENABLED` no sea `true`, el job se omite sin fallar. Pasos, secretos y guía de DonWeb en [`docs/deploy.md`](docs/deploy.md).

## Estructura del repositorio

```text
├── backend/                 API FastAPI, dominio y adaptadores
│   ├── app/                 aplicación (config, db, modelos, routers, tools, servicios, providers)
│   ├── alembic/             migraciones de base de datos (0001–0006)
│   ├── tests/               costura 1 (API/WS + Proveedor falso), costura 4 y documentación
│   └── Dockerfile
├── frontend/                SPA React + Vite + TypeScript
│   ├── src/                 aplicación, audio, VAD, i18n, cliente de API, estado y componentes
│   ├── public/              modelo Silero VAD local, AudioWorklet y WASM de ORT (/ort generado)
│   ├── e2e/                 pruebas Playwright (bilingües, axe, panel, avisos, red, WAV reales)
│   ├── scripts/             copia local de WASM de ORT y grabación del vídeo de muestra
│   ├── nginx.conf           servidor estático + proxy /api y /ws
│   └── Dockerfile
├── docs/
│   ├── adr/                 decisiones de arquitectura (0001–0009)
│   ├── demo/                guion, portada/arquitectura y vídeo de muestra con subtítulos
│   ├── observabilidad/      traza de ejemplo sanitizada (OTLP JSON + PNG)
│   ├── agents/              configuración de skills de ingeniería
│   ├── deploy.md            guía de despliegue público y checklist de activación
│   ├── observabilidad.md    trazas OTel GenAI, privacidad, perfil local y traza de ejemplo
│   └── portafolio.md        descripción corta para CV/LinkedIn
├── scripts/                 demo con servicios falsos y smoke_produccion.py (smoke de producción)
├── deploy/donweb/           Caddyfile de producción para DonWeb (HTTPS automático)
├── deploy/smoke/            override de Compose para el smoke local de producción
├── deploy/observabilidad/   perfil Compose opcional con colector OTel + Jaeger
├── .scratch/asistente-voz/  especificación y tickets
├── .github/workflows/       CI y CD (deploy por SSH a DonWeb)
├── .env.example             plantilla de variables de entorno para local
├── .env.production.example  plantilla de variables para producción en DonWeb
├── docker-compose.yml       PostgreSQL + backend + frontend para local
├── docker-compose.prod.yml  PostgreSQL + backend + frontend + Caddy para DonWeb
├── LICENSE                  licencia MIT
├── GLOSSARY.md              vocabulario canónico del dominio
└── AGENTS.md
```

## Despliegue público

La instancia pública está pensada para desplegarse en un **Cloud Server / Docker Hosting Cloud de DonWeb** (4 vCPU / 4 GB / 20 GB recomendado, Ubuntu/Debian con Docker) con una **Clave del servidor** de **OpenCode Console (créditos)** en `.env.production`: el visitante solo entra a la URL y prueba Vox sin aportar ninguna **Clave** (BYOK sigue disponible si no se define `OPENAI_API_KEY`). Todo el stack corre en ese host con [`docker-compose.prod.yml`](docker-compose.prod.yml): PostgreSQL 17 + pgvector, backend FastAPI (migraciones al arrancar), frontend Nginx y **Caddy** con HTTPS automático de Let's Encrypt; solo se publican los puertos 80/443 y el frontend, el backend y la base de datos quedan en la red interna. El compose ya fija la URL base compatible con OpenAI de OpenCode (`https://opencode.ai/inference/openai/v1`), los modelos económicos (`deepseek-v4.1-flash`, `whisper-large-v3-turbo`, `kokoro-82m`, `text-embedding-3-small`), las voces Kokoro es/en, `WEB_SEARCH_PROVIDER=opencode` y límites de tasa para la demo. Los artefactos están en el repositorio: [`docker-compose.prod.yml`](docker-compose.prod.yml), [`deploy/donweb/Caddyfile`](deploy/donweb/Caddyfile), [`.env.production.example`](.env.production.example), [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) y la guía completa en [`docs/deploy.md`](docs/deploy.md) (decisión en [ADR 0007](docs/adr/0007-despliegue-donweb-docker.md)).

Antes de activar, el stack de producción se puede verificar en local sin credenciales reales con el smoke reproducible [`scripts/smoke_produccion.py`](scripts/smoke_produccion.py): valida `.env.production.example` y `docker compose config`, levanta el compose real con el override [`deploy/smoke/docker-compose.smoke.yml`](deploy/smoke/docker-compose.smoke.yml) (Caddy HTTP local con el `Caddyfile` real, PostgreSQL, backend en modo servidor con el **Proveedor falso** y frontend Nginx) y comprueba SPA, cabeceras de seguridad, salud, modo servidor y un **Turno** completo por WebSocket; limpia siempre el proyecto aislado. Comando: `backend/.venv/Scripts/python.exe scripts/smoke_produccion.py` (Windows) o `backend/.venv/bin/python scripts/smoke_produccion.py` (Linux/macOS). Resultado, alcance y límites en [Smoke local de producción](docs/deploy.md#8-smoke-local-de-producción).

**Estado actual (2026-12-20):** la activación sigue **pendiente de los servicios pagados y las credenciales del propietario** (Cloud Server y dominio en DonWeb, más saldo y clave de servicio de OpenCode Console con créditos). No hay URL pública configurada ni verificada todavía; el workflow de deploy permanece desactivado hasta definir `DEPLOY_ENABLED=true`, `PUBLIC_URL` y los secretos `DONWEB_*` descritos en [`docs/deploy.md`](docs/deploy.md), donde también está el checklist de contratación, DNS, firewall, `.env.production`, apertura de la URL sin clave, **Turno** de voz real, smoke test y verificación manual. En producción todo es mismo origen (`https://<dominio>`): el frontend se compila sin `VITE_API_URL`/`VITE_WS_URL` y usa rutas relativas; en local se mantiene el proxy de Vite/Nginx.

## Documentación

- [Guía de despliegue y checklist de activación](docs/deploy.md)
- [Descripción corta para CV/LinkedIn](docs/portafolio.md)
- [Guion, storyboard y subtítulos del vídeo de muestra](docs/demo/guion.md)
- [Glosario del dominio](GLOSSARY.md)
- [Observabilidad: trazas OTel GenAI, traza de ejemplo y perfil local](docs/observabilidad.md)
- [Arnés de evals de voz](backend/evals/README.md)
- ADRs: [pipeline de voz](docs/adr/0001-pipeline-de-voz-en-backend.md) · [BYOK sin demo](docs/adr/0002-sin-modo-demo-byok.md) · [despliegue público](docs/adr/0003-despliegue-publico-gestionado.md) · [FastAPI + React](docs/adr/0004-fastapi-react.md) · [Perfil anónimo](docs/adr/0005-perfil-anonimo-por-navegador.md) · [demo pública con clave del servidor en OpenCode Console](docs/adr/0006-demo-publica-clave-servidor-opencode.md) · [despliegue en DonWeb con Docker Compose y Caddy](docs/adr/0007-despliegue-donweb-docker.md) · [evaluación de voz con Proveedor falso y corridas reales](docs/adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md) · [trazas OTel GenAI opt-in](docs/adr/0009-otel-genai-opt-in.md)
- [Especificación del sistema](.scratch/asistente-voz/spec.md)
- [Tickets](.scratch/asistente-voz/issues/)

## Licencia

Este proyecto se distribuye bajo la licencia [MIT](LICENSE).
