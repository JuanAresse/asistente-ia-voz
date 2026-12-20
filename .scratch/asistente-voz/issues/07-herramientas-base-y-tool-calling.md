# 07: Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web

**What to build:** El **Usuario** pregunta la hora, pide el clima de una ciudad o dice «abre YouTube» y Vox ejecuta la **Herramienta** adecuada y responde con el resultado; en pantalla se ve qué **Herramienta** está usando. El backend ejecuta un bucle de tool calling acotado, valida los argumentos y los errores de una **Herramienta** no rompen el **Turno**.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [x] Registro de **Herramientas** con esquema JSON, validación estricta de argumentos y bucle de hasta 5 iteraciones; los errores de una **Herramienta** vuelven al modelo como resultado estructurado.
- [x] `hora_fecha` devuelve la fecha y la hora actuales en la zona horaria IANA del **Usuario**.
- [x] `clima` usa Open-Meteo (URL base configurable) con geocodificación; ciudad no encontrada, caída del servicio y respuesta válida se manejan sin romper el **Turno**.
- [x] `abrir_web` valida `http`/`https` y emite `browser.action`; el frontend abre una pestaña nueva o muestra una tarjeta con enlace si el navegador la bloquea; los esquemas peligrosos se rechazan.
- [x] La UI muestra la actividad de **Herramientas** (inicio/fin, nombre, ok) y la tarjeta de **Acción de navegador**.
- [x] Pruebas de la costura 1 con el **Proveedor falso** programado para llamar a cada **Herramienta** (éxito, error de validación, error de dependencia, límite de iteraciones) y un stub de Open-Meteo.
- [x] Pruebas de la costura 4 para validación de argumentos y de URLs.
- [x] E2E de una **Acción de navegador**.

## Comments

**2026-12-20 — Completado.** Backend: paquete `app/tools/` con `RegistroHerramientas` (esquemas JSON de Pydantic estricto, `extra="forbid"`, errores estructurados sin romper el **Turno**), `hora_fecha`, `clima` (cliente Open-Meteo con URLs configurables `OPEN_METEO_GEOCODING_URL`/`OPEN_METEO_FORECAST_URL` y errores tipificados `ciudad_no_encontrada`, `servicio_no_disponible`, `respuesta_invalida`) y `abrir_web` (validación `http`/`https`, rechazo de esquemas peligrosos). `stream_chat_eventos` acumula llamadas a Herramientas del stream de chat; `SesionConversacion` ejecuta hasta 5 iteraciones, emite `tool.activity` (inicio/fin, `tool`, `call_id`, `ok`) y `browser.action`, pide una respuesta final sin Herramientas al agotar el límite y persiste las Herramientas usadas en el **Turno**. Proveedor falso ampliado para emitir `tool_calls` en streaming y servidor E2E con `POST /__script` para guiones. Frontend: estado de actividad de Herramientas y Acciones de navegador en el reductor, apertura de pestaña con `noopener,noreferrer`, tarjeta con enlace si el navegador bloquea, i18n es/en. Pruebas: backend 98 (34 de costura 4, 9 de costura 1 con stub de Open-Meteo, 2 de configuración, 53 previas), frontend 62, E2E Playwright 2.
