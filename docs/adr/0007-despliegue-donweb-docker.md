# Despliegue público en un Cloud Server de DonWeb con Docker Compose y Caddy

**Supera a [ADR 0003](0003-despliegue-publico-gestionado.md).**

Decidimos desplegar **Vox** en un único **Cloud Server / Docker Hosting Cloud de DonWeb** (Argentina) con Docker y Docker Compose: PostgreSQL 17 + pgvector, backend FastAPI, frontend Nginx y **Caddy** como proxy reverso con HTTPS automático de Let's Encrypt en los puertos 80/443. Reemplaza la combinación Vercel + Render + Neon. La demo pública usa la **Clave del servidor de OpenCode Console (créditos)** definida en [ADR 0006](0006-demo-publica-clave-servidor-opencode.md), guardada solo en `/opt/vox/.env.production` en el servidor.

## Considered Options

- **Vercel + Render + Neon** ([ADR 0003](0003-despliegue-publico-gestionado.md)): funcionaba y evitaba administrar servidor, pero el propietario prefirió centralizar todo en DonWeb por facturación local, control del host y evitar arranques en frío. Se retiran `render.yaml` y `frontend/vercel.json`.
- **Web Hosting / Node.js Hosting de DonWeb**: descartados porque no ofrecen root, Docker, PostgreSQL con pgvector ni control de WebSockets de larga duración.
- **Cloud Server con Easypanel u otro panel**: válido, pero suma una capa que Vox no necesita; Docker Compose + Caddy es el flujo documentado por DonWeb y coincide con el `docker-compose.yml` local.
- **VPS de otro proveedor**: la arquitectura Docker es portable, pero DonWeb tiene datacenters y facturación en Argentina.

## Consequences

- Un solo host sirve SPA, REST y WebSocket bajo el mismo origen (`https://<dominio>`), por lo que no hacen falta `VITE_API_URL`/`VITE_WS_URL` ni CORS entre dominios; `CORS_ORIGINS` es el dominio público.
- `docker-compose.prod.yml` publica únicamente Caddy en 80/443; PostgreSQL, backend y frontend quedan en la red interna de Docker. `alembic upgrade head` corre al arrancar el backend, igual que en local.
- El backend debe ejecutarse con **un solo worker/proceso**: el hub de WebSockets y el planificador de Avisos viven en memoria. No se escala horizontalmente sin rediseñar esa parte.
- Caddy necesita el puerto 80 accesible para HTTP-01 y los puertos 80/443 abiertos en el Firewall Virtual de DonWeb; el SSH (puerto propio del servidor) se restringe a la IP del administrador.
- Los datos viven en el volumen `vox_pgdata` del servidor; DonWeb aporta backups semanales y 2 snapshots, y se recomienda un `pg_dump` periódico adicional. El servidor es un punto único de fallo aceptado para un proyecto de portafolio.
- El despliegue continuo usa GitHub Actions por SSH (`DONWEB_HOST`, `DONWEB_PORT`, `DONWEB_USER`, `DONWEB_SSH_PRIVATE_KEY`) contra `/opt/vox`; la clave de OpenCode Console nunca se guarda en GitHub.
