# 07: Eval de latencia y costo + reporte consolidado `docs/evaluacion-voz.md`

**What to build:** La evaluación de latencia y costo por etapa y por **Turno** (tiempo a primer audio, STT, contexto, primer token del LLM, TTS, costo, tasa de error) con **Proveedor falso** y modo real opcional, y el reporte `docs/evaluacion-voz.md` completo generado desde los resultados crudos de las cuatro evals.

**Blocked by:** 03 — Banco y eval de tool calling; 04 — Banco y eval de memoria; 05 — Eval de Interrupción y Manos libres; (la parte real depende de 06)

**Status:** ready-for-agent

- [ ] Conjunto fijo de **Turnos** de medición en banco `latencia`: sin **Herramienta**, con una **Herramienta**, con varias frases TTS, interrumpido y fallido; N repeticiones por escenario (≥ 20) con **Proveedor falso** y margen de calentamiento declarado.
- [ ] Métricas por escenario y globales: tiempo a primer audio (desde la recepción del audio hasta el primer `assistant.audio`), tiempo de STT, tiempo de contexto e inyección de **Memoria**, tiempo al primer delta del LLM, tiempo de primera síntesis TTS lista, duración total, costo por **Turno** (tabla de precios versionada o "no disponible"), tasa de error y N; medianas y p95.
- [ ] `docs/evaluacion-voz.md` generado o verificado desde los JSON crudos: problema, método, bancos con hash, condiciones por corrida (modo, fecha, commit, modelos, N, sistema operativo/máquina, base de datos), tablas por suite con N, IC 95 % de Wilson para proporciones, p50/p95 para latencias, análisis breve de fallos y límites (qué prueba y qué no: fake = overhead propio sin red ni modelo; Go = LLM real con audio simulado; Console = audio real pendiente de créditos).
- [ ] Estado honesto de las corridas reales: resultados si se ejecutaron; si no, "pendiente de clave OpenCode Go" o "pendiente de créditos OpenCode Console" con el comando exacto.
- [ ] CI ejecuta las evals deterministas (tool calling, **Memoria**, latencia) y la eval de **Interrupción**; el tiempo total de CI sigue siendo razonable y sin red; documentado en el README de evals.
- [ ] Pruebas del generador de reporte (tablas derivadas de JSON, sin cifras escritas a mano); `ruff`, `mypy`, `pytest`, ESLint, `tsc`, Vitest, build y E2E en verde.
