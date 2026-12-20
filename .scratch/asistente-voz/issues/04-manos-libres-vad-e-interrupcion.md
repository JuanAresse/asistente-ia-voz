# 04: Manos libres, VAD e Interrupción

**What to build:** El **Usuario** activa **Manos libres** y conversa sin tocar nada: Vox detecta cuándo empieza a hablar y cuándo termina (tras el **Silencio de cierre**) y responde. Si el **Usuario** habla mientras Vox está respondiendo o pensando se produce la **Interrupción**: el audio se corta al instante, lo que Vox alcanzó a decir se guarda como **Turno** interrumpido y lo nuevo se procesa como **Turno** nuevo. También puede detener la reproducción, cancelar su **Turno** y silenciar el micrófono; la app recuerda el modo elegido.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [x] Silero VAD corre en un Web Worker; con **Manos libres** activo, un **Turno** se envía solo tras el **Silencio de cierre** (900 ms por defecto, configurable entre 500 y 2000 ms), con habla mínima y pre-roll que no cortan la primera sílaba.
- [x] La **Interrupción** en `hablando` o `pensando` detiene la reproducción al instante, vacía la cola, envía `cancel`, el backend cancela LLM/TTS y persiste el **Turno** como `interrumpido` con el texto generado; el nuevo audio se procesa como **Turno** nuevo.
- [x] En **Pulsar para hablar**, pulsar el botón (o la barra espaciadora) durante `hablando` o `pensando` produce la misma **Interrupción**.
- [x] Los controles de detener reproducción, cancelar **Turno** y silenciar/reactivar micrófono funcionan y son accesibles; el modo elegido persiste al recargar.
- [x] Pruebas de la costura 1 para `cancel`: en mitad del streaming del LLM, durante el TTS y antes de empezar a responder.
- [x] Pruebas de la costura 3: controlador de conversación con secuencias de eventos; VAD con frames sintéticos (umbral de **Silencio de cierre**, habla mínima, pre-roll).
- [x] E2E con un WAV de voz y silencios: **Manos libres** e **Interrupción**.

## Comments

**2026-12-20 — Implementado y cerrado (cierre).** Frontend: `CapturaMicrofono` con **AudioWorklet** (`captura-pcm.worklet.js`) que mezcla a mono, remuestrea a PCM de 16 kHz y entrega frames de 512 muestras; **Silero VAD** real (modelo oficial `silero_vad.onnx` v5.1.2, licencia MIT, incluido en `frontend/public/models/`) ejecutado en un **Web Worker** con **ONNX Runtime Web** (`ort-wasm-simd-threaded` servido localmente desde `/ort/`, sin red en runtime; CSP con `wasm-unsafe-eval`); máquina pura `evaluarVad`/`DetectorVad` sobre probabilidades (umbral 0,5, habla mínima 250 ms, pre-roll 300 ms sobre buffer PCM y **Silencio de cierre** configurable 500–2000 ms, 900 ms por defecto) y envío del **Turno** como WAV; bucle de **Manos libres** e **Interrupción** en `useConversacion` (detiene reproducción y cola, envía `cancel`, abre un Turno nuevo e ignora el `assistant.done` atrasado del Turno interrumpido); cambio de modo persistido (`usePreferenciasStore`) y botón de silenciar/reactivar micrófono. Backend: el Proveedor falso E2E admite `speech_seconds` en `POST /__script` para un TTS largo que permite interrumpir mientras Vox habla. E2E (`frontend/e2e/manos-libres-vad.spec.ts`): Chromium con micrófono falso alimentado por WAVs reales con voz en español y silencios (`--use-file-for-fake-audio-capture=...%noloop`) cubre **Manos libres** (Turno enviado tras el **Silencio de cierre** y respuesta de Vox) e **Interrupción** (corte mientras Vox habla, Turno primero persistido como `interrumpido` y nuevo Turno completado). Pruebas: backend **275** (`pytest -q`, Ruff/mypy/format en verde), frontend **118** (Vitest, 18 archivos, con VAD/worker/hook y frames de probabilidad sintéticos, umbral de cierre, habla mínima y pre-roll; lint/typecheck/build en verde) y E2E **14** en verde (2 nuevos de este ticket). `README.md` actualizado con estado, arquitectura, límites conocidos y detalles del E2E.
