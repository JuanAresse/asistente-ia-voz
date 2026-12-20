# 08: Memoria a largo plazo: Recuerdos

**What to build:** Sin que el **Usuario** lo pida, Vox recuerda hechos y preferencias estables que aparecen en la **Conversación** (su nombre, gustos, alergias) y los usa en **Turnos** futuros, incluso en **Conversaciones** nuevas; si algo cambia o se repite, el **Recuerdo** se actualiza o fusiona en vez de duplicarse. Decir «recuerda que…» guarda al momento y «olvida que…» elimina.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web

**Status:** ready-for-agent

- [x] Tras cada **Turno** (completado o interrumpido), una tarea en segundo plano con el **Proveedor** extrae altas, actualizaciones y bajas de **Recuerdos** con salida estructurada; un fallo de extracción se registra y no afecta al **Turno**.
- [x] Reglas de dominio puras: normalización, deduplicación por similitud de embeddings (umbral configurable) y resolución de contradicciones actualizando el **Recuerdo** existente.
- [x] **Recuerdos** con embedding (pgvector) por **Perfil**; antes de responder se recuperan los top-k relevantes (8 por defecto) más los críticos (p. ej. el nombre) y se inyectan en el contexto; si los embeddings fallan, se usan los más recientes con presupuesto de tokens.
- [x] **Herramienta** `recuerdo` (guardar/olvidar) guarda o borra al momento y confirma al **Usuario**.
- [x] Aislamiento estricto entre **Perfiles**; un **Recuerdo** borrado deja de influir en **Turnos** posteriores.
- [x] Pruebas de la costura 1: extracción, fusión, recuperación verificada en las peticiones recibidas por el **Proveedor falso**, herramienta `recuerdo` y aislamiento.
- [x] Pruebas de la costura 4 para las reglas de fusión, deduplicación y contradicción con vectores fijos.

## Comments

**2026-12-20 — Completado.** Backend: reglas puras en `app/domain/recuerdos.py` (normalización sin acentos/signos, similitud coseno, planificación de altas/fusión por umbral configurable/contradicciones/actualizaciones/olvidos, críticos por heurística de nombre y alergias y presupuesto de tokens) y `ServicioRecuerdos` en `app/services/memoria.py` (extracción en segundo plano con `completar_chat_estructurado` y `response_format` `json_schema` tras **Turnos** completados o interrumpidos, fallos registrados como `memory_extraction_failed` sin afectar al **Turno**; `crear_embeddings` con dimensión configurable; persistencia con pgvector y fusión; recuperación top-k por distancia coseno pgvector más críticos, con fallback a los más recientes por presupuesto de tokens si fallan los embeddings; guardado/olvido explícitos). Migración `0004_recuerdos` con tabla `recuerdos` por **Perfil**, índice único de contenido normalizado y `Vector`; configuración `EMBEDDINGS_DIMENSION` (1536), `MEMORY_SIMILARITY_THRESHOLD` (0,85), `MEMORY_TOP_K` (8) y `MEMORY_CONTEXT_TOKEN_BUDGET` (600). Herramienta `recuerdo` en `app/tools/recuerdo.py` (guardar/olvidar al momento con confirmación estructurada y actividad visible) y API `GET /api/memories`, `GET/PATCH/DELETE /api/memories/{id}` con aislamiento por **Perfil** (editar re-embebe si recibe la configuración de **Proveedor**). Proveedor falso ampliado con `/v1/embeddings` determinista/configurable, respuestas de extracción estructuradas y guiones `completion_replies`/`extraction_replies`; servidor E2E con `POST /__script` ampliado. Frontend: nombre localizado de la Herramienta `recuerdo` («Recuerdo»/«Memory») y prueba de actividad. Pruebas: backend 131 (costura 4 de reglas puras, costura 1 de extracción, fusión, recuperación top-k/críticos y fallback, herramienta `recuerdo`, aislamiento, borrado e interrupción), frontend 63, E2E Playwright 2; Ruff, mypy estricto, ESLint, `tsc` y build en verde.
