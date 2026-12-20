# 01: Fundación ejecutable: monorepo, Docker Compose, CI y Perfil anónimo

**What to build:** Un desarrollador clona el repositorio, ejecuta `docker compose up` y abre Vox en el navegador: la app carga su shell oscura tipo cabina en estado «En espera», crea un **Perfil** anónimo en la primera visita y responde en los endpoints de salud y preparación. El repositorio está publicado en GitHub y cada push y pull request ejecuta CI.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] `docker compose up` levanta PostgreSQL con pgvector, backend y frontend, aplica migraciones y deja la app accesible en el puerto documentado partiendo solo de `.env.example`.
- [ ] `GET /api/health` responde 200 sin depender de la base de datos; `GET /api/ready` comprueba la base de datos y devuelve 503 si no está disponible.
- [ ] Al abrir la app por primera vez se genera un UUID v4 de **Perfil** en el navegador y el backend crea el **Perfil** de forma perezosa; al recargar se mantiene el mismo **Perfil**; dos identificadores distintos no comparten datos.
- [ ] La UI muestra la cabina oscura en estado «En espera», con i18n configurado (es/en) desde el inicio.
- [ ] La configuración del backend se valida por entorno al arrancar y `.env.example` documenta todas las variables.
- [ ] Repositorio público `JuanAresse/asistente-ia-voz` creado y conectado como `origin`, con el primer commit publicado.
- [ ] CI en GitHub Actions ejecuta Ruff, mypy, pytest (unitarias y de integración), ESLint, `tsc`, Vitest, build del frontend y build de las imágenes Docker de backend y frontend, en verde.
- [ ] Pruebas de la costura 1 (API pública) para salud, preparación, creación y aislamiento de **Perfiles**; prueba Vitest mínima del cliente de **Perfil**.
- [ ] README inicial con descripción, requisitos y cómo levantar el stack.
