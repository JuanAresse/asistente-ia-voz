# 03: Banco y eval de tool calling (50 casos)

**What to build:** El banco `tool_calling` de 50 casos sobre las diez **Herramientas** y su evaluación determinista de punta a punta, con métricas por categoría y globales, resultados crudos y un reporte honesto sobre qué mide el modo **Proveedor falso** y qué solo puede medir una corrida real.

**Blocked by:** 02 — Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**Status:** ready-for-agent

- [x] Banco `tool_calling` v1 con 50 casos, manifiesto y SHA-256; sin PII ni secretos; al menos un 20 % (10 casos) en inglés.
- [x] Cobertura de las diez **Herramientas** y sus acciones principales (`hora_fecha`, `clima`, `abrir_web`, `temporizador`, `recordatorio`, `notas`, `listas`, `recuerdo`, `buscar_web`) y categorías: una **Herramienta** (≥ 15), multi-paso o varias **Herramientas** (≥ 6), sin **Herramienta** (≥ 4), argumentos inválidos (≥ 5), errores estructurados esperados como fecha pasada, URL inválida o lista duplicada (≥ 5), `buscar_web` desactivada (≥ 2) y límite de iteraciones con texto de respaldo (≥ 2).
- [x] Cada caso define guion del **Proveedor falso** para modo determinista y expectativa verificable: **Herramienta**(s) esperada(s) y orden, argumentos válidos contra el esquema, efecto observable (fila en base de datos, evento `browser.action` o `web.sources`, resultado ok o código de error), pasos y estado.
- [x] Grader determinista probado con casos que deben pasar y casos que deben fallar; el reporte etiqueta el modo fake como verificación del arnés y del contrato, no como calidad de un modelo.
- [x] Métricas por categoría y globales: exactitud de selección de **Herramienta**, validez de argumentos, éxito de tarea, pasos medios, latencia p50/p95, tokens, costo o "no disponible", tasa de error y N con IC 95 % de Wilson.
- [x] Corrida determinista completa (50/50 si el contrato está sano; si algún caso falla, se documenta el fallo y no se ajusta la expectativa sin justificarlo) con resultado crudo JSON versionado y tabla generada para `docs/evaluacion-voz.md`.
- [x] Validación offline del banco en tests/CI; el banco y su manifiesto quedan bajo licencia MIT del repositorio y se registra la confirmación de P2 para que P4 (Eval-lab ES) reutilice hasta 20 escenarios con atribución y hash.

## Comments

**2026-12-23 - Completado.** Commits `795fb98`, `86b4631`, `9daf5ea`, `962b227`, `3f8de97` (merge `58880fc`). Banco `tool_calling` v1 con 50 casos y manifiesto SHA-256 `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5`: 16 una_herramienta, 8 multi_herramienta, 5 sin_herramienta, 7 argumentos_invalidos, 10 error_estructurado, 2 buscar_web_desactivada, 2 limite_iteraciones; 12 en ingles (24 %). Corrida fake 50/50 (100 %, IC 95 % [92.9, 100.0]) en `backend/evals/resultados/20261222-002011-tool_calling-fake.json`; efectos nuevos (log, herramientas ofrecidas, API/evento) y stub `FakeOpenMeteo` en el arnes. Confirmacion de P2 registrada en el README de evals para reutilizacion por P4 (MIT, atribucion y hash). Suite en su rama: 382 passed.
