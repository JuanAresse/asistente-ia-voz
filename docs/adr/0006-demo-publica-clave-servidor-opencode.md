# Demo pública con clave del servidor en OpenCode Console

**Supera a [ADR 0002](0002-sin-modo-demo-byok.md)** en lo relativo a la demo pública.

La instancia pública de **Vox** debe poder probarse con solo abrir la URL: el propietario configura una **Clave** de servidor y el visitante no aporta ninguna. Decidimos usar **OpenCode Console en modo créditos (pago por uso)** como **Proveedor** compatible con OpenAI: `OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1`, una clave de servicio `oc_sk_...` con permisos «Models only» y presupuesto acotado, y búsqueda web con `WEB_SEARCH_PROVIDER=opencode` (`POST https://opencode.ai/console/api/websearch`, 0,01 USD por búsqueda). Configuración inicial recomendada: `deepseek-v4.1-flash` (chat con herramientas y salida estructurada), `whisper-large-v3-turbo` (STT), `kokoro-82m` (TTS con voces `ef_dora`/`af_heart`) y `text-embedding-3-small` (embeddings). **BYOK** se conserva para autoalojamiento sin `OPENAI_API_KEY` y para quien prefiera usar su propia **Clave**.

## Considered Options

- **OpenAI directo**: requería menos adaptaciones porque `buscar_web` ya usa la herramienta nativa `web_search`, pero el propietario prefirió centralizar el gasto en créditos de OpenCode Console y aprovechar modelos abiertos más económicos.
- **Suscripción OpenCode Go**: descartada para la demo pública porque está orientada a agentes de código, monitoriza el abuso, no incluye STT/TTS y exige tráfico y cabeceras de agente de código. Se usan **créditos Console**, que sí cubren chat, embeddings, audio y búsqueda web.
- **Mantener solo BYOK**: obliga a cada visitante a conseguir y pegar una **Clave**; demasiada fricción para un reclutador. Se conserva como alternativa si el servidor no define clave.

## Consequences

- El visitante no introduce ninguna **Clave**; **Ajustes** muestra el Proveedor del servidor en solo lectura y `POST /api/provider/validate` queda bloqueado en modo servidor para no validar otros proveedores desde un host público.
- La **Clave** vive solo en `.env.production` del servidor (con permisos `600`), nunca en el repositorio ni en GitHub; el backend la usa en memoria, la redacta en logs, errores y eventos, y las peticiones del modo servidor llevan la cabecera `x-opencode-session` estable para enrutado y caché de OpenCode.
- La búsqueda web usa la API HTTP de Console en lugar de la herramienta nativa de la Responses API: devuelve hasta 8 resultados con título, URL y extracto acotado a 1.000 caracteres para controlar el contexto y el coste; los errores `401/402/403/429/5xx` se mapean a códigos estables sin romper el **Turno**. `WEB_SEARCH_PROVIDER=none` la desactiva.
- El coste es variable para el propietario: requiere créditos Console, un límite de gasto/presupuesto en OpenCode Console y límites de tasa endurecidos en `docker-compose.prod.yml` (30 **Turnos** y 12 conexiones WebSocket por minuto e IP). Si se agotan los créditos, los **Turnos** fallan con `sin_saldo` sin romper la app. El host pasa a DonWeb según el [ADR 0007](0007-despliegue-donweb-docker.md).
- Cambiar de modelos, voces o proveedor dentro del catálogo compatible con OpenAI es solo configuración por entorno (`DEFAULT_*`, `OPENAI_BASE_URL`); no hay migración de datos.
