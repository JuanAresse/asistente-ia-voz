# 06: Conversaciones: historial, nueva/retomar y resumen rodante

**What to build:** El **Usuario** ve sus **Conversaciones** en el panel lateral, abre una anterior y continúa donde la dejó, empieza una nueva sin perder las anteriores y puede borrarlas. Vox usa el contexto reciente de los **Turnos** y, en **Conversaciones** largas, un resumen rodante para no perder el hilo.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [ ] `GET /api/conversations`, `GET /api/conversations/{id}` y `DELETE /api/conversations/{id}` filtran siempre por **Perfil** y devuelven los **Turnos** ordenados con su estado.
- [ ] Título autogenerado a partir del primer **Turno**; panel lateral con lista ordenada por actualización, abrir, nueva **Conversación** y borrar con confirmación.
- [ ] El contexto enviado al **Proveedor** incluye los últimos **Turnos** de la **Conversación** activa (ventana por defecto de 12); al superar la ventana se genera y actualiza un resumen rodante que se inyecta en el contexto.
- [ ] Retomar una **Conversación** antigua envía los **Turnos** nuevos a esa **Conversación** y la sube al principio de la lista.
- [ ] Pruebas de la costura 1: CRUD, aislamiento entre **Perfiles**, y contexto y resumen verificados en las peticiones recibidas por el **Proveedor falso**.
- [ ] E2E: abrir una **Conversación** anterior, cambiar entre **Conversaciones** y retomarla.
