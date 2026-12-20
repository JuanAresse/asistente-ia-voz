# 09: Panel lateral y Panel de memoria

**What to build:** El **Usuario** abre el **Panel de memoria** y ve todo lo que Vox sabe de él: **Recuerdos** y **Conversaciones** con sus **Turnos**; puede editar o borrar **Recuerdos**, borrar **Conversaciones**, exportar toda su **Memoria** en JSON y borrarla por completo con confirmación. También puede copiar su identificador de **Perfil** y restaurar otro. Lo que acaba de decir por voz aparece reflejado.

**Blocked by:** 06 — Conversaciones: historial, nueva/retomar y resumen rodante; 08 — Memoria a largo plazo: Recuerdos

**Status:** ready-for-agent

- [ ] `GET/PATCH/DELETE /api/memories/{id}` (editar re-embebe), `GET /api/profile/export` y `DELETE /api/profile/memory` (borra **Conversaciones**, **Recuerdos**, **Notas**, **Listas** y **Avisos** del **Perfil**, conserva el **Perfil**) cumplen aislamiento por **Perfil**.
- [ ] Panel con pestañas de **Recuerdos** y **Conversaciones** (ver **Turnos**, estados y herramientas), con editar, borrar, exportar JSON descargable y borrar todo con confirmación explícita.
- [ ] Copiar el identificador de **Perfil** y restaurar otro desde el panel; al restaurar se cargan los datos de ese **Perfil**.
- [ ] Los cambios hechos por voz se reflejan al abrir o refrescar el panel; borrar la **Memoria** de un **Perfil** no afecta a otro.
- [ ] Pruebas de la costura 1: CRUD, exportación, borrado total y aislamiento.
- [ ] E2E del panel: editar y borrar un **Recuerdo**, exportar y borrar todo.
