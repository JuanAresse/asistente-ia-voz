# 09: Panel lateral y Panel de memoria

**What to build:** El **Usuario** abre el **Panel de memoria** y ve todo lo que Vox sabe de él: **Recuerdos** y **Conversaciones** con sus **Turnos**; puede editar o borrar **Recuerdos**, borrar **Conversaciones**, exportar toda su **Memoria** en JSON y borrarla por completo con confirmación. También puede copiar su identificador de **Perfil** y restaurar otro. Lo que acaba de decir por voz aparece reflejado.

**Blocked by:** 06 — Conversaciones: historial, nueva/retomar y resumen rodante; 08 — Memoria a largo plazo: Recuerdos

**Status:** ready-for-agent

- [x] `GET/PATCH/DELETE /api/memories/{id}` (editar re-embebe), `GET /api/profile/export` y `DELETE /api/profile/memory` (borra **Conversaciones**, **Recuerdos**, **Notas**, **Listas** y **Avisos** del **Perfil**, conserva el **Perfil**) cumplen aislamiento por **Perfil**.
- [x] Panel con pestañas de **Recuerdos** y **Conversaciones** (ver **Turnos**, estados y herramientas), con editar, borrar, exportar JSON descargable y borrar todo con confirmación explícita.
- [x] Copiar el identificador de **Perfil** y restaurar otro desde el panel; al restaurar se cargan los datos de ese **Perfil**.
- [x] Los cambios hechos por voz se reflejan al abrir o refrescar el panel; borrar la **Memoria** de un **Perfil** no afecta a otro.
- [x] Pruebas de la costura 1: CRUD, exportación, borrado total y aislamiento.
- [x] E2E del panel: editar y borrar un **Recuerdo**, exportar y borrar todo.

## Comments

**2026-12-20 — Completado.** Backend: `GET /api/profile/export` (exportación JSON completa con **Perfil**, **Conversaciones** con sus **Turnos** —estado y **Herramientas** incluidas— y **Recuerdos**; incluye `notas`, `listas` y `avisos` vacíos para los tickets 10 y 11, y crea el **Perfil** de forma perezosa), `DELETE /api/profile/memory` (borra **Recuerdos** y **Conversaciones** con **Turnos** en cascada conservando el **Perfil**, preparado para sumar **Notas**, **Listas** y **Avisos**) y `PATCH /api/memories/{id}` ampliado para re-embeber con la configuración del **Proveedor** del cliente o, si no se envía, con la **Clave** del servidor. Todo filtra estrictamente por **Perfil**. Frontend: `PanelMemoria` sustituye al panel lateral anterior con pestañas de **Recuerdos** y **Conversaciones**, edición inline con re-embebido, borrado de **Recuerdos** y **Conversaciones** con confirmación, visualización de **Turnos** con estado y **Herramientas** usadas, exportación JSON descargable, borrado total con confirmación explícita, copia del identificador de **Perfil** y restauración de otro **Perfil** (persistencia, reconexión del WebSocket y recarga de datos), y refresco al abrir/refrescar el panel o al terminar un **Turno** por voz. Pruebas: backend 134 (costura 1 de CRUD/re-embebido, exportación, borrado total con aislamiento y conservación del **Perfil**), frontend 69 (panel, descarga, confirmación, copiar/restaurar **Perfil** con recarga de datos, refresco tras voz y **Turnos** con estados/herramientas), E2E Playwright 3 (editar y borrar un **Recuerdo**, exportar JSON y borrar toda la **Memoria**). Ruff, ruff format --check, mypy estricto, ESLint, `tsc` y build en verde.
