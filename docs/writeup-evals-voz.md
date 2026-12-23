# Cómo medí barge-in y latencia en mi asistente de voz

*Borrador sin publicar — Juan Arese, diciembre de 2026.*

## El problema: funcionaba, pero no tenía números

Vox es un asistente de voz web con STT → LLM → TTS en streaming, herramientas, memoria por Perfil, manos libres e interrupción. Funcionaba y tenía vídeo, CI y E2E, pero solo ofrecía afirmaciones cualitativas: no podía decir cuánto tarda la primera frase, cuánto cuesta un Turno, cuánto acierta al elegir una herramienta, si la memoria aísla Perfiles o si la interrupción corta a tiempo. Decidí medirlo con evals reproducibles y límites explícitos.

## Cómo armé la suite

Armé cuatro bancos JSON con manifiesto SHA-256 y validador offline: **tool calling** (50 casos), **Memoria** (30 escenarios), **Interrupción y Manos libres** (9 escenarios con WAV etiquetados) y **latencia** (6 escenarios × N repeticiones). Cada resultado crudo queda versionado con fecha, commit, modo, modelos, N y configuración; el [tracer bullet inicial de 3 casos](../backend/evals/resultados/20261221-232706-tool_calling-fake.json) también se conserva.

El modo por defecto es `fake`: el Proveedor falso determinista contra el backend real y PostgreSQL con pgvector, sin red; verifica arnés, contrato WebSocket/REST, persistencia y grader; no mide calidad de modelo. Las corridas versionadas [`20261222-002011-tool_calling-fake.json`](../backend/evals/resultados/20261222-002011-tool_calling-fake.json) (fecha 2026-12-22T00:20:11+00:00, commit `86b46312`, modo `fake`, N=50) y [`20261222-001136-memoria-fake.json`](../backend/evals/resultados/20261222-001136-memoria-fake.json) (fecha 2026-12-22T00:11:36+00:00, commit `6dde5f14`, modo `fake`, N=30) dan 50/50 = 100.0 % [92.9, 100.0] y 30/30 = 100.0 % [88.7, 100.0], con 0 contaminación y 0 duplicados.

El modo real `opencode-go` usa un Proveedor puente hacia OpenCode Go (clave solo en el puente, `x-opencode-session`, tope de salida, presupuesto máximo USD 2.0): chat y embeddings son reales; voz y escucha son audio falso determinista porque Go no cubre audio. Cada llamada upstream guarda `usage.opencode` con `list_cost` y `billing_source: go-plus`. El audio real (`opencode-console`) espera créditos.

Los graders son deterministas, sin juez LLM; [docs/evaluacion-voz.md](evaluacion-voz.md) y la tabla de los README se generan desde los JSON crudos, y `reporte --verificar` y `tabla-resultados --verificar` fallan si hay desincronización. Método en [backend/evals/README.md](../backend/evals/README.md) y decisión en el [ADR 0008](adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).

## Hallazgos

### 1. Tool calling real: 64/100 con equivalencia, 22/100 literal

Fuente: [`20261223-154537-tool_calling-opencode-go.json`](../backend/evals/resultados/20261223-154537-tool_calling-opencode-go.json), fecha 2026-12-23T15:21:28+00:00, commit `5bb40ed`, modo `opencode-go`, N=100 (50 casos × 2), chat `deepseek-v4.1-flash` y embeddings reales con audio falso. Con equivalencia acierta **64/100 = 64.0 %** (IC 95 % [54.2, 72.7]); con el grader literal, **22/100 = 22.0 %** ([15.0, 31.1]). Costó **USD 0.0603893**, con 410 llamadas upstream (todas con `usage.opencode` y `go-plus`) de 777.

Las expectativas literales salen del guion fake y un modelo real no las copia. Frente a argumentos inválidos (`argumentos_invalidos` 0/14: rechaza `javascript:`, corrige `example.com`, entiende «cinco» como 5), no insiste en `buscar_web` desactivada (`buscar_web_desactivada` 0/4) ni encadena cinco iteraciones (`limite_iteraciones` 0/4); agrupa llamadas o no devuelve fuentes `http(s)`. Documenté la equivalencia (estrictos estado, herramientas, orden, esquema, `resultado.ok`, código y `pasos_max`; relajados textos, pasos y URLs del guion) y conservé el literal sin retocar expectativas.

### 2. Memoria real: 8/30, cero contaminación y tres duplicados

Fuente: [`20261223-160435-memoria-opencode-go.json`](../backend/evals/resultados/20261223-160435-memoria-opencode-go.json), fecha 2026-12-23T15:45:51+00:00, commit `5bb40ed`, modo `opencode-go`, N=30 (30 escenarios × 1), mismo chat y embeddings reales con audio falso. Acierta **8/30 = 26.7 %** ([14.2, 44.5]) por equivalencia y **2/30 = 6.7 %** ([1.8, 21.3]) literal; costó **USD 0.05018211** (336 llamadas upstream de 635). **0 contaminaciones entre Perfiles** y **3 duplicados/contradicciones residuales** en `mem-008`, `mem-013` y `mem-018`. Causa dominante: el modelo llama herramientas explícitas (`recuerdo`, `notas`, `listas`) donde el guion esperaba extracción silenciosa, y dejó convivir el gato Misi con el perro Toby. En fake, 30/30 verifica contrato, persistencia y aislamiento, no calidad de modelo.

### 3. Interrupción y Manos libres: corte en ~290 ms, con N chico

Fuente: [`20261222-011407-interrupcion-fake.json`](../backend/evals/resultados/20261222-011407-interrupcion-fake.json), fecha 2026-12-22T01:16:22.131Z, commit `efa39946`, modo `fake`, N=9, Chromium headless con micrófono falso, WAV etiquetados y Silero VAD. Pasan **9/9**: **FP VAD 0** en 2 escenarios sin voz, **FN 1 documentado** (voz corta ~170 ms < habla mínima 250 ms) y 9/9 activaciones válidas detectadas. Audio detenido **1/1**, interrumpido persistido **2/2** y contexto conservado **2/2**. Tiempos: detección p50 **630.6 ms** / p95 961.9 ms; envío p50 **966.5 ms** / p95 2037.8 ms; inicio de voz a parada del cliente **289.9 ms** (N=1) y a `cancel` p50 290 ms (N=2). Son cotas headless con 1–9 muestras: con N<5 el p95 es el máximo observado.

## Latencia, costo y trazas OTel

Fuente: [`20261222-020346-latencia-fake.json`](../backend/evals/resultados/20261222-020346-latencia-fake.json), fecha 2026-12-22T02:03:46+00:00, commit `fb4562f2`, modo `fake`, N=120 (6 escenarios × 20 repeticiones, más 1 calentamiento no medido). El primer audio tarda p50 **2397.1 ms** / p95 **3038.5 ms** sobre los 100 Turnos medidos (de 120), tasa de error 16.7 % [11.1, 24.4] (20/120, incluye el `fallido` inyectado) y costo «no disponible». Es overhead propio local (`TestClient`, PostgreSQL y Proveedor falso), no latencia de producción. La corrida real de latencia con OpenCode Go está pendiente; se publicará en [docs/evaluacion-voz.md](evaluacion-voz.md) y `backend/evals/resultados/`. Los únicos costos reales hasta ahora son **USD 0.0603893** + **USD 0.05018211** = **USD 0.110571**.

Las trazas OTel GenAI son opt-in y no-op sin endpoint (extra `[otel]`), sin contenido sensible ni Clave. La [traza de ejemplo sanitizada](observabilidad/traza-ejemplo.json) tiene **14 spans**: raíz `invoke_agent Vox`, `vox.stt.transcribe`, `gen_ai.client.inference` (`chat`), `execute_tool`, `search_memory` (`gen_ai.memory.client`), `gen_ai.client.embeddings`, `vox.tts.synthesize` y `vox.memory.extract`. Sigue semconv-genai v0.1.0; los huecos (STT, TTS, Memoria, interrupción, schema URL) están en el [ADR 0009](adr/0009-otel-genai-opt-in.md) para P5.

## Decisiones y trade-offs

- **Fake primero, real acotado**: barato, reproducible y apto para CI sin claves; el real mide modelo y red, pero cuesta y depende de clave. No mezclo cifras y cada modo declara qué NO prueba.
- **Grader determinista y equivalencia**: sin juez LLM, verificadores auditables; no reescribí expectativas para subir el número: separé contrato de guion fake y conservé 22/100 y 2/30 como literal.
- **Presupuesto y uso**: tope de USD 2.0 por corrida, estimación previa con tabla versionada y `usage.opencode` por llamada; se gastó mucho menos.
- **Muestras chicas**: 2 repeticiones en tool calling, 1 en Memoria, 9 escenarios de interrupción y 5 repeticiones previstas para latencia real; alcanza para señales claras, no para colas finas.

## Límites honestos y próximos pasos

`fake` no prueba calidad de modelo, red ni STT/TTS reales; `opencode-go` mide chat y embeddings reales de `deepseek-v4.1-flash` con audio simulado, no audio real ni otros modelos. El audio real (`opencode-console`) espera créditos; la corrida real de latencia, ejecución; la interrupción necesita más N y micrófonos reales; falta un segundo modelo. La demo pública está pendiente de activación. Próximo paso: revisar estas cifras y los [README](../README.md) cuando el propietario apruebe este borrador; nada se anuncia aún.

## Resumen en inglés (English summary)

I built Vox, a browser voice assistant with streaming STT → LLM → TTS, tools, per-profile memory, hands-free mode and barge-in. It worked, but qualitative claims were not enough: first-phrase latency, cost per Turn, Tool selection and interruption timing were unknown. I built four versioned JSON banks with SHA-256 manifests: 50 tool-calling cases, 30 memory scenarios, 9 interruption scenarios with labelled WAVs, 6 latency scenarios × N repetitions. The default `fake` mode uses a deterministic Fake Provider to verify the harness, contract, persistence and graders; the real `opencode-go` mode sends chat and embeddings to OpenCode Go through a bridge, reports real usage and caps the budget at USD 2.0, with fake STT/TTS. Raw results are versioned JSONs; graders are deterministic; the report and README table are generated and verified from them. Tool calling scored 64/100 (64.0 %, 95 % CI [54.2, 72.7]) under equivalence versus 22/100 literal; Memory scored 8/30 (26.7 %, [14.2, 44.5]) versus 2/30 literal, with 0 cross-profile contamination, 3 residual duplicates and a combined real cost of USD 0.110571. Interruption passed 9/9 headless Chromium scenarios (0 false positives, 1 documented false negative), stopping audio in 289.9 ms in the only measured case. Fake first audio was p50 2397.1 ms / p95 3038.5 ms (pipeline overhead only). Real audio and the real latency run remain pending. This is an unpublished draft.
