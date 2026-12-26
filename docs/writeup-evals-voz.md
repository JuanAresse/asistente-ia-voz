# Cómo medí barge-in y latencia en mi asistente de voz

*Publicado en LinkedIn el 26/12/2026 — Juan Arese, diciembre de 2026.*

## El problema: funcionaba, pero no tenía números

Vox es un asistente de voz web con STT → LLM → TTS en streaming, herramientas, memoria por Perfil, manos libres e interrupción. Funcionaba y tenía vídeo, CI y E2E, pero solo ofrecía afirmaciones cualitativas: no podía decir cuánto tarda la primera frase, cuánto cuesta un Turno, cuánto acierta al elegir una herramienta, si la memoria aísla Perfiles o si la interrupción corta a tiempo. Decidí medirlo con evals reproducibles y límites explícitos.

## Cómo armé la suite

Armé cuatro bancos JSON con manifiesto SHA-256 y validador offline: **tool calling** (50 casos), **Memoria** (30 escenarios), **Interrupción y Manos libres** (9 escenarios) y **latencia** (6 escenarios × N repeticiones). Cada resultado crudo se versiona con fecha, commit, modo, modelos, N y configuración; el [tracer bullet inicial](../backend/evals/resultados/20261221-232706-tool_calling-fake.json) se conserva.

Por defecto corre `fake` (Proveedor falso determinista contra el backend real y PostgreSQL, sin red): verifica arnés, contrato WebSocket/REST, persistencia y grader, no calidad de modelo. El modo real `opencode-go` usa un Proveedor puente hacia OpenCode Go (clave solo en el puente, `x-opencode-session`, tope de salida, presupuesto máximo de USD 0.5–2.0): chat y embeddings son reales; voz y escucha son audio falso determinista porque Go no cubre audio. Cada llamada upstream guarda `usage.opencode` con `list_cost` y `billing_source: go-plus`. El audio real (`opencode-console`) es un modo previsto que espera créditos y no está implementado en Fase B (ticket 14).

Los graders son deterministas, sin juez LLM; [docs/evaluacion-voz.md](evaluacion-voz.md) y la tabla de los README se generan desde los JSON crudos, y `reporte`/`tabla-resultados` con `--verificar` fallan si hay desincronización. Método en [backend/evals/README.md](../backend/evals/README.md) y decisión en el [ADR 0008](adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).

## Hallazgos

### 1. Tool calling real: 64/100 con equivalencia, 22/100 literal

Fuente: [`20261223-154537-tool_calling-opencode-go.json`](../backend/evals/resultados/20261223-154537-tool_calling-opencode-go.json), 2026-12-23T15:21:28+00:00, commit `5bb40ed`, modo `opencode-go`, N=100 (50 casos × 2), chat `deepseek-v4.1-flash` y embeddings reales, audio falso. Con equivalencia acierta **64/100 = 64.0 %** (IC 95 % [54.2, 72.7]); con el grader literal, **22/100 = 22.0 %** ([15.0, 31.1]). Costó **USD 0.0603893** (410 llamadas upstream de 777, con `usage.opencode` y `go-plus`).

El modelo real no copia literales del guion fake: no insiste en `buscar_web` desactivada (`buscar_web_desactivada` 0/4), no encadena cinco iteraciones (`limite_iteraciones` 0/4), corrige argumentos inválidos (`argumentos_invalidos` 0/14) y agrupa llamadas. Documenté la equivalencia (estrictos estado, herramientas, orden, esquema y `pasos_max`; relajados textos y URLs) y conservé el literal sin retocar expectativas.

### 2. Memoria real: 8/30, cero contaminación y tres duplicados

Fuente: [`20261223-160435-memoria-opencode-go.json`](../backend/evals/resultados/20261223-160435-memoria-opencode-go.json), 2026-12-23T15:45:51+00:00, commit `5bb40ed`, modo `opencode-go`, N=30 (30 escenarios × 1), mismo modelo y audio falso. Acierta **8/30 = 26.7 %** ([14.2, 44.5]) por equivalencia y **2/30 = 6.7 %** ([1.8, 21.3]) literal; costó **USD 0.05018211** (336 llamadas upstream de 635). **0 contaminaciones entre Perfiles** y **3 duplicados/contradicciones residuales** en `mem-008`, `mem-013` y `mem-018`. Causa dominante: llama herramientas explícitas (`recuerdo`, `notas`, `listas`) donde el guion esperaba extracción silenciosa y dejó convivir el gato Misi con el perro Toby. En fake, [`20261222-001136-memoria-fake.json`](../backend/evals/resultados/20261222-001136-memoria-fake.json) (2026-12-22T00:11:36+00:00, commit `6dde5f14`, modo `fake`, N=30) da 30/30 y verifica contrato, persistencia y aislamiento, no calidad de modelo.

### 3. Interrupción y Manos libres: corte en ~290 ms, con N chico

Fuente: [`20261222-011407-interrupcion-fake.json`](../backend/evals/resultados/20261222-011407-interrupcion-fake.json), 2026-12-22T01:16:22.131Z, commit `efa39946`, modo `fake`, N=9, Chromium headless con micrófono falso, WAV etiquetados y Silero VAD. Pasan **9/9**: **FP VAD 0** en 2 escenarios sin voz, **FN 1 documentado** (voz corta ~170 ms < habla mínima 250 ms). Audio detenido **1/1**, interrumpido persistido **2/2** y contexto conservado **2/2**. Tiempos: detección p50 **630.6 ms**; envío p50 **966.5 ms**; voz a parada del cliente **289.9 ms** (N=1) y a `cancel` p50 290 ms (N=2). Cotas headless con 1–9 muestras: con N<5 el p95 es el máximo.

### 4. Latencia real: primer audio p50 4985.3 ms

Fuente: [`20261223-162527-latencia-opencode-go.json`](../backend/evals/resultados/20261223-162527-latencia-opencode-go.json), 2026-12-23T16:25:33+00:00, commit `d9a8304`, modo `opencode-go`, N=30 (6 escenarios × 5 repeticiones), chat `deepseek-v4.1-flash` y audio falso. **30/30** expectativas con el criterio real (**14/30** literales) y tasa de error 16.7 % [7.3, 33.6] (5/30, `fallido` inyectado por el puente). Primer audio p50 **4985.3 ms** / p95 **10137.9 ms** (N=25 de 30); etapas p50/p95: `stt_ms` 468.0 / 541.6, `contexto_ms` 1145.6 / 1312.5, `primer_delta_ms` 2703.3 / 7776.2, `tts_ms` 466.0 / 480.2 y `total_ms` 5704.6 / 10627.0. Costó **USD 0.01688103** en los Turnos medidos y **USD 0.0204609** con calentamiento y precarga (`usage.opencode.list_cost`, `go-plus`). Límites: N=5 por escenario (p95 ≈ máximo), un caso lento de 39.1 s en `varias_frases_tts`, incluye red y modelo pero STT/TTS falsos; `interrumpido` es real con `cancel` tras el primer audio.

## Latencia fake, costo total y trazas OTel

En `fake`, [`20261222-020346-latencia-fake.json`](../backend/evals/resultados/20261222-020346-latencia-fake.json) (2026-12-22T02:03:46+00:00, commit `fb4562f2`, modo `fake`, N=120 = 6 escenarios × 20) mide overhead propio sin red ni modelo: primer audio p50 **2397.1 ms** / p95 **3038.5 ms** (N=100 de 120) y costo «no disponible»; no es latencia de producción. Las tres corridas `opencode-go` costaron en total **USD 0.13103231** (0.0603893 + 0.05018211 + 0.0204609).

Las trazas OTel GenAI son opt-in y no-op sin endpoint (extra `[otel]`), sin contenido sensible ni Clave. La [traza de ejemplo sanitizada](observabilidad/traza-ejemplo.json) tiene **14 spans**: raíz `invoke_agent Vox`, `vox.stt.transcribe`, `gen_ai.client.inference` (`chat`), `execute_tool`, `search_memory`, `gen_ai.client.embeddings`, `vox.tts.synthesize` y `vox.memory.extract`. Sigue semconv-genai v0.1.0; huecos (STT, TTS, Memoria, interrupción, schema URL) en el [ADR 0009](adr/0009-otel-genai-opt-in.md) para P5.

## Decisiones y trade-offs

- **Fake primero, real acotado**: barato, reproducible y apto para CI sin claves; el real mide modelo y red, pero cuesta y depende de clave. No mezclo cifras y cada modo declara qué NO prueba.
- **Grader determinista y equivalencia**: sin juez LLM ni expectativas reescritas; separé contrato de guion fake y conservé 22/100, 2/30 y 14/30 como literales.
- **Presupuesto y uso**: tope de USD 0.5–2.0 por corrida, estimación previa con tabla versionada y `usage.opencode` por llamada; se gastó mucho menos.
- **Muestras chicas**: 2 repeticiones en tool calling, 1 en Memoria, 5 en latencia real y 9 escenarios de interrupción; alcanza para señales claras, no para colas finas.

## Límites honestos y próximos pasos

`fake` no prueba calidad de modelo, red ni STT/TTS reales; `opencode-go` mide chat y embeddings reales de `deepseek-v4.1-flash` con audio simulado, no audio real ni otros modelos. La latencia real incluye red y modelo con N=5 por escenario y un caso lento; el modo previsto de audio real (`opencode-console`) espera créditos y no está implementado en Fase B; la interrupción necesita más N y micrófonos reales; falta un segundo modelo. La demo pública está pendiente de activación. Publicado en LinkedIn el 26/12/2026; enlaces al [README](../README.md) y datos crudos.

## Resumen en inglés (English summary)

I built Vox, a browser voice assistant with streaming STT → LLM → TTS, tools, per-profile memory, hands-free mode and barge-in. Qualitative claims were not enough: latency, cost, Tool selection and interruption were unknown. I built four versioned JSON banks with SHA-256 manifests: 50 tool-calling, 30 memory, 9 interruption and 6 latency scenarios × N repetitions. The default `fake` mode uses a deterministic Fake Provider to verify harness, contract, persistence and graders; the real `opencode-go` mode sends chat and embeddings to OpenCode Go through a bridge with real usage and budget cap. Raw results are versioned JSONs; graders are deterministic; report and README table are generated and verified from them. Tool calling scored 64/100 (64.0 %, 95 % CI [54.2, 72.7]) under equivalence vs 22/100 literal; Memory scored 8/30 (26.7 %, [14.2, 44.5]) vs 2/30 literal, with 0 contamination and 3 residual duplicates. Real latency scored 30/30 (14/30 literal), first audio p50 4985.3 ms / p95 10137.9 ms; it cost USD 0.01688103 over measured Turns (USD 0.0204609 with warm-up and preload), USD 0.13103231 across the three `opencode-go` runs. Limits: N=5 per scenario (p95 ≈ maximum), one slow 39.1 s case, real network/model but fake STT/TTS. Interruption passed 9/9 headless Chromium scenarios (0 false positives, 1 documented false negative), stopping audio in 289.9 ms. Real audio remains pending credits. Published on LinkedIn on 2026-12-26.
