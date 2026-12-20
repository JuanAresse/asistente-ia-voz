# 10: Notas y Listas

**What to build:** El **Usuario** pide a Vox que apunte cosas («apunta que la wifi es…»), que lea, busque o borre sus **Notas**, y que gestione **Listas** hablando («añade leche a la lista de la compra», «quita huevos», «marca pan», «léeme la lista»). Todo queda visible y editable en el panel sin usar la voz.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web; 09 — Panel lateral y Panel de memoria

**Status:** ready-for-agent

- [ ] **Herramienta** `notas`: crear, listar, buscar y borrar; **Herramienta** `listas`: crear, borrar y listar **Listas**, y añadir, quitar, marcar/desmarcar y listar elementos; nombre de **Lista** único por **Perfil** sin distinguir mayúsculas.
- [ ] `GET/POST/PATCH/DELETE` de **Notas**, **Listas** y elementos filtran por **Perfil**; pestañas de **Notas** y **Listas** en el panel con creación, edición, marcado y borrado.
- [ ] Pruebas de la costura 1 contra el **Proveedor falso** para cada operación, incluidos errores (lista inexistente, elemento inexistente, nombre duplicado).
- [ ] E2E: añadir un elemento a una **Lista** por voz y verlo en el panel.
