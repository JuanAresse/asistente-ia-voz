# Pipeline de voz en el backend con adaptadores de proveedor

**Vox** exige voz como entrada y como salida, y es un proyecto de portafolio que debe demostrar ingeniería real. Decidimos que el navegador capture el audio del **Usuario** y que el backend ejecute el pipeline completo (voz a texto → modelo de lenguaje → texto a voz) detrás de adaptadores por capacidad compatibles con la API de OpenAI, con OpenAI como **Proveedor** por defecto. La detección de voz y la **Interrupción** ocurren en el navegador.

## Considered Options

- **Web Speech API del navegador**: gratis y sin backend de voz, pero el reconocimiento solo funciona bien en Chrome/Edge, la voz depende del sistema operativo y no demuestra el manejo del pipeline.
- **Pipeline híbrido**: dos caminos de voz que mantener y probar; más superficie sin beneficio para el portafolio.

## Consequences

- El sistema no funciona sin una **Clave** de un **Proveedor**; el acceso es BYOK (ver ADR-0002).
- Las herramientas de búsqueda web usan la herramienta nativa del **Proveedor** cuando la soporta (OpenAI por defecto); con otros proveedores puede no estar disponible.
