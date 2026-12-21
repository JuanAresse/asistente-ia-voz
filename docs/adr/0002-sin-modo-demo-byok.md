# Sin modo demo: BYOK y vídeo de muestra

> **Nota (2026-12-20):** la demo pública se cambió después a **clave del servidor con créditos de OpenCode Console** para que el visitante solo entre a la URL; ver [ADR 0006](0006-demo-publica-clave-servidor-opencode.md). Este ADR se conserva como decisión histórica y sigue aplicando al modo BYOK y al vídeo de muestra.

Decidimos que **Vox** no tenga modo demo ni respuestas simuladas: todas las respuestas provienen del **Proveedor** configurado. Quien prueba el sistema aporta su propia **Clave** (desde la app o desde `.env`), y quien solo quiere verlo funciona con un vídeo de muestra incluido en el proyecto. El sistema muestra una pantalla de configuración cuando no hay **Clave**.

## Considered Options

- **Modo demo con voz del navegador y respuestas guionizadas**: permitía probar sin **Clave**, pero mostraba capacidades falsas y duplicaba adaptadores de voz. Se descartó.
- **Solo `.env`**: menos código, pero más fricción para un reclutador.

## Consequences

- El repositorio debe incluir un vídeo demo guionizado como pieza principal de evaluación.
- La **Clave** aportada desde la app nunca se persiste en el repositorio ni en la base de datos.
