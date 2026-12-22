# Despliegue público de Vox en DonWeb

Arquitectura: un **Cloud Server / Docker Hosting Cloud de DonWeb** (Ubuntu o Debian con Docker y Docker Compose) ejecuta todo el sistema con [`docker-compose.prod.yml`](../docker-compose.prod.yml): PostgreSQL 17 + pgvector, backend FastAPI, frontend Nginx y **Caddy** como proxy reverso con HTTPS automático de Let's Encrypt. Reemplaza a Vercel + Render + Neon (ver [ADR 0007](adr/0007-despliegue-donweb-docker.md)). La instancia pública funciona en **modo demo con clave del servidor**: el propietario configura una clave de **OpenCode Console (créditos, pago por uso)** en `/opt/vox/.env.production` y el visitante solo entra a la URL y prueba Vox sin introducir ninguna **Clave** (decisión en [ADR 0006](adr/0006-demo-publica-clave-servidor-opencode.md)). Si no se define `OPENAI_API_KEY`, la app muestra el onboarding BYOK.

> **Estado de la activación (2026-12-20):** los artefactos de despliegue (`docker-compose.prod.yml`, `deploy/donweb/Caddyfile`, `.env.production.example`, `.github/workflows/deploy.yml`), el modo demo con clave del servidor y la búsqueda web por la API HTTP de OpenCode Console están listos en el repositorio, pero la activación pública está **pendiente de los servicios pagados y las credenciales del propietario** (Cloud Server y dominio en DonWeb + cuenta de OpenCode Console con saldo y clave de servicio). No hay ninguna URL pública verificada todavía: `vox.tudominio.com` es un **ejemplo/placeholder**, no una dirección activa. El workflow `Deploy` se omite mientras `DEPLOY_ENABLED` no sea `true`. Consulta el checklist final en la sección 9.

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

## 8. Smoke local de producción

Script reproducible cross-platform (Python del venv del backend, sin dependencias nuevas): [`scripts/smoke_produccion.py`](../scripts/smoke_produccion.py). Usa el compose real [`docker-compose.prod.yml`](../docker-compose.prod.yml) con un override versionado de smoke ([`deploy/smoke/docker-compose.smoke.yml`](../deploy/smoke/docker-compose.smoke.yml)) y la plantilla [`.env.production.example`](../.env.production.example), siempre en un proyecto Compose aislado (`vox-smoke-t11`).

```bash
# Desde la raíz del repositorio
backend/.venv/Scripts/python.exe scripts/smoke_produccion.py      # Windows
backend/.venv/bin/python scripts/smoke_produccion.py              # Linux/macOS
# Solo validaciones estáticas (no levanta el stack ni necesita el daemon):
backend/.venv/Scripts/python.exe scripts/smoke_produccion.py --solo-validar
```

Opciones: `--proyecto` (por defecto `vox-smoke-t11`), `--puerto` (por defecto uno libre) y `--espera` (segundos máximos de espera, por defecto 300). Requiere Docker con Compose v2; si faltan el comando `docker`, el plugin Compose o el daemon no responde, termina con código 2 y un mensaje claro (sin traza).

**Qué verifica**

1. Estático: que `.env.production.example` documente todas las variables que exige `Settings` del backend (más `DOMAIN`, `POSTGRES_PASSWORD`, `CORS_ORIGINS` y `OPENAI_API_KEY`, que pide el compose); que `docker compose --env-file .env.production.example -f docker-compose.prod.yml config --quiet` sea válido; que `docker compose config --format json` muestre que en producción solo **Caddy** publica puertos (80/443) y que `db`, `backend` y `frontend` quedan internos; y que el override combinado sea válido, publique solo Caddy en `127.0.0.1:<puerto>` (con `!override` en `ports`), use el `Caddyfile` real con `DOMAIN=http://127.0.0.1:<puerto>` (HTTP local, sin ACME) y fije `OPENAI_API_KEY=sk-smoke-fake`, `OPENAI_BASE_URL=http://fake-provider:8787/v1`, `WEB_SEARCH_PROVIDER=none` y `CORS_ORIGINS=http://127.0.0.1:<puerto>`.
2. Stack real levantado con `docker compose ... -p vox-smoke-t11 up -d --wait`: PostgreSQL 17 + pgvector, backend con migraciones Alembic al arrancar, frontend Nginx y Caddy con el `Caddyfile` real. El servicio `fake-provider` del override usa la imagen del backend y monta `backend/tests` en solo lectura para ejecutar `python -m tests.fake_provider_server` (el **Proveedor falso**) dentro de la red Compose con `FAKE_PROVIDER_HOST=0.0.0.0`.
3. Comportamiento a través del mismo origen (Caddy → Nginx → backend): `GET /` → 200 con HTML de la SPA; cabeceras de seguridad de Nginx presentes en `/` y `/api/health`; `/api/health` y `/api/ready` → 200; `/api/provider/defaults` → `clave_origen=servidor`, búsqueda web nativa desactivada y `base_url` del Proveedor falso sin exponer la **Clave**; `POST /api/provider/validate` → 403 (`peticion_invalida`); y un **Turno** completo por WebSocket `/ws/conversation`: `session.init` con perfil UUID nuevo, idioma `es`, zona `Europe/Madrid` y **sin** `proveedor` (el visitante no aporta **Clave**) → `session.ready` con `clave_origen=servidor`; `utterance` + WAV corto en binario → `turn.accepted`, `transcript.user` («hola vox»), `assistant.delta`, `assistant.audio` (WAV válido en base64), `assistant.done` con estado `completado` y texto «Hola, soy Vox.».
4. Limpieza garantizada en `finally`: `docker compose ... down -v --remove-orphans --rmi local` y comprobación de que no queden contenedores, redes, volúmenes ni imágenes etiquetados con el proyecto de smoke. No toca `.env`, `.env.local` ni contenedores de otros proyectos.

**Resultado (21/12/2026)**

- Commit ejecutado: `9d15f5b` (rama `feat/p2-11-smoke`, basada en `feat/vox-evals`).
- Condiciones: Windows 11 Pro, Docker 29.1.3, Docker Compose v2.40.3-desktop.1, Python 3.13 (venv del backend), con caché de BuildKit; **Proveedor falso** determinista, sin red externa ni claves reales.
- Resultado: **12/12 verificaciones OK**, código de salida 0, 62,8 s (la primera ejecución, con construcción de imágenes sin caché de capas, tardó 133,2 s: 80,3 s de build). Proyecto `vox-smoke-t11` eliminado por completo al final (0 contenedores, redes, volúmenes e imágenes restantes; los contenedores de otros proyectos siguieron intactos).

```text
Smoke local de producción de Vox (proyecto=vox-smoke-t11, origen=http://127.0.0.1:56686)
Validaciones estáticas:
  ... Cobertura de variables de .env.production.example OK (0.39 s)
  ... docker compose config de producción (solo Caddy publica 80/443) OK (0.64 s)
  ... docker compose config con override de smoke (solo Caddy en loopback) OK (0.69 s)
Stack de producción aislado:
  ... Construir imágenes (puede tardar la primera vez) OK (14.34 s)
  ... Levantar contenedores (up -d --wait) OK (23.69 s)
  ... Esperar /api/ready OK (0.71 s)
  ... GET / sirve la SPA con cabeceras de seguridad OK (0.57 s)
  ... GET /api/health responde 200 OK (0.59 s)
  ... GET /api/ready responde 200 OK (0.65 s)
  ... GET /api/provider/defaults en modo servidor OK (0.51 s)
  ... POST /api/provider/validate responde 403 OK (0.53 s)
  ... Turno completo por WebSocket sin Clave del visitante OK (1.56 s)
  ... Limpiar stack (down -v --remove-orphans --rmi local) OK (17.53 s)

Smoke OK: 12 verificaciones en 62.8 s; proyecto vox-smoke-t11 limpio.
```

**Ajustes aplicados para el smoke**

- `.env.production.example`: se documentaron `DATABASE_URL` (derivada por el compose) y `OPEN_METEO_GEOCODING_URL`/`OPEN_METEO_FORECAST_URL`, que faltaban para cubrir todas las variables de `Settings`; el test de documentación lo comprueba.
- `backend/tests/fake_provider.py` y `fake_provider_server.py`: host configurable (`FAKE_PROVIDER_HOST`, por defecto `127.0.0.1` como antes) para que el **Proveedor falso** escuche en la red Compose.
- No hizo falta cambiar `docker-compose.prod.yml` ni `deploy/donweb/Caddyfile`: el `Caddyfile` real funciona con `DOMAIN=http://127.0.0.1:<puerto>` (HTTP explícito, sin ACME).

**Límites de esta verificación**

- No cubre emisión/renovación de certificados TLS de Let's Encrypt (ACME), DNS, firewall de DonWeb, SSH, GitHub Actions ni la URL pública real: el smoke usa HTTP local en loopback y la activación sigue **pendiente de los servicios pagados y las credenciales del propietario** (sección 9).
- No usa OpenCode Console real (la **Clave** es ficticia y el upstream es el **Proveedor falso**): no valida saldo, modelos, voces ni búsqueda web reales.
- No abre un navegador: verifica el contrato HTTP/WebSocket; la UI, el micrófono y la reproducción de audio en navegador siguen cubiertos por las pruebas E2E y por la verificación manual de la sección 6.
- Se ejecutó en Windows 11 con Docker Desktop; el script es Python estándar y se apoya en `docker compose` v2 (`!override` requiere Compose ≥ 2.24), pero no se corrió en Linux/macOS en esta fecha.

## 9. Checklist final de activación (2026-12-20)

- [x] Artefactos de despliegue en el repositorio: `docker-compose.prod.yml` (db pgvector, backend, frontend, Caddy; solo 80/443 públicos; healthchecks; volúmenes; rotación de logs; clave del servidor y configuración de OpenCode Console; límites de tasa), `deploy/donweb/Caddyfile` (HTTPS automático y reverse proxy), `.env.production.example`, workflow `.github/workflows/deploy.yml` por SSH a DonWeb con smoke test público, ADR 0007 y guía completa en este archivo. Se retiraron `render.yaml` y `frontend/vercel.json`.
- [x] Modo demo con clave del servidor implementado y probado: el frontend omite el onboarding si `clave_origen=servidor`, `POST /api/provider/validate` queda bloqueado en modo servidor, `buscar_web` usa la API HTTP de OpenCode Console cuando `WEB_SEARCH_PROVIDER=opencode` y las peticiones llevan `x-opencode-session`.
- [x] CI documentado y verificado localmente en el repositorio (backend, frontend, E2E y build de imágenes según `.github/workflows/ci.yml`); el CD se omite sin fallar mientras `DEPLOY_ENABLED` no sea `true`.
- [x] Smoke local de producción ejecutado contra el stack real en local (21/12/2026, commit `9d15f5b`): compose de producción y override de smoke, SPA, cabeceras de seguridad, salud, modo servidor y **Turno** completo por WebSocket con **Proveedor falso**, con limpieza total del proyecto aislado (sección 8). No cubre TLS/ACME, DNS, firewall, proveedor real ni navegador.
- [ ] Contratar y pagar el Cloud Server / Docker Hosting Cloud en DonWeb (4 vCPU / 4 GB / 20 GB recomendado) con Ubuntu/Debian + Docker, y el dominio — **bloqueado: requiere pago y credenciales del propietario**.
- [ ] Crear la cuenta de OpenCode Console con saldo, fijar presupuesto/límite de gasto y crear la clave de servicio `oc_sk_...` con permisos «Models only» — **bloqueado: requiere pago y credenciales del propietario**.
- [ ] Configurar DNS (registro A al servidor), Firewall Virtual (80/443 público, SSH solo IP del administrador) y preparar el servidor (llaves SSH, UFW, `/opt/vox`, `.env.production`) — **bloqueado: requiere el servidor activo**.
- [ ] Hacer push de los commits locales a `origin/main`, desplegar (manual o workflow con `DEPLOY_ENABLED=true`, `PUBLIC_URL`, secretos `DONWEB_*`) y ver el CI en verde en GitHub — **pendiente de publicar el repositorio y del servidor**.
- [ ] La URL pública sirve la SPA por HTTPS/WSS y muestra la cabina sin pedir ninguna clave al visitante — **bloqueado: requiere el despliegue activo**.
- [ ] Smoke test público (`/`, `/api/health` y `/api/ready`) en verde tras el primer despliegue — **bloqueado: requiere el despliegue activo**.
- [ ] Verificación manual de un **Turno** real de **Pulsar para hablar**, una búsqueda web y la voz en español usando la clave del servidor en la URL pública — **bloqueado: requiere URL pública activa y saldo en OpenCode Console**.
- [ ] Añadir la URL pública real al README, a `docs/portafolio.md` y al ticket 15 — **bloqueado: requiere el despliegue activo**.

## 10. Observabilidad opcional (OpenTelemetry)

Las trazas OpenTelemetry GenAI de Vox son **opt-in y están apagadas por defecto**: sin el extra `[otel]` y sin endpoint OTLP configurado la instrumentación es no-op y no importa el SDK. En producción no se levanta ningún colector; `docker-compose.prod.yml` ya pasa estas variables al backend con sus valores apagados por defecto y se pueden activar más adelante editando `.env.production` sin tocar el compose:

| Variable | Por defecto | Uso |
|---|---|---|
| `OTEL_SERVICE_NAME` | `vox-backend` | `service.name` del resource OTel |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | vacío | Endpoint base OTLP HTTP/protobuf (Vox agrega `/v1/traces`); vacío = no-op |
| `OTEL_EXPORTER_OTLP_TRACES_ENDPOINT` | vacío | Endpoint completo de trazas; prioridad sobre el base |
| `OTEL_EXPORTER_OTLP_PROTOCOL` | `http/protobuf` | Único protocolo admitido |
| `OTEL_SDK_DISABLED` | `false` | `true` desactiva por completo OTel (no-op) |
| `OTEL_INSTRUMENTATION_GENAI_CAPTURE_CONTENT` | `NO_CONTENT` | Único valor soportado; la captura de contenido no está implementada |

- La exportación es OTLP HTTP/protobuf con `BatchSpanProcessor` y `force_flush()` al apagar el backend; la privacidad por defecto excluye textos, **Recuerdos**, audio, vectores, **Clave** y mensajes de excepciones.
- Para inspeccionar trazas en local, el perfil Compose opcional [`deploy/observabilidad/docker-compose.otel.yml`](../deploy/observabilidad/docker-compose.otel.yml) levanta colector OpenTelemetry + Jaeger (`http://localhost:16686`). Requiere instalar el extra `[otel]` en el backend (`pip install -e ".[otel]"`); la imagen Docker base no lo incluye.
- Árbol de spans, atributos `gen_ai.*`/`vox.*` de semconv-genai v0.1.0, huecos del estándar, traza de ejemplo sanitizada y comandos de regeneración: [`docs/observabilidad.md`](observabilidad.md) y [ADR 0009](adr/0009-otel-genai-opt-in.md).
