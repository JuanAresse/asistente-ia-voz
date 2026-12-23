# 08: Trazas OTel GenAI del Turno (STT, LLM, Herramientas, TTS)

**What to build:** Instrumentación OpenTelemetry GenAI opt-in del **Turno**: un extra `[otel]` que sin endpoint es no-op, un span raíz `invoke_agent` con hijos para STT, cada llamada al LLM, cada **Herramienta** y cada síntesis TTS, con atributos `gen_ai.*` verificados contra semconv-genai v0.1.0, export OTLP y privacidad por defecto sin contenido.

**Blocked by:** 01 — Medición por etapa del Turno y uso del Proveedor

**Status:** ready-for-agent

- [x] Extra `[otel]` opcional con SDK y exportador OTLP HTTP/protobuf de versiones fijadas; sin endpoint o con OTel deshabilitado la instrumentación es no-op y el backend funciona aunque el extra no esté instalado (import perezoso).
- [x] Span raíz por **Turno** (`invoke_agent Vox`) con `gen_ai.operation.name=invoke_agent`, nombre del agente, `gen_ai.provider.name`, `gen_ai.conversation.id` (UUID real de la **Conversación**), atributos propios `vox.turno_id` y estado final (`completado`, `interrumpido`, `fallido`), y `error.type` en fallos.
- [x] Hijos: span de STT (modelo, duración, mime, bytes, `error.type`), un `gen_ai.client.inference` por llamada al LLM (streaming por paso, resumen rodante y extracción) con `gen_ai.operation.name=chat`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons` y `error.type`, un span `execute_tool` por **Herramienta** con nombre, id de llamada, resultado y código de error, y un span por síntesis TTS (voz, idioma, tamaño o duración, `error.type`).
- [x] El uso (tokens) sale de la misma captura que el ticket 01; si el **Proveedor** no reporta uso, los atributos de uso se omiten (no se inventan).
- [x] Nombres y atributos contrastados contra la documentación de semconv-genai v0.1.0 (versión y URL citadas en el código/ADR); si el estándar no define operaciones de audio, se usan spans propios con nombre estable y se anotan como hueco.
- [x] Privacidad: ningún atributo, evento ni nombre de span contiene **Clave**, texto del **Usuario** o de Vox, contenido de **Recuerdos** ni audio; prueba que recorre los spans exportados de un **Turno** con **Memoria** y lo verifica; sin endpoint no se crean spans (prueba).
- [x] Pruebas con un proveedor de trazas propio y exportador en memoria (árbol de spans, atributos, `error.type` en fallo del **Proveedor**, interrupción, flush al apagar); `ruff`, `mypy`, `pytest` verdes con el extra instalado.

## Comments

**2026-12-23 - Completado.** Commits `8db46ca`, `db40cc9` (merge `cb5a785`). Extra opcional `[otel]` (`opentelemetry-sdk` y `opentelemetry-exporter-otlp-proto-http` `>=1.46,<2`), no-op sin endpoint/proveedor y sin importar el SDK; `create_app(..., tracer_provider=...)` como seam de tests; spans por Turno: `invoke_agent Vox` (`gen_ai.conversation.id` real, `vox.turn.status`, `error.type`), `chat {model}` (`gen_ai.*` de modelo/tokens/finish reasons/operacion), `execute_tool {nombre}`, `vox.stt.transcribe` y `vox.tts.synthesize` (spans propios documentados: semconv-genai v0.1.0 no define STT/TTS), export OTLP HTTP con flush en lifespan; sin contenido, audio, Recuerdos ni Clave; tests con `InMemorySpanExporter` (23 nuevos) y CI instala `[dev,otel]`. Suite en su rama: 342 passed.
