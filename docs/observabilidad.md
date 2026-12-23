# Observabilidad: trazas OpenTelemetry GenAI de Vox

Vox puede exportar trazas **OpenTelemetry GenAI** por Turno de forma **opt-in**: sin el extra `[otel]` y sin un endpoint OTLP configurado la instrumentación es **no-op** y el SDK ni siquiera se importa. Las decisiones, el mapeo al estándar y los huecos están en el [ADR 0009](adr/0009-otel-genai-opt-in.md). Por defecto **no se registra contenido**: ni texto de conversación, ni **Recuerdos**, ni audio, ni vectores, ni **Clave**, ni mensajes de excepciones.

## Activar la exportación

```bash
cd backend
python -m pip install -e ".[otel]"
```

Variables estándar (todas opcionales y apagadas por defecto; también están en [`.env.example`](../.env.example), [`.env.production.example`](../.env.production.example) y [`docs/deploy.md`](deploy.md)):

| Variable | Por defecto | Uso |
|---|---|---|
| `OTEL_SERVICE_NAME` | `vox-backend` | `service.name` del resource OTel |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | vacío | Endpoint base OTLP HTTP/protobuf; Vox agrega `/v1/traces` (p. ej. `http://localhost:4318`) |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | vacío | Endpoint completo de trazas; tiene prioridad sobre el base |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` | Único protocolo admitido |
| `OTEL_SDK_DISABLED` | `false` | `true` fuerza no-op aunque haya endpoint |
| `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` | `NO_CONTENT` | Único valor soportado: la captura de contenido es opt-in explícita y **no está implementada** |

Con `OTEL_EXPORTER_OTLP_ENDPOINT` definido, Vox exporta por OTLP HTTP/protobuf con un `BatchSpanProcessor` y fuerza `force_flush()` al apagar la aplicación en el lifespan. El resource lleva `service.name` (`OTEL_SERVICE_NAME`) y `service.version` (`APP_VERSION`). En pruebas y en el script de traza de ejemplo se inyecta un `TracerProvider` propio con exportador en memoria; nunca se registra como proveedor global de OpenTelemetry.

## Árbol de spans

Estándar de referencia: **semantic-conventions-genai v0.1.0** (publicado el 21/11/2026; [tag v0.1.0](https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0)). Ese tag **no publica schema URL** propio (su README dice `TODO`) y depende de OpenTelemetry semantic conventions v1.45.0 (base: <https://opentelemetry.io/schemas/1.45.0>). Vox no inventa valores de `gen_ai.operation.name` ni un schema URL GenAI: usa los del estándar donde existen y spans propios con prefijo `vox.` donde hay hueco.

| Span | Kind | Padre | Atributos principales |
|---|---|---|---|
| `invoke_agent Vox` | INTERNAL | raíz | `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name=vox`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.conversation.id`, `vox.turno_id`, `vox.idioma`, `vox.turn.status` (`completado`/`interrumpido`/`fallido`), `error.type` |
| `vox.stt.transcribe` | CLIENT | Turno | `vox.stt.modelo`, `vox.stt.mime`, `vox.stt.audio_bytes`, `vox.stt.idioma`, `vox.stt.duracion_ms`, `error.type` (hueco del estándar: no hay span batch de STT) |
| `chat {modelo}` | CLIENT | Turno o `vox.memory.extract` | `gen_ai.operation.name=chat`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `gen_ai.request.stream`, `gen_ai.output.type=json` (estructurado), `gen_ai.conversation.id`, `vox.llm.operacion` (`chat`/`resumen`/`extraccion`), `error.type` |
| `execute_tool {herramienta}` | INTERNAL | Turno | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type=function`, `gen_ai.conversation.id`, `vox.tool.ok`, `vox.tool.duracion_ms`, `error.type` (código de la Herramienta) |
| `vox.tts.synthesize` | CLIENT | Turno | `vox.tts.modelo`, `vox.tts.voz`, `vox.tts.idioma`, `vox.tts.caracteres`, `vox.tts.audio_bytes`, `vox.tts.duracion_ms`, `error.type` (hueco del estándar: no hay span de síntesis TTS) |
| `search_memory` | INTERNAL | Turno | `gen_ai.operation.name=search_memory` (`gen_ai.memory.client`, kind INTERNAL permitido para almacenes en el mismo proceso), `gen_ai.memory.store.id` (UUID del **Perfil**), `gen_ai.memory.record.count`, `vox.memory.top_k`, `vox.memory.modo` (`vectorial`/`fallback`), `vox.memory.fallback`, `vox.memory.fallback_motivo` (`sin_embeddings`/`embeddings`/`pgvector`/`vacio`), `vox.memory.inyectados`, `vox.memory.resultado` (`ok`/`error`), `vox.memory.duracion_ms`, `error.type` |
| `embeddings {modelo}` | CLIENT | `search_memory`, `execute_tool recuerdo` o `vox.memory.extract` | `gen_ai.operation.name=embeddings` (`gen_ai.client.embeddings`), `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.embeddings.dimension.count`, `gen_ai.usage.input_tokens`, `vox.embeddings.proposito` (`recuperacion`/`guardado`/`olvido`/`extraccion`), `vox.embeddings.entradas`, `vox.embeddings.duracion_ms`, `error.type` |
| `vox.memory.extract` | INTERNAL | Turno que la originó | `gen_ai.conversation.id`, `vox.turno_id`, `vox.memory.altas`, `vox.memory.actualizaciones`, `vox.memory.bajas`, `vox.memory.duracion_ms`, `error.type`; sus hijas son `chat {modelo}` (`vox.llm.operacion=extraccion`) y `embeddings {modelo}` (`vox.embeddings.proposito=extraccion`) |

La extracción en segundo plano conserva el contexto OTel al crearse con `asyncio.create_task`: su span `vox.memory.extract` cuelga del Turno que la originó con el **mismo `trace_id`**, aunque el span raíz del Turno ya haya terminado. Los atributos de **Memoria** nunca incluyen textos de consulta, Recuerdos, vectores ni contenido de operaciones: solo top-k, modo, conteos y duración. Los atributos `gen_ai.memory.query.text`, `gen_ai.memory.records`, `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.tool.call.arguments` y `gen_ai.tool.call.result` (opt-in del estándar) no se registran.

**Lista blanca en la fachada.** `Trazas`/`SpanVox` (`app/observability/trazas.py`) descartan antes de llamar al SDK cualquier atributo que no esté en `ATRIBUTOS_PERMITIDOS`: los `gen_ai.*` usados por Vox (`gen_ai.agent.name`, `gen_ai.conversation.id`, `gen_ai.embeddings.dimension.count`, `gen_ai.memory.record.count`, `gen_ai.memory.store.id`, `gen_ai.operation.name`, `gen_ai.output.type`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.request.stream`, `gen_ai.response.finish_reasons`, `gen_ai.response.model`, `gen_ai.tool.call.id`, `gen_ai.tool.name`, `gen_ai.tool.type`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`), los `vox.*` de la tabla de spans (`vox.idioma`, `vox.llm.operacion`, `vox.memory.*`, `vox.stt.*`, `vox.tts.*`, `vox.tool.ok`, `vox.tool.duracion_ms`, `vox.embeddings.*`, `vox.turn.status`, `vox.turno_id`) y `error.type`. Cualquier otro atributo (en especial `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, `gen_ai.tool.definitions`, `gen_ai.tool.call.arguments`, `gen_ai.memory.query.text`, `gen_ai.memory.records`, texto crudo o claves no documentadas) se ignora aunque un emisor futuro lo pase, tanto al abrir el span como en `poner()`/`poner_si()`. La misma lista se usa al serializar la traza de ejemplo en `evals/otlp_json.py` y cualquier atributo nuevo debe añadirse en ambos sitios y en el ADR 0009.

## Traza de ejemplo sanitizada

- JSON OTLP: [`docs/observabilidad/traza-ejemplo.json`](observabilidad/traza-ejemplo.json) — 14 spans de un Turno con **Proveedor falso**: recuperación vectorial de un **Recuerdo** (`search_memory` + embedding), dos **Herramientas** (`recuerdo` para guardar y `hora_fecha`), TTS y extracción en segundo plano (`vox.memory.extract` + `chat` estructurado + embedding).
- Captura PNG generada desde ese JSON: [`docs/observabilidad/traza-ejemplo.png`](observabilidad/traza-ejemplo.png).

Regenerar ambos artefactos (requiere PostgreSQL con pgvector y migraciones aplicadas; sin red externa ni **Clave** real):

```powershell
cd backend
$env:PYTHONPATH = (Get-Location).Path
$env:DATABASE_URL = "postgresql+asyncpg://vox:vox@localhost:5433/vox"
python -m evals.traza_ejemplo
```

```bash
# Linux/macOS
cd backend
export PYTHONPATH="$PWD"
export DATABASE_URL="postgresql+asyncpg://vox:vox@localhost:5433/vox"
python -m evals.traza_ejemplo
```

- El script crea un **Perfil** y una **Conversación** nuevos, ejecuta un Turno semilla para guardar un **Recuerdo**, limpia los spans y ejecuta el Turno de ejemplo con el **Proveedor falso** y la app real (`create_app` + `TestClient`). Usa una clave ficticia de sesión que nunca se escribe en la traza.
- `python -m evals.traza_ejemplo --sin-png` escribe solo el JSON (sin Node). Opciones: `--database-url`, `--json`, `--png`.
- La captura PNG la produce `frontend/scripts/renderizar-traza.cjs` con Playwright/Chromium headless a partir del JSON OTLP (sin servicios externos ni recursos remotos). Requiere Node 22 y Playwright con Chromium (`cd frontend && npm ci && npx playwright install chromium` si todavía no están). Si `frontend/node_modules` no existe en el worktree, se puede definir `NODE_PATH` apuntando al `node_modules` que tenga Playwright.
- El JSON solo contiene `resourceSpans`/`scopeSpans`/`spans` con `traceId`, `spanId`, `parentSpanId`, `name`, `kind`, `startTimeUnixNano`, `endTimeUnixNano`, `attributes`, `status`; no incluye eventos, textos, **Recuerdos**, audio, vectores ni **Clave**. El test `backend/tests/test_traza_ejemplo.py` lo verifica junto con la existencia y tamaño del PNG.

## Perfil Compose local: colector OTel + Jaeger

Archivo opcional [`deploy/observabilidad/docker-compose.otel.yml`](../deploy/observabilidad/docker-compose.otel.yml): levanta un colector OpenTelemetry (`otel/opentelemetry-collector-contrib`, OTLP HTTP en `4318` y gRPC en `4317`) que reenvía a Jaeger (`jaegertracing/all-in-one`, UI en `http://localhost:16686`). **No forma parte del compose de producción ni se activa por defecto.**

Con Vox ejecutándose en el host (venv con `pip install -e ".[otel]"`):

```bash
docker compose -f deploy/observabilidad/docker-compose.otel.yml up -d
# en el entorno del backend:
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4318
uvicorn app.main:app --reload
```

Uso combinado con el compose local de Vox (misma red Compose, el backend toma `OTEL_EXPORTER_OTLP_ENDPOINT=http://otel-collector:4318` desde `.env`):

```bash
docker compose -f docker-compose.yml -f deploy/observabilidad/docker-compose.otel.yml up -d --build
```

> La imagen base del backend instala solo las dependencias de runtime; para exportar desde el backend contenedor hace falta una imagen que incluya el extra `[otel]`. El camino principal verificado para inspeccionar trazas en local es el backend con venv y `[otel]` apuntando al colector en `http://localhost:4318`.

Abrí `http://localhost:16686`, elegí el servicio `vox-backend` y buscá la traza del Turno. El compose de producción ya admite `OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT`, `OTEL_EXPORTER_OTLP_PROTOCOL`, `OTEL_SDK_DISABLED` y `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` con valores apagados por defecto.

## Huecos del estándar (candidatos para P5)

Documentados en el [ADR 0009](adr/0009-otel-genai-opt-in.md); no se publicó nada upstream:

- **STT batch**: v0.1.0 no define operación ni span de transcripción (`user_speech` describe captura de voz y `realtime_inference` inferencia bidireccional). Vox usa `vox.stt.transcribe`.
- **TTS**: no hay operación ni span de síntesis de voz; Vox usa `vox.tts.synthesize`.
- **Memoria**: `gen_ai.memory.client` cubre operaciones CRUD/búsqueda (`search_memory`, `create_memory`, etc.), pero no la extracción/consolidación en segundo plano con LLM ni atributos de fallback, top-k o inyección de la recuperación. Vox usa `vox.memory.extract` y atributos `vox.memory.*`; la búsqueda sí usa `gen_ai.memory.client` y los `gen_ai.memory.*` aplicables.
- **Interrupción**: no hay span ni atributo estándar para barge-in; el estado queda en `vox.turn.status=interrumpido` y el Turno no se marca como error.
- **Schema URL**: el release v0.1.0 no publica schema URL propio y depende de semconv v1.45.0.
