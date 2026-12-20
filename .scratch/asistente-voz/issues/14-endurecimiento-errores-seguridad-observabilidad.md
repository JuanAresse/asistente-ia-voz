# 14: Endurecimiento: errores, reconexión, seguridad y observabilidad

**What to build:** Ante fallos reales (clave inválida o sin saldo a mitad de sesión, límite de velocidad, tiempo agotado, caída del WebSocket, corte a mitad de un **Turno**), la app informa con mensajes traducidos y accesibles, se recupera sola y conserva la **Memoria**. Los logs permiten diagnosticar sin filtrar secretos y la instancia pública está protegida.

**Blocked by:** 04 — Manos libres, VAD e Interrupción; 10 — Notas y Listas; 11 — Avisos: Temporizadores y Recordatorios; 12 — Búsqueda web nativa del Proveedor

**Status:** ready-for-agent

- [ ] Todos los errores del **Proveedor** se mapean a códigos estables y mensajes traducidos (clave inválida con acceso a Ajustes, sin saldo, límite de velocidad con espera indicada, tiempo agotado, no disponible); un error en un **Turno** lo deja `fallido` sin perder **Turnos** ni **Recuerdos** previos.
- [ ] Reconexión automática del WebSocket con espera exponencial y estado visible; al reconectar se reanudan la sesión y los avisos pendientes.
- [ ] Límite de tasa configurable por IP en conexiones WebSocket y **Turnos** nuevos, con respuesta o evento adecuado.
- [ ] Cabeceras de seguridad, CORS restringido, comprobación de `Origin` en WebSocket y validación estricta de entrada en REST y WebSocket.
- [ ] Prueba automática de que la **Clave** no aparece en base de datos, logs capturados ni mensajes de error; logs JSON con identificador de petición, **Turno**, duración, herramientas y códigos de error, sin **Clave** ni texto completo de las **Conversaciones**.
- [ ] `/api/health` y `/api/ready` definitivos (incluida la comprobación de base de datos).
- [ ] Pruebas de la costura 1 para cada escenario de error y de reconexión; E2E de caída y recuperación del WebSocket.
