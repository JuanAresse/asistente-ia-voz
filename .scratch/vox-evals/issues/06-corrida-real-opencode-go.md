# 06: Corrida real con OpenCode Go (modo puente: chat y embeddings reales, audio falso)

**What to build:** El modo `opencode-go` del arnés para medir selección de **Herramienta**, argumentos, éxito, pasos, latencia y tokens con un modelo real de OpenCode Go (`deepseek-v4.1-flash`) y embeddings reales, manteniendo STT y TTS con el **Proveedor falso** determinista (Go no cubre audio), con presupuesto máximo por corrida y clave nunca expuesta.

**Blocked by:** 03 — Banco y eval de tool calling (50 casos); 04 — Banco y eval de memoria (30 escenarios)

**Status:** ready-for-agent

- [ ] Modo `opencode-go` en el arnés: un **Proveedor puente** con el mismo contrato compatible con OpenAI enruta chat (streaming y estructurado) y embeddings al upstream real de OpenCode Go y sirve STT/TTS desde el **Proveedor falso** (transcripción = enunciado del caso, audio determinista).
- [ ] La clave se lee de `OPENCODE_API_KEY` en el entorno o en `.env.local` del hub; nunca se imprime, no aparece en logs, resultados crudos ni mensajes de error, y su ausencia produce un mensaje claro con estado "pendiente de clave OpenCode Go".
- [ ] Presupuesto máximo por corrida (argumento o configuración) con estimación previa usando una tabla de precios versionada (fecha y fuente); el arnés aborta antes de excederlo; el resultado registra modelo, tokens por llamada, consumo estimado y si algún precio o uso faltó ("no disponible").
- [ ] Pruebas de contrato sin red: el modo puente se prueba contra un upstream simulado local (reenvía chat/embeddings, mantiene audio falso, no filtra la clave); ninguna prueba ni job de CI llama a OpenCode Go.
- [ ] Corrida real acotada (tool calling completo y **Memoria**, con repeticiones si el presupuesto lo permite): si hay clave y cupo, se ejecuta y se guardan resultados crudos JSON y tablas; si no, se entregan el comando exacto y el estado "pendiente de clave OpenCode Go" sin cifras inventadas.
- [ ] El reporte separa claramente los resultados reales de los deterministas, con modelo, fecha, commit, N, repeticiones y presupuesto.
