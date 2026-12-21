# 01: Medición por etapa del Turno y uso del Proveedor

**What to build:** Cada **Turno** —completado, interrumpido o fallido— deja una línea JSON de métricas con marcas de tiempo monótonas por etapa y el uso reportado por el **Proveedor**, sin contenido ni **Clave**. El **Proveedor falso** reporta uso determinista y configurable para que las evals de latencia, costo y las trazas OTel tengan una fuente única y comprobable.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Cada **Turno** emite una línea JSON de métricas (p. ej. `turn_metrics`) con marcas de tiempo de: recepción del audio, fin de STT, fin de contexto (recuperación de **Memoria** + prompt), primer delta del LLM, inicio y fin de cada **Herramienta**, primera síntesis TTS lista, primer audio emitido y fin; duraciones derivadas y tolerancia a etapas ausentes según el caso.
- [ ] Incluye estado del **Turno**, código de error, número de pasos del bucle de **Herramientas**, número de **Recuerdos** inyectados y modo de recuperación (vectorial o fallback), sin texto de conversación.
- [ ] Captura el uso (tokens de entrada/salida) por llamada cuando el **Proveedor** lo reporta: chat en streaming (solicitando inclusión de uso), respuestas estructuradas, embeddings, y STT/TTS si lo reportan; cuando no lo reporta, queda `no disponible` (nunca un número inventado).
- [ ] El **Proveedor falso** emite `usage` determinista y configurable en streaming y en respuestas no streaming, con valores por defecto documentados; su registro de peticiones conserva las **Herramientas** ofrecidas.
- [ ] Pruebas: **Turno** normal, con **Herramienta**, interrumpido, fallido y con **Proveedor** sin uso; una prueba verifica que la línea de métricas y los logs no contienen **Clave**, texto del **Usuario**, texto de Vox, contenido de **Recuerdos**, audio ni vectores.
- [ ] Sin cambios en el protocolo WebSocket público ni en el comportamiento visible; `ruff`, `ruff format --check`, `mypy` y `pytest` verdes (los 288 tests previos siguen pasando).
