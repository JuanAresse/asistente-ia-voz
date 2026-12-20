# 11: Avisos: Temporizadores y Recordatorios

**What to build:** El **Usuario** dice «pon un temporizador de 5 minutos» o «recuérdame llamar al dentista mañana a las 9»; al vencer, con la app abierta, suena un tono, Vox lo anuncia en voz alta y aparece un toast. Si la app estaba cerrada, el aviso se entrega al volver. Puede listar y cancelar avisos hablando o desde el panel.

**Blocked by:** 07 — Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web; 09 — Panel lateral y Panel de memoria

**Status:** ready-for-agent

- [ ] **Herramientas** `temporizador` y `recordatorio` (crear, listar, cancelar); las fechas relativas y absolutas se calculan con la zona horaria y la fecha actual inyectadas; las fechas pasadas se rechazan con un error explicable.
- [ ] **Aviso** persistido con tipo, texto, `due_at` y estado (`pendiente|entregado|cancelado`); el planificador reclama los vencidos de forma atómica para entregarlos una sola vez.
- [ ] Con conexión activa se emite `aviso.due` con audio TTS sintetizado con la **Clave** de la conexión (o sin audio si falla); el cliente reproduce el audio o un tono, muestra un toast y el aviso queda entregado. Sin conexión permanece pendiente y se entrega al reconectar.
- [ ] Panel con pestaña de **Avisos**: listar pendientes y entregados y cancelar; `GET/POST/DELETE /api/avisos` filtran por **Perfil**.
- [ ] Pruebas de la costura 1: creación, vencimiento, entrega única, entrega pendiente al reconectar, cancelación y rechazo de fechas pasadas.
- [ ] Pruebas de la costura 4 para el cálculo de `due_at` con zonas horarias y fechas relativas.
- [ ] E2E de un **Temporizador** con toast y audio.
