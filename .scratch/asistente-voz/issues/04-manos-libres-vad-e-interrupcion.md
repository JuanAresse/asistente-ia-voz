# 04: Manos libres, VAD e Interrupción

**What to build:** El **Usuario** activa **Manos libres** y conversa sin tocar nada: Vox detecta cuándo empieza a hablar y cuándo termina (tras el **Silencio de cierre**) y responde. Si el **Usuario** habla mientras Vox está respondiendo o pensando se produce la **Interrupción**: el audio se corta al instante, lo que Vox alcanzó a decir se guarda como **Turno** interrumpido y lo nuevo se procesa como **Turno** nuevo. También puede detener la reproducción, cancelar su **Turno** y silenciar el micrófono; la app recuerda el modo elegido.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [ ] Silero VAD corre en un Web Worker; con **Manos libres** activo, un **Turno** se envía solo tras el **Silencio de cierre** (900 ms por defecto, configurable entre 500 y 2000 ms), con habla mínima y pre-roll que no cortan la primera sílaba. _(Desviación consciente: implementado VAD adaptativo por energía con esa misma semántica — habla mínima 250 ms, Silencio de cierre configurable y pre-roll de 300 ms sobre el buffer de MediaRecorder — sin modelo Silero/ONNX; ver comentario)._
- [x] La **Interrupción** en `hablando` o `pensando` detiene la reproducción al instante, vacía la cola, envía `cancel`, el backend cancela LLM/TTS y persiste el **Turno** como `interrumpido` con el texto generado; el nuevo audio se procesa como **Turno** nuevo.
- [x] En **Pulsar para hablar**, pulsar el botón (o la barra espaciadora) durante `hablando` o `pensando` produce la misma **Interrupción**.
- [x] Los controles de detener reproducción, cancelar **Turno** y silenciar/reactivar micrófono funcionan y son accesibles; el modo elegido persiste al recargar.
- [x] Pruebas de la costura 1 para `cancel`: en mitad del streaming del LLM, durante el TTS y antes de empezar a responder.
- [x] Pruebas de la costura 3: controlador de conversación con secuencias de eventos; VAD con frames sintéticos (umbral de **Silencio de cierre**, habla mínima, pre-roll).
- [ ] E2E con un WAV de voz y silencios: **Manos libres** e **Interrupción**.

## Comments

**2026-12-20 — Implementado.** Frontend: `CapturaMicrofono` con escucha continua (MediaRecorder con trozos de 100 ms y buffer para pre-roll de 300 ms), VAD adaptativo por energía (`evaluarVad`) con habla mínima de 250 ms y **Silencio de cierre** configurable (500–2000 ms, por defecto 900), bucle de manos libres en `useConversacion` con **Interrupción** (detiene reproducción, envía `cancel` y abre un Turno nuevo), cambio de modo persistido (`usePreferenciasStore`) y botón de silenciar/reactivar micrófono. Backend: prueba adicional de cancelación durante la síntesis de voz. Pruebas: backend 50 (11 WS), frontend 50 (VAD, preferencias, máquina de estados, cabina).

**Pendiente/desviaciones:** (1) el VAD es adaptativo por energía en el hilo principal en lugar de Silero VAD en un Web Worker — se priorizó cero dependencias de modelos y E2E determinista; la interfaz `evaluarVad` permite sustituirlo; (2) el E2E de manos libres e interrupción con WAV real queda pendiente (la interrupción está cubierta en backend y en la máquina de estados).
