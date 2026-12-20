# 08: Memoria a largo plazo: Recuerdos

**What to build:** Sin que el **Usuario** lo pida, Vox recuerda hechos y preferencias estables que aparecen en la **Conversación** (su nombre, gustos, alergias) y los usa en **Turnos** futuros, incluso en **Conversaciones** nuevas; si algo cambia o se repite, el **Recuerdo** se actualiza o fusiona en vez de duplicarse. Decir «recuerda que…» guarda al momento y «olvida que…» elimina.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web

**Status:** ready-for-agent

- [ ] Tras cada **Turno** (completado o interrumpido), una tarea en segundo plano con el **Proveedor** extrae altas, actualizaciones y bajas de **Recuerdos** con salida estructurada; un fallo de extracción se registra y no afecta al **Turno**.
- [ ] Reglas de dominio puras: normalización, deduplicación por similitud de embeddings (umbral configurable) y resolución de contradicciones actualizando el **Recuerdo** existente.
- [ ] **Recuerdos** con embedding (pgvector) por **Perfil**; antes de responder se recuperan los top-k relevantes (8 por defecto) más los críticos (p. ej. el nombre) y se inyectan en el contexto; si los embeddings fallan, se usan los más recientes con presupuesto de tokens.
- [ ] **Herramienta** `recuerdo` (guardar/olvidar) guarda o borra al momento y confirma al **Usuario**.
- [ ] Aislamiento estricto entre **Perfiles**; un **Recuerdo** borrado deja de influir en **Turnos** posteriores.
- [ ] Pruebas de la costura 1: extracción, fusión, recuperación verificada en las peticiones recibidas por el **Proveedor falso**, herramienta `recuerdo` y aislamiento.
- [ ] Pruebas de la costura 4 para las reglas de fusión, deduplicación y contradicción con vectores fijos.
