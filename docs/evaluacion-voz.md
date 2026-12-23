# Evaluación de voz de Vox

> Informe generado automáticamente desde los resultados crudos JSON de `backend/evals/resultados/` con `python -m evals reporte`. No editar a mano: cualquier cambio en los JSON o en los bancos se refleja al regenerar, y `python -m evals reporte --verificar` (y la suite de pruebas) falla si queda desincronizado. Metodología y comandos detallados en [`backend/evals/README.md`](../backend/evals/README.md) y en el [ADR 0008](adr/0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md).

## Problema

Un asistente de voz no se evalúa con afirmaciones cualitativas: importa cuánto tarda en sonar la primera frase, cuánto cuesta un Turno, cuánto acierta al elegir y ejecutar Herramientas, si la Memoria guarda, actualiza, olvida y aísla Perfiles sin fugas, y si la Interrupción corta a tiempo. Este informe consolida la evidencia medible de Vox 1.1 a partir de corridas reproducibles con fecha, commit, banco y hash.

## Método

- **Arnés de backend** (`python -m evals`): recorre el backend real (WebSocket `/ws/conversation`, API REST y PostgreSQL con pgvector) con el Proveedor falso en proceso o, en modo real, con un Proveedor puente hacia OpenCode Go; cada caso estrena Perfil y Conversación con UUID.
- **Arnés de navegador** (Playwright + Chromium headless): reproduce WAV etiquetados por el micrófono falso contra la app compilada, el backend real y el Proveedor falso para Interrupción y Manos libres.
- **Bancos versionados** con manifiesto SHA-256 canónico y validador offline; graders deterministas sin juez LLM; resultados crudos JSON versionados en `backend/evals/resultados/`.
- **Estadística**: proporciones con IC 95 % de Wilson (`z = 1.959963984540054`); latencias con p50/p95 nearest-rank (`rango = ceil(p/100 · n)`); tasa de error = Turnos fallidos / intentos (las interrupciones son estado propio, no error). Costo solo con uso reportado y tabla de precios versionada; si falta, `no disponible`.
- **Modos**: `fake` (determinista, Proveedor falso, sin red externa), `opencode-go` (chat y embeddings reales contra OpenCode Go; STT/TTS simulados de forma determinista) y `opencode-console` (audio real, pendiente de créditos).

## Bancos

Bancos versionados y manifiesto SHA-256 canónico tal como quedaron registrados en las corridas crudas. Cualquier cambio en un banco invalida su hash hasta correr `python -m evals manifest`; el validador offline (`python -m evals validar`) comprueba esquema, expectativas y hash.

| Banco | Versión | SHA-256 | N casos | Categorías |
|---|---|---|---:|---|
| [`tool_calling`](../backend/evals/bancos/tool_calling.json) | 1 | `7a786c2ad87983d3e2a03c88bfb3d46d09f8b57dbd8852c48419c5b5d617a0f5` | 50 | argumentos_invalidos, buscar_web_desactivada, error_estructurado, limite_iteraciones, multi_herramienta, sin_herramienta, una_herramienta |
| [`memoria`](../backend/evals/bancos/memoria.json) | 1 | `c6b4da10ca931d96f113c4ae3ac369d7f03e51a3f8893b90c2fd014caa31a8ce` | 30 | actualizar_preferencia, aislar_perfiles, contradecir, fallback_sin_embeddings, guardar_automatico, guardar_explicito, olvidar |
| [`interrupcion`](../backend/evals/bancos/interrupcion.json) | 1 | `896483b4708852d390ceaa479e02404cd1ead21a62df220236adf872f7bff18c` | 9 | interrupcion_hablando, interrupcion_pensando, manos_libres, sin_voz, voz_corta, voz_en_ingles |
| [`latencia`](../backend/evals/bancos/latencia.json) | 1 | `7f7cde9971dad78f49df5ffcda7d3407e0ad41a416cea63f1f1e4aea12fad14d` | 6 | fallido, interrumpido, memoria_con_inyeccion, sin_herramienta, una_herramienta, varias_frases_tts |

## Condiciones por corrida

Cada fila corresponde a la corrida cruda seleccionada (la más reciente por banco y modo). Los campos se leen del propio JSON; cuando una corrida antigua no registró condiciones de máquina o base de datos se indica explícitamente.

| Suite | Modo | Fecha (UTC) | Commit | Modelos | N | Configuración | Máquina / SO | Base de datos |
|---|---|---|---|---|---:|---|---|---|
| tool_calling v1 | fake (determinista) | 2026-12-22T00:20:11+00:00 | `86b463125f0a595ccabe19759c4405659a42bb6e` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 50 | semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=— | no registrada en el resultado crudo | no registrada en el resultado crudo |
| memoria v1 | fake (determinista) | 2026-12-22T00:11:36+00:00 | `6dde5f1466eec38786757f88c74c2d5d30c02103` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 30 | semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=— | no registrada en el resultado crudo | no registrada en el resultado crudo |
| interrupcion v1 | fake (determinista) | 2026-12-22T01:16:22.131Z | `efa39946fe2bb511755cd42895b87c96ef881f55` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 9 | — | Windows_NT 10.0.26300 x64; AMD Ryzen 7 5700U with Radeon Graphics; 16 hilos; 37.8 GB RAM; Chromium headless 161.0.8219.4 (Playwright); Node v22.12.0 | no registrada en el resultado crudo |
| latencia v1 | fake (determinista) | 2026-12-22T02:03:46+00:00 | `fb4562f293f101e922722e51576bb8335dd93113` | chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings | 120 | semilla=0, repeticiones=20, max_casos=—, presupuesto_max_usd=—, calentamiento=1 | Windows-11-10.0.26300-SP0; AMD64 Family 23 Model 104 Stepping 1, AuthenticAMD; 16 hilos; Python 3.13.0 | PostgreSQL con pgvector (localhost:5433/vox_t07) |

## Tool calling

**Qué mide.** El contrato de tool calling de las Herramientas de Vox con un banco de 50 casos en español e inglés (una y varias Herramientas, sin Herramienta, argumentos inválidos, errores estructurados, búsqueda web desactivada y límite de iteraciones). El grader verifica estado, Herramientas y orden, argumentos contra esquema, resultado, pasos, texto y efectos observables (eventos, API, logs).

### Tool calling — fake (determinista)

- Corrida: [`20261222-002011-tool_calling-fake.json`](../backend/evals/resultados/20261222-002011-tool_calling-fake.json) · fecha `2026-12-22T00:20:11+00:00` · commit `86b463125f0a595ccabe19759c4405659a42bb6e` · banco `tool_calling` v1 · N=50 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=—.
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

### Tool calling — corrida real

**Estado:** pendiente de clave OpenCode Go (corrida real del ticket 06). Cuando exista el resultado `backend/evals/resultados/*-tool_calling-opencode-go.json`, regenerar con `python -m evals reporte`.

Comando reproducible: `python -m evals run --banco tool_calling --modo opencode-go --presupuesto-max-usd 0.5`.


## Memoria

**Qué mide.** El ciclo de vida de la Memoria de Vox en 30 escenarios y siete categorías (guardar explícito y automático, actualizar preferencia, contradecir, olvidar, aislar Perfiles y fallback sin embeddings). Verifica los Recuerdos en PostgreSQL, la API `/api/memories`, el bloque inyectado en el prompt recibido por el Proveedor falso y `turn_metrics`, con contadores de contaminación entre Perfiles y duplicados residuales.

### Memoria — fake (determinista)

- Corrida: [`20261222-001136-memoria-fake.json`](../backend/evals/resultados/20261222-001136-memoria-fake.json) · fecha `2026-12-22T00:11:36+00:00` · commit `6dde5f1466eec38786757f88c74c2d5d30c02103` · banco `memoria` v1 · N=30 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: semilla=0, repeticiones=1, max_casos=—, presupuesto_max_usd=—.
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

### Memoria — corrida real

**Estado:** pendiente de clave OpenCode Go (corrida real del ticket 06). Cuando exista el resultado `backend/evals/resultados/*-memoria-opencode-go.json`, regenerar con `python -m evals reporte`.

Comando reproducible: `python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5`.


## Interrupción y Manos libres

**Qué mide.** El comportamiento real de **Manos libres** y la **Interrupción** en Chromium headless con la app compilada, el backend real con PostgreSQL y el Proveedor falso guionizado, reproduciendo WAV etiquetados por el micrófono falso. Mide falsos positivos/negativos del VAD, el tiempo de detección de inicio y de envío tras el fin de voz con distintos **Silencio de cierre**, si el audio se detiene y en cuánto tiempo, cuándo el backend recibe `cancel` y persiste el Turno como `interrumpido`, y si el Turno siguiente conserva el contexto. La línea de tiempo se ancla al WAV por correlación de la envolvente RMS con los tramos de voz etiquetados (resolución de trama de 32 ms).

### Interrupción y Manos libres — fake (determinista)

- Corrida: [`20261222-011407-interrupcion-fake.json`](../backend/evals/resultados/20261222-011407-interrupcion-fake.json) · fecha `2026-12-22T01:16:22.131Z` · commit `efa39946fe2bb511755cd42895b87c96ef881f55` · banco `interrupcion` v1 · N=9 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: —.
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
- En modo `fake` la respuesta del Turno siguiente es guionizada: se verifica que el prompt lleva el contexto del Turno interrumpido y que la continuación se persiste; no evalúa la calidad de un modelo.


## Latencia y costo

**Qué mide.** Tiempo a primer audio y p50/p95 por etapa (`stt_ms`, `contexto_ms` —incluye recuperación e inyección de Memoria—, `primer_delta_ms`, `tts_ms` y `total_ms`), distribución de estados, tokens y costo por Turno sobre el conjunto fijo de Turnos del banco `latencia` v1 (sin Herramienta, una Herramienta, varias frases TTS, interrumpido, fallido y con inyección de Memoria). La tasa de error es Turnos fallidos / intentos con IC 95 % de Wilson; las interrupciones son estado propio y no cuentan como error.

### Latencia y costo — fake (determinista)

- Corrida: [`20261222-020346-latencia-fake.json`](../backend/evals/resultados/20261222-020346-latencia-fake.json) · fecha `2026-12-22T02:03:46+00:00` · commit `fb4562f293f101e922722e51576bb8335dd93113` · banco `latencia` v1 · N=120 · modelos: chat=fake-model, stt=fake-stt, tts=fake-tts, embeddings=fake-embeddings · configuración: semilla=0, repeticiones=20, max_casos=—, presupuesto_max_usd=—, calentamiento=1.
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
- **Escenarios con Turnos fallidos**: `fallido`. El escenario `fallido` inyecta un fallo del Proveedor por diseño: sus Turnos cuentan en la tasa de error y no son fallos del arnés.

### Latencia y costo — corrida real

**Estado:** pendiente de la corrida real (ticket 06). El modo `opencode-go` (chat y embeddings reales contra OpenCode Go con audio simulado determinista) y la corrida real con presupuesto se agregan en el ticket 06; cuando exista el resultado `backend/evals/resultados/*-latencia-opencode-go.json`, regenerar este informe con `python -m evals reporte`.

Comando reproducible (con tope de presupuesto): `python -m evals run --banco latencia --modo opencode-go --repeticiones 5 --presupuesto-max-usd 0.5`.


## Qué prueba y qué NO prueba cada modo

| Modo | Qué prueba | Qué NO prueba |
|---|---|---|
| `fake` (determinista) | Arnés, contrato WebSocket/REST, ejecución de Herramientas, persistencia, grader determinista, métricas por etapa, interrupción/VAD con WAV etiquetados y overhead propio del pipeline sin red. | Calidad de un modelo, red externa, STT/TTS reales y latencia de un LLM real; el costo de modelos falsos no está disponible. |
| `opencode-go` | Chat y embeddings reales contra OpenCode Go (selección de Herramientas, Memoria, latencia del LLM y red del proveedor); STT/TTS simulados de forma determinista. | STT/TTS reales, red de audio y calidad de la voz; depende de la clave y del presupuesto de la corrida. |
| `opencode-console` | Audio real (STT/TTS), chat, embeddings y búsqueda web cuando el propietario cargue créditos. | Comparación entre proveedores o modelos (fuera de alcance); no disponible sin créditos. |

**Estado de las corridas reales con OpenCode Go:** pendiente de clave OpenCode Go (ticket 06). Comandos reproducibles:

```bash
python -m evals run --banco tool_calling --modo opencode-go --presupuesto-max-usd 0.5
python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5
python -m evals run --banco latencia --modo opencode-go --repeticiones 5 --presupuesto-max-usd 0.5
```

**Audio real (OpenCode Console):** pendiente de créditos OpenCode Console. Comando reproducible cuando estén disponibles: `python -m evals run --banco tool_calling --modo opencode-console` (y el resto de bancos con `--modo opencode-console`).


## Análisis de fallos

Fallos y errores de ejecución leídos de cada resultado crudo (los fallos de expectativa se separan de los errores del Proveedor o del arnés).

- `tool_calling` v1 — fake (determinista): sin fallos de expectativa ni errores de ejecución (aciertos 50/50; tasa de error 0.0 %).
- `memoria` v1 — fake (determinista): sin fallos de expectativa ni errores de ejecución (aciertos 30/30; tasa de error 0.0 %).
- `interrupcion` v1 — fake (determinista): sin fallos (9/9 escenarios OK).
- `latencia` v1 — fake (determinista): tasa de error 16.7 % (20/120 Turnos fallidos; IC 95 % [11.1, 24.4]); errores del arnés: 0.
  - Escenarios con Turnos fallidos: `fallido` (fallo del Proveedor inyectado por diseño en `fallido`; cuenta en la tasa de error y no es un fallo del arnés).
  - Sin fallos de expectativa ni errores del arnés.
- No hay fallos de expectativa ni errores del arnés en las corridas seleccionadas.


## Límites

- **Fake vs real**: en modo `fake` el Proveedor falso emite las llamadas y respuestas guionizadas: verifica el arnés, el contrato WebSocket/REST, el grader y la persistencia, pero **no** mide la calidad de un modelo, ni red externa, ni STT/TTS reales. `opencode-go` = LLM/embeddings reales con audio simulado determinista; `opencode-console` = audio real pendiente de créditos OpenCode Console.
- **Audio simulado vs real**: la eval de Interrupción usa WAV sintetizados (voces SAPI locales y ruido pseudoaleatorio) reproducidos por el micrófono falso de Chromium; no cubre micrófonos reales, acentos, ruido de sala ni modelos de audio reales.
- **Overhead propio vs red**: las latencias fake incluyen el overhead del `TestClient`, PostgreSQL y el Proveedor falso locales; no representan latencia de producción ni de un modelo real. Las corridas reales incluyen la red y el modelo del proveedor, pero no red de audio mientras STT/TTS sean simulados.
- **Tamaños de muestra**: tool_calling (fake) N=50; memoria (fake) N=30; interrupcion (fake) N=9; latencia (fake) N=120. En Interrupción las métricas de tiempos tienen entre 1 y 9 muestras, así que p95 con N<5 es el máximo observado y no una cola estable.
- **Estadística**: proporciones con IC 95 % de Wilson; latencias con percentiles nearest-rank. No se hacen tests de significancia ni comparaciones que los datos no soporten.
- **Costo**: solo se calcula con uso reportado y una tabla de precios versionada con fecha y fuente; si falta alguno, `costo_usd` es `null` y las tablas muestran `no disponible`. En modo fake los modelos falsos no tienen tarifa.
- **Fecha y commit**: cada corrida registra su fecha UTC y el commit del worktree; los resultados no se reescriben. Una corrida real no ejecutada se publica como pendiente con su comando y sin cifras simuladas.
- **Privacidad**: los resultados no contienen clave, audio, texto de conversación ni contenido de Recuerdos.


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

Corridas reales opcionales (requieren `OPENCODE_API_KEY` o créditos; consumen presupuesto y leen el tope de `--presupuesto-max-usd`):

```bash
python -m evals run --banco tool_calling --modo opencode-go --presupuesto-max-usd 0.5
python -m evals run --banco memoria --modo opencode-go --presupuesto-max-usd 0.5
python -m evals run --banco latencia --modo opencode-go --repeticiones 5 --presupuesto-max-usd 0.5
python -m evals run --banco tool_calling --modo opencode-console
```
