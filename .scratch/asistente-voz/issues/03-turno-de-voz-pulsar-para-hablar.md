# 03: Turno de voz en Pulsar para hablar

**What to build:** Con una **Clave** válida, el **Usuario** mantiene pulsado el botón de hablar, dice algo y lo suelta: ve su **Transcripción**, el estado pasa a Pensando y luego a Hablando, el texto de Vox aparece en streaming y escucha la respuesta en voz alta de forma fluida. La **Conversación** y el **Turno** quedan persistidos en su **Perfil**. Es el pipeline real STT → LLM → TTS sobre WebSocket.

**Blocked by:** 02 — Proveedor y Clave (BYOK)

**Status:** ready-for-agent

- [ ] El WebSocket de conversación acepta `session.init`, `utterance` y `cancel` y emite `session.ready`, `turn.accepted`, `transcript.user`, `assistant.delta`, `assistant.audio` (secuencia creciente), `assistant.done` y `turn.failed`, con el orden y la semántica de la especificación.
- [ ] El bucle de un **Turno** llama al **Proveedor** con la **Clave** del **Usuario**: STT sobre el audio recibido, chat con streaming y TTS por frases; el audio de respuesta se reproduce en el navegador sin huecos entre fragmentos.
- [ ] La cabina muestra orbe reactivo al nivel de audio, píldora de estado (En espera / Escuchando / Pensando / Hablando), **Transcripción** del **Usuario** y texto de Vox apareciendo en streaming.
- [ ] El primer **Turno** crea una **Conversación**; cada **Turno** se persiste con texto del usuario, texto del asistente, estado y herramientas; reconectar no duplica ni pierde **Turnos**.
- [ ] Errores de micrófono (permiso denegado, sin dispositivo) y del **Proveedor** se muestran como mensajes traducidos y la app vuelve a un estado utilizable.
- [ ] Pruebas de la costura 1 contra el **Proveedor falso**: eventos, orden, persistencia y errores.
- [ ] E2E Playwright con micrófono falso: pulsar, hablar, soltar → **Transcripción**, respuesta visible y audio reproducido.
- [ ] Pruebas Vitest del controlador de conversación para el flujo de **Pulsar para hablar**.
