# Vox — Asistente IA por voz

**Vox** es un asistente de voz para navegador: escucha por el micrófono, piensa con un modelo de lenguaje, responde en voz alta y recuerda lo que importa. Es un proyecto de portafolio construido como sistema final, con arquitectura, pruebas, CI y decisiones documentadas.

> Estado: en construcción por tickets. Completado: **01 — Fundación ejecutable**, **02 — Proveedor y Clave (BYOK)**, **03 — Turno de voz en Pulsar para hablar**, **04 — Manos libres, VAD e Interrupción** (VAD adaptativo por energía), **06 — Conversaciones: historial, nueva/retomar y resumen rodante**, **07 — Herramientas base y bucle de tool calling** (hora/fecha, clima con Open-Meteo, abrir web y Acción de navegador), **08 — Memoria (Recuerdos)** (extracción automática, fusión con embeddings pgvector, recuperación y herramienta `recuerdo`), **09 — Panel lateral y Panel de memoria** (Recuerdos y Conversaciones con Turnos, edición/borrado, exportación JSON, borrado total y restauración de Perfil), **10 — Notas y Listas** (herramientas `notas` y `listas`, CRUD REST por Perfil, pestañas de Notas y Listas en el panel, exportación y borrado total), **11 — Avisos: Temporizadores y Recordatorios** (herramientas `temporizador` y `recordatorio`, planificador con reclamación atómica, `aviso.due` con TTS o tono, pestaña Avisos en el panel, exportación y borrado total), **12 — Búsqueda web nativa del Proveedor** (herramienta `buscar_web` condicionada a la capacidad `busqueda_web_nativa`, Responses API de OpenAI con la Clave del Usuario, evento `web.sources`, fuentes citadas en la UI y persistidas en el Turno), **13 — Acabado bilingüe y accesible** (selector de idioma de conversación es/en independiente de la interfaz, persistido en Perfil y navegador, catálogos i18n completos y `Intl`, teclado con espacio como Pulsar para hablar, `aria-live`, etiquetas ARIA, contraste AA, `prefers-reduced-motion`, diseño responsive y E2E en español e inglés con auditoría axe) y **14 — Endurecimiento: errores, reconexión, seguridad y observabilidad** (errores del Proveedor estables y traducidos con acceso a Ajustes, reconexión automática exponencial con sesión reanudada y avisos pendientes, límite de tasa por IP, cabeceras/CORS/Origin/validación estricta, logs JSON sin secretos ni contenido completo, `/api/health` y `/api/ready` reales, pruebas de costura 1, Vitest y E2E de corte y recuperación del WebSocket). **05 — Despliegue público y CD**: artefactos listos (pendiente activar con las credenciales del propietario). Siguiente: 15 — Vídeo, README y cierre de portafolio.

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 17 + pgvector |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Zustand, TanStack Query, i18next |
| Pruebas | pytest + httpx (backend), Vitest + Testing Library (frontend) |
| Operación | Docker multi-stage, Docker Compose, GitHub Actions |
| Calidad | Ruff, mypy (estricto), ESLint, TypeScript estricto |

## Arquitectura

```
Navegador (React SPA)
        │  HTTPS /api/*   +   WSS /ws/*
        ▼
   Nginx (frontend estático + proxy)
        │
        ▼
   FastAPI (API + WebSocket)  ──►  PostgreSQL 17 + pgvector
        │
        └──►  Proveedor de IA compatible con OpenAI (STT · LLM · TTS · embeddings)
```

- Las decisiones y el vocabulario del dominio viven en [`GLOSSARY.md`](GLOSSARY.md) y [`docs/adr/`](docs/adr/).
- La especificación completa del sistema está en [`.scratch/asistente-voz/spec.md`](.scratch/asistente-voz/spec.md) y los tickets en [`.scratch/asistente-voz/issues/`](.scratch/asistente-voz/issues/).

## Ejecutarlo en local con Docker

Requisitos: Docker Desktop (o Docker Engine + Compose v2).

```bash
cp .env.example .env
docker compose up --build
```

- App: <http://localhost:8080>
- Backend: <http://localhost:8000/api/health> y <http://localhost:8000/api/ready>
- Documentación interactiva de la API: <http://localhost:8000/docs>

`docker compose up` levanta PostgreSQL con pgvector, aplica las migraciones de Alembic y arranca backend y frontend. La primera vez descarga las imágenes base y las construye.

### Variables de entorno

Todas tienen valores por defecto en `docker-compose.yml`; `.env.example` las documenta.

| Variable | Por defecto | Uso |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `vox` | Credenciales de PostgreSQL |
| `POSTGRES_PORT` | `5432` (ejemplo: `5433`) | Puerto del host para PostgreSQL |
| `DATABASE_URL` | derivada de `POSTGRES_*` en Compose | Cadena del backend (`postgresql+asyncpg://…`); si se define, tiene prioridad |
| `BACKEND_PORT` | `8000` | Puerto del host para la API |
| `FRONTEND_PORT` | `8080` | Puerto del host para la app |
| `CORS_ORIGINS` | `http://localhost:8080` | Orígenes permitidos, separados por comas y con esquema `http(s)://` |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` o `CRITICAL`; se valida al arrancar |
| `OPENAI_API_KEY` | vacío | Opcional, solo autoalojamiento: si se define, la app usa la Clave del servidor y no la pide en la interfaz |
| `OPENAI_BASE_URL` | `https://api.openai.com/v1` | URL base del Proveedor por defecto |
| `DEFAULT_CHAT_MODEL`, `DEFAULT_STT_MODEL`, `DEFAULT_TTS_MODEL`, `DEFAULT_EMBEDDINGS_MODEL` | `gpt-4o-mini`, `gpt-4o-mini-transcribe`, `gpt-4o-mini-tts`, `text-embedding-3-small` | Modelos por defecto que se proponen en onboarding |
| `DEFAULT_TTS_VOICE_ES`, `DEFAULT_TTS_VOICE_EN` | `nova`, `alloy` | Voces por defecto para español e inglés |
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

## Proveedor y Clave (BYOK)

Vox no incluye ninguna Clave. Al abrir la app por primera vez, un asistente de configuración pide:

- **Proveedor**: OpenAI (por defecto) o uno compatible con OpenAI (URL base propia).
- **Clave**: se valida contra el Proveedor con una llamada mínima antes de continuar y se muestra un error traducido si falla (clave inválida, sin saldo, límite de velocidad, tiempo agotado, Proveedor no disponible).
- **Modelos y voces** por idioma, con valores por defecto razonables.
- **Persistencia**: guardar la Clave solo en esta pestaña (`sessionStorage`) o en este navegador (`localStorage`).

La Clave nunca se escribe en la base de datos ni en los logs: viaja por HTTPS en cada petición y el backend la usa solo en memoria. Desde **Ajustes** se puede cambiar el Proveedor, los modelos o la Clave, o eliminarla del dispositivo. Si el servidor define `OPENAI_API_KEY`, la interfaz no pide Clave y usa la del servidor.

## Herramientas y tool calling

Vox ejecuta un bucle de tool calling acotado (hasta 5 iteraciones) en el backend con un registro de **Herramientas** que expone esquemas JSON y valida los argumentos de forma estricta con Pydantic. Los errores de validación o de ejecución vuelven al modelo como resultado estructurado y no rompen el **Turno**. Cada llamada emite `tool.activity` (inicio/fin y `ok`) y se guarda en el **Turno**; la UI muestra la actividad en vivo.

- `hora_fecha`: fecha y hora actuales en la zona horaria IANA del **Usuario**.
- `clima`: geocodificación y tiempo actual con Open-Meteo (temperatura, sensación térmica, estado y viento).
- `abrir_web`: solo acepta URLs `http`/`https`, rechaza esquemas peligrosos como `javascript:` o `data:` y emite `browser.action`; el frontend intenta abrir una pestaña nueva y, si el navegador la bloquea, muestra una tarjeta con el enlace.
- `notas`: crear, listar, buscar y borrar **Notas** del **Perfil**.
- `listas`: crear, borrar y listar **Listas** (nombre único por **Perfil** sin distinguir mayúsculas) y añadir, quitar, marcar/desmarcar y listar elementos.
- `temporizador`: crear (duración en segundos y etiqueta opcional), listar y cancelar **Temporizadores**.
- `recordatorio`: crear (texto y fecha/hora absoluta ISO 8601 en la zona del **Usuario** o duración relativa), listar y cancelar **Recordatorios**; rechaza fechas pasadas con un error explicable.
- `buscar_web`: solo se registra y se ofrece al modelo si la capacidad `busqueda_web_nativa` del **Proveedor** está activa; usa la herramienta nativa de búsqueda web mediante la Responses API y devuelve un resumen con las fuentes citadas.

## Búsqueda web nativa del Proveedor

- **Capacidad y ajuste**: `buscar_web` solo se registra y se expone al modelo cuando `busqueda_web_nativa` está activa. Con el preset OpenAI viene activa por defecto y puede activarse o desactivarse desde el formulario de **Proveedor** (onboarding y **Ajustes**), quedando persistida junto al resto de la configuración en la pestaña o el navegador. En proveedores personalizados queda desactivada y no se ofrece al modelo.
- **Responses API con la Clave del Usuario**: al ejecutarse `buscar_web`, el backend llama a `POST /v1/responses` con el modelo de chat configurado y la herramienta nativa `web_search`, autenticando con la **Clave** del **Usuario** (o la del servidor en autoalojamiento). La petición convive con el resto de **Herramientas** de función del bucle de tool calling del **Turno**.
- **Fuentes citadas en la UI**: la respuesta se devuelve al modelo como resultado estructurado (`respuesta` y `fuentes`) y el backend emite el evento `web.sources` con los enlaces citados; además las fuentes se conservan en el campo `herramientas` del **Turno** sin migración ni ruptura de **Turnos** previos. La cabina y el Panel de memoria muestran las fuentes como enlaces accesibles en español e inglés.
- **Errores sin romper el Turno**: un fallo del **Proveedor** al buscar (`clave_invalida`, `sin_saldo`, `limite_velocidad`, `proveedor_no_disponible`, `tiempo_agotado`, `peticion_invalida`), una respuesta vacía o argumentos inválidos vuelven al modelo como error estructurado de la **Herramienta**; el **Turno** se completa y Vox lo comunica con naturalidad. La **Clave** nunca se persiste ni aparece en logs, eventos o errores.
- **Proveedor falso**: implementa `/v1/responses` con respuestas guionizables (`responses_replies` con texto y fuentes) y errores inyectables (`responses_mode`) para las pruebas de costura 1 y E2E.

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
- **Seguridad**: cabeceras habituales en backend y frontend (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, `Content-Security-Policy`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `X-Permitted-Cross-Domain-Policies`, `Strict-Transport-Security`); CORS restringido a los orígenes configurados con métodos y cabeceras permitidas acotados (`GET/POST/PATCH/DELETE/OPTIONS`, `Accept`, `Content-Type`, `X-Vox-Profile`, `X-Request-ID`); comprobación de `Origin` en el WebSocket contra la lista de CORS; validación estricta Pydantic (`extra="forbid"`, tipos y límites) en REST, `session.init`, `utterance`, `cancel`, `ping` y configuración del **Proveedor**; `X-Request-ID` saneado o regenerado.
- **Logs JSON y secretos**: cada evento de la aplicación es una línea JSON con `request_id`/`connection_id`, `turno_id`, `duration_ms`, herramientas (nombre, `ok` y código de error), estado y códigos de error; los campos sensibles se redactan y no se registran **Clave**, audio ni texto completo de **Conversaciones** (solo metadatos). Una prueba de costura 1 recorre validación, **Turnos** y errores inyectados y comprueba que la **Clave** no aparece en ninguna tabla de base de datos, en los logs capturados ni en respuestas/eventos de error.
- **Salud y preparación**: `GET /api/health` responde vivo con versión sin tocar la base de datos; `GET /api/ready` ejecuta una comprobación real (`SELECT 1`) y responde `200 {"status": "ready"}` o `503` con el sobre de error `base_de_datos_no_disponible` y cabeceras de seguridad.
- **Pruebas**: costura 1 para cada error del **Proveedor**, fallo de chat/TTS, corte de WebSocket a mitad de **Turno**, límites de tasa y expiración de ventana, reconexión con **Avisos** pendientes, validación estricta, CORS/Origin/cabeceras, logs sin secretos y health/ready; Vitest para mensajes traducidos, acceso a Ajustes, espera indicada, estado de reconexión, backoff exponencial, reanudación de sesión, deduplicación de avisos y limpieza de temporizadores; y E2E Playwright de caída y recuperación del WebSocket (reconexión visible, **Conversación** reanudada y aviso pendiente entregado) y de error de clave con apertura de Ajustes.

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
- **Persistencia por Perfil**: tabla `avisos` (migración Alembic `0006_avisos`) con tipo (`temporizador|recordatorio`), texto, `due_at`, estado (`pendiente|entregado|cancelado`), `entregado_en` y `creado_en`, con índice por (`estado`, `due_at`).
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
$env:DATABASE_URL="postgresql+asyncpg://vox:vox@localhost:5432/vox"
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

### Pruebas E2E (Playwright)

Las pruebas E2E usan Chromium con micrófono falso, el **Proveedor falso** (`python -m tests.fake_provider_server`, puerto 8787), el backend con `OPENAI_API_KEY=sk-e2e` y `OPENAI_BASE_URL=http://127.0.0.1:8787/v1`, y el frontend compilado con `npx vite preview --host 127.0.0.1 --port 4173`. Incluyen flujos en español e inglés, comprobaciones de teclado y responsive y una auditoría automática de accesibilidad con `@axe-core/playwright`. Con ese stack levantado y la base de datos migrada (y `CORS_ORIGINS=http://127.0.0.1:4173` en el backend):

```bash
cd frontend
npx playwright install chromium   # solo la primera vez
npm run test:e2e
```

En cada push y en cada pull request, [`.github/workflows/ci.yml`](.github/workflows/ci.yml) ejecuta lint, tipos, pruebas unitarias y de integración, E2E, build del frontend y build de las imágenes Docker.

## Estructura del repositorio

```
├── backend/                 API FastAPI, dominio y adaptadores
│   ├── app/                 aplicación (config, db, modelos, routers, tools)
│   ├── alembic/             migraciones de base de datos
│   ├── tests/               pruebas de la API pública (costura 1)
│   └── Dockerfile
├── frontend/                SPA React + Vite + TypeScript
│   ├── src/                 aplicación, i18n, cliente de API, estado (Perfil, Proveedor)
│   ├── nginx.conf           servidor estático + proxy /api y /ws
│   └── Dockerfile
├── docs/
│   ├── adr/                 decisiones de arquitectura
│   └── agents/              configuración de skills de ingeniería
├── .scratch/asistente-voz/  especificación y tickets
├── .github/workflows/       CI/CD
├── docker-compose.yml
├── GLOSSARY.md              vocabulario canónico del dominio
└── AGENTS.md
```

## Despliegue público

La instancia pública se despliega en **Vercel** (frontend), **Render** (backend Docker con migraciones al arrancar) y **Neon** (PostgreSQL + pgvector), sin ninguna **Clave** del dueño: cada visitante usa la suya (BYOK). Los artefactos están en el repositorio: [`render.yaml`](render.yaml), [`frontend/vercel.json`](frontend/vercel.json) y [`.github/workflows/deploy.yml`](.github/workflows/deploy.yml) (backend → Render con smoke test de `/api/ready`, frontend → Vercel y smoke test público).

La activación requiere las cuentas y credenciales del propietario: sigue la guía paso a paso en [`docs/deploy.md`](docs/deploy.md). El frontend lee `VITE_API_URL` y `VITE_WS_URL` en tiempo de build (en local se omiten y usa el proxy de Vite/Nginx).

## Documentación

- [Guía de despliegue](docs/deploy.md)
- [Glosario del dominio](GLOSSARY.md)
- ADRs: [pipeline de voz](docs/adr/0001-pipeline-de-voz-en-backend.md) · [BYOK sin demo](docs/adr/0002-sin-modo-demo-byok.md) · [despliegue público](docs/adr/0003-despliegue-publico-gestionado.md) · [FastAPI + React](docs/adr/0004-fastapi-react.md) · [Perfil anónimo](docs/adr/0005-perfil-anonimo-por-navegador.md)
- [Especificación del sistema](.scratch/asistente-voz/spec.md)
- [Tickets](.scratch/asistente-voz/issues/)
