Status: ready-for-agent

# Vox 1.1 — Evaluación de voz, trazas OTel GenAI y cierre deploy-ready

## Problem Statement

**Vox** ya funciona: recibe voz, responde con un **Proveedor** compatible con OpenAI, usa diez **Herramientas**, guarda **Memoria** por **Perfil**, corta la reproducción al **Interrumpir**, tiene **Manos libres** con Silero VAD, E2E, CI y un vídeo de muestra. Pero un reclutador técnico que lo evalúa hoy solo encuentra afirmaciones cualitativas: no puede comprobar **cuánto tarda** en sonar la primera frase, **cuánto cuesta** un **Turno**, **cuánto acierta** al elegir una **Herramienta**, si la **Memoria** guarda, actualiza, olvida y aísla **Perfiles** sin fugas, ni si la **Interrupción** corta a tiempo. Tampoco hay **trazas** por etapa: solo logs JSON con la duración total del **Turno**, así que diagnosticar un **Turno** lento o fallido es leer líneas sueltas. Y el **README** (solo en español, sin resultados) y la configuración de despliegue todavía no tienen una verificación local reproducible que demuestre que lo que se activará en DonWeb es exactamente lo probado.

Para quien mantiene el portafolio, el riesgo es vender como "sistema final" algo que no se puede medir ni auditar. Para quien contrata, la señal que falta es la que más pesa en 2026: **evals con números, condiciones y límites, y observabilidad por etapa**.

## Solution

Convertir Vox en **Vox 1.1**: el mismo producto, sin features nuevas, con evidencia medible y reproducible encima.

1. **Medición por etapa** dentro del **Turno** (STT, recuperación de **Memoria**, primer token del LLM, primera síntesis TTS, primer audio emitido, cada **Herramienta**, fin) y captura de **uso** (tokens) del **Proveedor** cuando lo reporta, sin registrar contenido ni **Clave**.
2. **Suite de evals de voz** con **Proveedor falso** determinista por defecto, bancos JSON versionados con manifiesto y hash, y corrida real opcional con **OpenCode Go** (chat y embeddings; audio simulado determinista porque Go no cubre STT/TTS) y **OpenCode Console** (audio real, pendiente de créditos):
   - **Tool calling**: 50 casos (40–60) sobre las diez **Herramientas**, con casos de una herramienta, multi-paso, argumentos inválidos, herramienta no disponible, error estructurado, sin herramienta y límite de iteraciones, en español e inglés.
   - **Memoria**: 30 escenarios en siete categorías (guardar explícito, guardar automático, actualizar preferencia, contradecir, olvidar, aislar **Perfiles**, fallback sin embeddings).
   - **Interrupción y Manos libres**: WAV etiquetados reproducidos en Chromium real; falsos positivos/negativos del VAD, tiempos de detección y de corte del TTS, y contexto del **Turno** siguiente.
   - **Latencia y costo**: tiempo a primer audio, p50/p95 por etapa (STT, LLM, TTS), costo por **Turno**, tasa de error, con condiciones publicadas.
3. **Trazas OTel GenAI** opt-in (extra `[otel]`, no-op sin endpoint): spans para el **Turno** raíz, STT, cada llamada al LLM, cada **Herramienta**, cada síntesis TTS, recuperación y extracción de **Memoria**, con atributos `gen_ai.*` según semantic conventions GenAI v0.1.0 cuando existan y atributos propios documentados donde el estándar tiene huecos. Export OTLP, traza de ejemplo sanitizada y captura.
4. **README EN/ES** con tabla de resultados y límites arriba, generada desde los JSON crudos y verificada contra ellos (nada escrito a mano que no salga de una corrida).
5. **Verificación deploy-ready**: smoke test local reproducible del stack de producción (compose de DonWeb + Caddy + modo servidor con **Proveedor falso**), runbook final y wizard de activación para el propietario. El despliegue real **no se activa**.

Todo número publicado sale de una corrida real o de un test determinista con fecha, commit y condiciones. Lo que dependa de claves o créditos que no existen se publica como **"pendiente de clave OpenCode Go"** o **"pendiente de créditos OpenCode Console"**, con el comando reproducible.

## User Stories

### Medición del Turno

1. Como desarrollador de Vox, quiero que cada **Turno** registre marcas de tiempo monótonas por etapa (recepción, fin de STT, fin de contexto, primer delta del LLM, primer audio TTS listo, primer audio emitido, fin), para calcular latencias por etapa sin depender de la UI.
2. Como desarrollador, quiero que la medición registre tokens de entrada y salida por llamada al **Proveedor** cuando este los reporta, y que indique "no disponible" cuando no, para calcular costo sin inventar cifras.
3. Como desarrollador, quiero que la medición viaje en una línea JSON de metadatos (`turn_metrics` o equivalente) sin texto de conversación, sin audio y sin **Clave**, para conservar la privacidad ya garantizada por los logs.
4. Como desarrollador, quiero que el **Proveedor falso** pueda reportar uso determinista (tokens fijos o guionados) en streaming y en respuestas estructuradas, para probar el cálculo de costo y los spans sin red.
5. Como desarrollador, quiero que las métricas se capturen también en **Turnos** interrumpidos y fallidos (con estado y código), para que la tasa de error y los cortes sean medibles.
6. Como responsable de privacidad, quiero una prueba que verifique que las métricas y las trazas no contienen **Clave**, texto del **Usuario**, texto de Vox, contenido de **Recuerdos** ni audio.

### Arnés y bancos de evaluación

7. Como ingeniero de evals, quiero un **arnés de evals de voz** ejecutable por línea de comandos que recorra el backend real (WebSocket y REST, base de datos PostgreSQL con pgvector y **Proveedor falso**), para medir el sistema y no una maqueta.
8. Como ingeniero de evals, quiero que cada banco sea un JSON versionado con esquema, manifiesto, SHA-256, número de casos y categorías, para saber exactamente qué se evaluó.
9. Como ingeniero de evals, quiero un validador offline que compruebe el esquema y las expectativas de cada banco sin red, para que un caso mal escrito falle antes de correr.
10. Como ingeniero de evals, quiero que el arnés corra por defecto en modo **determinista** (todo **Proveedor falso**, sin red, semilla fija), para CI y reproducibilidad.
11. Como ingeniero de evals, quiero que el arnés pueda correr en modo **OpenCode Go** (chat y embeddings reales, STT/TTS con audio falso determinista), para medir selección de **Herramienta**, extracción de **Memoria** y latencia real de LLM sin créditos de audio.
12. Como ingeniero de evals, quiero que el arnés pueda correr en modo **OpenCode Console** (audio real, chat, embeddings y búsqueda web), para la corrida completa opcional cuando el propietario cargue créditos.
13. Como ingeniero de evals, quiero que cada corrida registre fecha, commit, modo, modelos, N, condiciones y presupuesto máximo, y guarde resultados crudos en JSON, para que cualquiera pueda reproducirla o auditarla.
14. Como ingeniero de evals, quiero que el arnés corte una corrida real si supera el presupuesto máximo configurado, para no consumir cupo o saldo por error.
15. Como ingeniero de evals, quiero que un fallo del **Proveedor** se registre como error del caso (no como respuesta válida) y que el reporte muestre la tasa de error por separado, para no confundir caída con acierto.
16. Como lector del reporte, quiero que los bancos y resultados sean públicos en el repositorio bajo licencia MIT, para que P4 (Eval-lab ES) pueda reutilizar hasta 20 escenarios con atribución y hash.

### Tool calling

17. Como ingeniero de evals, quiero un banco de 50 casos de tool calling que cubra las diez **Herramientas** (`hora_fecha`, `clima`, `abrir_web`, `temporizador`, `recordatorio`, `notas`, `listas`, `recuerdo`, `buscar_web` y sus acciones), para medir el contrato completo.
18. Como ingeniero de evals, quiero casos de una sola **Herramienta**, de varias en un mismo **Turno**, de sin **Herramienta** (charla), de argumentos inválidos, de error estructurado esperado (fecha pasada, URL inválida, lista duplicada), de `buscar_web` desactivada y de límite de 5 iteraciones, para cubrir camino feliz y bordes.
19. Como ingeniero de evals, quiero al menos un 20 % de los casos en inglés, para cubrir el modo bilingüe.
20. Como ingeniero de evals, quiero que el grader sea determinista: **Herramienta** esperada (conjunto y orden), argumentos válidos contra el esquema, efecto verificable (fila creada, evento emitido, resultado de la **Herramienta**) y número de pasos, para no depender de un juez LLM.
21. Como ingeniero de evals, quiero que en modo determinista el **Proveedor falso** emita las llamadas guionadas del caso y que el reporte lo declare explícitamente como **verificación del arnés y del contrato**, no como calidad del modelo.
22. Como ingeniero de evals, quiero que en modo real el modelo elija las **Herramientas** y el mismo grader mida **selección correcta**, **argumentos válidos**, **éxito**, **número de pasos**, **latencia p50/p95**, **tokens** y **costo**, global y por categoría con IC 95 % de Wilson.
23. Como revisor, quiero ver cada fallo del banco con su caso, entrada, **Herramientas** llamadas y resultado esperado, para diagnosticar sin releer el banco completo.

### Memoria

24. Como ingeniero de evals, quiero un banco de 30 escenarios de **Memoria** en siete categorías (guardar explícito 4, guardar automático 5, actualizar preferencia 5, contradecir 4, olvidar 4, aislar **Perfiles** 4, fallback sin embeddings 4), para cubrir el ciclo de vida del **Recuerdo**.
25. Como ingeniero de evals, quiero que los escenarios de guardar automático usen la extracción estructurada del **Proveedor falso** y que los explícitos usen la **Herramienta** `recuerdo` («recuerda que…», «olvida que…»).
26. Como ingeniero de evals, quiero escenarios de contradecir («vivo en Rosario» → «me mudé a Córdoba») que verifiquen que se actualiza el **Recuerdo** existente y no se duplica, y de actualizar preferencia (voz, ciudad, comida) con el mismo criterio.
27. Como ingeniero de evals, quiero escenarios de aislar **Perfiles** donde dos **Perfiles** guardan **Recuerdos** parecidos y se verifica que ninguno ve los del otro en su prompt ni en su API, con 0 contaminaciones esperadas.
28. Como ingeniero de evals, quiero escenarios de fallback sin embeddings (capacidad ausente, error del **Proveedor** o vector vacío) que verifiquen que se inyectan **Recuerdos** recientes dentro del presupuesto de tokens y que el **Turno** no falla.
29. Como ingeniero de evals, quiero métricas de exactitud por escenario y por categoría con IC 95 % de Wilson, **latencia de inyección** (recuperación + construcción del prompt) p50/p95, duplicados residuales y contaminación entre **Perfiles**.
30. Como ingeniero de evals, quiero que la **Memoria** se verifique en la base de datos real y en el prompt recibido por el **Proveedor falso**, no solo en la UI.

### Interrupción y Manos libres

31. Como ingeniero de evals, quiero un banco de escenarios de **Interrupción** y **Manos libres** con WAV etiquetados (tramos de voz, silencios, ruido, susurro o voz corta) y su expectativa (inicio de habla, fin de **Turno**, interrupción), para medir el VAD y el corte sobre audio real.
32. Como ingeniero de evals, quiero correr esos escenarios en Chromium headless contra la app real, backend real y **Proveedor falso**, reproduciendo el WAV por el micrófono falso, para no simular el runtime del navegador.
33. Como ingeniero de evals, quiero medir **falsos positivos** del VAD (se activa con silencio o ruido sin voz), **falsos negativos** (no detecta voz válida) y el error de tiempo entre el fin real de la voz y el envío del **Turno** (con **Silencio de cierre** de 900 ms y variantes 500/2000 ms), para caracterizar el detector.
34. Como ingeniero de evals, quiero medir en cada **Interrupción** si el audio se detiene, el tiempo desde el inicio del habla del **Usuario** (según el WAV) hasta que la reproducción se detiene y hasta que el backend recibe `cancel`, para cuantificar el corte.
35. Como ingeniero de evals, quiero verificar que el **Turno** interrumpido queda persistido como `interrumpido` con el texto alcanzado y que el **Turno** siguiente conserva el contexto de la **Conversación**, para asegurar que interrumpir no rompe el hilo.
36. Como ingeniero de evals, quiero que los umbrales funcionales (p. ej. ¿se detuvo sí/no?, ¿se conservó el contexto sí/no?) sean deterministas y que los tiempos se reporten como p50/p95 con las condiciones del entorno (Chromium headless, máquina, N).
37. Como desarrollador, quiero pruebas unitarias del VAD puro (`evaluarVad`) con secuencias etiquetadas de probabilidad para cubrir bordes del **Silencio de cierre**, habla mínima y pre-roll, además de los escenarios de navegador.

### Latencia y costo

38. Como ingeniero de evals, quiero un conjunto fijo de **Turnos** de medición (sin herramienta, con una herramienta, con varias frases TTS, interrumpido y fallido) ejecutado N veces con **Proveedor falso**, para publicar tiempo a primer audio y p50/p95 por etapa del overhead propio.
39. Como ingeniero de evals, quiero el mismo conjunto en modo real (Go o Console), para separar latencia del modelo de la del pipeline.
40. Como ingeniero de evals, quiero el costo por **Turno** calculado con una tabla de precios versionada (fecha y fuente) y "no disponible" si falta el precio o el uso, para no inventar costos.
41. Como lector, quiero tasa de error (turnos fallidos / intentos), número de intentos, mediana y p95 de tiempo a primer audio, STT, LLM y TTS, y costo medio por **Turno**, con las condiciones y el modo.
42. Como lector, quiero que las cifras del **README** y de `docs/evaluacion-voz.md` salgan de los JSON crudos versionados y que se pueda regenerar el reporte con un comando.

### Trazas OTel GenAI

43. Como desarrollador, quiero instrumentación OpenTelemetry opt-in (extra `[otel]`) que sin endpoint configurado sea no-op y no agregue dependencias duras en runtime, para no afectar CI ni el despliegue.
44. Como desarrollador, quiero un span raíz por **Turno** (`invoke_agent`) con `gen_ai.conversation.id` real (UUID de **Conversación**) y atributos de estado (`completado`, `interrumpido`, `fallido`) y `error.type` cuando aplique.
45. Como desarrollador, quiero spans hijos para STT, cada llamada al LLM (streaming por paso, resumen rodante, extracción) con `gen_ai.operation.name`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`/`output_tokens`, `gen_ai.response.finish_reasons` y `error.type`, para ver modelo, tokens y duración por llamada.
46. Como desarrollador, quiero un span por **Herramienta** (`execute_tool`) con nombre, `call.id`, resultado (`ok`/error) y duración; y spans para cada síntesis TTS (voz, caracteres, duración) y para STT (modelo, duración, bytes de audio), documentando si el estándar GenAI v0.1.0 cubre o no audio.
47. Como desarrollador, quiero spans de **Memoria**: recuperación e inyección (número de **Recuerdos**, top-k, fallback sí/no) y extracción en segundo plano (con la llamada estructurada como hija), enlazada al **Turno** que la originó.
48. Como responsable de privacidad, quiero que por defecto ninguna traza contenga texto de conversación, **Recuerdos**, audio ni **Clave**, y que la captura de contenido sea opt-in explícita y apagada por defecto.
49. Como desarrollador, quiero exportar por OTLP (HTTP/protobuf) a un colector configurable por variables estándar (`OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_SERVICE_NAME`), con flush al apagar, y un perfil Compose opcional con colector + Jaeger para ver la traza localmente.
50. Como lector, quiero una traza de ejemplo sanitizada (JSON y captura PNG) generada por un script reproducible con **Proveedor falso**, y la versión del estándar citada (semconv-genai v0.1.0) con la lista de huecos.
51. Como integrante de P5, quiero que los huecos del estándar detectados (STT, TTS, memoria, interrupción) queden documentados como candidatos a contribución, sin publicar nada.

### README, portafolio y cierre

52. Como reclutador, quiero ver en la primera pantalla del **README** (ES) y de su versión inglesa (EN) una tabla de resultados con N, resultado y condiciones, y tres límites honestos, para decidir en un minuto.
53. Como reclutador, quiero que el vídeo de muestra siga arriba, con subtítulos, y que el **README** explique qué prueba y qué NO prueba la suite.
54. Como lector, quiero que la tabla de resultados se genere desde los JSON crudos entre marcadores y que un test falle si el **README** y los JSON se desincronizan.
55. Como lector, quiero que `README.en.md` sea la versión inglesa completa enlazada desde `README.md` y viceversa, con enlaces y secciones equivalentes.
56. Como desarrollador, quiero que la prueba de documentación valide enlaces en ambos idiomas, los ADRs (0008 y 0009), el glosario actualizado y la ausencia de métricas escritas a mano sin respaldo.
57. Como reclutador, quiero un borrador de write-up en español ("Cómo medí barge-in y latencia en mi asistente de voz") con resumen en inglés en el repo, listo para publicar cuando el owner lo apruebe.

### Deploy-ready

58. Como propietario, quiero un smoke test local reproducible que levante el stack de producción (PostgreSQL + pgvector, backend, frontend Nginx y Caddy con el Caddyfile real) con un **Proveedor falso** y un dominio local HTTP, y compruebe `/`, `/api/health`, `/api/ready`, cabeceras de seguridad, modo servidor (`clave_origen=servidor`, `/api/provider/validate` → 403) y un **Turno** por WebSocket sin **Clave** del visitante.
59. Como propietario, quiero que el smoke valide también `docker-compose.prod.yml` y `.env.production.example` con `docker compose config`, y que cualquier ajuste necesario quede en el repositorio.
60. Como propietario, quiero un runbook de activación final en `docs/deploy.md` (resumen de pasos, valores que se capturan, verificación y rollback) y un wizard interactivo que guíe la compra en DonWeb, la clave de OpenCode Console, DNS, firewall, `.env.production` y secretos de GitHub; el wizard se valida estáticamente y **no se ejecuta** en Fase B.
61. Como propietario, quiero que las variables OTel opcionales queden documentadas y disponibles en `.env.production.example`/compose sin activarse por defecto.
62. Como propietario, quiero un checklist final de deploy-ready que distinga lo verificado en local de lo que requiere servicios pagos (DonWeb, dominio, créditos Console), sin marcar como hecho lo pendiente.

### Transparencia y reglas del programa

63. Como lector, quiero que cada tabla diga modo (determinista / Go / Console), fecha, commit, N y limitaciones, para distinguir verificación del arnés de calidad del modelo.
64. Como responsable del programa, quiero que ninguna corrida real se ejecute sin clave/créditos disponibles y que, si faltan, el entregable incluya comando reproducible y estado pendiente explícito.
65. Como responsable del programa, quiero que ni claves ni audio ni PII aparezcan en bancos, resultados, trazas o logs.
66. Como mantenedor, quiero que los tickets 09–13 del tracker anterior sigan congelados como backlog y que esta iteración no agregue features de producto.

## Implementation Decisions

### 1. Alcance y principios

- **Sin features nuevas de producto**: no se tocan herramientas, UI, pipeline de voz ni despliegue funcional salvo la instrumentación mínima necesaria (métricas por etapa, captura de uso) y ajustes que el smoke de producción revele.
- **Un solo arnés de backend** (paquete Python dentro del backend, ejecutable por CLI) que maneja el backend real a través de su contrato WebSocket/REST contra PostgreSQL real y el **Proveedor falso**; más un **arnés de navegador** Playwright para **Interrupción** y **Manos libres**. Ambos escriben resultados con el mismo esquema de reporte.
- **Bancos como contrato**: JSON versionados, con `schema_version`, `id` estable por caso, categoría, enunciado, expectativas, guion del **Proveedor falso** (solo para modo determinista) y manifiesto con SHA-256. Licencia MIT del repositorio; reutilizables por P4 con atribución y hash.
- **Verdad incómoda**: en modo determinista el **Proveedor falso** emite las llamadas guionadas; la métrica de selección de **Herramienta** en ese modo valida el arnés y el contrato, no la calidad de un modelo. Los números de calidad del modelo solo se publican de corridas reales y se etiquetan como tales.

### 2. Medición por etapa y uso

- Un objeto de **métricas del Turno** acompaña al **Turno** durante su procesamiento (sin cambiar el protocolo WebSocket público): marcas de tiempo monótonas (`t_audio_recibido`, `t_stt_fin`, `t_contexto_fin`, `t_primer_delta_llm`, `t_tts_inicio`, `t_primer_audio`, `t_fin`), duración por **Herramienta**, número de pasos del bucle, uso acumulado (tokens de entrada/salida por llamada y desglose por operación: chat, resumen, extracción, embeddings, STT, TTS si el **Proveedor** reporta), estado y código de error.
- Al cerrar el **Turno** se emite una línea de log JSON `turn_metrics` con esos metadatos (sin contenido). El arnés puede consumir esa línea (o un colector en memoria inyectado) sin leer la base de datos para tiempos.
- **Uso**: el chat en streaming se pide con inclusión de uso (`stream_options.include_usage` o equivalente compatible); las respuestas estructuradas y embeddings ya devuelven uso. Si el **Proveedor** no devuelve uso, el campo queda en `null` y el costo se reporta "no disponible".
- **Proveedor falso**: se amplía para reportar `usage` determinista en streaming (último chunk) y en respuestas estructuradas, con valores configurables por caso (por defecto derivados de una estimación fija y documentada, nunca aleatorios), y para conservar en su registro las peticiones con sus parámetros de uso y herramientas ofrecidas.
- **Tasa de error**: turnos `fallido` / turnos intentados; interrupciones cuentan como estado propio, no como error.

### 3. Arnés de evals de backend

- **Modos**: `fake` (por defecto; todo el **Proveedor** es falso, sin red, semilla fija), `opencode-go` (chat y embeddings reales contra OpenCode Go con `OPENCODE_API_KEY`; STT y TTS los sirve el **Proveedor falso** de forma determinista) y `opencode-console` (todo real con créditos Console; incluye audio). El modo `opencode-go` usa un **Proveedor puente**: mismo contrato OpenAI, enruta chat/embeddings al upstream real y audio al falso local. La clave se lee de entorno o de `.env.local` del hub; nunca se imprime ni se guarda en resultados.
- **Presupuesto**: cada corrida real declara `presupuesto_max_usd`; antes de cada llamada se estima el peor costo con la tabla de precios y se aborta la corrida si excedería el tope. Los resultados registran consumo estimado y tokens.
- **Aislamiento**: cada corrida crea **Perfiles** y **Conversaciones** nuevas con UUID; puede limpiar o usar una base de datos de pruebas; nunca toca datos de demo.
- **Bancos**:
  - `tool_calling`: 50 casos (≥ 20 % en inglés), 10 categorías de **Herramienta** más multi-paso, sin herramienta, argumento inválido, error esperado, búsqueda web desactivada y límite de iteraciones.
  - `memoria`: 30 escenarios en las siete categorías ya enumeradas.
  - `interrupcion`: escenarios de **Manos libres** e **Interrupción** con referencias a WAV etiquetados y expectativas.
  - `latencia`: conjunto fijo de **Turnos** (sin herramienta, una herramienta, varias frases TTS, interrumpido, fallido) con N repeticiones.
- **Graders deterministas**: conjunto y orden de **Herramientas** esperadas, validez de argumentos contra el esquema de la **Herramienta**, efecto observable (fila en base de datos, evento `browser.action`/`web.sources`, resultado de la **Herramienta**), pasos máximos, estado del **Turno** y texto/ausencia de texto esperados. Para **Memoria**: estado final de **Recuerdos** del **Perfil**, bloque de **Recuerdos** presente en el prompt enviado al **Proveedor** y ausencia de **Recuerdos** de otro **Perfil**.
- **Estadística**: proporciones con IC 95 % de Wilson (N y aciertos por categoría y global); latencias con mediana y p95 (por etapa y tiempo a primer audio); costo medio por **Turno**; tasa de error. Sin tests de significancia ni comparaciones que los datos no soporten.
- **Resultados crudos**: un JSON por corrida en el repositorio (modo, fecha, commit, banco y hashes, modelos, N, configuración, presupuesto, métricas agregadas y por caso) y un generador que produce las tablas Markdown de `docs/evaluacion-voz.md` y del **README**.
- **Corrida real sin clave/créditos**: si falta `OPENCODE_API_KEY` o créditos Console, el ticket entrega el modo implementado, probado con un upstream simulado local (pruebas de contrato) y el estado "pendiente de clave OpenCode Go" / "pendiente de créditos OpenCode Console"; nunca se simulan números reales.

### 4. Arnés de Interrupción y Manos libres

- **WAV etiquetados** en el repositorio (voz sintetizada en español/inglés y tonos/ruido generados, sin PII), cada uno con un JSON de etiquetas (intervalos de voz, silencios, tipo de escenario). Se reutilizan los dos WAV existentes (manos libres e interrupción) y se agregan los necesarios para silencio puro, ruido sin voz, voz corta, y **Silencio de cierre** 500/900/2000 ms.
- **Ejecución**: Playwright en Chromium headless con micrófono falso (`--use-file-for-fake-audio-capture`), app compilada, backend real y **Proveedor falso** guionizado por el arnés; cada escenario registra marcas de tiempo del navegador (`performance.now`) y del backend (log `turn`/`turn_metrics`, eventos WS) y guarda un resultado por escenario.
- **Métricas**:
  - VAD: falsos positivos (activación con silencio/ruido), falsos negativos (voz válida no detectada), error de tiempo de detección de inicio y de envío tras el fin de voz.
  - **Interrupción**: se dispara sí/no, tiempo desde el inicio de voz del segundo tramo (etiqueta del WAV) hasta que la reproducción se detiene en el cliente y hasta que el backend persiste/recibe `cancel`; estado del **Turno** (`interrumpido`), texto alcanzado conservado y contexto del **Turno** siguiente (el prompt del siguiente **Turno** incluye el **Turno** interrumpido y la respuesta nueva usa ese contexto).
- **Pruebas unitarias** del VAD puro con secuencias de probabilidad etiquetadas para bordes (mínimo de habla, cierre, reanudación, pre-roll).
- **Condiciones**: los tiempos del arnés de navegador son cotas propias del entorno headless y se reportan con esa etiqueta, N y máquina; los criterios funcionales (detuvo, conservó contexto) son binarios y estables.

### 5. Trazas OTel GenAI

- **Extra opcional `[otel]`** con SDK y exportador OTLP HTTP; sin `OTEL_EXPORTER_OTLP_ENDPOINT` (o con OTel deshabilitado) la instrumentación es no-op y no importa el SDK. Variables estándar OTel (`OTEL_SERVICE_NAME`, `OTEL_EXPORTER_OTLP_ENDPOINT`, `OTEL_EXPORTER_OTLP_PROTOCOL=http/protobuf`) más configuración de Vox para habilitar trazas si se desea. Se documenta en `.env.example`, `.env.production.example` (comentado, apagado) y `docs/deploy.md`.
- **Árbol de spans por Turno** (nombres y atributos definitivos se fijan en los tests contra la versión citada del estándar):
  - Raíz `invoke_agent Vox`: `gen_ai.operation.name=invoke_agent`, `gen_ai.agent.name=vox`, `gen_ai.provider.name`, `gen_ai.conversation.id` (UUID real de la **Conversación**), atributos propios `vox.turno_id`, `vox.idioma`, `vox.turn.status`, y `error.type` si falla.
  - `transcribe` (STT): modelo, duración, mime, bytes, `error.type`. Si semconv-genai v0.1.0 no define operación de transcripción, se usa un span propio con nombre estable y se anota el hueco.
  - `gen_ai.client.inference` por llamada al modelo (chat en streaming por paso, resumen rodante, extracción estructurada): `gen_ai.operation.name=chat`, `gen_ai.provider.name`, `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.response.finish_reasons`, `error.type`; `gen_ai.conversation.id` cuando hay **Conversación** real.
  - `execute_tool {herramienta}` por **Herramienta**: `gen_ai.operation.name=execute_tool`, `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type=function`, resultado ok/error, `error.type` con el código de la **Herramienta**.
  - Síntesis TTS por frase: voz, idioma, caracteres o duración, `error.type`; hueco documentado si el estándar no lo cubre.
  - **Memoria**: `recuperar` (top-k, nº de **Recuerdos** inyectados, fallback sí/no, duración), `extraer` (hijo del **Turno** que la originó, con la llamada `gen_ai.client.inference` estructurada como hija), y `embeddings` cuando aplique.
- **Privacidad por defecto**: sin contenido de conversación, **Recuerdos**, audio ni **Clave** en atributos, eventos o nombres de span. La captura de contenido es opt-in explícita (variable apagada por defecto) y se alinea con `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT=NO_CONTENT`. Los atributos propios de Vox usan prefijo `vox.` y se listan en el ADR.
- **Export y flush**: procesador batch y apagado ordenado en el lifespan de la aplicación; resource con `service.name` (por defecto `vox-backend`) y `service.version`. Los logs JSON siguen siendo la fuente de verdad de métricas propias; las trazas agregan diagnóstico por etapa.
- **Traza de ejemplo**: script reproducible con **Proveedor falso** que ejecuta un **Turno** con una **Herramienta** y **Memoria** y guarda el OTLP JSON sanitizado más una captura PNG generada desde ese JSON (sin requerir servicios externos). Perfil Compose opcional con colector OTel + Jaeger para inspección local.
- **Versión del estándar**: semconv-genai **v0.1.0** (21/11/2026), documentada con commit/URL y lista de huecos (audio STT/TTS, memoria, interrupción, extracción) como candidatos para P5.

### 6. Reporte, README y ADRs

- `docs/evaluacion-voz.md`: problema, método, bancos y hashes, condiciones por corrida (modo, fecha, commit, modelos, N, máquina), tablas de resultados por suite con IC, límites (qué prueba y qué no: falso vs real, audio simulado vs real, overhead propio vs red), fallos analizados y comandos de reproducción.
- **README**: `README.md` (ES) y `README.en.md` (EN) con enlace cruzado; arriba: descripción de una línea, vídeo, tabla de resultados (generada entre marcadores desde JSON) y tres límites; luego qué es, demo, cómo se evalúa, arquitectura, quick start, tests/CI/observabilidad, límites y próximos pasos, documentación. Se puede mover detalle extenso a `docs/` para que la primera pantalla quede legible en ambos idiomas.
- `backend/tests/test_documentacion.py` se amplía: enlaces válidos en ambos README, ADRs 0008 y 0009 enlazados, tabla de resultados idéntica a la generada desde JSON, cifras trazables, versión del vídeo y subtítulos.
- **ADRs**: `0008-evaluacion-de-voz-con-proveedor-falso-y-corridas-reales.md` (bancos abiertos, falso por defecto, verdad sobre el modo determinista, métricas/IC, costo) y `0009-otel-genai-opt-in.md` (spans, atributos propios, versión del estándar, privacidad, no-op por defecto). `GLOSSARY.md` incorpora los términos nuevos (Evaluación de voz, Escenario, Corrida determinista, Corrida real, Traza GenAI) sin detalles de implementación.
- **Write-up** en `docs/writeup-evals-voz.md` (ES ~800–1.200 palabras + resumen EN), sin publicar.

### 7. Deploy-ready

- **Smoke local de producción**: script reproducible que valida `docker compose --env-file .env.production.example -f docker-compose.prod.yml config`, levanta el stack real de producción en local con un override de smoke (Caddy en HTTP local sobre el Caddyfile real parametrizado por `DOMAIN`, base de datos migrada, backend en modo servidor con **Proveedor falso** alcanzable como upstream y una `OPENAI_API_KEY` ficticia, frontend Nginx) y verifica `/`, `/api/health`, `/api/ready`, cabeceras de seguridad, `/api/provider/defaults` con `clave_origen=servidor`, `POST /api/provider/validate` → 403 y un **Turno** completo por WebSocket (y su texto/respuesta) sin que el visitante aporte **Clave**. Limpia contenedores, redes y volúmenes del proyecto de smoke al terminar.
- **Runbook + wizard**: `docs/deploy.md` se completa con el resultado del smoke local y un runbook de activación ordenado; el wizard de activación (script bash interactivo con etapas: compra DonWeb, DNS, firewall, SSH, `.env.production`, OpenCode Console, secretos/variables de GitHub Actions, verificación) se valida con `bash -n`, no se ejecuta y queda documentado como paso humano.
- **Pendiente de activación** (no se marca como hecho): contratar DonWeb, dominio, créditos Console, DNS, secretos, deploy real, smoke público y URL pública.

### 8. Entregables y responsabilidades

- P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios de los bancos de tool calling y **Memoria** de Vox, publicados en este repositorio bajo MIT con manifiesto y hash; la confirmación formal de P2 se registra al publicarse los bancos (tickets 03 y 04).
- P5 puede tomar los huecos del estándar OTel documentados en el ADR 0009 como candidatos de contribución; P2 no publica nada upstream.

## Testing Decisions

**Qué hace buena a una prueba**: verifica comportamiento observable en costuras públicas (eventos WebSocket, payloads HTTP, filas en base de datos, prompts recibidos por el **Proveedor falso**, spans exportados a memoria, tabla generada desde JSON) y no detalles internos. Determinista por defecto, sin red; las pruebas que necesitan navegador usan Playwright con WAV fijos; las de OTel usan `InMemorySpanExporter` con un proveedor de trazas propio (sin tocar el proveedor global).

**Seams acordados** (se prueban en estos puntos, no se agregan otros salvo necesidad justificada):

1. **Contrato WebSocket/REST del backend con el Proveedor falso** (costura existente, prior art: `tests/test_conversation_ws.py`, `test_herramientas_ws.py`, `test_memoria_ws.py`): el arnés maneja el backend real contra PostgreSQL real y el **Proveedor falso**; los bancos y graders se prueban de punta a punta por aquí.
2. **Línea de métricas del Turno** (log JSON `turn_metrics`) y registro de uso del **Proveedor**: se prueba con **Turnos** completados, interrumpidos, con herramienta y fallidos; nunca contiene contenido ni **Clave**.
3. **Proveedor falso ampliado** (uso determinista y modo puente para Go): pruebas de contrato que verifican que el puente reenvía chat/embeddings al upstream simulado y mantiene audio falso; nunca se llama a un upstream real en tests.
4. **VAD puro y controlador de conversación** (costura existente, prior art: `vad.test.ts`, `conversacion.test.ts`, `useConversacion.manosLibres.test.tsx`): secuencias etiquetadas de probabilidad y eventos; bordes de **Silencio de cierre**, habla mínima y pre-roll.
5. **Navegador real (Playwright) con micrófono falso y Proveedor falso** (costura existente, prior art: `manos-libres-vad.spec.ts`): escenarios de **Interrupción** y **Manos libres**; lo funcional es binario y los tiempos se reportan con condiciones.
6. **Instrumentación OTel** con exportador en memoria: árbol de spans, atributos `gen_ai.*`, `error.type` en fallos, propagación al resumen y a la extracción en segundo plano, no-op sin endpoint y ausencia de contenido/**Clave** por defecto.
7. **Generador de reporte y documentación**: JSON crudos → tablas Markdown; test que compara la tabla del **README** con la generada y valida enlaces en ES/EN, ADRs y versión del estándar citada.
8. **Stack de producción en local**: smoke reproducible sobre `docker-compose.prod.yml` real con override de smoke; valida compose, Caddy, Nginx, backend en modo servidor, salud y un **Turno**.
9. **Regresión**: los 288 tests de backend, 119 de frontend y 15 E2E actuales siguen en verde, más los nuevos; CI ejecuta las evals deterministas.

## Out of Scope

- Features nuevas de producto (notas/listas/avisos ya existentes, tickets 09–13 congelados como backlog, sin cambios de UI ni de protocolo salvo lo mínimo para métricas internas).
- STT/TTS reales sin créditos: la corrida completa con audio real es opcional y queda pendiente de créditos Console; no bloquea deploy-ready.
- Juez LLM para tool calling o **Memoria** (los verificadores son deterministas); no se introduce calibración humana en esta iteración.
- Fine-tuning, modelos locales de chat, MCP, WebRTC, telefonía.
- Activar el despliegue real, comprar servicios, publicar el write-up o abrir contribuciones upstream (requieren OK del owner, ADR 0004/0005).
- Re-grabar el vídeo de muestra (existe; una decisión del owner si quiere un addendum).
- Cambiar la arquitectura de proveedor único compatible con OpenAI más allá del **Proveedor puente** del arnés.
- Evaluar latencia de red de proveedores de forma comparativa entre modelos (solo se mide el modelo configurado por corrida).

## Further Notes

- **Estado de partida verificado (21/12/2026)**: `main` en `40acdeb` (sincronizado con `origin/main` tras publicar los tickets 01–15 y el despliegue DonWeb); backend 288 tests, frontend 119 tests en 18 archivos, E2E 15, Ruff/mypy/ESLint/tsc/build y `docker compose config` en verde. No existe OTel ni medición por etapa; no hay `README.en.md`, ni script de smoke local, ni CLI de evals.
- **Entorno**: no hay `OPENCODE_API_KEY` ni `.env.local` en el hub al cerrar Fase A; no hay créditos Console. Docker Desktop disponible (los tests de backend requieren PostgreSQL con pgvector en el puerto 5433 o `DATABASE_URL`).
- **Decisiones pendientes del owner**: ver el resumen de Fase A (`workstreams/p2-vox/fase-a.md`): clave OpenCode Go para corridas reales de chat, créditos Console para audio real, publicación del write-up, eventual addendum de vídeo.
- **Orden sugerido de Fase B**: 01 → 02 → (03, 04, 05, 08 en paralelo) → (06, 07, 09) → 10 → (11 en paralelo desde el inicio) → 12 → 13; 14 cuando existan créditos.
