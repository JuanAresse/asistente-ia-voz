# 10: Notas y Listas

**What to build:** El **Usuario** pide a Vox que apunte cosas («apunta que la wifi es…»), que lea, busque o borre sus **Notas**, y que gestione **Listas** hablando («añade leche a la lista de la compra», «quita huevos», «marca pan», «léeme la lista»). Todo queda visible y editable en el panel sin usar la voz.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web; 09 — Panel lateral y Panel de memoria

**Status:** ready-for-agent

- [x] **Herramienta** `notas`: crear, listar, buscar y borrar; **Herramienta** `listas`: crear, borrar y listar **Listas**, y añadir, quitar, marcar/desmarcar y listar elementos; nombre de **Lista** único por **Perfil** sin distinguir mayúsculas.
- [x] `GET/POST/PATCH/DELETE` de **Notas**, **Listas** y elementos filtran por **Perfil**; pestañas de **Notas** y **Listas** en el panel con creación, edición, marcado y borrado.
- [x] Pruebas de la costura 1 contra el **Proveedor falso** para cada operación, incluidos errores (lista inexistente, elemento inexistente, nombre duplicado).
- [x] E2E: añadir un elemento a una **Lista** por voz y verlo en el panel.

## Comments

**2026-12-20 — Completado.** Backend: migración Alembic `0005_notas_y_listas` con tablas `notas`, `listas` (restricción única por `perfil_id` y `nombre_normalizado`) y `elementos_lista`; reglas puras en `app/domain/notas_listas.py` (limpieza, normalización de nombres sin mayúsculas/acentos y búsqueda); servicio reutilizable y herramientas `notas` y `listas` con validación Pydantic estricta (`extra="forbid"`, `strict=True`) y errores estructurados que no rompen el **Turno**; routers REST `GET/POST/PATCH/DELETE` de **Notas**, **Listas** y elementos con aislamiento estricto por **Perfil** y códigos estables (`nota_no_encontrada`, `lista_no_encontrada`, `lista_duplicada`, `elemento_no_encontrado`); `GET /api/profile/export` incluye **Notas** y **Listas** con sus elementos y `DELETE /api/profile/memory` las borra junto al resto de la **Memoria** conservando el **Perfil**. Frontend: pestañas de **Notas** y **Listas** en `PanelMemoria` con creación, edición, marcado/desmarcado y borrado, i18n es/en, nombres de **Herramientas** traducidos, refresco al abrir/actualizar el panel y tras **Turnos** de voz. Pruebas: backend 180 (nuevas pruebas de costura 1 con **Proveedor falso** para cada operación, errores, aislamiento, exportación y borrado total, CRUD REST y validación, más costura 4 de normalización y esquemas), frontend 73 (Vitest/Testing Library de las pestañas y operaciones de **Notas** y **Listas**, y refresco tras voz en el panel) y E2E Playwright 4 (añadir «leche» a una **Lista** creada por voz y verlo en el panel). Ruff, `ruff format --check`, mypy estricto, ESLint, `tsc` y build en verde.
