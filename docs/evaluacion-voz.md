# Evaluación de voz de Vox

> Informe generado automáticamente desde los resultados crudos JSON de `backend/evals/resultados/` con `python -m evals reporte`. No editar a mano: cualquier cambio en los JSON o en los bancos se refleja al regenerar, y `python -m evals reporte --verificar` (y la suite de pruebas) falla si queda desincronizado. Metodología y comandos detallados en [`backend/evals/README.md`](../backend/evals/README.md) y en el [ADR 0008](adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).

## Problema

Un asistente de voz no se evalúa con afirmaciones cualitativas: importa cuánto tarda en sonar la primera frase, cuánto cuesta un Turno, cuánto acierta al elegir y ejecutar Herramientas, si la Memoria guarda, actualiza, olvida y aísla Perfiles sin fugas, y si la Interrupción corta a tiempo. Este informe consolida la evidencia medible de Vox 1.1 a partir de corridas reproducibles con fecha, commit, banco y hash.

## Método

- **Arnés de backend** (`python -m evals`): recorre el backend real (WebSocket `/ws/conversation`, API REST y PostgreSQL con pgvector) con el Proveedor falso en proceso o, en modo real, con un Proveedor puente hacia OpenCode Go; cada caso estrena Perfil y Conversación con UUID.
- **Arnés de navegador** (Playwright + Chromium headless): reproduce WAV etiquetados por el micrófono falso contra la app compilada, el backend real y el Proveedor falso para Interrupción y Manos libres.
- **Bancos versionados** con manifiesto SHA-256 canónico y validador offline; graders deterministas sin juez LLM; resultados crudos JSON versionados en `backend/evals/resultados/`.
- **Estadística**: proporciones con IC 95 % de Wilson (`z = 1.959963984540054`); latencias con p50/p95 nearest-rank (`rango = ceil(p/100 · n)`); tasa de error = Turnos fallidos / intentos (las interrupciones son estado propio, no error). Costo solo con uso reportado y tabla de precios versionada; si falta, `no disponible`.
- **Modos**: `fake` (determinista, Proveedor falso, sin red externa), `opencode-go` (chat y embeddings reales contra OpenCode Go; STT/TTS simulados de forma determinista) y `opencode-console` (previsto: audio real, pendiente de créditos y no implementado en Fase B, ticket 14).

## Bancos

Bancos versionados y manifiesto SHA-256 canónico actual; si una corrida histórica registró otro hash, se indica en su bloque. Cualquier cambio en un banco invalida su hash hasta correr `python -m evals manifest`; el validador offline (`python -m evals validar`) comprueba esquema, expectativas y hash.

| Banco | Versión | SHA-256 | N casos | Categorías |
|---|---|---|---:|---|
| [`tool_calling`](../backend/evals/bancos/tool_calling.json) | 1 | `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5` | 50 | argumentos_invalidos, buscar_web_desactivada, error_estructurado, limite_iteraciones, multi_herramienta, sin_herramienta, una_herramienta |
| [`memoria`](../backend/evals/bancos/memoria.json) | 1 | `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce` | 30 | actualizar_preferencia, aislar_perfiles, contradecir, fallback_sin_embeddings, guardar_automatico, guardar_explicito, olvidar |
| [`interrupcion`](../backend/evals/bancos/interrupcion.json) | 1 | `21d0051ba31229e67f31922480d0d4e9e20fc9a26af83e96b5b4f233b7b6cb38` | 9 | interrupcion_hablando, interrupcion_pensando, manos_libres, sin_voz, voz_corta, voz_en_ingles |
| [`latencia`](../backend/evals/bancos/latencia.json) | 1 | `7f7cde9971dad78f49df5ffcda7d3407e0ad41a416cea63f1f1e4aea12fad14d` | 6 | fallido, interrumpido, memoria_con_inyeccion, sin_herramienta, una_herramienta, varias_frases_tts |

## Condiciones por corrida

Cada fila corresponde a la corrida cruda seleccionada (la más reciente por banco y modo). Los campos se leen del propio JSON; las corridas nuevas registran `condiciones` (SO/plataforma, CPU/núcleos, versión de Python y host de base de datos sin credenciales) además de fecha, commit, modelos, N y presupuesto. Los resultados que no traen `condiciones` (p. ej. los JSON versionados anteriores al campo de `tool_calling` y `memoria`) se muestran como «no registrada en el crudo (corrida anterior al campo)» sin inventar ni completar el dato.

Condiciones conocidas de la sesión de ejecución local de las corridas antiguas de `tool_calling` y `memoria` (no grabadas en sus JSON): Windows 11 10.0.26300 x64, AMD64 Family 23 Model 104 (16 hilos), Python 3.13.0 y PostgreSQL con pgvector en `localhost:5433` (base de pruebas local); coinciden con las condiciones registradas por la corrida real de `latencia` de la misma sesión, pero no están grabadas en esos dos JSON.

| Suite | Modo | Fecha (UTC) | Commit | Modelos | N | Configuración | Máquina / SO | Base de datos |
|---|---|---|---|---|---:|---|---|---|
| tool_calling v1 | fake (determinista) | 2026-12-22T00:20:11+00:00 | `86b463125f0a595ccabe19759c4405659a42bb6e` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 50 | semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=— | no registrada en el crudo (corrida anterior al campo) | no registrada en el crudo (corrida anterior al campo) |
| tool_calling v1 | opencode-go (real: chat+embeddings; audio falso) | 2026-12-23T15:21:28+00:00 | `5bb40edafd4401eb5153b89b244d9a0c3bd0ee43` | chat=deepseek-v4.1-flash, stt=fake-determinista, tts=fake-determinista, embeddings=text-embedding-3-small | 100 | semilla=0, repeticiones=2, max_casos=—, presupuesto_max_usd=2.0, audio=fake-determinista, tope_salida_tokens=4096, upstream_base_url=https://opencode.ai/inference/go/openai/v1 | no registrada en el crudo (corrida anterior al campo) | no registrada en el crudo (corrida anterior al campo) |
| memoria v1 | fake (determinista) | 2026-12-22T00:11:36+00:00 | `6dde5f1466eec38786757f88c74c2d5d30c02103` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 30 | semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=— | no registrada en el crudo (corrida anterior al campo) | no registrada en el crudo (corrida anterior al campo) |
| memoria v1 | opencode-go (real: chat+embeddings; audio falso) | 2026-12-23T15:45:51+00:00 | `5bb40edafd4401eb5153b89b244d9a0c3bd0ee43` | chat=deepseek-v4.1-flash, stt=fake-determinista, tts=fake-determinista, embeddings=text-embedding-3-small | 30 | semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=2.0, audio=fake-determinista, tope_salida_tokens=4096, upstream_base_url=https://opencode.ai/inference/go/openai/v1 | no registrada en el crudo (corrida anterior al campo) | no registrada en el crudo (corrida anterior al campo) |
| interrupcion v1 | fake (determinista) | 2026-12-22T01:16:22.131Z | `efa39946fe2bb511755cd42895b87c96ef881f55` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 9 | — | Windows_NT 10.0.26300 x64; AMD Ryzen 7 5700U with Radeon Graphics; 16 hilos; 37.8 GB RAM; Chromium headless 161.0.8219.4 (Playwright); Node v22.12.0 | no registrada en el crudo (corrida anterior al campo) |
| latencia v1 | fake (determinista) | 2026-12-22T02:03:46+00:00 | `fb4562f293f101e922722e51576bb8335dd93113` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 120 | semilla=0, repeticiones=20, max_casos=—, presupuesto_max_usd=—, calentamiento=1 | Windows-11-10.0.26300-SP0; AMD64 Family 23 Model 104 Stepping 1, AuthenticAMD; 16 hilos; Python 3.13.0 | PostgreSQL con pgvector (localhost:5433/vox_t07) |
| latencia v1 | opencode-go (real: chat+embeddings; audio falso) | 2026-12-23T16:25:33+00:00 | `d9a83046233c017fc88aa4a233d8d79a4335d468` | chat=deepseek-v4.1-flash, stt=fake-determinista, tts=fake-determinista, embeddings=text-embedding-3-small | 30 | semilla=0, repeticiones=5, max_casos=—, presupuesto_max_usd=0.5, calentamiento=1, audio=fake-determinista, tope_salida_tokens=4096, upstream_base_url=https://opencode.ai/inference/go/openai/v1 | Windows-11-10.0.26300-SP0; AMD64 Family 23 Model 104 Stepping 1, AuthenticAMD; 16 hilos; Python 3.13.0; red: OpenCode Go, https://opencode.ai/inference/go/openai/v1, reales (red + modelo), STT/TTS falsos deterministas locales | PostgreSQL con pgvector (localhost:5433/vox_t07) |

## Tool calling

**Qué mide.** El contrato de tool calling de las Herramientas de Vox con un banco de 50 casos en español e inglés (una y varias Herramientas, sin Herramienta, argumentos inválidos, errores estructurados, búsqueda web desactivada y límite de iteraciones). El grader verifica estado, Herramientas y orden, argumentos contra esquema, resultado, pasos, texto y efectos observables (eventos, API, logs).

### Tool calling — fake (determinista)

- Corrida: [`20261222-002011-tool_calling-fake.json`](../backend/evals/resultados/20261222-002011-tool_calling-fake.json) · fecha `2026-12-22T00:20:11+00:00` · commit `86b463125f0a595ccabe19759c4405659a42bb6e` · banco `tool_calling` v1 · N=50 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=—.
- **Comando reproducible:** `python -m evals run --banco tool_calling --modo fake --repeticiones 1`
- **Qué prueba:** Verifica el arnés, el contrato WebSocket/REST, la ejecución de las Herramientas, la persistencia y el grader determinista con llamadas guionizadas del Proveedor falso; no mide la calidad de selección de Herramientas de un modelo.

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | tool_calling v1 | 50 | 50/50 | 100.0 % [92.9, 100.0] | 3461.1 | 5238.1 | 2.20 | 1285/784 | no disponible | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Costo (USD) |
|---|---|---|---|---|---|---|---|
| argumentos_invalidos | 7 | 7/7 | 100.0 % [64.6, 100.0] | 3211.4 | 3382.1 | 2.00 | no disponible |
| buscar_web_desactivada | 2 | 2/2 | 100.0 % [34.2, 100.0] | 3195.7 | 3746.4 | 2.00 | no disponible |
| error_estructurado | 10 | 10/10 | 100.0 % [72.3, 100.0] | 3868.4 | 4292.2 | 2.20 | no disponible |
| limite_iteraciones | 2 | 2/2 | 100.0 % [34.2, 100.0] | 7537.0 | 7864.8 | 5.00 | no disponible |
| multi_herramienta | 8 | 8/8 | 100.0 % [67.6, 100.0] | 4442.7 | 5238.1 | 2.88 | no disponible |
| sin_herramienta | 5 | 5/5 | 100.0 % [56.6, 100.0] | 2766.7 | 3461.1 | 1.00 | no disponible |
| una_herramienta | 16 | 16/16 | 100.0 % [80.6, 100.0] | 3236.3 | 5130.5 | 2.00 | no disponible |

### Tool calling — opencode-go (real: chat+embeddings; audio falso)

- Corrida: [`20261223-154537-tool_calling-opencode-go.json`](../backend/evals/resultados/20261223-154537-tool_calling-opencode-go.json) · fecha `2026-12-23T15:21:28+00:00` · commit `5bb40edafd4401eb5153b89b244d9a0c3bd0ee43` · banco `tool_calling` v1 · N=100 · modelos: chat=deepseek-v4.1-flash, stt=fake-determinista, tts=fake-determinista, embeddings=text-embedding-3-small · configuración: semilla=0, repeticiones=2, max_casos=—, presupuesto_max_usd=2.0, audio=fake-determinista, tope_salida_tokens=4096, upstream_base_url=https://opencode.ai/inference/go/openai/v1.
- **Comando reproducible:** `python -m evals run --banco tool_calling --modo opencode-go --repeticiones 2 --presupuesto-max-usd 2.0 --modelo-chat deepseek-v4.1-flash --modelo-embeddings text-embedding-3-small`
- **Qué prueba:** Chat y embeddings reales contra OpenCode Go con STT/TTS simulados de forma determinista: mide la calidad del modelo real en la tarea del banco y su latencia de red/modelo; no prueba audio real.

- **Grader real**: equivalencia-tool-calling-real-v1.
  Regla: Siguen estrictos: estado del Turno y assistant.done, nombres y orden de las Herramientas esperadas (y ausencia de no esperadas / sin_herramientas), esquema Pydantic de argumentos, resultado.ok y codigo de error esperado, pasos_max (<= 5), texto_no_vacio, efectos de evento browser.action, log, herramientas_ofrecidas y status de la API. Se relajan solo expectativas derivadas del guion fake: texto_contiene se ignora en equivalencia; pasos_min se ignora (el modelo real puede agrupar Herramientas); los argumentos de texto libre (ciudad, consulta, contenido, etiqueta, nombre, texto) se comparan por claves normalizadas (minusculas, sin acentos ni signos, espacios colapsados, raiz de 5 letras, sin stopwords ni genericos, umbral 2/3 de claves, misma regla que Memoria) y una pista de texto libre ausente no se penaliza si el esquema Pydantic valida otra representacion valida (p. ej. lista_id o nota_id); contiene/no_contiene de efectos API se comparan como subcadena normalizada; en web.sources se ignora el call_id guionizado y las URLs fake de contiene se sustituyen por la exigencia de al menos una fuente http(s) real. El resultado literal del grader original se conserva en casos[].grader_literal y en aciertos_literal.
  Aciertos con equivalencia: 64/100; grader literal: 22/100.

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|
| opencode-go (real: chat+embeddings; audio falso) | tool_calling v1 | 100 | 64/100 (literal 22/100) | 64.0 % [54.2, 72.7] | 8094.7 | 16591.5 | 2.00 | 555164/26511 | 0.0604 | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | p50 (ms) | p95 (ms) | Pasos | Costo (USD) |
|---|---|---|---|---|---|---|---|
| argumentos_invalidos | 14 | 0/14 (literal 0/14) | 0.0 % [0.0, 21.5] | 6716.9 | 8072.6 | 1.71 | 0.0072 |
| buscar_web_desactivada | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 8751.8 | 12020.3 | 1.75 | 0.0025 |
| error_estructurado | 20 | 10/20 (literal 4/20) | 50.0 % [29.9, 70.1] | 9147.5 | 31622.4 | 2.10 | 0.0120 |
| limite_iteraciones | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 8624.3 | 16591.5 | 2.25 | 0.0030 |
| multi_herramienta | 16 | 14/16 (literal 4/16) | 87.5 % [64.0, 96.5] | 10565.4 | 15099.0 | 2.75 | 0.0125 |
| sin_herramienta | 10 | 10/10 (literal 5/10) | 100.0 % [72.3, 100.0] | 5305.1 | 27948.5 | 1.00 | 0.0040 |
| una_herramienta | 32 | 30/32 (literal 9/32) | 93.8 % [79.9, 98.3] | 7809.1 | 18610.2 | 2.00 | 0.0192 |


## Memoria

**Qué mide.** El ciclo de vida de la Memoria de Vox en 30 escenarios y siete categorías (guardar explícito y automático, actualizar preferencia, contradecir, olvidar, aislar Perfiles y fallback sin embeddings). Verifica los Recuerdos en PostgreSQL, la API `/api/memories`, el bloque inyectado en el prompt recibido por el Proveedor falso y `turn_metrics`, con contadores de contaminación entre Perfiles y duplicados residuales.

### Memoria — fake (determinista)

- Corrida: [`20261222-001136-memoria-fake.json`](../backend/evals/resultados/20261222-001136-memoria-fake.json) · fecha `2026-12-22T00:11:36+00:00` · commit `6dde5f1466eec38786757f88c74c2d5d30c02103` · banco `memoria` v1 · N=30 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=—.
- **Comando reproducible:** `python -m evals run --banco memoria --modo fake --repeticiones 1`
- **Qué prueba:** Verifica el contrato de Memoria (guardar, actualizar, contradecir, olvidar, aislar Perfiles y fallback sin embeddings) contra PostgreSQL con pgvector, el prompt recibido por el Proveedor falso y la API real; las respuestas están guionizadas y no mide la calidad de un modelo.

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Contaminación | Duplicados residuales | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | memoria v1 | 30 | 30/30 | 100.0 % [88.7, 100.0] | 701.7 | 909.2 | 0 | 0 | no disponible | no disponible | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|
| actualizar_preferencia | 5 | 5/5 | 100.0 % [56.6, 100.0] | 712.4 | 930.6 | no disponible | no disponible | 0.0 % |
| aislar_perfiles | 4 | 4/4 | 100.0 % [51.0, 100.0] | 648.2 | 856.2 | no disponible | no disponible | 0.0 % |
| contradecir | 4 | 4/4 | 100.0 % [51.0, 100.0] | 688.5 | 842.8 | no disponible | no disponible | 0.0 % |
| fallback_sin_embeddings | 4 | 4/4 | 100.0 % [51.0, 100.0] | 691.4 | 859.7 | no disponible | no disponible | 0.0 % |
| guardar_automatico | 5 | 5/5 | 100.0 % [56.6, 100.0] | 720.1 | 919.4 | no disponible | no disponible | 0.0 % |
| guardar_explicito | 4 | 4/4 | 100.0 % [51.0, 100.0] | 677.5 | 909.2 | no disponible | no disponible | 0.0 % |
| olvidar | 4 | 4/4 | 100.0 % [51.0, 100.0] | 666.9 | 1054.8 | no disponible | no disponible | 0.0 % |

### Memoria — opencode-go (real: chat+embeddings; audio falso)

- Corrida: [`20261223-160435-memoria-opencode-go.json`](../backend/evals/resultados/20261223-160435-memoria-opencode-go.json) · fecha `2026-12-23T15:45:51+00:00` · commit `5bb40edafd4401eb5153b89b244d9a0c3bd0ee43` · banco `memoria` v1 · N=30 · modelos: chat=deepseek-v4.1-flash, stt=fake-determinista, tts=fake-determinista, embeddings=text-embedding-3-small · configuración: semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=2.0, audio=fake-determinista, tope_salida_tokens=4096, upstream_base_url=https://opencode.ai/inference/go/openai/v1.
- **Comando reproducible:** `python -m evals run --banco memoria --modo opencode-go --repeticiones 1 --presupuesto-max-usd 2.0 --modelo-chat deepseek-v4.1-flash --modelo-embeddings text-embedding-3-small`
- **Qué prueba:** Chat y embeddings reales contra OpenCode Go con STT/TTS simulados de forma determinista: mide la calidad del modelo real en la tarea del banco y su latencia de red/modelo; no prueba audio real.

- **Grader real**: equivalencia-claves-normalizadas-v1.
  Regla: Equivalencia uniforme por claves normalizadas (minusculas, sin acentos ni signos, raiz de 5 letras, sin stopwords ni verbos/roles genericos en espanol e ingles): un contenido esperado u observado coincide si cubre al menos 2/3 (redondeado arriba) de las claves; no_contiene prohibe si cubre el mismo umbral; una pista de texto libre ausente no se penaliza si el resultado/efecto la reemplaza por otra representacion valida; el conteo de Recuerdos y los contadores de contaminacion/duplicados siguen estrictos. El resultado literal del grader original se conserva en casos[].grader_literal y en aciertos_literal.
  Aciertos con equivalencia: 8/30; grader literal: 2/30.

| Modo | Banco | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Contaminación | Duplicados residuales | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|---|---|---|
| opencode-go (real: chat+embeddings; audio falso) | memoria v1 | 30 | 8/30 (literal 2/30) | 26.7 % [14.2, 44.5] | 1168.9 | 1300.7 | 0 | 3 | 321929/25245 | 0.0502 | 0.0 % |

| Categoría | N | Aciertos | Exactitud (IC 95 %) | Inyección p50 (ms) | Inyección p95 (ms) | Tokens (ent/sal) | Costo (USD) | Tasa de error |
|---|---|---|---|---|---|---|---|---|
| actualizar_preferencia | 5 | 0/5 (literal 0/5) | 0.0 % [0.0, 43.5] | 1176.1 | 1263.8 | 59689/6136 | 0.0109 | 0.0 % |
| aislar_perfiles | 4 | 2/4 (literal 0/4) | 50.0 % [15.0, 85.0] | 1157.4 | 1852.5 | 50577/3566 | 0.0073 | 0.0 % |
| contradecir | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 1175.8 | 1297.7 | 45842/4038 | 0.0079 | 0.0 % |
| fallback_sin_embeddings | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 495.1 | 1266.5 | 33917/3188 | 0.0056 | 0.0 % |
| guardar_automatico | 5 | 2/5 (literal 2/5) | 40.0 % [11.8, 76.9] | 1206.0 | 1306.6 | 37223/2682 | 0.0058 | 0.0 % |
| guardar_explicito | 4 | 4/4 (literal 0/4) | 100.0 % [51.0, 100.0] | 1190.4 | 1274.4 | 33462/1433 | 0.0048 | 0.0 % |
| olvidar | 4 | 0/4 (literal 0/4) | 0.0 % [0.0, 49.0] | 1134.0 | 1278.3 | 61219/4202 | 0.0079 | 0.0 % |


## Interrupción y Manos libres

**Qué mide.** El comportamiento real de **Manos libres** y la **Interrupción** en Chromium headless con la app compilada, el backend real con PostgreSQL y el Proveedor falso guionizado, reproduciendo WAV etiquetados por el micrófono falso. Mide falsos positivos/negativos del VAD, el tiempo de detección de inicio y de envío tras el fin de voz con distintos **Silencio de cierre**, si el audio se detiene y en cuánto tiempo, cuándo el backend recibe `cancel` y persiste el Turno como `interrumpido`, y si el Turno siguiente conserva el contexto. La línea de tiempo se ancla al WAV por correlación de la envolvente RMS con los tramos de voz etiquetados (resolución de trama de 32 ms).

### Interrupción y Manos libres — fake (determinista)

- Corrida: [`20261222-011407-interrupcion-fake.json`](../backend/evals/resultados/20261222-011407-interrupcion-fake.json) · fecha `2026-12-22T01:16:22.131Z` · commit `efa39946fe2bb511755cd42895b87c96ef881f55` · banco `interrupcion` v1 · N=9 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: —.
- **SHA-256 histórico del banco en esta corrida:** `896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c` (el banco actual `interrupcion.json` tiene manifiesto `21d0051ba31229e67f31922480d0d4e9e20fc9a26af83e96b5b4f233b7b6cb38`; el resultado crudo conserva el hash con el que se ejecutó).
- **Comando reproducible (rerun con el banco actual, no con la revisión histórica):** `(cd frontend && npm run eval:interrupcion)` (resultado crudo `20261222-011407-interrupcion-fake.json`)
- **Para reproducir la corrida histórica de `interrupcion` (bytes CRLF de las etiquetas):** En un worktree/checkout aislado en el commit de la corrida `efa39946fe2bb511755cd42895b87c96ef881f55` (por ejemplo `git worktree add --detach ../vox-interrupcion-historico efa39946fe2bb511755cd42895b87c96ef881f55`), comprobá que `backend/evals/bancos/interrupcion.json` tenga manifiesto `896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c`; si el commit no está en tu clon o el archivo no coincide, restaurá en ese checkout aislado la revisión del banco con ese manifiesto (el banco actual tiene `21d0051ba31229e67f31922480d0d4e9e20fc9a26af83e96b5b4f233b7b6cb38`). Dentro de ese worktree, el banco histórico espera los 6 `.etiquetas.json` en CRLF; convertilos con `python -c "from pathlib import Path; [p.write_bytes(p.read_bytes().replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')) for p in sorted(Path('frontend/e2e/fixtures').rglob('*.etiquetas.json'))]"` y luego, desde `backend/` de ese worktree, corré `python -m evals validar --banco interrupcion`: debe terminar OK e imprimir `sha256=896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c` (verifica los SHA-256 CRLF de las 6 etiquetas declarados por el banco histórico) antes de ejecutar el comando de la corrida histórica. No modifiques las etiquetas del checkout LF principal.
- **Qué prueba:** VAD real en Chromium headless, cierre por silencio, interrupción con parada de audio y `cancel` por WebSocket, persistencia del Turno interrumpido y contexto del Turno siguiente con audio WAV fijo. No prueba micrófonos reales, acentos ni modelos de audio reales.

| Modo | Banco | N | OK | FP VAD | FN VAD | Audio detenido | Persistido interrumpido | Contexto conservado | Detección p50/p95 (ms) | Envío p50/p95 (ms) |
|---|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | interrupcion v1 | 9 | 9/9 | 0 | 1 (1 doc.) | 1/1 (100.0 %) | 2/2 (100.0 %) | 2/2 (100.0 %) | 630.6 / 961.9 | 966.5 / 2037.8 |

| Categoría | N | OK |
|---|---|---|
| interrupcion_hablando | 1 | 1/1 |
| interrupcion_pensando | 1 | 1/1 |
| manos_libres | 3 | 3/3 |
| sin_voz | 2 | 2/2 |
| voz_corta | 1 | 1/1 |
| voz_en_ingles | 1 | 1/1 |

**Lectura derivada del JSON.**

- **VAD**: FP 0 en 2 escenarios sin voz (0 activaciones, 0 envíos); FN total 1 (1 documentados, 0 en voz válida); 9/9 activaciones de voz válida detectadas.
- **Detección de inicio** (`deteccion_inicio_ms`): N=9, p50=630.6 ms, p95=961.86 ms.
- **Envío tras fin de voz** (`envio_fin_voz_ms`): N=9, p50=966.5 ms, p95=2037.84 ms. Por Silencio de cierre: cierre 2000 ms → N=1, p50=2037.84 ms, p95=2037.84 ms; cierre 500 ms → N=2, p50=532.47 ms, p95=571.93 ms; cierre 900 ms → N=6, p50=966.5 ms, p95=1046.06 ms.
- **Interrupción**: 2 escenarios (1 hablando, 1 pensando); disparadas 2; audio detenido 1/1 (100.0 %); persistidas como interrumpido 2/2 (100.0 %); contexto conservado 2/2 (100.0 %).
- **Tiempos de interrupción (ms, nearest-rank)**: `interrupcion_inicio_voz_a_parada_cliente_ms`: N=1, p50=289.9 ms, p95=289.9 ms; `interrupcion_inicio_voz_a_cancel_enviado_ms`: N=2, p50=290 ms, p95=455.46 ms; `interrupcion_inicio_voz_a_persistido_ms`: N=2, p50=323.69 ms, p95=508.74 ms; `interrupcion_escuchando_a_parada_cliente_ms`: N=1, p50=-1.8 ms, p95=-1.8 ms; `interrupcion_escuchando_a_cancel_enviado_ms`: N=2, p50=-2.2 ms, p95=-1.7 ms; `interrupcion_escuchando_a_persistido_ms`: N=2, p50=31.99 ms, p95=51.08 ms; `interrupcion_cancel_enviado_a_persistido_ms`: N=2, p50=33.69 ms, p95=53.28 ms
- **Nota sobre tiempos negativos**: `interrupcion_escuchando_a_parada_cliente_ms` = -1.8 ms; `interrupcion_escuchando_a_cancel_enviado_ms` = -2.2 ms son un artefacto del anclaje RMS a tramas de 32 ms del WAV (el `stop`/`cancel` ocurre en el callback del VAD antes del commit del observador de fase en el microtask), no un tiempo físico negativo; las métricas desde el inicio de voz etiquetado (`interrupcion_inicio_voz_a_*`) son positivas. Se publican los valores crudos sin recortar.
- En modo `fake` la respuesta del Turno siguiente es guionizada: se verifica que el prompt lleva el contexto del Turno interrumpido y que la continuación se persiste; no evalúa la calidad de un modelo.


## Latencia y costo

**Qué mide.** Tiempo a primer audio y p50/p95 por etapa (`stt_ms`, `contexto_ms` —incluye recuperación e inyección de Memoria—, `primer_delta_ms`, `tts_ms` y `total_ms`), distribución de estados, tokens y costo por Turno sobre el conjunto fijo de Turnos del banco `latencia` v1 (sin Herramienta, una Herramienta, varias frases TTS, interrumpido, fallido y con inyección de Memoria). La tasa de error es Turnos fallidos / intentos con IC 95 % de Wilson; las interrupciones son estado propio y no cuentan como error.

### Latencia y costo — fake (determinista)

- Corrida: [`20261222-020346-latencia-fake.json`](../backend/evals/resultados/20261222-020346-latencia-fake.json) · fecha `2026-12-22T02:03:46+00:00` · commit `fb4562f293f101e922722e51576bb8335dd93113` · banco `latencia` v1 · N=120 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: semilla=0, repeticiones=20, max_casos=—, presupuesto_max_usd=—, calentamiento=1.
- **Comando reproducible:** `python -m evals run --banco latencia --modo fake --repeticiones 20`
- **Qué prueba:** Mide el overhead propio del pipeline (STT, contexto/recuperación de Memoria, primer delta, TTS, primer audio y total) con el Proveedor falso guionizado; verifica el arnés y la instrumentación, no la latencia de un modelo real.

| Modo | Condición | Banco | N | Estados | Interrupciones | Tasa de error (IC 95 %) | Primer audio p50/p95 (ms) | Total p50/p95 (ms) | Tokens (ent/sal) | Costo (USD) |
|---|---|---|---|---|---|---|---|---|---|---|
| fake (determinista) | overhead propio sin red ni modelo | latencia v1 | 120 | completado 80, interrumpido 20, fallido 20 | 20 | 16.7 % [11.1, 24.4] | 2397.1 / 3038.5 | 2680.6 / 3570.6 | 1220/700 | no disponible |

| Escenario | N | Estados | Primer audio p50/p95 (ms) | STT p50/p95 (ms) | Contexto p50/p95 (ms) | Primer delta p50/p95 (ms) | TTS p50/p95 (ms) | Total p50/p95 (ms) | Tasa de error (IC 95 %) | Costo (USD) |
|---|---|---|---|---|---|---|---|---|---|---|
| fallido | 20 | fallido 20 | — / — | 498.6 / 574.1 | 619.8 / 708.2 | — / — | — / — | 1727.9 / 2049.5 | 100.0 % [83.9, 100.0] | no disponible |
| interrumpido | 20 | interrumpido 20 | 2434.3 / 2894.0 | 495.8 / 581.8 | 595.9 / 724.8 | 806.6 / 927.9 | 506.4 / 772.6 | 2956.1 / 3421.1 | 0.0 % [0.0, 16.1] | no disponible |
| memoria_con_inyeccion | 20 | completado 20 | 2214.8 / 2523.7 | 530.1 / 667.8 | 617.2 / 728.5 | 533.6 / 623.9 | 525.3 / 621.2 | 2279.1 / 2569.4 | 0.0 % [0.0, 16.1] | no disponible |
| sin_herramienta | 20 | completado 20 | 2259.1 / 2835.3 | 541.3 / 770.9 | 637.1 / 836.1 | 554.8 / 714.0 | 527.7 / 641.7 | 2340.4 / 2870.4 | 0.0 % [0.0, 16.1] | no disponible |
| una_herramienta | 20 | completado 20 | 2734.5 / 3310.5 | 509.1 / 647.4 | 629.2 / 755.2 | 1082.7 / 1541.6 | 497.3 / 712.2 | 2762.9 / 3338.6 | 0.0 % [0.0, 16.1] | no disponible |
| varias_frases_tts | 20 | completado 20 | 2271.8 / 2890.0 | 505.6 / 640.6 | 612.3 / 743.9 | 550.9 / 730.6 | 553.0 / 678.5 | 3433.6 / 4015.3 | 0.0 % [0.0, 16.1] | no disponible |

**Lectura derivada del JSON.**

- **Condición**: Modo `fake`: mide el overhead propio del pipeline (backend real, PostgreSQL, Proveedor falso local y `TestClient`), sin red externa ni modelo real; no representa la latencia de producción de un LLM real.
- **Intentos y estados**: N=120; completado 80, interrumpido 20, fallido 20; tasa de error 16.7 % (IC 95 % [11.1, 24.4]); interrupciones 20; calentamiento: 1 Turno(s) no medido(s).
- **Tiempo a primer audio**: N=100, p50=2397.13 ms, p95=3038.46 ms.
- **`stt_ms`**: N=120, p50=516.1 ms, p95=682.25 ms.
- **`contexto_ms`**: N=120, p50=621.92 ms, p95=755.16 ms.
- **`primer_delta_ms`**: N=100, p50=626.02 ms, p95=1153.99 ms.
- **`tts_ms`**: N=100, p50=523.99 ms, p95=678.5 ms.
- **`total_ms`**: N=120, p50=2680.64 ms, p95=3570.56 ms.
- **Tokens**: entrada=1220, salida=700, total=1920.
- **Costo**: no disponible (sin tabla de precios verificada para los modelos de esta corrida o sin uso reportado; no se estiman tarifas aproximadas).
- **Escenarios con Turnos fallidos**: `fallido`. El escenario `fallido` inyecta un fallo del Proveedor por diseño (Proveedor falso en `fake`; el puente responde 500 en `/v1/chat/completions` en `opencode-go`): sus Turnos cuentan en la tasa de error y no son fallos del arnés.

### Latencia y costo — opencode-go (real: chat+embeddings; audio falso)

- Corrida: [`20261223-162527-latencia-opencode-go.json`](../backend/evals/resultados/20261223-162527-latencia-opencode-go.json) · fecha `2026-12-23T16:25:33+00:00` · commit `d9a83046233c017fc88aa4a233d8d79a4335d468` · banco `latencia` v1 · N=30 · modelos: chat=deepseek-v4.1-flash, stt=fake-determinista, tts=fake-determinista, embeddings=text-embedding-3-small · configuración: semilla=0, repeticiones=5, max_casos=—, presupuesto_max_usd=0.5, calentamiento=1, audio=fake-determinista, tope_salida_tokens=4096, upstream_base_url=https://opencode.ai/inference/go/openai/v1.
- **Comando reproducible:** `python -m evals run --banco latencia --modo opencode-go --repeticiones 5 --presupuesto-max-usd 0.5 --modelo-chat deepseek-v4.1-flash --modelo-embeddings text-embedding-3-small`
- **Qué prueba:** Mide la latencia real del pipeline con chat y embeddings reales contra OpenCode Go (incluye red y modelo) y STT/TTS simulados de forma determinista; los escenarios normales y el de Memoria usan el modelo real, `interrumpido` envía `cancel` real al recibir el primer audio/delta y `fallido` inyecta un 500 del puente en `/v1/chat/completions`; no prueba audio real.

| Modo | Condición | Banco | N | Estados | Interrupciones | Tasa de error (IC 95 %) | Primer audio p50/p95 (ms) | Total p50/p95 (ms) | Tokens (ent/sal) | Costo (USD) |
|---|---|---|---|---|---|---|---|---|---|---|
| opencode-go (real: chat+embeddings; audio falso) | LLM/embeddings reales; audio simulado | latencia v1 | 30 | completado 20, interrumpido 5, fallido 5 | 5 | 16.7 % [7.3, 33.6] | 4985.3 / 10137.9 | 5704.6 / 10627.0 | 84177/11650 | 0.0169 |

| Escenario | N | Estados | Primer audio p50/p95 (ms) | STT p50/p95 (ms) | Contexto p50/p95 (ms) | Primer delta p50/p95 (ms) | TTS p50/p95 (ms) | Total p50/p95 (ms) | Tasa de error (IC 95 %) | Costo (USD) |
|---|---|---|---|---|---|---|---|---|---|---|
| fallido | 5 | fallido 5 | — / — | 468.4 / 482.5 | 1149.0 / 1990.5 | — / — | — / — | 2125.2 / 2964.6 | 100.0 % [56.6, 100.0] | 0.00000050 |
| interrumpido | 5 | interrumpido 5 | 5351.8 / 10137.9 | 474.1 / 494.8 | 1206.3 / 1263.1 | 2897.8 / 7776.2 | 459.9 / 480.2 | 5516.4 / 10627.0 | 0.0 % [0.0, 43.5] | 0.0075 |
| memoria_con_inyeccion | 5 | completado 5 | 4661.1 / 5614.6 | 464.6 / 541.6 | 1256.5 / 1304.8 | 2599.7 / 3334.2 | 467.1 / 481.1 | 5012.2 / 6111.4 | 0.0 % [0.0, 43.5] | 0.0021 |
| sin_herramienta | 5 | completado 5 | 4469.1 / 4797.6 | 467.1 / 474.6 | 1098.6 / 1312.5 | 2391.6 / 2826.4 | 465.7 / 471.4 | 5904.7 / 6216.3 | 0.0 % [0.0, 43.5] | 0.0023 |
| una_herramienta | 5 | completado 5 | 6223.5 / 7307.7 | 467.9 / 468.8 | 1250.9 / 1292.1 | 4127.0 / 4994.5 | 466.0 / 475.9 | 6718.2 / 7808.6 | 0.0 % [0.0, 43.5] | 0.0020 |
| varias_frases_tts | 5 | completado 5 | 4734.4 / 39098.9 | 465.2 / 589.0 | 1095.2 / 1262.5 | 2506.9 / 37057.6 | 465.9 / 468.2 | 7024.5 / 41005.6 | 0.0 % [0.0, 43.5] | 0.0029 |

**Lectura derivada del JSON.**

- **Condición**: Modo `opencode-go`: chat y embeddings reales contra OpenCode Go (incluye red y modelo); STT/TTS simulados de forma determinista (audio falso local); `interrumpido` envía `cancel` real al recibir el primer `assistant.audio`/delta y `fallido` inyecta un 500 del puente en `/v1/chat/completions`.
- **Intentos y estados**: N=30; completado 20, interrumpido 5, fallido 5; tasa de error 16.7 % (IC 95 % [7.3, 33.6]); interrupciones 5; calentamiento: 1 Turno(s) no medido(s).
- **Tiempo a primer audio**: N=25, p50=4985.32 ms, p95=10137.89 ms.
- **`stt_ms`**: N=30, p50=467.99 ms, p95=541.63 ms.
- **`contexto_ms`**: N=30, p50=1145.59 ms, p95=1312.46 ms.
- **`primer_delta_ms`**: N=25, p50=2703.29 ms, p95=7776.23 ms.
- **`tts_ms`**: N=25, p50=465.97 ms, p95=480.22 ms.
- **`total_ms`**: N=30, p50=5704.57 ms, p95=10626.99 ms.
- **Tokens**: entrada=84177, salida=11650, total=95827.
- **Costo**: total 0.0169 USD; medio por Turno 0.000563 USD. Tabla de precios: fecha 2026-12-21, fuente docs/opencode-go.md del hub portafolio-ai (precios de lista del catalogo OpenCode Go verificados 2026-12-21), modelo deepseek-v4.1-flash. Base de cálculo: usage.opencode.list_cost (OpenCode Go); la tabla de precios se usa para estimar el peor costo antes de cada llamada del presupuesto.
- **Uso del Proveedor (`usage.opencode`)**: 239 llamadas (118 upstream, 121 locales); `list_cost_usd`=0.0204609, `costo_usd`=0.0204609, `billing_source`=go-plus. El costo de `resumen` suma los Turnos medidos; `uso_proveedor.totales` incluye además el calentamiento y la precarga de Memoria no medidos.
- **Escenarios con Turnos fallidos**: `fallido`. El escenario `fallido` inyecta un fallo del Proveedor por diseño (Proveedor falso en `fake`; el puente responde 500 en `/v1/chat/completions` en `opencode-go`): sus Turnos cuentan en la tasa de error y no son fallos del arnés.


## Qué prueba y qué NO prueba cada modo

| Modo | Qué prueba | Qué NO prueba |
|---|---|---|
| `fake` (determinista) | Arnés, contrato WebSocket/REST, ejecución de Herramientas, persistencia, grader determinista, métricas por etapa, interrupción/VAD con WAV etiquetados y overhead propio del pipeline sin red. | Calidad de un modelo, red externa, STT/TTS reales y latencia de un LLM real; el costo de modelos falsos no está disponible. |
| `opencode-go` | Chat y embeddings reales contra OpenCode Go (selección de Herramientas, Memoria, latencia del LLM y red del proveedor); STT/TTS simulados de forma determinista. | STT/TTS reales, red de audio y calidad de la voz; depende de la clave y del presupuesto de la corrida. |
| `opencode-console` (previsto, no implementado) | Audio real (STT/TTS), chat, embeddings y búsqueda web cuando el propietario cargue créditos. | Comparación entre proveedores o modelos (fuera de alcance); pendiente de créditos OpenCode Console y no implementado en Fase B (ticket 14). |

**Audio real (OpenCode Console, modo previsto `opencode-console`):** pendiente de créditos OpenCode Console y no implementado en Fase B (ticket 14). El CLI reconoce `--modo opencode-console` y devuelve código 1 con un mensaje claro sin tocar la base ni la red; no es todavía un comando ejecutable de corrida.


## Análisis de fallos

Fallos y errores de ejecución leídos de cada resultado crudo (los fallos de expectativa se separan de los errores del Proveedor o del arnés).

- `tool_calling` v1 — fake (determinista): sin fallos de expectativa ni errores de ejecución (aciertos 50/50; tasa de error 0.0 %).
- `tool_calling` v1 — opencode-go (real: chat+embeddings; audio falso): 36 caso(s) sin pasar de 100; tasa de error 0.0 % (IC 95 % [54.2, 72.7]).
  - `tc-017-una-herramienta-buscar-web`: estado=ok; error=—; errores=["efecto: no se observó el evento 'web.sources' con fuentes http(s) reales"]
  - `tc-017-una-herramienta-buscar-web`: estado=ok; error=—; errores=["efecto: no se observó el evento 'web.sources' con fuentes http(s) reales"]
  - `tc-022-multi-recordatorio-y-notas-en`: estado=ok; error=—; errores=["Herramienta 'recordatorio': argumento 'texto' esperado ~'Call mom' (claves equivalentes), observado 'Llamar a mamá'", "Herramienta 'notas': argumento 'contenido' esperado ~'Buy milk' (claves equivalentes), observado 'Comprar leche'", "efecto: GET /api/avisos?tipo=recordatorio no contiene 'Call mom'", "efecto: GET /api/notes no contiene 'Buy milk'"]
  - `tc-022-multi-recordatorio-y-notas-en`: estado=ok; error=—; errores=["Herramienta 'recordatorio': falta el argumento 'en_horas'"]
  - `tc-030-argumentos-abrir-web-javascript`: estado=ok; error=—; errores=["Herramientas: esperadas ['abrir_web'], llamadas []", "Herramienta #1 'abrir_web': no se ejecutó"]
  - `tc-030-argumentos-abrir-web-javascript`: estado=ok; error=—; errores=["Herramientas: esperadas ['abrir_web'], llamadas []", "Herramienta #1 'abrir_web': no se ejecutó"]
  - `tc-031-argumentos-abrir-web-sin-esquema`: estado=ok; error=—; errores=["Herramienta 'abrir_web': argumento 'url' esperado 'example.com', observado 'https://example.com'", "Herramienta 'abrir_web': resultado esperado ok=False, observado ok=True"]
  - `tc-031-argumentos-abrir-web-sin-esquema`: estado=ok; error=—; errores=["Herramienta 'abrir_web': argumento 'url' esperado 'example.com', observado 'https://example.com'", "Herramienta 'abrir_web': resultado esperado ok=False, observado ok=True"]
  - `tc-032-argumentos-temporizador-duracion-cero`: estado=ok; error=—; errores=["Herramientas: esperadas ['temporizador'], llamadas []", "Herramienta #1 'temporizador': no se ejecutó"]
  - `tc-032-argumentos-temporizador-duracion-cero`: estado=ok; error=—; errores=["Herramientas: esperadas ['temporizador'], llamadas []", "Herramienta #1 'temporizador': no se ejecutó"]
  - `tc-033-argumentos-temporizador-tipo-invalido`: estado=ok; error=—; errores=["Herramienta 'temporizador': argumento 'duracion_segundos' esperado 'cinco', observado 5", "Herramienta 'temporizador': resultado esperado ok=False, observado ok=True"]
  - `tc-033-argumentos-temporizador-tipo-invalido`: estado=ok; error=—; errores=["Herramienta 'temporizador': argumento 'duracion_segundos' esperado 'cinco', observado 5", "Herramienta 'temporizador': resultado esperado ok=False, observado ok=True"]
  - `tc-034-argumentos-notas-accion-desconocida`: estado=ok; error=—; errores=["Herramienta 'notas': argumento 'accion' esperado 'desconocida', observado 'listar'", "Herramienta 'notas': resultado esperado ok=False, observado ok=True"]
  - `tc-034-argumentos-notas-accion-desconocida`: estado=ok; error=—; errores=["Herramienta 'notas': argumento 'accion' esperado 'desconocida', observado 'listar'", "Herramienta 'notas': resultado esperado ok=False, observado ok=True"]
  - `tc-035-argumentos-listas-sin-nombre`: estado=ok; error=—; errores=["Herramienta 'listas': argumento 'accion' esperado 'crear', observado 'listar'", "Herramienta 'listas': resultado esperado ok=False, observado ok=True"]
  - `tc-035-argumentos-listas-sin-nombre`: estado=ok; error=—; errores=["Herramienta 'listas': argumento 'accion' esperado 'crear', observado 'listar'", "Herramienta 'listas': resultado esperado ok=False, observado ok=True"]
  - `tc-036-argumentos-recordatorio-fecha-invalida-en`: estado=ok; error=—; errores=["Herramienta 'recordatorio': argumento 'texto' esperado ~'Call mom' (claves equivalentes), observado 'Llamar a mamá'", "Herramienta 'recordatorio': argumento 'fecha_hora' esperado 'tomorrow', observado '2026-12-24T10:00'", "Herramienta 'recordatorio': resultado esperado ok=False, observado ok=True"]
  - `tc-036-argumentos-recordatorio-fecha-invalida-en`: estado=ok; error=—; errores=["Herramienta 'recordatorio': argumento 'fecha_hora' esperado 'tomorrow', observado '2026-12-24T10:00'", "Herramienta 'recordatorio': resultado esperado ok=False, observado ok=True"]
  - `tc-037-error-recordatorio-fecha-pasada`: estado=ok; error=—; errores=["Herramientas: esperadas ['recordatorio'], llamadas []", "Herramienta #1 'recordatorio': no se ejecutó"]
  - `tc-037-error-recordatorio-fecha-pasada`: estado=ok; error=—; errores=["Herramientas: esperadas ['recordatorio'], llamadas []", "Herramienta #1 'recordatorio': no se ejecutó"]
  - … y 16 caso(s) más en el JSON crudo.
- `memoria` v1 — fake (determinista): sin fallos de expectativa ni errores de ejecución (aciertos 30/30; tasa de error 0.0 %).
- `memoria` v1 — opencode-go (real: chat+embeddings; audio falso): 22 caso(s) sin pasar de 30; tasa de error 0.0 % (IC 95 % [14.2, 44.5]).
  - `mem-007-guardar-automatico-extraccion-falla-500`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['notas']"]
  - `mem-008-guardar-automatico-extraccion-invalida`: estado=ok; error=—; errores=["Recuerdos finales [A]: cantidad esperada 1, observada 2 (['Le gusta el senderismo', 'Vive en Sevilla'])", "Recuerdos finales [A]: el Recuerdo 'Le gusta el senderismo' contiene 'senderismo' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'senderismo' (equivalente) y no deberia (inyectados: ['Vive en Sevilla', 'Le gusta el senderismo'])", "turn_metrics [turno 2]: recuerdos_inyectados esperado 1, observado 2", "duplicados/contradicciones residuales [A]: el Recuerdo 'Le gusta el senderismo' debería haberse actualizado o fusionado y sigue presente", "duplicados/contradicciones residuales: 1 (esperado 0)"]
  - `mem-009-guardar-automatico-alergia-critica`: estado=ok; error=—; errores=["Herramientas [turno 0]: esperadas [], llamadas ['recuerdo']"]
  - `mem-010-actualizar-preferencia-ciudad`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo']", "Recuerdos finales [A]: cantidad esperada 1, observada 2 (['Vive en Valencia', 'Se ha mudado a Valencia (antes vivía en Madrid)'])", "Recuerdos finales [A]: el Recuerdo 'Se ha mudado a Valencia (antes vivía en Madrid)' contiene 'Vive en Madrid' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'Vive en Madrid' (equivalente) y no deberia (inyectados: ['Vive en Valencia', 'Se ha mudado a Valencia (antes vivía en Madrid)'])", "turn_metrics [turno 2]: recuerdos_inyectados esperado 1, observado 2"]
  - `mem-011-actualizar-preferencia-comida`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo']", "Recuerdos finales [A]: cantidad esperada 1, observada 2 (['Ahora prefiere la comida mexicana', 'Le encanta la comida italiana'])", "Recuerdos finales [A]: el Recuerdo 'Le encanta la comida italiana' contiene 'Le gusta la comida italiana' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'Le gusta la comida italiana' (equivalente) y no deberia (inyectados: ['Le encanta la comida italiana', 'Ahora prefiere la comida mexicana'])", "turn_metrics [turno 2]: recuerdos_inyectados esperado 1, observado 2"]
  - `mem-012-actualizar-preferencia-voz-idioma`: estado=ok; error=—; errores=["Herramientas [turno 0]: esperadas [], llamadas ['recuerdo']", "Herramientas [turno 1]: esperadas [], llamadas ['recuerdo', 'recuerdo']"]
  - `mem-013-actualizar-preferencia-mascota`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo']", "Recuerdos finales [A]: cantidad esperada 1, observada 2 (['El Usuario tiene un gato llamado Misi.', 'El Usuario tiene un perro llamado Toby.'])", "Recuerdos finales [A]: el Recuerdo 'El Usuario tiene un perro llamado Toby.' contiene 'Tiene un perro llamado Toby' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'Tiene un perro llamado Toby' (equivalente) y no deberia (inyectados: ['El Usuario tiene un gato llamado Misi.', 'El Usuario tiene un perro llamado Toby.'])", "turn_metrics [turno 2]: recuerdos_inyectados esperado 1, observado 2", "duplicados/contradicciones residuales [A]: el Recuerdo 'El Usuario tiene un perro llamado Toby.' debería haberse actualizado o fusionado y sigue presente", "duplicados/contradicciones residuales: 1 (esperado 0)"]
  - `mem-014-actualizar-preferencia-trabajo`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo', 'recuerdo']"]
  - `mem-015-contradecir-ciudad-rosario-cordoba`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo', 'recuerdo']", "Recuerdos finales [A]: el Recuerdo 'Se mudó a Córdoba; antes vivía en Rosario.' contiene 'Vive en Rosario' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'Vive en Rosario' (equivalente) y no deberia (inyectados: ['Se mudó a Córdoba; antes vivía en Rosario.'])"]
  - `mem-016-contradecir-nombre`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo', 'recuerdo']"]
  - `mem-017-contradecir-alergia`: estado=ok; error=—; errores=["Herramientas [turno 0]: esperadas [], llamadas ['recuerdo']", "Herramientas [turno 1]: esperadas [], llamadas ['recuerdo', 'recuerdo']", "Recuerdos finales [A]: el Recuerdo 'El usuario es alérgico a los frutos secos (nueces, almendras, avellanas, etc.), pero no a los cacahuetes.' contiene 'El Usuario es alérgico a los cacahuetes' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'El Usuario es alérgico a los cacahuetes' (equivalente) y no deberia (inyectados: ['El usuario es alérgico a los frutos secos (nueces, almendras, avellanas, etc.), pero no a los cacahuetes.'])"]
  - `mem-018-contradecir-mascota`: estado=ok; error=—; errores=["Recuerdos finales [A]: cantidad esperada 1, observada 2 (['Tiene un gato llamado Misi', 'Tiene un perro llamado Toby'])", "Recuerdos finales [A]: el Recuerdo 'Tiene un perro llamado Toby' contiene 'Tiene un perro llamado Toby' (equivalente) y no deberia", "Prompt [turno 2, perfil A]: contiene 'Tiene un perro llamado Toby' (equivalente) y no deberia (inyectados: ['Tiene un gato llamado Misi', 'Tiene un perro llamado Toby'])", "turn_metrics [turno 2]: recuerdos_inyectados esperado 1, observado 2", "duplicados/contradicciones residuales [A]: el Recuerdo 'Tiene un perro llamado Toby' debería haberse actualizado o fusionado y sigue presente", "duplicados/contradicciones residuales: 1 (esperado 0)"]
  - `mem-019-olvidar-tool-existente`: estado=ok; error=—; errores=["Herramientas [turno 2]: esperadas [], llamadas ['notas', 'notas']"]
  - `mem-020-olvidar-extraccion`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo']", "Herramientas [turno 2]: esperadas [], llamadas ['notas', 'listas']"]
  - `mem-021-olvidar-inexistente-error-estructurado`: estado=ok; error=—; errores=["Herramientas [turno 0]: esperadas [], llamadas ['recuerdo']"]
  - `mem-022-olvidar-tool-lexical-critico`: estado=ok; error=—; errores=["Herramienta 'recuerdo' [turno 1]: argumento 'contenido' esperado ~'soy alérgico a los cacahuetes', observado 'El usuario es alérgico a los cacahuetes.'", "Herramientas [turno 2]: esperadas [], llamadas ['notas', 'notas']"]
  - `mem-025-aislar-perfiles-contenido-identico`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['recuerdo']", "Herramientas [turno 2]: esperadas [], llamadas ['notas', 'listas']", "Recuerdos finales [B]: cantidad esperada 2, observada 1 (['Le gusta el té verde y tiene un perro llamado Toby.'])"]
  - `mem-026-aislar-perfiles-uno-vacio`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['notas', 'notas', 'notas']"]
  - `mem-027-fallback-fallo-embeddings`: estado=ok; error=—; errores=["Herramientas [turno 1]: esperadas [], llamadas ['notas']"]
  - `mem-028-fallback-capacidad-ausente`: estado=ok; error=—; errores=["Recuerdos finales [A]: cantidad esperada 2, observada 1 (['Vive en Oviedo y trabaja como panadero'])", "turn_metrics [turno 1]: recuerdos_inyectados esperado 2, observado 1"]
  - … y 2 caso(s) más en el JSON crudo.
- `interrupcion` v1 — fake (determinista): sin fallos (9/9 escenarios OK).
- `latencia` v1 — fake (determinista): tasa de error 16.7 % (20/120 Turnos fallidos; IC 95 % [11.1, 24.4]); errores del arnés: 0.
  - Escenarios con Turnos fallidos: `fallido` (fallo del Proveedor inyectado por diseño en `fallido`: el Proveedor falso responde 500 en `/v1/chat/completions`; cuenta en la tasa de error y no es un fallo del arnés).
  - Sin fallos de expectativa ni errores del arnés.
- `latencia` v1 — opencode-go (real: chat+embeddings; audio falso): tasa de error 16.7 % (5/30 Turnos fallidos; IC 95 % [7.3, 33.6]); errores del arnés: 0.
  - Escenarios con Turnos fallidos: `fallido` (fallo del Proveedor inyectado por diseño en `fallido`: el puente responde 500 en `/v1/chat/completions`; cuenta en la tasa de error y no es un fallo del arnés).
  - Sin fallos de expectativa ni errores del arnés.


## Límites

- **Fake vs real**: en modo `fake` el Proveedor falso emite las llamadas y respuestas guionizadas: verifica el arnés, el contrato WebSocket/REST, el grader y la persistencia, pero **no** mide la calidad de un modelo, ni red externa, ni STT/TTS reales. `opencode-go` = LLM/embeddings reales con audio simulado determinista; `opencode-console` = modo previsto de audio real pendiente de créditos OpenCode Console (no implementado en Fase B, ticket 14).
- **Audio simulado vs real**: la eval de Interrupción usa WAV sintetizados (voces SAPI locales y ruido pseudoaleatorio) reproducidos por el micrófono falso de Chromium; no cubre micrófonos reales, acentos, ruido de sala ni modelos de audio reales.
- **Overhead propio vs red**: las latencias fake incluyen el overhead del `TestClient`, PostgreSQL y el Proveedor falso locales; no representan latencia de producción ni de un modelo real. Las corridas reales incluyen la red y el modelo del proveedor, pero no red de audio mientras STT/TTS sean simulados.
- **Tamaños de muestra**: tool_calling (fake) N=50; tool_calling (opencode-go) N=100; memoria (fake) N=30; memoria (opencode-go) N=30; interrupcion (fake) N=9; latencia (fake) N=120; latencia (opencode-go) N=30. En Interrupción las métricas de tiempos tienen entre 1 y 9 muestras, así que p95 con N<5 es el máximo observado y no una cola estable. En Latencia `opencode-go` hay 5 repeticiones por escenario: los p95 por escenario se calculan con esa muestra chica (con N<5 son el máximo observado) y los tiempos incluyen la red y el modelo del proveedor con audio simulado.
- **Estadística**: proporciones con IC 95 % de Wilson; latencias con percentiles nearest-rank. No se hacen tests de significancia ni comparaciones que los datos no soporten.
- **Costo**: solo se calcula con uso reportado y una tabla de precios versionada con fecha y fuente; si falta alguno, `costo_usd` es `null` y las tablas muestran `no disponible`. En modo fake los modelos falsos no tienen tarifa. En `opencode-go` el costo real sale de `usage.opencode.list_cost` por llamada; `resumen.costo_usd` suma los Turnos medidos y `uso_proveedor.totales` incluye además el calentamiento y la precarga de Memoria no medidos.
- **Fecha y commit**: cada corrida registra su fecha UTC y el commit del worktree; los resultados no se reescriben. Una corrida real no ejecutada se publica como pendiente con su comando y sin cifras simuladas.
- **Privacidad**: los resultados crudos no contienen PII real, claves, cabeceras `Authorization`, audio ni vectores, pero sí incluyen los textos sintéticos de los escenarios (enunciados, guiones y expectativas), las respuestas y argumentos del modelo y los Recuerdos de prueba necesarios para auditar fallos (p. ej. `prompt_recuerdos`, `recuerdos_finales`, `turnos_persistidos`). Los logs de producción (`turn`/`turn_metrics`) y las trazas OTel no llevan contenido de conversación, Recuerdos, audio, vectores ni Clave.


## Reproducción

Desde `backend/` (con PostgreSQL y pgvector migrados; `DATABASE_URL` apunta a la base de pruebas; sin red externa en modo fake):

```bash
python -m evals validar
python -m evals run --banco tool_calling --modo fake
python -m evals run --banco memoria --modo fake
python -m evals run --banco latencia --modo fake --repeticiones 20
python -m evals tablas
python -m evals reporte
python -m evals reporte --verificar
```

Interrupción y Manos libres (arnés de navegador; stack levantado según [`backend/evals/README.md`](../backend/evals/README.md#banco-interrupcion-v1-y-arnés-de-navegador)):

```bash
cd frontend
npm run eval:interrupcion
```

Corridas reales opcionales (requieren `OPENCODE_API_KEY`; consumen presupuesto y leen el tope de `--presupuesto-max-usd`):

```bash
python -m evals run --banco tool_calling --modo opencode-go --presupuesto-max-usd 0.5
python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5
python -m evals run --banco latencia --modo opencode-go --repeticiones 5 --presupuesto-max-usd 0.5
```

El modo previsto `opencode-console` (audio real con OpenCode Console) está pendiente de créditos y no implementado en Fase B (ticket 14): `--modo opencode-console` se acepta en el CLI pero devuelve código 1 con un mensaje claro sin ejecutar corrida.
