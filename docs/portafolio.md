# Vox — Descripción para CV, LinkedIn y portafolio

- **Repositorio:** <https://github.com/JuanAresse/asistente-ia-voz>
- **Vídeo de muestra (reproducible, ~3 min con voz y subtítulos):** [`docs/demo/vox-demo.mp4`](demo/vox-demo.mp4) · [guion](demo/guion.md)
- **Demo pública:** pendiente de activación por el propietario (Cloud Server de DonWeb con Docker Compose + Caddy y clave del servidor en OpenCode Console; ver [`docs/deploy.md`](deploy.md)). Cuando exista una URL verificada, sustitúyela aquí y en el README; no se ha inventado ninguna URL.
  - Placeholder para el CV/LinkedIn: `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR`

## Descripción corta (una frase, español)

**Vox** es un asistente de IA por voz en el navegador, con conversación en tiempo real en español e inglés, interrupción, herramientas (clima, web, temporizadores, recordatorios, notas, listas, búsqueda web con fuentes), memoria persistente con PostgreSQL + pgvector y un panel para controlarla; construido con FastAPI, React + TypeScript, Docker Compose, CI/CD y pruebas E2E con Playwright. La demo pública está preparada para funcionar con una clave del servidor en OpenCode Console (el visitante solo entra a la URL) y conserva BYOK como modo de autoalojamiento.

## Descripción para LinkedIn (español)

> **Vox — asistente de IA por voz, de punta a punta** 🎙️
>
> He construido Vox, una app web para hablar con un asistente de IA que escucha, piensa, responde en voz alta, usa herramientas y recuerda información entre conversaciones. La demo pública está pensada para probarse con solo abrir la URL: el servidor usa una clave de OpenCode Console con créditos acotados y el visitante no introduce ninguna. También conserva el modo BYOK (la clave del visitante se valida en el navegador, viaja por HTTPS y nunca se guarda en el servidor, la base de datos ni los logs).
>
> Qué incluye:
> - Pipeline real de voz STT → LLM → TTS en streaming, **Pulsar para hablar**, **Manos libres** con detección de voz y **Interrupción**.
> - Herramientas: hora y fecha, clima con Open-Meteo, abrir webs de forma segura, temporizadores, recordatorios, notas, listas y búsqueda web nativa con fuentes citadas.
> - **Memoria** a largo plazo con extracción automática de recuerdos, embeddings en PostgreSQL + pgvector y **Panel de memoria** para ver, editar, exportar o borrar todo.
> - Interfaz bilingüe español/inglés, accesible con teclado y lector de pantalla, responsive y auditada con axe.
> - Arquitectura en capas con FastAPI + SQLAlchemy/Alembic, React 19 + TypeScript + Vite, Docker Compose, CI/CD en GitHub Actions, pruebas unitarias, de integración, de UI y E2E con Playwright, más observabilidad con logs JSON sin secretos.
>
> El vídeo de muestra (con voz y subtítulos), la arquitectura, los ADRs y las instrucciones para ejecutarlo con Docker están en el repositorio. La demo pública está preparada para desplegarse en un Cloud Server de DonWeb con Docker Compose + Caddy (HTTPS automático), clave del servidor en OpenCode Console (créditos) y búsqueda web por su API HTTP.
>
> 🔗 Código y vídeo: https://github.com/JuanAresse/asistente-ia-voz
> 🎬 Demo pública: pendiente de activación (se añadirá la URL aquí cuando esté verificada).

## Bullets para CV (español)

- **Vox — Asistente IA por voz full-stack (proyecto de portafolio).** Aplicación web de voz en tiempo real con FastAPI (Python 3.13), React 19 + TypeScript, PostgreSQL 17 + pgvector, Docker Compose y GitHub Actions.
- Diseñé e implementé el pipeline STT → LLM → TTS por WebSocket con streaming y TTS por frases, modos **Pulsar para hablar** y **Manos libres**, **Interrupción** con cancelación y persistencia del **Turno** interrumpido, reconexión automática y búsqueda web nativa.
- Implementé la demo pública con clave del servidor en OpenCode Console (créditos, API compatible con OpenAI y búsqueda web por HTTP) y el modo BYOK con **Clave** solo en memoria, redacción en logs/errores y validación contra el **Proveedor**; cabeceras de seguridad, CORS/`Origin`, validación estricta Pydantic, límites de tasa por IP y logs JSON con trazabilidad sin secretos.
- Construí la **Memoria** con extracción automática de **Recuerdos**, deduplicación/contradicciones por embeddings con pgvector, **Notas**, **Listas**, **Avisos** con planificador y reclamación atómica, y **Panel de memoria** con exportación JSON y borrado total por **Perfil**.
- Cobertura en cuatro costuras: integración de API/WebSocket contra PostgreSQL y **Proveedor falso**, dominio puro, Vitest/Testing Library y E2E con Playwright (español/inglés, teclado, responsive y auditoría axe); CI con lint, tipos, pruebas, E2E y build de imágenes Docker.
- Documentación de portafolio: README con arquitectura y vídeo reproducible, ADRs, glosario, especificación, guía de despliegue y checklist de activación.

## Short description (English)

**Vox** is a browser-based voice AI assistant prepared for a public demo backed by a server-side key on OpenCode Console credits (visitors just open the URL; BYOK remains available for self-hosting), with real-time bilingual (Spanish/English) voice conversations, interruption, tools (weather, safe web opening, timers, reminders, notes, lists, web search with sources), long-term memory backed by PostgreSQL + pgvector with a memory panel, and an engineering setup covering Docker Compose, CI/CD, accessibility and Playwright E2E tests (FastAPI + React + TypeScript).

- **Repository:** https://github.com/JuanAresse/asistente-ia-voz
- **Demo video:** `docs/demo/vox-demo.mp4` (reproducible recording with the local fake provider, synthesized Spanish voiceover and subtitles)
- **Public demo:** pending activation by the owner on a DonWeb Cloud Server with Docker Compose + Caddy and a server-side OpenCode Console key; no live URL has been invented. See [`docs/deploy.md`](deploy.md).
