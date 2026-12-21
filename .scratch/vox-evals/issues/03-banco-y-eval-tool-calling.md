# 03: Banco y eval de tool calling (50 casos)

**What to build:** El banco `tool_calling` de 50 casos sobre las diez **Herramientas** y su evaluación determinista de punta a punta, con métricas por categoría y globales, resultados crudos y un reporte honesto sobre qué mide el modo **Proveedor falso** y qué solo puede medir una corrida real.

**Blocked by:** 02 — Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**Status:** ready-for-agent

- [ ] Banco `tool_calling` v1 con 50 casos, manifiesto y SHA-256; sin PII ni secretos; al menos un 20 % (10 casos) en inglés.
- [ ] Cobertura de las diez **Herramientas** y sus acciones principales (`hora_fecha`, `clima`, `abrir_web`, `temporizador`, `recordatorio`, `notas`, `listas`, `recuerdo`, `buscar_web`) y categorías: una **Herramienta** (≥ 15), multi-paso o varias **Herramientas** (≥ 6), sin **Herramienta** (≥ 4), argumentos inválidos (≥ 5), errores estructurados esperados como fecha pasada, URL inválida o lista duplicada (≥ 5), `buscar_web` desactivada (≥ 2) y límite de iteraciones con texto de respaldo (≥ 2).
- [ ] Cada caso define guion del **Proveedor falso** para modo determinista y expectativa verificable: **Herramienta**(s) esperada(s) y orden, argumentos válidos contra el esquema, efecto observable (fila en base de datos, evento `browser.action` o `web.sources`, resultado ok o código de error), pasos y estado.
- [ ] Grader determinista probado con casos que deben pasar y casos que deben fallar; el reporte etiqueta el modo fake como verificación del arnés y del contrato, no como calidad de un modelo.
- [ ] Métricas por categoría y globales: exactitud de selección de **Herramienta**, validez de argumentos, éxito de tarea, pasos medios, latencia p50/p95, tokens, costo o "no disponible", tasa de error y N con IC 95 % de Wilson.
- [ ] Corrida determinista completa (50/50 si el contrato está sano; si algún caso falla, se documenta el fallo y no se ajusta la expectativa sin justificarlo) con resultado crudo JSON versionado y tabla generada para `docs/evaluacion-voz.md`.
- [ ] Validación offline del banco en tests/CI; el banco y su manifiesto quedan bajo licencia MIT del repositorio y se registra la confirmación de P2 para que P4 (Eval-lab ES) reutilice hasta 20 escenarios con atribución y hash.
