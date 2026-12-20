# 03: Turno de voz en Pulsar para hablar

**What to build:** Con una **Clave** válida, el **Usuario** mantiene pulsado el botón de hablar, dice algo y lo suelta: ve su **Transcripción**, el estado pasa a Pensando y luego a Hablando, el texto de Vox aparece en streaming y escucha la respuesta en voz alta de forma fluida. La **Conversación** y el **Turno** quedan persistidos en su **Perfil**. Es el pipeline real STT → LLM → TTS sobre WebSocket.

**Blocked by:** 02 — Proveedor y Clave (BYOK)

**Status:** ready-for-agent

- [x] El WebSocket de conversación acepta `session.init`, `utterance` y `cancel` y emite `session.ready`, `turn.accepted`, `transcript.user`, `assistant.delta`, `assistant.audio` (secuencia creciente), `assistant.done` y `turn.failed`, con el orden y la semántica de la especificación.
- [x] El bucle de un **Turno** llama al **Proveedor** con la **Clave** del **Usuario**: STT sobre el audio recibido, chat con streaming y TTS por frases; el audio de respuesta se reproduce en el navegador sin huecos entre fragmentos.
- [x] La cabina muestra orbe reactivo al nivel de audio, píldora de estado (En espera / Escuchando / Pensando / Hablando), **Transcripción** del **Usuario** y texto de Vox apareciendo en streaming.
- [x] El primer **Turno** crea una **Conversación**; cada **Turno** se persiste con texto del usuario, texto del asistente, estado y herramientas; reconectar no duplica ni pierde **Turnos**.
- [x] Errores de micrófono (permiso denegado, sin dispositivo) y del **Proveedor** se muestran como mensajes traducidos y la app vuelve a un estado utilizable.
- [x] Pruebas de la costura 1 contra el **Proveedor falso**: eventos, orden, persistencia y errores.
- [x] E2E Playwright con micrófono falso: pulsar, hablar, soltar → **Transcripción**, respuesta visible y audio reproducido.
- [x] Pruebas Vitest del controlador de conversación para el flujo de **Pulsar para hablar**.

## Comments

**2026-12-20 — Completado.** Backend: WebSocket `/ws/conversation` (`session.init`, `utterance` + binario, `cancel`), orquestador de Turnos con STT → chat en streaming → TTS por frases (WAV) y persistencia de Conversación y Turno (migración 0002), adaptadores de ejecución del Proveedor con clave de cliente o de servidor. Frontend: máquina de estados pura, captura con MediaRecorder, reproducción Web Audio, hook de conversación, cabina con orbe reactivo, estados, transcripción en vivo, botón de hablar y barra espaciadora. E2E Playwright con micrófono falso en CI. Pruebas: backend 49, frontend 38, E2E 1.
