# 11: Smoke test local reproducible del stack de producción (DonWeb)

**What to build:** Un smoke test local reproducible que levante el stack real de `docker-compose.prod.yml` (PostgreSQL con pgvector, backend, frontend Nginx y Caddy con el Caddyfile real) en un proyecto aislado con un **Proveedor falso** como upstream, y verifique modo servidor sin **Clave** del visitante, salud, cabeceras y un **Turno** completo, dejando documentado el resultado y cualquier ajuste de configuración.

**Blocked by:** None (can start immediately)

**Status:** ready-for-agent

- [x] Script reproducible (documentado en README y `docs/deploy.md`) que valida `docker compose --env-file .env.production.example -f docker-compose.prod.yml config` y comprueba que `.env.production.example` cubre todas las variables que exige el compose de producción.
- [x] Levanta el stack real de producción en un proyecto aislado con un override de smoke: dominio local servido por Caddy por HTTP (sin ACME) usando el Caddyfile real parametrizado por `DOMAIN`, backend en modo servidor con una **Clave** ficticia y `OPENAI_BASE_URL` apuntando al **Proveedor falso** con servicios simulados de clima/búsqueda, base de datos migrada por el arranque del backend y frontend Nginx.
- [x] Comprueba: `/` responde 200 con la SPA, `/api/health` y `/api/ready` en verde, cabeceras de seguridad, `/api/provider/defaults` con `clave_origen=servidor`, `POST /api/provider/validate` responde 403, y un **Turno** completo por WebSocket (eventos esperados, texto y audio) sin que el visitante aporte **Clave**; confirma que solo Caddy publica puertos y que base de datos, backend y frontend quedan internos.
- [x] Limpia al terminar contenedores, red y volúmenes del proyecto de smoke; no toca el `.env` local ni otros contenedores; si Docker no está disponible falla con un mensaje claro.
- [x] Resultado documentado en `docs/deploy.md` con fecha, commit, condiciones y salida relevante (o lo no ejecutado, sin marcarlo como verificado); ajustes que surjan al compose, `.env.production.example`, Caddyfile o docs aplicados y probados.

## Comments

**2026-12-23 - Completado.** Commits `9a26f6f`, `f701a8f`, `d63f002`, `12f9822`, `97fb3fd`, `9d15f5b`, `4fd941f` (merge `7ea4498`). Script `scripts/smoke_produccion.py` + override `deploy/smoke/docker-compose.smoke.yml`: valida `docker-compose.prod.yml` y cobertura de `.env.production.example` (se anadieron `DATABASE_URL` y las URLs de Open-Meteo que faltaban), levanta el stack real (PostgreSQL+pgvector, backend, Nginx, Caddy con el Caddyfile real por HTTP local) con Proveedor falso interno y clave ficticia, y verifica 12/12 checks: SPA 200, `/api/health`, `/api/ready`, cabeceras, `clave_origen=servidor`, `POST /api/provider/validate` 403, Turno completo por WebSocket sin Clave del visitante, solo Caddy publica puertos y limpieza total (0 residuos). Resultado: 12/12 OK en 62.8 s (primera corrida con build 133.2 s) sobre `9d15f5b`; documentado en `docs/deploy.md`. Suite en su rama: 296 passed.
