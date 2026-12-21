# Evaluación de voz con Proveedor falso por defecto y corridas reales etiquetadas

Para publicar números de **Vox** que un reclutador técnico pueda auditar y reproducir, las evals necesitan bancos versionados, condiciones explícitas y límites honestos. Decidimos evaluar el backend real (WebSocket y REST contra PostgreSQL con pgvector) con bancos JSON abiertos, **Proveedor falso** determinista por defecto y corridas reales opcionales claramente etiquetadas.

## Decisión

- **Bancos abiertos con manifiesto**: cada banco es un JSON versionado (`schema_version`, `banco`, `version`, `descripcion`, `casos` y `manifiesto`) bajo licencia MIT del repositorio. El manifiesto embebido guarda el algoritmo (`sha256`), el hash SHA-256 del JSON canónico del banco sin el propio manifiesto (claves ordenadas, sin espacios, UTF-8), el número de **Escenarios** y las categorías ordenadas. Un validador offline comprueba esquema, ids únicos, **Herramientas** existentes en el registro, consistencia entre expectativa y guion del **Proveedor falso**, expectativas no vacías y hash del manifiesto. P4 (Eval-lab ES) puede reutilizar hasta 20 escenarios con atribución y hash.
- **Proveedor falso por defecto**: el modo `fake` usa semilla fija, no hace llamadas de red externas y recorre el backend real con el **Proveedor falso** en proceso y PostgreSQL real; cada caso estrena **Perfil** y **Conversación**. Es el modo de CI y de reproducibilidad.
- **Qué prueba y qué no el modo determinista**: en modo `fake` el **Proveedor falso** emite las llamadas guionizadas del **Escenario**. Por eso verifica el arnés, el contrato WebSocket/REST, la ejecución de **Herramientas**, el grader determinista, la persistencia y las métricas; **no** mide la calidad de selección de **Herramientas** de un modelo, ni la red, ni STT/TTS reales, ni la calidad de las respuestas. Las tablas y resultados lo etiquetan como `fake (determinista)`.
- **Corridas reales etiquetadas**: los modos `opencode-go` (chat y embeddings reales, audio simulado determinista) y `opencode-console` (audio real cuando haya créditos) se registran con modo, modelos, fecha, commit, N, repeticiones y presupuesto máximo. La **Clave** se lee del entorno y nunca aparece en bancos, resultados, tablas ni logs. Si falta clave o créditos, el entregable publica "pendiente de clave OpenCode Go" o "pendiente de créditos OpenCode Console" con el comando reproducible, sin cifras simuladas.
- **Fallos separados de aciertos**: un fallo del **Proveedor** (`turn.failed` o modo de error del **Proveedor falso**) se registra como `error` de ejecución del caso y se cuenta en la tasa de error; un incumplimiento de la expectativa es un fallo del caso (`passed: false`) con errores descriptivos. Un caso con error de ejecución nunca cuenta como acierto.
- **Métricas**: exactitud global y por categoría con intervalo de confianza de Wilson al 95 % (`z = 1.959963984540054`, redondeado a 4 decimales); latencias con p50 y p95 por percentil nearest-rank (`rango = ceil(p/100 · n)`); pasos medios; tokens del uso reportado por el **Proveedor**; tasa de error (casos con error de ejecución / intentos). Sin tests de significancia ni comparaciones que los datos no soporten.
- **Costo solo con uso y precio verificados**: el costo por **Turno** se calcula únicamente cuando el **Proveedor** reporta uso y existe una tabla de precios versionada con fecha y fuente. Si falta el uso o el precio, el resultado guarda `costo_usd: null` y las tablas muestran "no disponible"; nunca se estiman tarifas aproximadas.
- **Resultados crudos versionados**: cada corrida escribe un JSON con `schema_version`, fecha, commit, modo, proveedor/modelos, banco (id, versión, SHA-256, N), configuración, resumen global, resumen por categoría y resultado por caso; las tablas Markdown se generan desde esos JSON. Los resultados no contienen **Clave**, audio, texto de conversación ni datos sensibles.

## Considered Options

- **Juez LLM para tool calling y Memoria**: más flexible, pero no determinista, con costo por evaluación y difícil de auditar. Se descartó: los verificadores son deterministas (eventos, argumentos contra esquema, resultados, filas vía API, estado del **Turno**).
- **Probar solo funciones internas con mocks**: rápido, pero no demostraría que el sistema real (WebSocket, REST, PostgreSQL, **Proveedor falso**) funciona. Se descartó: el arnés recorre el backend real.
- **Evaluar solo con modelos reales**: más representativo de la calidad, pero depende de claves, créditos y red, y no es reproducible en CI. Se descartó como modo por defecto; las corridas reales se conservan como modo explícito y etiquetado.
- **Estimar el costo con tarifas genéricas**: da cifras atractivas pero no verificables. Se descartó a favor de "no disponible" hasta tener uso y precios confirmados.
- **Manifiesto en archivo aparte**: obliga a mantener dos archivos sincronizados. Se prefirió el manifiesto embebido en cada banco, verificable offline y recalculable por CLI.

## Consequences

- El CI valida los bancos offline y ejecuta el tracer bullet determinista sin red externa ni claves.
- Los números publicados en el README y en `docs/evaluacion-voz.md` deben salir de los JSON crudos versionados y poder regenerarse con el generador de tablas.
- Un resultado en modo `fake` demuestra contrato, arnés y reproducibilidad; cualquier afirmación sobre la calidad de un modelo exige una corrida real con su modo, fecha, commit y N.
- Los bancos y resultados son públicos bajo licencia MIT; la reutilización externa debe citar el repositorio y el hash del manifiesto.
- El esquema de bancos queda preparado para `tool_calling`, `memoria`, `interrupcion` y `latencia`, y el de resultados es común al arnés de backend y al de navegador.
