# 06: Conversaciones: historial, nueva/retomar y resumen rodante

**What to build:** El **Usuario** ve sus **Conversaciones** en el panel lateral, abre una anterior y continúa donde la dejó, empieza una nueva sin perder las anteriores y puede borrarlas. Vox usa el contexto reciente de los **Turnos** y, en **Conversaciones** largas, un resumen rodante para no perder el hilo.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [x] `GET /api/conversations`, `GET /api/conversations/{id}` y `DELETE /api/conversations/{id}` filtran siempre por **Perfil** y devuelven los **Turnos** ordenados con su estado.
- [x] Título autogenerado a partir del primer **Turno**; panel lateral con lista ordenada por actualización, abrir, nueva **Conversación** y borrar con confirmación.
- [x] El contexto enviado al **Proveedor** incluye los últimos **Turnos** de la **Conversación** activa (ventana por defecto de 12); al superar la ventana se genera y actualiza un resumen rodante que se inyecta en el contexto.
- [x] Retomar una **Conversación** antigua envía los **Turnos** nuevos a esa **Conversación** y la sube al principio de la lista.
- [x] Pruebas de la costura 1: CRUD, aislamiento entre **Perfiles**, y contexto y resumen verificados en las peticiones recibidas por el **Proveedor falso**.
- [ ] E2E: abrir una **Conversación** anterior, cambiar entre **Conversaciones** y retomarla. _(Cubierto con pruebas de UI en Vitest/Testing Library sobre la cabina real; el E2E Playwright de este flujo queda pendiente.)_

## Comments

**2026-12-20 — Completado (salvo E2E Playwright).** Backend: `GET/DELETE /api/conversations`, `GET /api/conversations/{id}` con aislamiento por **Perfil**, migración `0003` (`resumen_hasta_orden`), resumen rodante incremental con `completar_chat` inyectado en el prompt de sistema cuando hay más de 12 **Turnos** previos, y contexto de la **Conversación** retomada. Frontend: `PanelConversaciones` (listar, abrir/retomar, nueva, borrar con confirmación en línea), `useConversacion` con `conversacionId`, `revision`, reconexión al cambiar de **Conversación** y carga del último **Turno** guardado en la cabina. Pruebas: backend 53 (CRUD y aislamiento, retomar y orden, resumen rodante verificado en las peticiones al **Proveedor falso**), frontend 53.
