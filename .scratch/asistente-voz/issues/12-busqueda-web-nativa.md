# 12: Búsqueda web nativa del Proveedor

**What to build:** Si el **Proveedor** soporta búsqueda web nativa (OpenAI por defecto), el **Usuario** puede preguntar por información actual y Vox la busca y responde citando las fuentes; si el **Proveedor** no la soporta o el **Usuario** la desactiva, la **Herramienta** no se ofrece al modelo.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web; 02 — Proveedor y Clave (BYOK)

**Status:** ready-for-agent

- [ ] `buscar_web` solo se registra y se expone al modelo cuando la capacidad `busqueda_web_nativa` está activa; en proveedores personalizados queda desactivada por defecto y hay un ajuste para activarla o desactivarla.
- [ ] Con OpenAI se usa la Responses API con la herramienta nativa de búsqueda web y la **Clave** del **Usuario**, junto al resto de **Herramientas** de función.
- [ ] La respuesta muestra las fuentes citadas en la UI.
- [ ] Pruebas de la costura 1 con el **Proveedor falso**: con la capacidad activa la herramienta se ofrece y se usa; con la capacidad inactiva no se ofrece; un error de búsqueda no rompe el **Turno**.
