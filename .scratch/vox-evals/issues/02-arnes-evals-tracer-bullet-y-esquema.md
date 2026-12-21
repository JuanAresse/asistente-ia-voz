# 02: Arnés de evals de voz (tracer bullet), esquema de bancos y ADR 0008

**What to build:** Un arnés de evals ejecutable por CLI que recorre el backend real (WebSocket y REST contra PostgreSQL con pgvector y **Proveedor falso**) y un primer recorrido vertical completo: banco JSON mínimo de 3 casos de tool calling, grader determinista, métricas y resultado crudo. Quedan fijados el esquema de bancos, el manifiesto con hash, el validador offline, el formato de resultados y las decisiones de metodología (ADR 0008).

**Blocked by:** 01 — Medición por etapa del Turno y uso del Proveedor

**Status:** ready-for-agent

- [ ] Comando documentado del arnés (con el entorno del backend) que corre en modo `fake` por defecto, sin red, con semilla fija y contra el backend real y PostgreSQL real; dos corridas producen los mismos aciertos y conteos.
- [ ] Banco JSON v1 con esquema documentado (id estable, categoría, enunciado, expectativas, guion del **Proveedor falso** para modo determinista) y validador offline que falla ante ids duplicados, **Herramientas** inexistentes, guion faltante en modo fake o expectativas vacías.
- [ ] Manifiesto con SHA-256, número de casos y categorías por banco; estructura preparada para `tool_calling`, `memoria`, `interrupcion` y `latencia`.
- [ ] Recorrido vertical con 3 casos (una **Herramienta**, dos **Herramientas** encadenadas, sin **Herramienta**): ejecuta, aplica el grader (conjunto y orden de **Herramientas**, argumentos válidos contra el esquema, efecto observable, pasos, estado del **Turno**) y escribe un resultado crudo JSON con versión de esquema, fecha, commit, modo, N, configuración, resultado por caso y agregados (aciertos, IC 95 % de Wilson, latencia p50/p95, pasos, tokens y costo o "no disponible").
- [ ] Un fallo del **Proveedor** se registra como error del caso, separado de un fallo del modelo o del grader; un caso con expectativa incorrecta falla (pruebas del grader y del manejo de errores).
- [ ] ADR 0008 con las decisiones de metodología: bancos abiertos con manifiesto, **Proveedor falso** por defecto, qué prueba y qué no el modo determinista, métricas con IC, costo solo con precios/uso verificados y corridas reales etiquetadas.
- [ ] `GLOSSARY.md` incorpora los términos nuevos (Evaluación de voz, Escenario, Corrida determinista, Corrida real) sin detalles de implementación; README de evals con comandos; `ruff`, `mypy`, `pytest` verdes.
