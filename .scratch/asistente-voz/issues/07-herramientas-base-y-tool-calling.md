# 07: Herramientas base y bucle de tool calling: hora/fecha, clima, abrir web

**What to build:** El **Usuario** pregunta la hora, pide el clima de una ciudad o dice «abre YouTube» y Vox ejecuta la **Herramienta** adecuada y responde con el resultado; en pantalla se ve qué **Herramienta** está usando. El backend ejecuta un bucle de tool calling acotado, valida los argumentos y los errores de una **Herramienta** no rompen el **Turno**.

**Blocked by:** 03 — Turno de voz en Pulsar para hablar

**Status:** ready-for-agent

- [ ] Registro de **Herramientas** con esquema JSON, validación estricta de argumentos y bucle de hasta 5 iteraciones; los errores de una **Herramienta** vuelven al modelo como resultado estructurado.
- [ ] `hora_fecha` devuelve la fecha y la hora actuales en la zona horaria IANA del **Usuario**.
- [ ] `clima` usa Open-Meteo (URL base configurable) con geocodificación; ciudad no encontrada, caída del servicio y respuesta válida se manejan sin romper el **Turno**.
- [ ] `abrir_web` valida `http`/`https` y emite `browser.action`; el frontend abre una pestaña nueva o muestra una tarjeta con enlace si el navegador la bloquea; los esquemas peligrosos se rechazan.
- [ ] La UI muestra la actividad de **Herramientas** (inicio/fin, nombre, ok) y la tarjeta de **Acción de navegador**.
- [ ] Pruebas de la costura 1 con el **Proveedor falso** programado para llamar a cada **Herramienta** (éxito, error de validación, error de dependencia, límite de iteraciones) y un stub de Open-Meteo.
- [ ] Pruebas de la costura 4 para validación de argumentos y de URLs.
- [ ] E2E de una **Acción de navegador**.
