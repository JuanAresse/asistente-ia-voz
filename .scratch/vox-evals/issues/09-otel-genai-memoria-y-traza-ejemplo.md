# 09: OTel GenAI de Memoria, traza de ejemplo, perfil local y ADR 0009

**What to build:** Los spans de **Memoria** (recuperación e inyección, extracción en segundo plano, embeddings), una traza de ejemplo sanitizada generada con el **Proveedor falso** (JSON OTLP + captura PNG), un perfil Compose opcional de colector/Jaeger y el ADR 0009 con la versión del estándar, el mapeo y los huecos.

**Blocked by:** 08 — Trazas OTel GenAI del Turno

**Status:** ready-for-agent

- [x] Span de recuperación e inyección de **Memoria** (duración, top-k, número de **Recuerdos** inyectados, fallback sí/no, resultado) como hijo del **Turno**.
- [x] Span de extracción en segundo plano enlazado al **Turno** que la originó (mismo trace_id) con la llamada estructurada como `gen_ai.client.inference` hija, y spans de embeddings cuando aplique; prueba de que la extracción conserva la relación aunque el **Turno** ya haya terminado.
- [x] Script reproducible con **Proveedor falso** que ejecuta un **Turno** con una **Herramienta** y **Memoria** y genera una traza de ejemplo OTLP JSON sanitizada y una captura PNG producida desde ese JSON, sin servicios externos ni credenciales; el JSON no contiene textos de conversación, **Recuerdos** ni **Clave** (verificado).
- [x] Perfil Compose opcional (colector OTel + Jaeger) para inspeccionar la traza en local, documentado; variables OTel estándar (`OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`) documentadas en `.env.example`, `.env.production.example` y `docs/deploy.md`, apagadas por defecto; el compose de producción las admite sin activarlas.
- [x] ADR 0009: versión del estándar (semconv-genai v0.1.0, 21/11/2026), árbol de spans, atributos propios `vox.*`, privacidad por defecto, no-op sin endpoint, export OTLP y lista de huecos del estándar (STT, TTS, memoria, interrupción, extracción) como candidatos para P5 sin publicar nada.
- [x] Sección de observabilidad en README (ES y EN cuando exista el ticket 10) con enlace a la traza de ejemplo; pruebas verdes.

## Comments

**2026-12-23 - Completado.** Commits `72bbc9c`, `76ebf80`, `bab8221` (merge `f3a8916`). Spans de Memoria: `search_memory` (`gen_ai.memory.client`, top_k, modo, fallback, inyectados, duracion), `gen_ai.client.embeddings`/`embeddings {model}` y `vox.memory.extract` hijo del Turno originador (mismo trace_id) con la llamada estructurada hija; traza de ejemplo sanitizada de 14 spans en `docs/observabilidad/traza-ejemplo.json` y PNG (generada con `python -m evals.traza_ejemplo`; script `frontend/scripts/renderizar-traza.cjs`), perfil Compose opcional `deploy/observabilidad/docker-compose.otel.yml` (colector+Jaeger), `docs/observabilidad.md`, ADR 0009 con semconv-genai v0.1.0 y huecos (STT, TTS, memoria/extraccion, interrupcion) como candidatos P5. Suite en su rama: 433 passed.
