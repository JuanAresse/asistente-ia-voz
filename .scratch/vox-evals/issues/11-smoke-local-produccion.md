# 11: Smoke test local reproducible del stack de producción (DonWeb)

**What to build:** Un smoke test local reproducible que levante el stack real de `docker-compose.prod.yml` (PostgreSQL con pgvector, backend, frontend Nginx y Caddy con el Caddyfile real) en un proyecto aislado con un **Proveedor falso** como upstream, y verifique modo servidor sin **Clave** del visitante, salud, cabeceras y un **Turno** completo, dejando documentado el resultado y cualquier ajuste de configuración.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [ ] Script reproducible (documentado en README y `docs/deploy.md`) que valida `docker compose --env-file .env.production.example -f docker-compose.prod.yml config` y comprueba que `.env.production.example` cubre todas las variables que exige el compose de producción.
- [ ] Levanta el stack real de producción en un proyecto aislado con un override de smoke: dominio local servido por Caddy por HTTP (sin ACME) usando el Caddyfile real parametrizado por `DOMAIN`, backend en modo servidor con una **Clave** ficticia y `OPENAI_BASE_URL` apuntando al **Proveedor falso** con servicios simulados de clima/búsqueda, base de datos migrada por el arranque del backend y frontend Nginx.
- [ ] Comprueba: `/` responde 200 con la SPA, `/api/health` y `/api/ready` en verde, cabeceras de seguridad, `/api/provider/defaults` con `clave_origen=servidor`, `POST /api/provider/validate` responde 403, y un **Turno** completo por WebSocket (eventos esperados, texto y audio) sin que el visitante aporte **Clave**; confirma que solo Caddy publica puertos y que base de datos, backend y frontend quedan internos.
- [ ] Limpia al terminar contenedores, red y volúmenes del proyecto de smoke; no toca el `.env` local ni otros contenedores; si Docker no está disponible falla con un mensaje claro.
- [ ] Resultado documentado en `docs/deploy.md` con fecha, commit, condiciones y salida relevante (o lo no ejecutado, sin marcarlo como verificado); ajustes que surjan al compose, `.env.production.example`, Caddyfile o docs aplicados y probados.
