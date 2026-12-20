# 13: Acabado bilingüe y accesible

**What to build:** El **Usuario** elige el idioma de conversación (español o inglés): Vox escucha con el idioma correcto, responde en ese idioma y habla con la voz configurada para él; toda la interfaz está traducida y auditada en ambos idiomas. La app se maneja solo con teclado y lector de pantalla, respeta `prefers-reduced-motion` y es usable en móvil.

**Blocked by:** 04 — Manos libres, VAD e Interrupción; 10 — Notas y Listas; 11 — Avisos: Temporizadores y Recordatorios; 12 — Búsqueda web nativa del Proveedor

**Status:** ready-for-agent

- [ ] Selector de idioma de conversación (es/en) que ajusta STT, prompt de sistema, textos de anuncios y voz TTS; se persiste en el **Perfil** y en el navegador.
- [ ] Catálogos es/en completos y sin claves faltantes (prueba automática); fechas y números con `Intl`; sin textos hardcodeados en componentes.
- [ ] Teclado: toda la app es operable con teclado, espacio = **Pulsar para hablar** salvo en campos de texto, foco visible y orden lógico.
- [ ] `aria-live` para **Transcripción** y estado; etiquetas ARIA en los controles; contraste AA; `prefers-reduced-motion` desactiva las animaciones no esenciales.
- [ ] Diseño responsive usable en escritorio y móvil.
- [ ] E2E en español y en inglés; auditoría automática de accesibilidad (axe) sin violaciones críticas.
