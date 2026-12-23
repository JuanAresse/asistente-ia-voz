# 07: Eval de latencia y costo + reporte consolidado `docs/evaluacion-voz.md`

**What to build:** La evaluación de latencia y costo por etapa y por **Turno** (tiempo a primer audio, STT, contexto, primer token del LLM, TTS, costo, tasa de error) con **Proveedor falso** y modo real opcional, y el reporte `docs/evaluacion-voz.md` completo generado desde los resultados crudos de las cuatro evals.

**Blocked by:** 03 — Banco y eval de tool calling; 04 — Banco y eval de memoria; 05 — Eval de Interrupción y Manos libres; (la parte real depende de 06)

**Status:** ready-for-agent

- [x] Conjunto fijo de **Turnos** de medición en banco `latencia`: sin **Herramienta**, con una **Herramienta**, con varias frases TTS, interrumpido y fallido; N repeticiones por escenario (≥ 20) con **Proveedor falso** y margen de calentamiento declarado.
- [x] Métricas por escenario y globales: tiempo a primer audio (desde la recepción del audio hasta el primer `assistant.audio`), tiempo de STT, tiempo de contexto e inyección de **Memoria**, tiempo al primer delta del LLM, tiempo de primera síntesis TTS lista, duración total, costo por **Turno** (tabla de precios versionada o "no disponible"), tasa de error y N; medianas y p95.
- [x] `docs/evaluacion-voz.md` generado o verificado desde los JSON crudos: problema, método, bancos con hash, condiciones por corrida (modo, fecha, commit, modelos, N, sistema operativo/máquina, base de datos), tablas por suite con N, IC 95 % de Wilson para proporciones, p50/p95 para latencias, análisis breve de fallos y límites (qué prueba y qué no: fake = overhead propio sin red ni modelo; Go = LLM real con audio simulado; Console = audio real pendiente de créditos).
- [x] Estado honesto de las corridas reales: resultados si se ejecutaron; si no, "pendiente de clave OpenCode Go" o "pendiente de créditos OpenCode Console" con el comando exacto.
- [x] CI ejecuta las evals deterministas (tool calling, **Memoria**, latencia) y la eval de **Interrupción**; el tiempo total de CI sigue siendo razonable y sin red; documentado en el README de evals.
- [x] Pruebas del generador de reporte (tablas derivadas de JSON, sin cifras escritas a mano); `ruff`, `mypy`, `pytest`, ESLint, `tsc`, Vitest, build y E2E en verde.

## Comments

**2026-12-23 - Completado.** Commits `164173d`, `9afa542`, `fb4562f`, `09b1988`, `c28ab8c`, `db4aff9`, `573c2f4`, `d9a8304`, `8bfae5d` (merges `9dcaa0a`, `4227d41`). Banco `latencia` v1 (6 escenarios, hash `7f7cde9971dad78f49df5ffcda7d3407e0ad41a416cea63f1f1e4aea12fad14d`), arnes y tablas; corrida fake N=20: 120 intentos, primer audio p50 2397.1 / p95 3038.5 ms (N=100 medidos), tasa de error 16.7 % [11.1, 24.4] (20 fallidos inyectados), costo no disponible (`20261222-020346-latencia-fake.json`). Generador/verificador `python -m evals reporte` de `docs/evaluacion-voz.md` y pasos acotados en CI. Modo real `opencode-go` (`equivalencia-latencia-real-v1`): N=30 (6x5), 30/30 expectativas reales (14/30 literales), primer audio p50 4985.32 / p95 10137.89 ms (N=25), etapas p50/p95: stt 468.0/541.6, contexto 1145.6/1312.5, primer delta 2703.3/7776.2, tts 466.0/480.2, total 5704.6/10627.0 ms; costo real medido USD 0.01688103 (total con calentamiento/precarga USD 0.0204609, `usage.opencode` en 118/118 llamadas upstream); tasa de error 16.7 % (fallido inyectado por 500 en chat); `20261223-162527-latencia-opencode-go.json`. Reporte y tabla de README regenerados y verificados.
