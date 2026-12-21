# Despliegue público de Vox en DonWeb

Arquitectura: un **Cloud Server / Docker Hosting Cloud de DonWeb** (Ubuntu o Debian con Docker y Docker Compose) ejecuta todo el sistema con [`docker-compose.prod.yml`](../docker-compose.prod.yml): PostgreSQL 17 + pgvector, backend FastAPI, frontend Nginx y **Caddy** como proxy reverso con HTTPS automático de Let's Encrypt. Reemplaza a Vercel + Render + Neon (ver [ADR 0007](adr/0007-despliegue-donweb-docker.md)). La instancia pública funciona en **modo demo con clave del servidor**: el propietario configura una clave de **OpenCode Console (créditos, pago por uso)** en `/opt/vox/.env.production` y el visitante solo entra a la URL y prueba Vox sin introducir ninguna **Clave** (decisión en [ADR 0006](adr/0006-demo-publica-clave-servidor-opencode.md)). Si no se define `OPENAI_API_KEY`, la app muestra el onboarding BYOK.

> **Estado de la activación (2026-12-20):** los artefactos de despliegue (`docker-compose.prod.yml`, `deploy/donweb/Caddyfile`, `.env.production.example`, `.github/workflows/deploy.yml`), el modo demo con clave del servidor y la búsqueda web por la API HTTP de OpenCode Console están listos en el repositorio, pero la activación pública está **pendiente de los servicios pagados y las credenciales del propietario** (Cloud Server y dominio en DonWeb + cuenta de OpenCode Console con saldo y clave de servicio). No hay ninguna URL pública verificada todavía: `vox.tudominio.com` es un **ejemplo/placeholder**, no una dirección activa. El workflow `Deploy` se omite mientras `DEPLOY_ENABLED` no sea `true`. Consulta el checklist final en la sección 8.

## 0. Proveedor de IA (OpenCode Console, créditos)

Vox necesita chat, STT, TTS, embeddings y búsqueda web. En la demo pública se centralizan en **OpenCode Console con saldo prepago** (no en la suscripción OpenCode Go, que está orientada a agentes de código y no incluye audio):

1. Entra en <https://opencode.ai/console>, crea una cuenta/workspace y añade saldo en **Billing → Top up balance** (la recarga tiene una comisión de 4,6 % + 0,31 USD; el saldo se gasta por uso).
2. Configura un **presupuesto/límite de gasto** acotado para el workspace en Console y evita dejar una tarjeta con auto-recarga ilimitada.
3. En **API → Service accounts**, crea una cuenta de servicio (por ejemplo `vox-demo`) con una API key `oc_sk_...` de permisos **Models only** (sirve para chat, embeddings, audio y búsqueda web de Console) y caducidad razonable.
4. Copia la clave una sola vez: se usará como `OPENAI_API_KEY` en `.env.production` del servidor y **nunca** se escribe en el repositorio ni en GitHub.
5. Endpoints y modelos recomendados (ya vienen por defecto en `docker-compose.prod.yml` y `.env.production.example`):
   - `OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1`
   - `DEFAULT_CHAT_MODEL=deepseek-v4.1-flash`
   - `DEFAULT_STT_MODEL=whisper-large-v3-turbo`
   - `DEFAULT_TTS_MODEL=kokoro-82m`
   - `DEFAULT_EMBEDDINGS_MODEL=text-embedding-3-small`
   - `DEFAULT_TTS_VOICE_ES=ef_dora`, `DEFAULT_TTS_VOICE_EN=af_heart`
   - `WEB_SEARCH_PROVIDER=opencode` y `OPENCODE_WEB_SEARCH_URL=https://opencode.ai/console/api/websearch` (0,01 USD por búsqueda).

## 1. Contratar el Cloud Server y el dominio en DonWeb

DonWeb vende la misma infraestructura como **Docker Hosting Cloud** (Docker y Docker Compose preinstalados) o como **Cloud Server** con la imagen Click&Go **Docker**. **No** uses Web Hosting compartido, Node.js Hosting ni WordPress Hosting: no dan root, Docker, PostgreSQL con pgvector ni control de WebSockets.

1. Contrata un **Cloud Server / Docker Hosting Cloud** con estos recursos recomendados:
   - **4 vCPU, 4 GB RAM, 20 GB NVMe, 1 TB de transferencia** (mínimo viable 2 vCPU / 2 GB / 20 GB; si el presupuesto lo permite, 4 vCPU / 8 GB / 30 GB da más margen para builds).
   - Pago anual de 12 meses si querés el dominio gratis por 1 año (TLDs `.ONLINE`, `.SITE`, `.WEBSITE`, `.STORE` o `.UNO`; `.com`/`.com.ar` se registran aparte). Revisa el precio de renovación y los impuestos mostrados en el carrito.
2. En el asistente de creación elige **Ubuntu 24.04 LTS** (o 22.04 / Debian 12/13) con el stack **Docker**.
3. Genera un par de llaves SSH locales (`ssh-keygen -t ed25519 -C vox-donweb`) y pega la **clave pública** (`id_ed25519.pub`) en el campo «Llave SSH pública» del formulario. Guardá la contraseña de `root` en un gestor de contraseñas por si la necesitás.
4. Cuando el servidor esté listo, anotá en *Mi cuenta → Mis Servicios → Cloud & IaaS → Gestionar → Software y accesos → SSH*: la **IP pública**, el **puerto SSH propio** (no es el 22) y el usuario (`root`, o creá un usuario con `sudo`).
5. Dominio y DNS:
   - Si registrás el dominio en DonWeb, en *Mis Servicios → Cloud & IaaS → Dominios y DNS* agregá el dominio apuntando al servidor (o creá un registro **A** `@` → IPv4 del servidor). Para `www`, agregá otro registro A o un CNAME a `@`.
   - Si usás un proveedor de DNS externo (Cloudflare, etc.), creá allí el registro **A** hacia la IPv4 del servidor y esperá la propagación.
6. **Firewall Virtual de DonWeb** (política por defecto *Drop*):
   - Abrí **TCP 80** y **TCP 443** para cualquier IP (`0.0.0.0/0`). El 80 es obligatorio para que Let's Encrypt valide el certificado (HTTP-01) y Caddy redirige a HTTPS.
   - Abrí tu **puerto SSH personalizado** solo para tu IP actual (no lo dejes abierto a todo Internet).
   - **No** abras 5432, 8000 ni 8080: PostgreSQL, backend y frontend solo se alcanzan dentro de la red interna de Docker.

> El servidor Cloud Server de DonWeb usa un puerto SSH distinto en cada máquina; consultalo siempre en el panel y no uses el 22 por defecto.

## 2. Preparar el servidor

Conectate por SSH (`ssh -i ~/.ssh/id_ed25519 -p PUERTO root@IP`) y ejecutá:

```bash
# Actualizar el sistema e instalar herramientas básicas
apt update && apt upgrade -y
apt install -y curl ca-certificates ufw git

# Opcional: usuario con sudo para operar sin root
adduser vox
usermod -aG sudo vox
# Copiá tu clave pública para el nuevo usuario y probá entrar con él.

# Copia tu llave pública en el usuario que vaya a desplegar (root o vox):
mkdir -p ~/.ssh && chmod 700 ~/.ssh
echo "ssh-ed25519 AAAA...tu_clave_publica..." >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys

# Opcional: 2 GB de swap (útil si compilás las imágenes en el servidor)
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab

# Firewall local: permití tu puerto SSH real, 80 y 443
ufw allow PUERTO_SSH/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable
ufw status

# Verificar Docker y Docker Compose
docker --version
docker compose version
```

Comprobá también que el Firewall Virtual de DonWeb tenga abiertos 80/443 y tu puerto SSH (sección 1).

## 3. Clonar el repositorio y crear `.env.production`

El repositorio tiene que estar publicado en GitHub (hacé push de `main`) o clonado por otro medio en `/opt/vox`. En el servidor:

```bash
sudo mkdir -p /opt/vox
sudo chown "$USER":"$USER" /opt/vox
git clone https://github.com/JuanAresse/asistente-ia-voz.git /opt/vox
cd /opt/vox
cp .env.production.example .env.production
chmod 600 .env.production
nano .env.production
```

Completá como mínimo en `.env.production`:

```dotenv
DOMAIN=vox.tudominio.com
CORS_ORIGINS=https://vox.tudominio.com
POSTGRES_USER=vox
POSTGRES_PASSWORD=una-contrasena-larga-y-aleatoria
POSTGRES_DB=vox
OPENAI_API_KEY=oc_sk_...            # clave de servicio de OpenCode Console
```

El resto de variables (`OPENAI_BASE_URL`, modelos, voces Kokoro, `WEB_SEARCH_PROVIDER=opencode`, `OPENCODE_WEB_SEARCH_URL` y límites de tasa) ya tienen los valores recomendados en `docker-compose.prod.yml`; podés sobreescribirlos en `.env.production` si querés. **`DOMAIN` no debe incluir `https://` ni barra final**, y `CORS_ORIGINS` debe ser exactamente `https://` + tu dominio (el navegador envía ese `Origin` al WebSocket). No subas `.env.production` al repositorio.

## 4. Primer despliegue manual

```bash
cd /opt/vox
docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build
# Al recrear el backend cambia su IP interna; reiniciar frontend hace que Nginx lo resuelva de nuevo:
docker compose --env-file .env.production -f docker-compose.prod.yml restart frontend
docker compose --env-file .env.production -f docker-compose.prod.yml ps
docker compose --env-file .env.production -f docker-compose.prod.yml logs -f caddy
```

- La primera vez Caddy emite el certificado Let's Encrypt (necesita DNS propagado y 80/443 abiertos); puede tardar unos segundos.
- El backend ejecuta `alembic upgrade head` al arrancar antes de lanzar `uvicorn` (un solo proceso/worker).
- Verificá desde tu máquina:

```bash
curl -I https://vox.tudominio.com
curl -fsS https://vox.tudominio.com/api/health
curl -fsS https://vox.tudominio.com/api/ready
```

- Si el certificado no se emite, revisá que el dominio apunte a la IPv4 correcta, que 80/443 estén abiertos en DonWeb y en UFW, y que no haya otro servicio usando esos puertos. No reintentes muchas veces seguidas: Let's Encrypt bloquea intentos fallidos.

## 5. Despliegue continuo con GitHub Actions (opcional)

El workflow [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) se activa cuando definís `DEPLOY_ENABLED=true` y los secretos de DonWeb. En *Settings → Secrets and variables → Actions*:

| Tipo | Nombre | Valor |
|---|---|---|
| Secreto | `DONWEB_HOST` | IP pública del Cloud Server |
| Secreto | `DONWEB_PORT` | Puerto SSH propio del servidor |
| Secreto | `DONWEB_USER` | Usuario SSH (`root` o `vox`) |
| Secreto | `DONWEB_SSH_PRIVATE_KEY` | Contenido completo de la clave privada (`id_ed25519`) asociada a la pública cargada en el servidor |
| Variable | `DEPLOY_ENABLED` | `true` para activar el workflow |
| Variable | `PUBLIC_URL` | URL HTTPS pública sin barra final (por ejemplo `https://vox.tudominio.com`) |
| Variable | `DONWEB_APP_DIR` | Opcional; ruta del repo en el servidor (por defecto `/opt/vox`) |

En cada push a `main` (o al ejecutarlo manualmente), el job:

1. Configura la clave SSH y agrega el host a `known_hosts` con `ssh-keyscan`.
2. Entra por SSH al servidor, hace `git fetch --prune origin && git pull --ff-only origin main`, reconstruye y levanta los contenedores con `docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build`, reinicia `frontend` y muestra `ps`.
3. Ejecuta un smoke test público contra `$PUBLIC_URL`, `/api/health` y `/api/ready` con reintentos.

La clave de OpenCode Console **no** se guarda en GitHub: vive solo en `/opt/vox/.env.production` del servidor (permisos `600`). El repositorio debe estar clonado en `/opt/vox` y sin cambios locales en archivos versionados (`.env.production` está ignorado por git). Si preferís desplegar manualmente, ejecutá vos los mismos comandos de la sección 4.

## 6. Verificación manual en la URL pública (pendiente tras activar)

1. Abrí la URL pública en una ventana de incógnito: debe aparecer directamente la cabina de Vox, **sin onboarding de Clave** ni pedir ninguna key (el servidor usa su clave de OpenCode Console). **Ajustes** debe mostrar el proveedor del servidor en solo lectura y las capacidades activas (incluida Búsqueda web).
2. Mantén pulsado **Hablar** y di algo: verás tu transcripción, la respuesta en streaming y oirás la voz en español. Prueba también **Manos libres** e **Interrupción**.
3. Pide una búsqueda («busca en la web…»): debe ejecutar `buscar_web` y mostrar fuentes citadas enlazadas (se factura a 0,01 USD por búsqueda en OpenCode Console).
4. Prueba un cambio de idioma (interfaz/conversación) y el **Panel de memoria**; confirma que no hay errores de CORS ni de WebSocket en la consola del navegador.
5. Revisa en OpenCode Console **Usage** que el gasto y las búsquedas se están descontando del saldo esperado y que el límite de tasa (`RATE_LIMIT_TURNS=30` por minuto e IP) responde `limite_velocidad` si se abusa.
6. Anota la URL pública real en el README, en `docs/portafolio.md` y en el ticket 15; cambia el placeholder `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR`.

## 7. Backups, rollback y seguridad

- **Backups de DonWeb:** el Cloud Server incluye backups automáticos semanales y 2 snapshots bajo demanda. Además, agregá un volcado de PostgreSQL periódico fuera del servidor, por ejemplo una tarea cron que ejecute `docker compose --env-file /opt/vox/.env.production -f /opt/vox/docker-compose.prod.yml exec -T db pg_dump -U vox vox | gzip > /opt/vox/backups/vox-$(date +\%F).sql.gz` y descargue/roté esos archivos. Probá una restauración antes de darla por buena.
- **Rollback de código:** revertí el commit en `main` y hacé push (el workflow vuelve a desplegar), o por SSH entrá en `/opt/vox`, hacé `git checkout <commit-anterior>` y corré `docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build && docker compose --env-file .env.production -f docker-compose.prod.yml restart frontend`; después volvé a `main`.
- **Rollback de datos:** restaurá el snapshot desde el panel de DonWeb o el volcado con `gunzip -c backups/vox-AAAA-MM-DD.sql.gz | docker compose --env-file .env.production -f docker-compose.prod.yml exec -T db psql -U vox -d vox`. Nunca uses `docker compose down -v`: `-v` borra el volumen `vox_pgdata`.
- **Seguridad:** dejá solo 80/443 públicos y SSH restringido a tu IP en el Firewall Virtual; usá llaves SSH (sin contraseña) y deshabilitá el login por contraseña si es posible; `.env.production` con `chmod 600`; no publiques puertos de `db`, `backend` ni `frontend`; mantené el sistema actualizado (`apt upgrade`, reconstruir imágenes ante cambios de dependencias) y revisá logs con `docker compose ... logs`.

## 8. Checklist final de activación (2026-12-20)

- [x] Artefactos de despliegue en el repositorio: `docker-compose.prod.yml` (db pgvector, backend, frontend, Caddy; solo 80/443 públicos; healthchecks; volúmenes; rotación de logs; clave del servidor y configuración de OpenCode Console; límites de tasa), `deploy/donweb/Caddyfile` (HTTPS automático y reverse proxy), `.env.production.example`, workflow `.github/workflows/deploy.yml` por SSH a DonWeb con smoke test público, ADR 0007 y guía completa en este archivo. Se retiraron `render.yaml` y `frontend/vercel.json`.
- [x] Modo demo con clave del servidor implementado y probado: el frontend omite el onboarding si `clave_origen=servidor`, `POST /api/provider/validate` queda bloqueado en modo servidor, `buscar_web` usa la API HTTP de OpenCode Console cuando `WEB_SEARCH_PROVIDER=opencode` y las peticiones llevan `x-opencode-session`.
- [x] CI documentado y verificado localmente en el repositorio (backend, frontend, E2E y build de imágenes según `.github/workflows/ci.yml`); el CD se omite sin fallar mientras `DEPLOY_ENABLED` no sea `true`.
- [ ] Contratar y pagar el Cloud Server / Docker Hosting Cloud en DonWeb (4 vCPU / 4 GB / 20 GB recomendado) con Ubuntu/Debian + Docker, y el dominio — **bloqueado: requiere pago y credenciales del propietario**.
- [ ] Crear la cuenta de OpenCode Console con saldo, fijar presupuesto/límite de gasto y crear la clave de servicio `oc_sk_...` con permisos «Models only» — **bloqueado: requiere pago y credenciales del propietario**.
- [ ] Configurar DNS (registro A al servidor), Firewall Virtual (80/443 público, SSH solo IP del administrador) y preparar el servidor (llaves SSH, UFW, `/opt/vox`, `.env.production`) — **bloqueado: requiere el servidor activo**.
- [ ] Hacer push de los commits locales a `origin/main`, desplegar (manual o workflow con `DEPLOY_ENABLED=true`, `PUBLIC_URL`, secretos `DONWEB_*`) y ver el CI en verde en GitHub — **pendiente de publicar el repositorio y del servidor**.
- [ ] La URL pública sirve la SPA por HTTPS/WSS y muestra la cabina sin pedir ninguna clave al visitante — **bloqueado: requiere el despliegue activo**.
- [ ] Smoke test público (`/`, `/api/health` y `/api/ready`) en verde tras el primer despliegue — **bloqueado: requiere el despliegue activo**.
- [ ] Verificación manual de un **Turno** real de **Pulsar para hablar**, una búsqueda web y la voz en español usando la clave del servidor en la URL pública — **bloqueado: requiere URL pública activa y saldo en OpenCode Console**.
- [ ] Añadir la URL pública real al README, a `docs/portafolio.md` y al ticket 15 — **bloqueado: requiere el despliegue activo**.
