# 11: Avisos: Temporizadores y Recordatorios

**What to build:** El **Usuario** dice «pon un temporizador de 5 minutos» o «recuérdame llamar al dentista mañana a las 9»; al vencer, con la app abierta, suena un tono, Vox lo anuncia en voz alta y aparece un toast. Si la app estaba cerrada, el aviso se entrega al volver. Puede listar y cancelar avisos hablando o desde el panel.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web; 09 — Panel lateral y Panel de memoria

**Status:** ready-for-agent

- [x] **Herramientas** `temporizador` y `recordatorio` (crear, listar, cancelar); las fechas relativas y absolutas se calculan con la zona horaria y la fecha actual inyectadas; las fechas pasadas se rechazan con un error explicable.
- [x] **Aviso** persistido con tipo, texto, `due_at` y estado (`pendiente|entregado|cancelado`); el planificador reclama los vencidos de forma atómica para entregarlos una sola vez.
- [x] Con conexión activa se emite `aviso.due` con audio TTS sintetizado con la **Clave** de la conexión (o sin audio si falla); el cliente reproduce el audio o un tono, muestra un toast y el aviso queda entregado. Sin conexión permanece pendiente y se entrega al reconectar.
- [x] Panel con pestaña de **Avisos**: listar pendientes y entregados y cancelar; `GET/POST/DELETE /api/avisos` filtran por **Perfil**.
- [x] Pruebas de la costura 1: creación, vencimiento, entrega única, entrega pendiente al reconectar, cancelación y rechazo de fechas pasadas.
- [x] Pruebas de la costura 4 para el cálculo de `due_at` con zonas horarias y fechas relativas.
- [x] E2E de un **Temporizador** con toast y audio.

## Comments

**2026-12-20 — Completado.** Backend: migración Alembic `0006_avisos` con tabla `avisos` e índice por (`estado`, `due_at`); reglas puras en `app/domain/avisos.py` para cálculo de `due_at` con zona horaria IANA y fecha actual inyectadas, duraciones relativas, rechazo de fechas pasadas y texto hablado localizado; servicio con reclamación atómica de vencidos (`FOR UPDATE SKIP LOCKED` + `RETURNING`), hub de conexiones activas y planificador en segundo plano de un solo proceso; herramientas `temporizador` y `recordatorio` con validación Pydantic estricta (`extra="forbid"`, `strict=True`) y errores estructurados (`fecha_pasada`, `fecha_invalida`, `aviso_no_encontrado`, `aviso_no_pendiente`) que no rompen el **Turno**; entrega `aviso.due` con TTS sintetizado con la **Clave** de la conexión activa (o sin audio si falla) y entrega de pendientes al reconectar; routers `GET/POST/DELETE /api/avisos` con aislamiento estricto por **Perfil** y códigos estables; `GET /api/profile/export` incluye **Avisos** y `DELETE /api/profile/memory` los borra junto al resto de la **Memoria** conservando el **Perfil**. Frontend: pestaña **Avisos** en `PanelMemoria` con creación, listado de pendientes/entregados y cancelación, i18n es/en, nombres de **Herramientas** traducidos, recepción de `aviso.due` con toast accesible, deduplicación, reproducción del audio TTS o tono de respaldo (`ReproductorAvisos`) y refresco del panel. Pruebas: backend 238 (nuevas pruebas de costura 1 con **Proveedor falso** para creación, vencimiento, entrega única, entrega pendiente al reconectar, cancelación, rechazo de fechas pasadas, TTS fallido sin audio, reclamación atómica concurrente, CRUD REST, aislamiento, exportación y borrado total, más costura 4 de zonas horarias, fechas relativas y esquemas), frontend 81 (Vitest/Testing Library de la pestaña **Avisos**, toast y deduplicación, reproducción de audio y fallback a tono, y catálogos es/en) y E2E Playwright 5 (un **Temporizador** con audio real, toast y aviso entregado visible en el panel). Ruff, `ruff format --check`, mypy estricto, ESLint, `tsc` y build en verde.
