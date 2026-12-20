# 04: Manos libres, VAD e Interrupción

**What to build:** El **Usuario** activa **Manos libres** y conversa sin tocar nada: Vox detecta cuándo empieza a hablar y cuándo termina (tras el **Silencio de cierre**) y responde. Si el **Usuario** habla mientras Vox está respondiendo o pensando se produce la **Interrupción**: el audio se corta al instante, lo que Vox alcanzó a decir se guarda como **Turno** interrumpido y lo nuevo se procesa como **Turno** nuevo. También puede detener la reproducción, cancelar su **Turno** y silenciar el micrófono; la app recuerda el modo elegido.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [ ] Silero VAD corre en un Web Worker; con **Manos libres** activo, un **Turno** se envía solo tras el **Silencio de cierre** (900 ms por defecto, configurable entre 500 y 2000 ms), con habla mínima y pre-roll que no cortan la primera sílaba.
- [ ] La **Interrupción** en `hablando` o `pensando` detiene la reproducción al instante, vacía la cola, envía `cancel`, el backend cancela LLM/TTS y persiste el **Turno** como `interrumpido` con el texto generado; el nuevo audio se procesa como **Turno** nuevo.
- [ ] En **Pulsar para hablar**, pulsar el botón (o la barra espaciadora) durante `hablando` o `pensando` produce la misma **Interrupción**.
- [ ] Los controles de detener reproducción, cancelar **Turno** y silenciar/reactivar micrófono funcionan y son accesibles; el modo elegido persiste al recargar.
- [ ] Pruebas de la costura 1 para `cancel`: en mitad del streaming del LLM, durante el TTS y antes de empezar a responder.
- [ ] Pruebas de la costura 3: controlador de conversación con secuencias de eventos; envoltorio VAD con frames sintéticos (umbral de **Silencio de cierre**, habla mínima, pre-roll).
- [ ] E2E con un WAV de voz y silencios: **Manos libres** e **Interrupción**.
