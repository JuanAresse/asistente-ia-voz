# 09: OTel GenAI de Memoria, traza de ejemplo, perfil local y ADR 0009

**What to build:** Los spans de **Memoria** (recuperación e inyección, extracción en segundo plano, embeddings), una traza de ejemplo sanitizada generada con el **Proveedor falso** (JSON OTLP + captura PNG), un perfil Compose opcional de colector/Jaeger y el ADR 0009 con la versión del estándar, el mapeo y los huecos.

**Blocked by:** 08 — Trazas OTel GenAI del Turno

**Status:** ready-for-agent

- [ ] Span de recuperación e inyección de **Memoria** (duración, top-k, número de **Recuerdos** inyectados, fallback sí/no, resultado) como hijo del **Turno**.
- [ ] Span de extracción en segundo plano enlazado al **Turno** que la originó (mismo trace_id) con la llamada estructurada como `gen_ai.client.inference` hija, y spans de embeddings cuando aplique; prueba de que la extracción conserva la relación aunque el **Turno** ya haya terminado.
- [ ] Script reproducible con **Proveedor falso** que ejecuta un **Turno** con una **Herramienta** y **Memoria** y genera una traza de ejemplo OTLP JSON sanitizada y una captura PNG producida desde ese JSON, sin servicios externos ni credenciales; el JSON no contiene textos de conversación, **Recuerdos** ni **Clave** (verificado).
- [ ] Perfil Compose opcional (colector OTel + Jaeger) para inspeccionar la traza en local, documentado; variables OTel estándar (`OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`) documentadas en `.env.example`, `.env.production.example` y `docs/deploy.md`, apagadas por defecto; el compose de producción las admite sin activarlas.
- [ ] ADR 0009: versión del estándar (semconv-genai v0.1.0, 21/11/2026), árbol de spans, atributos propios `vox.*`, privacidad por defecto, no-op sin endpoint, export OTLP y lista de huecos del estándar (STT, TTS, memoria, interrupción, extracción) como candidatos para P5 sin publicar nada.
- [ ] Sección de observabilidad en README (ES y EN cuando exista el ticket 10) con enlace a la traza de ejemplo; pruebas verdes.
