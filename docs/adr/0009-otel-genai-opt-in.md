# Trazas OTel GenAI opt-in para Vox (semconv-genai v0.1.0)

Para diagnosticar un **Turno** lento o fallido por etapa sin comprometer la privacidad ni sumar dependencias duras al despliegue, decidimos instrumentar **Vox** con trazas **OpenTelemetry GenAI** opt-in: un extra `[otel]` opcional que sin endpoint OTLP es no-op, export OTLP HTTP/protobuf al apagar y, por defecto, solo metadatos (sin texto de conversación, **Recuerdos**, audio, vectores, **Clave** ni mensajes de excepciones). Los atributos siguen **semantic-conventions-genai v0.1.0** (publicado el 21/11/2026) cuando el estándar define el span; donde hay huecos se usan spans y atributos propios con prefijo `vox.`.

## Estándar de referencia

- **semconv-genai v0.1.0** (release del 2026-11-21): <https://github.com/open-telemetry/semantic-conventions-genai/releases/tag/v0.1.0>; definiciones de spans en `model/gen-ai/spans.yaml` de ese tag.
- **Schema URL**: el tag v0.1.0 **no publica schema URL propio** (su README dice `TODO`) y declara dependencia de OpenTelemetry semantic conventions **v1.45.0** (schema de la base: <https://opentelemetry.io/schemas/1.45.0>). Vox no inventa un schema URL GenAI: el `TracerProvider` se crea con `Resource` (`service.name`, `service.version`) y scope `vox` + versión de la app, sin `schema_url`.
- Spans estándar usados: `gen_ai.invoke_agent.internal` (`invoke_agent`), `gen_ai.client.inference` (`chat`), `gen_ai.execute_tool`, `gen_ai.client.embeddings` (`embeddings`) y `gen_ai.memory.client` (`search_memory`). Spans propios: `vox.stt.transcribe`, `vox.tts.synthesize` y `vox.memory.extract`.

## Árbol de spans

| Span | Kind | Padre | Atributos |
|---|---|---|---|
| `invoke_agent Vox` | INTERNAL | raíz | `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name=vox`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.conversation.id` (UUID real de la **Conversación**), `vox.turno_id`, `vox.idioma`, `vox.turn.status` (`completado`/`interrumpido`/`fallido`), `error.type` |
| `vox.stt.transcribe` | CLIENT | Turno | `vox.stt.modelo`, `vox.stt.mime`, `vox.stt.audio_bytes`, `vox.stt.idioma`, `vox.stt.duracion_ms`, `error.type` |
| `chat {modelo}` | CLIENT | Turno o `vox.memory.extract` | `gen_ai.operation.name=chat`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `gen_ai.request.stream`, `gen_ai.output.type=json`, `gen_ai.conversation.id`, `vox.llm.operacion` (`chat`/`resumen`/`extraccion`), `error.type` |
| `execute_tool {herramienta}` | INTERNAL | Turno | `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type=function`, `gen_ai.conversation.id`, `vox.tool.ok`, `vox.tool.duracion_ms`, `error.type` (código de la **Herramienta**) |
| `vox.tts.synthesize` | CLIENT | Turno | `vox.tts.modelo`, `vox.tts.voz`, `vox.tts.idioma`, `vox.tts.caracteres`, `vox.tts.audio_bytes`, `vox.tts.duracion_ms`, `error.type` |
| `search_memory` | INTERNAL | Turno | `gen_ai.operation.name=search_memory`, `gen_ai.memory.store.id` (UUID del **Perfil**), `gen_ai.memory.record.count`, `vox.memory.top_k`, `vox.memory.modo` (`vectorial`/`fallback`), `vox.memory.fallback`, `vox.memory.fallback_motivo` (`sin_embeddings`/`embeddings`/`pgvector`/`vacio`), `vox.memory.inyectados`, `vox.memory.resultado` (`ok`/`error`), `vox.memory.duracion_ms`, `error.type` |
| `embeddings {modelo}` | CLIENT | `search_memory`, `execute_tool recuerdo` o `vox.memory.extract` | `gen_ai.operation.name=embeddings`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.embeddings.dimension.count`, `gen_ai.usage.input_tokens`, `vox.embeddings.proposito` (`recuperacion`/`guardado`/`olvido`/`extraccion`), `vox.embeddings.entradas`, `vox.embeddings.duracion_ms`, `error.type` |
| `vox.memory.extract` | INTERNAL | Turno que la originó | `gen_ai.conversation.id`, `vox.turno_id`, `vox.memory.altas`, `vox.memory.actualizaciones`, `vox.memory.bajas`, `vox.memory.duracion_ms`, `error.type` |

- **Memoria**: `gen_ai.memory.client` es el span estándar de operaciones de memoria (`search_memory`, `create_memory`, `update_memory`, `upsert_memory`, `delete_memory`, `create_memory_store`, `delete_memory_store`). La recuperación de **Recuerdos** de Vox es una búsqueda en el almacén del **Perfil** y usa `gen_ai.memory.client` con `gen_ai.operation.name=search_memory` y kind INTERNAL (el estándar permite INTERNAL para sistemas de memoria en el mismo proceso). `gen_ai.memory.query.text` y `gen_ai.memory.records` son opt-in y no se registran. El estándar no cubre el pipeline de extracción/consolidación con LLM en segundo plano: ese span es propio (`vox.memory.extract`), cuelga del Turno que lo originó con el mismo `trace_id` (el contexto OTel viaja con `asyncio.create_task` aunque el Turno ya haya cerrado) y tiene como hijas la llamada estructurada `chat {modelo}` (`vox.llm.operacion=extraccion`) y los `embeddings {modelo}` de las operaciones aplicadas.
- **Embeddings**: `gen_ai.client.embeddings` con nombre `embeddings {modelo}`, kind CLIENT, `gen_ai.operation.name=embeddings`, dimensión y tokens de entrada si el **Proveedor** reporta uso. Se emite tanto para la consulta de recuperación como para guardar/actualizar/olvidar **Recuerdos** (herramienta `recuerdo`, extracción o edición REST con instrumentación disponible).
- **Fallback de recuperación**: si no hay capacidad de embeddings, fallan los embeddings o falla la consulta pgvector, el Turno sigue con **Recuerdos** recientes (`vox.memory.modo=fallback`, `vox.memory.fallback=true`, `vox.memory.fallback_motivo`). El span de embeddings fallido lleva `error.type` y estado ERROR; el de recuperación no se marca como error si el fallback tuvo éxito. Si la recuperación completa falla, `search_memory` lleva `error.type` y estado ERROR.
- **Resumen rodante y extracción**: usan los mismos spans `chat {modelo}` del ticket 08 con `vox.llm.operacion=resumen` y `vox.llm.operacion=extraccion`; los tres tipos son hijos del Turno (la extracción, a través de `vox.memory.extract`).

## Atributos propios `vox.*`

Todos son metadatos acotados, sin contenido:

- **Turno**: `vox.turno_id`, `vox.idioma`, `vox.turn.status`.
- **LLM**: `vox.llm.operacion` (`chat`, `resumen`, `extraccion`).
- **STT/TTS**: `vox.stt.*` (modelo, mime, bytes de audio, idioma, duración) y `vox.tts.*` (modelo, voz, idioma, caracteres, bytes de audio, duración).
- **Herramientas**: `vox.tool.ok`, `vox.tool.duracion_ms`.
- **Memoria**: `vox.memory.top_k`, `vox.memory.modo`, `vox.memory.fallback`, `vox.memory.fallback_motivo`, `vox.memory.inyectados`, `vox.memory.resultado`, `vox.memory.duracion_ms`, `vox.memory.altas`, `vox.memory.actualizaciones`, `vox.memory.bajas`.
- **Embeddings**: `vox.embeddings.proposito`, `vox.embeddings.entradas`, `vox.embeddings.duracion_ms`.
- **Error**: `error.type` con el código estable del **Proveedor**, de la **Herramienta** o de Vox (`error_interno`, `salida_invalida`).

## Privacidad por defecto

- Nunca se registran textos de conversación, **Recuerdos**, audio, vectores, **Clave**, argumentos/resultados de **Herramientas** ni mensajes de excepciones. No se agregan eventos a los spans, `status.description` queda vacío y todo `use_span` desactiva `record_exception` y `set_status_on_exception`.
- La captura de contenido es opt-in explícita y **no está implementada**: `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` solo acepta `NO_CONTENT` (validado al arrancar); cualquier otro valor falla la configuración.
- Los atributos opt-in del estándar (`gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, `gen_ai.tool.definitions`, `gen_ai.tool.call.arguments`, `gen_ai.tool.call.result`, `gen_ai.prompt.variables`, `gen_ai.memory.query.text`, `gen_ai.memory.records`) no se emiten. La fachada `Trazas`/`SpanVox` aplica una lista blanca explícita (`ATRIBUTOS_PERMITIDOS` en `app/observability/trazas.py`) **antes de llamar al SDK**: descarta cualquier atributo que no sea uno de los `gen_ai.*`/`vox.*` documentados en el árbol de spans o `error.type`, tanto en los atributos iniciales del span como en `poner()`/`poner_si()`/`poner_duracion()`, aunque un emisor futuro pase un atributo de contenido. La traza de ejemplo pasa además por un serializador OTLP con la misma lista blanca que descarta eventos, descripciones y attributes de resource no permitidos.
- Las pruebas de privacidad recorren todos los spans de un Turno con **Memoria** y **Herramienta** y comprueban ausencia de **Clave**, texto del **Usuario** y de Vox, contenido de **Recuerdos**, audio/base64, vectores y mensajes de error del **Proveedor**.

## No-op, export y apagado

- `crear_trazas(settings, tracer_provider=None)` devuelve un trazador **no-op** sin endpoint OTLP, con `OTEL_SDK_DISABLED=true`, con protocolo distinto de `http/protobuf` o si el SDK/exportador no están instalados (el extra `[otel]` es opcional y sin endpoint no se importa el SDK). En no-op los spans, atributos y duraciones no hacen nada y el Turno funciona igual.
- Con `OTEL_EXPORTER_OTLP_ENDPOINT` (se agrega `/v1/traces`) o `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` se crea un `TracerProvider` propio con `Resource` (`service.name` = `OTEL_SERVICE_NAME`, por defecto `vox-backend`; `service.version` = versión de la app), `BatchSpanProcessor` y `OTLPSpanExporter` HTTP/protobuf. El lifespan de FastAPI llama `trazas.apagar()` al apagar: `force_flush()` y `shutdown()` solo del proveedor propio.
- Un `tracer_provider` inyectado (pruebas con `SimpleSpanProcessor` + `InMemorySpanExporter`, script de traza de ejemplo) tiene prioridad y nunca se registra como proveedor global de OpenTelemetry.
- Los logs JSON siguen siendo la fuente de verdad de las métricas propias (`turn_metrics`); las trazas agregan diagnóstico por etapa.
- Perfil local opcional con colector OpenTelemetry + Jaeger en [`deploy/observabilidad/docker-compose.otel.yml`](../../deploy/observabilidad/docker-compose.otel.yml), documentado en [`docs/observabilidad.md`](../observabilidad.md). El compose de producción admite las variables OTel con valores apagados por defecto y no levanta colector.
- Traza de ejemplo sanitizada generada con el **Proveedor falso** y PostgreSQL real por `python -m evals.traza_ejemplo`: [`traza-ejemplo.json`](../observabilidad/traza-ejemplo.json) y [`traza-ejemplo.png`](../observabilidad/traza-ejemplo.png).

## Considered Options

- **Auto-instrumentación con instrumentaciones OTel de terceros**: capturaría contenido por defecto o exigiría configuración adicional, y no modela el **Turno**, la **Memoria** de Vox ni la propagación a la extracción en segundo plano. Se descartó a favor de una fachada explícita (`Trazas`, `SpanVox`) con lista blanca de atributos.
- **Usar solo spans propios `vox.*` también para LLM, herramientas y embeddings**: más simple, pero ignoraba spans y atributos que v0.1.0 sí define. Se usan los `gen_ai.*` estándar donde existen y `vox.*` solo donde hay hueco o hacen falta metadatos propios.
- **Trazas siempre activas o con exportador por defecto**: suma dependencias y riesgo de privacidad en CI y despliegue. Se descartó: sin endpoint es no-op y el extra es opcional.
- **Llamar `gen_ai.memory.client` a la extracción en segundo plano**: el estándar restringe `gen_ai.operation.name` de memoria a operaciones CRUD/búsqueda; inventar un valor o reutilizar `upsert_memory` para un pipeline con LLM habría sido engañoso. Se prefirió `vox.memory.extract` y documentar el hueco.
- **Captura de contenido opt-in activable**: el estándar la contempla, pero Vox no la necesita para diagnosticar latencias y errores y amplía la superficie de fuga. Queda apagada y no implementada (`NO_CONTENT` únicamente).

## Consequences

- El CI no necesita colector ni red: las pruebas OTel usan `InMemorySpanExporter` con un proveedor propio; la traza de ejemplo se valida como artefacto versionado (JSON OTLP + PNG) y se regenera con `python -m evals.traza_ejemplo`.
- Cualquier atributo nuevo debe añadirse a la lista blanca documentada aquí y en `ATRIBUTOS_PERMITIDOS` de `backend/app/observability/trazas.py` y de `backend/evals/otlp_json.py`; los atributos de contenido del estándar siguen prohibidos por defecto y la fachada descarta lo no listado antes del SDK.
- Los huecos detectados (**STT batch**, **TTS**, **extracción/consolidación de memoria**, **interrupción** y **schema URL** ausente en v0.1.0) quedan como candidatos para P5; P2 no publica nada upstream sin aprobación del owner.
- El backend en Docker solo incluye dependencias base: para exportar trazas desde un contenedor hace falta una imagen con el extra `[otel]`; en local el camino documentado es el venv con `[otel]` apuntando al colector opcional.
