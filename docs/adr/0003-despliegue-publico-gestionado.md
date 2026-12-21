# Despliegue público en servicios gestionados

> **Nota (2026-12-20):** esta decisión fue reemplazada por el [ADR 0007](0007-despliegue-donweb-docker.md): el despliegue público pasa a un Cloud Server de DonWeb con Docker Compose y Caddy. Este ADR se conserva como decisión histórica.

**Vox** debe estar hosteado en internet para que cualquier reclutador pueda probarlo por su cuenta con su propia **Clave**. Decidimos desplegarlo en servicios gestionados: frontend estático en Vercel, backend en contenedor Docker en Render y PostgreSQL gestionado en Neon, con despliegue continuo desde GitHub Actions. El mismo `docker-compose.yml` sirve para desarrollo y pruebas locales.

## Considered Options

- **Solo local con Docker Compose** (lo decidimos antes y lo descartamos): el reclutador no podía probar el sistema en vivo y dependía únicamente del vídeo de muestra.
- **Un VPS con Docker Compose**: da control total y evita arranques en frío, pero cuesta dinero y exige administración continua.

## Consequences

- La instancia pública no incluye ninguna **Clave** del dueño: cada visitante aporta la suya (BYOK) desde la app; viaja por HTTPS y nunca se persiste en el servidor.
- Los planes gratuitos pueden provocar arranques en frío: el primer **Turno** tras un periodo de inactividad puede tardar más.
- El despliegue continuo publica frontend, backend y migraciones en cada push a `main`.
- Sustituir Render por Fly.io, Railway o un VPS no cambia la arquitectura: el backend sigue siendo la misma imagen Docker.
