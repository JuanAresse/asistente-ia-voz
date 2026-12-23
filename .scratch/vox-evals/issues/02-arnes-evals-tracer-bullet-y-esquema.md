# 02: Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**What to build:** Un arnés de evals ejecutable por CLI que recorre el backend real (WebSocket y REST contra PostgreSQL con pgvector y **Proveedor falso**) y un primer recorrido vertical completo: banco JSON mínimo de 3 casos de tool calling, grader determinista, métricas y resultado crudo. Quedan fijados el esquema de bancos, el manifiesto con hash, el validador offline, el formato de resultados y las decisiones de metodología (ADR 0008).

**Blocked by:** 01 — Medición por etapa del Turno y uso del Proveedor

**Status:** ready-for-agent

- [x] Comando documentado del arnés (con el entorno del backend) que corre en modo `fake` por defecto, sin red, con semilla fija y contra el backend real y PostgreSQL real; dos corridas producen los mismos aciertos y conteos.
- [x] Banco JSON v1 con esquema documentado (id estable, categoría, enunciado, expectativas, guion del **Proveedor falso** para modo determinista) y validador offline que falla ante ids duplicados, **Herramientas** inexistentes, guion faltante en modo fake o expectativas vacías.
- [x] Manifiesto con SHA-256, número de casos y categorías por banco; estructura preparada para `tool_calling`, `memoria`, `interrupcion` y `latencia`.
- [x] Recorrido vertical con 3 casos (una **Herramienta**, dos **Herramientas** encadenadas, sin **Herramienta**): ejecuta, aplica el grader (conjunto y orden de **Herramientas**, argumentos válidos contra el esquema, efecto observable, pasos, estado del **Turno**) y escribe un resultado crudo JSON con versión de esquema, fecha, commit, modo, N, configuración, resultado por caso y agregados (aciertos, IC 95 % de Wilson, latencia p50/p95, pasos, tokens y costo o "no disponible").
- [x] Un fallo del **Proveedor** se registra como error del caso, separado de un fallo del modelo o del grader; un caso con expectativa incorrecta falla (pruebas del grader y del manejo de errores).
- [x] ADR 0008 con las decisiones de metodología: bancos abiertos con manifiesto, **Proveedor falso** por defecto, qué prueba y qué no el modo determinista, métricas con IC, costo solo con precios/uso verificados y corridas reales etiquetadas.
- [x] `GLOSSARY.md` incorpora los términos nuevos (Evaluación de voz, Escenario, Corrida determinista, Corrida real) sin detalles de implementación; README de evals con comandos; `ruff`, `mypy`, `pytest` verdes.

## Comments

**2026-12-23 - Completado.** Commits `a1d9196`, `ba3286b`, `dcfdf66`, `325c32b`, `f5f1a93` (merge `a496b33`). Paquete `backend/evals` con CLI `python -m evals` (validar/manifest/run/tablas), arnes contra backend real + PostgreSQL + Proveedor falso, estadistica Wilson/percentiles nearest-rank, banco tracer de 3 casos (`tool_calling.json`, SHA-256 `b388f798ae18804542b02a710bc71ab219dce884d51c34d48f756bc7c8b8f6e4`), resultado crudo `20261221-232706-tool_calling-fake.json` (3/3), ADR 0008, terminos en GLOSSARY.md, README de evals y pasos deterministas en CI. Suite en su rama: 356 passed; 45 tests de evals.
