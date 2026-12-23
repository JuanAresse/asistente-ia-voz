# Despliegue público de Vox en DonWeb

Arquitectura: un **Cloud Server / Docker Hosting Cloud de DonWeb** (Ubuntu o Debian con Docker y Docker Compose) ejecuta todo el sistema con [`docker-compose.prod.yml`](../docker-compose.prod.yml): PostgreSQL 17 + pgvector, backend FastAPI, frontend Nginx y **Caddy** como proxy reverso con HTTPS automático de Let's Encrypt. Reemplaza a Vercel + Render + Neon (ver [ADR 0007](adr/0007-despliegue-donweb-docker.md)). La instancia pública funciona en **modo demo con clave del servidor**: el propietario configura una clave de **OpenCode Console (créditos, pago por uso)** en `/opt/vox/.env.production` y el visitante solo entra a la URL y prueba Vox sin introducir ninguna **Clave** (decisión en [ADR 0006](adr/0006-demo-publica-clave-servidor-opencode.md)). Si no se define `OPENAI_API_KEY`, la app muestra el onboarding BYOK.

> **Estado de la activación (2026-12-23):** los artefactos de despliegue (`docker-compose.prod.yml`, `deploy/donweb/Caddyfile`, `.env.production.example`, `.github/workflows/deploy.yml`), el modo demo con clave del servidor, el wizard de activación y el smoke local reproducible están listos y verificados en local. La activación pública sigue **pendiente de los servicios pagos y las credenciales del propietario** (Cloud Server y dominio en DonWeb + cuenta de OpenCode Console con saldo y clave de servicio `oc_sk_...`). No hay ninguna URL pública verificada todavía: `vox.tudominio.com` es un **ejemplo/placeholder**, no una dirección activa. El workflow `Deploy` se omite mientras `DEPLOY_ENABLED` no sea `true`. Consulta el checklist final en la sección 13.

## 0. Runbook de activación y wizard

El runbook tiene diez **pasos** numerados (1–10) en la tabla siguiente. El wizard interactivo recorre nueve **etapas** humanas (`TOTAL_STAGES=9`): sus etapas 1–8 corresponden a los pasos 1–8 del runbook y su etapa 9 agrupa los pasos 9 (primer despliegue y verificación pública) y 10 (rollback y backups). Cada valor que se captura tiene un único destino; los secretos nunca se versionan ni se pegan en GitHub salvo los cuatro secretos SSH que usa el workflow de deploy.

| Paso | Acción | Valores que se capturan | Dónde se guardan |
|---|---|---|---|
| 1 | Contratar Cloud Server / Docker Hosting Cloud y dominio en DonWeb | — | Credenciales de DonWeb en tu gestor de contraseñas (nada en el repo) |
| 2 | Generar llave SSH propia y anotar IP, puerto SSH propio y usuario | `DONWEB_HOST`, `DONWEB_PORT`, `DONWEB_USER`, ruta de la llave privada | Secretos de GitHub (paso 8); llave privada en tu máquina (`~/.ssh/`) |
| 3 | Crear registros DNS `A` de `@` y `www` hacia la IP | `DOMAIN` | `/opt/vox/.env.production` en el servidor (modo 600) |
| 4 | Configurar Firewall Virtual de DonWeb: 80/443 público y SSH solo tu IP | — | Panel de DonWeb |
| 5 | Preparar servidor: UFW, swap, `/opt/vox`, clonar repo y `chmod 600 .env.production` | — | Servidor |
| 6 | Completar `.env.production` | `DOMAIN`, `CORS_ORIGINS`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `OPENAI_API_KEY` (`oc_sk_...`) | `/opt/vox/.env.production` (modo 600); nunca en Git ni en GitHub |
| 7 | Crear cuenta de OpenCode Console con saldo y límite de gasto y una service account `Models only` | `OPENAI_API_KEY` (`oc_sk_...`) | Solo en `/opt/vox/.env.production`; nunca en GitHub ni en el repo |
| 8 | Cargar secretos y variables de GitHub Actions y activar el workflow | Secretos `DONWEB_HOST`, `DONWEB_PORT`, `DONWEB_USER`, `DONWEB_SSH_PRIVATE_KEY`; variables `PUBLIC_URL`, `DONWEB_APP_DIR` (opcional) y `DEPLOY_ENABLED=true` | GitHub → Settings → Secrets and variables → Actions |
| 9 | Desplegar (push a `main` o `workflow_dispatch`) y verificar la URL pública | `PUBLIC_URL`; smoke `/`, `/api/health`, `/api/ready`; Turno real con voz y búsqueda web | La URL pública real verificada se anota en README (ES/EN), `docs/portafolio.md` y el ticket 15 |
| 10 | Rollback y backups | — | Snapshots de DonWeb + volcados `pg_dump` fuera del servidor |

### Wizard interactivo de activación

[`scripts/wizard_activacion_vox.sh`](../scripts/wizard_activacion_vox.sh) recorre las nueve etapas humanas en orden (DonWeb, SSH, DNS, firewall, preparación del servidor, `.env.production`, OpenCode Console, secretos/variables de GitHub y verificación/rollback), abre las URLs en el navegador, pide los valores (con entrada oculta para secretos), escribe `.env.production` de forma idempotente con `write_env`, carga secretos y variables con `gh secret set`/`gh variable set` y muestra un resumen final con lo que quedó pendiente.

```bash
# Desde la raíz del repositorio (Linux, macOS o Git Bash en Windows)
bash scripts/wizard_activacion_vox.sh
# Opcional: escribir en otra ruta (por defecto .env.production en la raíz del repo)
VOX_ENV_FILE=/ruta/a/.env.production bash scripts/wizard_activacion_vox.sh
```

- **Requisitos:** `bash` (Linux/macOS/Git Bash en Windows), `gh` autenticado (`gh auth login`) para cargar secretos y variables solo; si `gh` no está o no está autenticado, el wizard avisa y deja anotados los nombres para cargarlos a mano. `ssh`/`scp` solo se usan en los comandos que el wizard imprime para que los ejecutes vos: el wizard **no** ejecuta SSH, `scp`, UFW ni `docker compose`, e imprime las `scp`/`ssh` para subir `.env.production` a `/opt/vox/.env.production` con `chmod 600`.
- **Secretos:** `OPENAI_API_KEY` (`oc_sk_...`) y `POSTGRES_PASSWORD` se piden con entrada oculta; si `POSTGRES_PASSWORD` se deja vacía se genera una aleatoria hexadecimal; ningún valor secreto se imprime al final ni se pasa como argumento visible (los secretos de GitHub viajan por stdin a `gh`). `DONWEB_SSH_PRIVATE_KEY` se lee del archivo local indicado y nunca se muestra.
- **Idempotencia:** re-ejecutarlo actualiza las líneas existentes de `.env.production` (que queda con modo `600`) y sobrescribe los secretos/variables de GitHub por nombre; no borra valores ajenos del archivo.
- **Validación estática (Fase B, sin ejecutarlo):** `bash -n scripts/wizard_activacion_vox.sh` en verde (y `shellcheck --shell=bash scripts/wizard_activacion_vox.sh` si está instalado); el test [`backend/tests/test_despliegue_documentacion.py`](../backend/tests/test_despliegue_documentacion.py) comprueba sintaxis, bit ejecutable, que las etapas coinciden con `TOTAL_STAGES`, la trazabilidad de cada valor de `.env.production` y que cada `set_secret`/`set_var` coincide exactamente con los `secrets.*`/`vars.*` de [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml). El wizard **no se ejecutó end-to-end** en Fase B.

## 1. Contratar el Cloud Server y el dominio en DonWeb

DonWeb vende la misma infraestructura como **Docker Hosting Cloud** (Docker y Docker Compose preinstalados) o como **Cloud Server** con la imagen Click&Go **Docker**. **No** uses Web Hosting compartido, Node.js Hosting ni WordPress Hosting: no dan root, Docker, PostgreSQL con pgvector ni control de WebSockets.

1. Contrata un **Cloud Server / Docker Hosting Cloud** con estos recursos recomendados:
   - **4 vCPU, 4 GB RAM, 20 GB NVMe, 1 TB de transferencia** (mínimo viable 2 vCPU / 2 GB / 20 GB; si el presupuesto lo permite, 4 vCPU / 8 GB / 30 GB da más margen para builds).
   - Pago anual de 12 meses si querés el dominio gratis por 1 año (TLDs `.ONLINE`, `.SITE`, `.WEBSITE`, `.STORE` o `.UNO`; `.com`/`.com.ar` se registran aparte). Revisa el precio de renovación y los impuestos mostrados en el carrito.
2. En el asistente de creación elige **Ubuntu 24.04 LTS** (o 22.04 / Debian 12/13) con el stack **Docker**.
3. Guarda las credenciales de DonWeb en tu gestor de contraseñas.
4. Dominio: si lo registrás en DonWeb queda asociado a tu cuenta; si usás otro registrador, igual podés configurar el DNS en DonWeb o en tu proveedor externo (paso 3).

## 2. Llave SSH, puerto propio y datos de conexión

1. Genera un par de llaves SSH locales y pega la **clave pública** (`id_ed25519.pub`) en el campo «Llave SSH pública» del formulario de creación (o en *Software y accesos → SSH*):

   ```bash
   ssh-keygen -t ed25519 -C vox-donweb -f ~/.ssh/id_ed25519
   cat ~/.ssh/id_ed25519.pub
   ```

2. Cuando el servidor esté listo, anota en *Mi cuenta → Mis Servicios → Cloud & IaaS → Gestionar → Software y accesos → SSH*:
   - `DONWEB_HOST`: **IP pública** del servidor.
   - `DONWEB_PORT`: **puerto SSH propio** (no es el 22; cada máquina de DonWeb usa uno distinto).
   - `DONWEB_USER`: usuario SSH (`root`, o un usuario con `sudo` como `vox`).
   - La ruta local de tu clave privada (`~/.ssh/id_ed25519`), que el workflow guarda como secreto `DONWEB_SSH_PRIVATE_KEY`.
3. Guarda la contraseña de `root` en tu gestor de contraseñas por si la necesitás; el acceso normal será con llave.

## 3. DNS

- Si registrás el dominio en DonWeb: en *Mis Servicios → Cloud & IaaS → Dominios y DNS* agregá el dominio apuntando al servidor (o creá un registro **A** `@` → IPv4 del servidor). Para `www`, agregá otro registro A hacia la misma IP o un CNAME a `@`.
- Si usás un proveedor de DNS externo (Cloudflare, etc.), creá allí el registro **A** `@` y el de `www` hacia la IPv4 del servidor y esperá la propagación.
- Verifica la propagación antes de seguir: `dig +short TU_DOMINIO` o `nslookup TU_DOMINIO` debe devolver la IP de `DONWEB_HOST`.
- El dominio se captura como `DOMAIN` en `.env.production` (sin `https://` ni barra final) y `CORS_ORIGINS` se deriva como `https://` + `DOMAIN`.

## 4. Firewall Virtual de DonWeb

En el panel de DonWeb, **Firewall Virtual** del servidor (política por defecto *Drop*):

- Abrí **TCP 80** y **TCP 443** para cualquier IP (`0.0.0.0/0`). El 80 es obligatorio para que Let's Encrypt valide el certificado (HTTP-01) y Caddy redirige a HTTPS.
- Abrí tu **puerto SSH personalizado** (`DONWEB_PORT`) solo para tu IP actual (no lo dejes abierto a todo Internet).
- **No** abras 5432, 8000 ni 8080: PostgreSQL, backend y frontend solo se alcanzan dentro de la red interna de Docker.

> El servidor Cloud Server de DonWeb usa un puerto SSH distinto en cada máquina; consultalo siempre en el panel y no uses el 22 por defecto.

## 5. Preparar el servidor y clonar en `/opt/vox`

Conectate por SSH (`ssh -i ~/.ssh/id_ed25519 -p PUERTO USER@IP`) y ejecutá:

```bash
# Actualizar el sistema e instalar herramientas básicas
apt update && apt upgrade -y
apt install -y curl ca-certificates ufw git

# Opcional: usuario con sudo para operar sin root
adduser vox
usermod -aG sudo vox
# Copiá tu clave pública para el nuevo usuario y probá entrar con él:
#   mkdir -p /home/vox/.ssh && chmod 700 /home/vox/.ssh
#   cp ~/.ssh/authorized_keys /home/vox/.ssh/authorized_keys
#   chown -R vox:vox /home/vox/.ssh && chmod 600 /home/vox/.ssh/authorized_keys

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

# Clonar el repositorio en /opt/vox y preparar la plantilla de entorno
mkdir -p /opt/vox
chown "$USER":"$USER" /opt/vox
git clone https://github.com/JuanAresse/asistente-ia-voz.git /opt/vox
cd /opt/vox
cp .env.production.example .env.production
chmod 600 .env.production
```

- Reemplazá `PUERTO_SSH` por tu `DONWEB_PORT` real también en UFW.
- El repositorio tiene que estar publicado en GitHub (hacé push de `main`) o clonado por otro medio en `/opt/vox`.
- Comprobá que el Firewall Virtual de DonWeb tenga abiertos 80/443 y tu puerto SSH (sección 4), y que no haya otro servicio ocupando 80/443.

## 6. Crear `.env.production` en el servidor (`chmod 600`)

El archivo vive **solo** en `/opt/vox/.env.production` (ignorado por Git), con permisos `600`. Podés generarlo localmente con el wizard y subirlo con `scp`, o editar la copia de la plantilla en el servidor con `nano /opt/vox/.env.production`.

Valores mínimos que se capturan:

```dotenv
DOMAIN=vox.tudominio.com
CORS_ORIGINS=https://vox.tudominio.com
POSTGRES_USER=vox
POSTGRES_PASSWORD=una-contrasena-larga-y-aleatoria
POSTGRES_DB=vox
OPENAI_API_KEY=oc_sk_...            # clave de servicio de OpenCode Console (solo aquí)
```

- `DOMAIN`: dominio público **sin** `https://` ni barra final (ejemplo/placeholder: `vox.tudominio.com`).
- `CORS_ORIGINS`: exactamente `https://` + tu dominio (el navegador envía ese `Origin` al WebSocket).
- `POSTGRES_*`: credenciales de PostgreSQL 17 + pgvector; `POSTGRES_PASSWORD` debe ser larga y aleatoria (el wizard la genera si la dejás vacía). `DATABASE_URL` la deriva `docker-compose.prod.yml` con el host interno `db:5432`.
- `OPENAI_API_KEY`: la clave de servicio `oc_sk_...` de OpenCode Console (paso 7). Es el único lugar donde vive; **nunca** se sube al repositorio ni a GitHub.
- El resto de variables (`OPENAI_BASE_URL`, modelos, voces Kokoro, `WEB_SEARCH_PROVIDER=opencode`, `OPENCODE_WEB_SEARCH_URL`, límites de tasa y variables OTel opcionales apagadas) ya tienen valores recomendados en `docker-compose.prod.yml` y `.env.production.example`; se pueden sobrescribir en `.env.production` si hace falta.

Subida desde tu máquina (si usás el wizard, al final del paso 7 imprime estos comandos con tus valores):

```bash
scp -i ~/.ssh/id_ed25519 -P PUERTO .env.production USER@IP:/opt/vox/.env.production
ssh -i ~/.ssh/id_ed25519 -p PUERTO USER@IP 'chmod 600 /opt/vox/.env.production && ls -l /opt/vox/.env.production'
```

Verificá en el servidor que el archivo no sea legible por otros (`-rw-------`). No subas `.env.production` al repositorio.

## 7. OpenCode Console: cuenta, saldo, límite y clave `oc_sk_...`

Vox necesita chat, STT, TTS, embeddings y búsqueda web. En la demo pública se centralizan en **OpenCode Console con saldo prepago** (no en la suscripción OpenCode Go, que está orientada a agentes de código y no incluye audio):

1. Entra en <https://opencode.ai/console>, crea una cuenta/workspace y añade saldo en **Billing → Top up balance** (la recarga tiene una comisión de 4,6 % + 0,31 USD; el saldo se gasta por uso).
2. Configura un **presupuesto/límite de gasto** acotado para el workspace en Console y evita dejar una tarjeta con auto-recarga ilimitada.
3. En **API → Service accounts**, crea una cuenta de servicio (por ejemplo `vox-demo`) con una API key `oc_sk_...` de permisos **Models only** (sirve para chat, embeddings, audio y búsqueda web de Console) y caducidad razonable.
4. Copia la clave una sola vez: se usa como `OPENAI_API_KEY` en `/opt/vox/.env.production` (paso 6) y **nunca** se escribe en el repositorio ni en GitHub. Si ya tenías el wizard abierto y dejaste la clave vacía, pecala cuando la pida el paso 7 (entrada oculta).
5. Endpoints y modelos recomendados (ya vienen por defecto en `docker-compose.prod.yml` y `.env.production.example`):
   - `OPENAI_BASE_URL=https://opencode.ai/inference/openai/v1`
   - `DEFAULT_CHAT_MODEL=deepseek-v4.1-flash`
   - `DEFAULT_STT_MODEL=whisper-large-v3-turbo`
   - `DEFAULT_TTS_MODEL=kokoro-82m`
   - `DEFAULT_EMBEDDINGS_MODEL=text-embedding-3-small`
   - `DEFAULT_TTS_VOICE_ES=ef_dora`, `DEFAULT_TTS_VOICE_EN=af_heart`
   - `WEB_SEARCH_PROVIDER=opencode` y `OPENCODE_WEB_SEARCH_URL=https://opencode.ai/console/api/websearch` (0,01 USD por búsqueda).

## 8. Secretos y variables de GitHub Actions; activación de `DEPLOY_ENABLED`

El workflow [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) se activa cuando definís la variable `DEPLOY_ENABLED=true` y los secretos de DonWeb. En *Settings → Secrets and variables → Actions*:

| Tipo | Nombre | Valor | Dónde se guarda |
|---|---|---|---|
| Secreto | `DONWEB_HOST` | IP pública del Cloud Server | GitHub Actions (secreto) |
| Secreto | `DONWEB_PORT` | Puerto SSH propio del servidor | GitHub Actions (secreto) |
| Secreto | `DONWEB_USER` | Usuario SSH (`root` o `vox`) | GitHub Actions (secreto) |
| Secreto | `DONWEB_SSH_PRIVATE_KEY` | Contenido completo de la clave privada (`id_ed25519`) asociada a la pública cargada en el servidor | GitHub Actions (secreto) |
| Variable | `DEPLOY_ENABLED` | `true` para activar el workflow | GitHub Actions (variable) |
| Variable | `PUBLIC_URL` | URL HTTPS pública sin barra final (por ejemplo `https://vox.tudominio.com`) | GitHub Actions (variable) |
| Variable | `DONWEB_APP_DIR` | Opcional; ruta del repo en el servidor (por defecto `/opt/vox`) | GitHub Actions (variable) |

El wizard los carga con `gh secret set`/`gh variable set` (via stdin para secretos); a mano sería:

```bash
gh secret set DONWEB_HOST --body "IP_O_HOST"
gh secret set DONWEB_PORT --body "PUERTO_SSH"
gh secret set DONWEB_USER --body "root"
gh secret set DONWEB_SSH_PRIVATE_KEY < ~/.ssh/id_ed25519
gh variable set PUBLIC_URL --body "https://TU_DOMINIO"
gh variable set DONWEB_APP_DIR --body "/opt/vox"
gh variable set DEPLOY_ENABLED --body "true"
```

En cada push a `main` (o al ejecutarlo manualmente con `workflow_dispatch`), el job:

1. Configura la clave SSH y agrega el host a `known_hosts` con `ssh-keyscan`.
2. Entra por SSH al servidor, hace `git fetch --prune origin && git pull --ff-only origin main` en `DONWEB_APP_DIR` (`/opt/vox` por defecto), reconstruye y levanta los contenedores con `docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build`, reinicia `frontend` y muestra `ps`.
3. Ejecuta un smoke test público contra `$PUBLIC_URL`, `/api/health` y `/api/ready` con reintentos.

La clave de OpenCode Console (`oc_sk_...`) **no** se guarda en GitHub: vive solo en `/opt/vox/.env.production` del servidor (permisos `600`). El repositorio debe estar clonado en `/opt/vox` y sin cambios locales en archivos versionados (`.env.production` está ignorado por git). Si preferís desplegar manualmente, ejecutá vos los mismos comandos de la sección 9.

## 9. Primer despliegue y verificación pública

Despliegue manual (alternativa al workflow):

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
- Verificá desde tu máquina (smoke público):

```bash
curl -I https://vox.tudominio.com
curl -fsS https://vox.tudominio.com/api/health
curl -fsS https://vox.tudominio.com/api/ready
```

- Si el certificado no se emite, revisá que el dominio apunte a la IPv4 correcta, que 80/443 estén abiertos en DonWeb y en UFW, y que no haya otro servicio usando esos puertos. No reintentes muchas veces seguidas: Let's Encrypt bloquea intentos fallidos.

**Verificación manual en la URL pública (pendiente tras activar):**

1. Abrí la URL pública en una ventana de incógnito: debe aparecer directamente la cabina de Vox, **sin onboarding de Clave** ni pedir ninguna key (el servidor usa su clave de OpenCode Console). **Ajustes** debe mostrar el proveedor del servidor en solo lectura y las capacidades activas (incluida Búsqueda web).
2. Mantén pulsado **Hablar** y di algo: verás tu transcripción, la respuesta en streaming y oirás la voz en español. Prueba también **Manos libres** e **Interrupción**.
3. Pide una búsqueda («busca en la web…»): debe ejecutar `buscar_web` y mostrar fuentes citadas enlazadas (se factura a 0,01 USD por búsqueda en OpenCode Console).
4. Prueba un cambio de idioma (interfaz/conversación) y el **Panel de memoria**; confirma que no hay errores de CORS ni de WebSocket en la consola del navegador.
5. Revisa en OpenCode Console **Usage** que el gasto y las búsquedas se están descontando del saldo esperado y que el límite de tasa (`RATE_LIMIT_TURNS=30` por minuto e IP) responde `limite_velocidad` si se abusa.
6. Anota la URL pública real en el README (ES/EN), en `docs/portafolio.md` y en el ticket 15; cambia el placeholder `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR`.

## 10. Rollback, backups y seguridad

- **Backups de DonWeb:** el Cloud Server incluye backups automáticos semanales y 2 snapshots bajo demanda. Además, agregá un volcado de PostgreSQL periódico fuera del servidor, por ejemplo una tarea cron que ejecute `docker compose --env-file /opt/vox/.env.production -f /opt/vox/docker-compose.prod.yml exec -T db pg_dump -U vox vox | gzip > /opt/vox/backups/vox-$(date +\%F).sql.gz` y descargue/rote esos archivos. Probá una restauración antes de darla por buena.
- **Rollback de código:** revertí el commit en `main` y hacé push (el workflow vuelve a desplegar), o por SSH entrá en `/opt/vox`, hacé `git checkout <commit-anterior>` y corré `docker compose --env-file .env.production -f docker-compose.prod.yml up -d --build && docker compose --env-file .env.production -f docker-compose.prod.yml restart frontend`; después volvé a `main`.
- **Rollback de datos:** restaurá el snapshot desde el panel de DonWeb o el volcado con `gunzip -c backups/vox-AAAA-MM-DD.sql.gz | docker compose --env-file .env.production -f docker-compose.prod.yml exec -T db psql -U vox -d vox`. Nunca uses `docker compose down -v`: `-v` borra el volumen `vox_pgdata`.
- **Seguridad:** dejá solo 80/443 públicos y SSH restringido a tu IP en el Firewall Virtual; usá llaves SSH (sin contraseña) y deshabilitá el login por contraseña si es posible; `.env.production` con `chmod 600`; no publiques puertos de `db`, `backend` ni `frontend`; mantené el sistema actualizado (`apt upgrade`, reconstruir imágenes ante cambios de dependencias) y revisá logs con `docker compose ... logs`. La clave `oc_sk_...` solo vive en `/opt/vox/.env.production` y en OpenCode Console; si se filtra, rotala en Console y actualizá el archivo.

## 11. Smoke local de producción

Script reproducible cross-platform (Python del venv del backend, sin dependencias nuevas): [`scripts/smoke_produccion.py`](../scripts/smoke_produccion.py). Usa el compose real [`docker-compose.prod.yml`](../docker-compose.prod.yml) con un override versionado de smoke ([`deploy/smoke/docker-compose.smoke.yml`](../deploy/smoke/docker-compose.smoke.yml)) y la plantilla [`.env.production.example`](../.env.production.example), siempre en un proyecto Compose aislado (`vox-smoke-t11`).

```bash
# Desde la raíz del repositorio
backend/.venv/Scripts/python.exe scripts/smoke_produccion.py      # Windows
backend/.venv/bin/python scripts/smoke_produccion.py              # Linux/macOS
# Solo validaciones estáticas (no levanta el stack ni necesita el daemon):
backend/.venv/Scripts/python.exe scripts/smoke_produccion.py --solo-validar
```

Opciones: `--proyecto` (por defecto `vox-smoke-t11`; **debe empezar por `vox-smoke-`**: cualquier otro valor, incluido `vox`, se rechaza con error claro y código 1 antes de tocar Docker para que la limpieza `down -v` nunca pueda alcanzar el stack de producción), `--puerto` (por defecto uno libre) y `--espera` (segundos máximos de espera, por defecto 300). Requiere Docker con Compose v2; si faltan el comando `docker`, el plugin Compose o el daemon no responde, termina con código 2 y un mensaje claro (sin traza).

**Qué verifica**

1. Estático: que `.env.production.example` documente todas las variables que exige `Settings` del backend (más `DOMAIN`, `POSTGRES_PASSWORD`, `CORS_ORIGINS` y `OPENAI_API_KEY`, que pide el compose); que `docker compose --env-file .env.production.example -f docker-compose.prod.yml config --quiet` sea válido; que `docker compose config --format json` muestre que en producción solo **Caddy** publica puertos (80/443) y que `db`, `backend` y `frontend` quedan internos; y que el override combinado sea válido, publique solo Caddy en `127.0.0.1:<puerto>` (con `!override` en `ports`), use el `Caddyfile` real con `DOMAIN=http://127.0.0.1:<puerto>` (HTTP local, sin ACME) y fije `OPENAI_API_KEY=sk-smoke-fake`, `OPENAI_BASE_URL=http://fake-provider:8787/v1`, `WEB_SEARCH_PROVIDER=none` y `CORS_ORIGINS=http://127.0.0.1:<puerto>`.
2. Stack real levantado con `docker compose ... -p vox-smoke-t11 up -d --wait`: PostgreSQL 17 + pgvector, backend con migraciones Alembic al arrancar, frontend Nginx y Caddy con el `Caddyfile` real. El servicio `fake-provider` del override usa la imagen del backend y monta `backend/tests` en solo lectura para ejecutar `python -m tests.fake_provider_server` (el **Proveedor falso**) dentro de la red Compose con `FAKE_PROVIDER_HOST=0.0.0.0`.
3. Comportamiento a través del mismo origen (Caddy → Nginx → backend): `GET /` → 200 con HTML de la SPA; cabeceras de seguridad de Nginx presentes en `/` y `/api/health`; `/api/health` y `/api/ready` → 200; `/api/provider/defaults` → `clave_origen=servidor`, búsqueda web nativa desactivada y `base_url` del Proveedor falso sin exponer la **Clave**; `POST /api/provider/validate` → 403 (`peticion_invalida`); y un **Turno** completo por WebSocket `/ws/conversation`: `session.init` con perfil UUID nuevo, idioma `es`, zona `Europe/Madrid` y **sin** `proveedor` (el visitante no aporta **Clave**) → `session.ready` con `clave_origen=servidor`; `utterance` + WAV corto en binario → `turn.accepted`, `transcript.user` («hola vox»), `assistant.delta`, `assistant.audio` (WAV válido en base64), `assistant.done` con estado `completado` y texto «Hola, soy Vox.».
4. Limpieza garantizada en `finally`: `docker compose ... down -v --remove-orphans --rmi local` y comprobación de que no queden contenedores, redes, volúmenes ni imágenes etiquetados con el proyecto de smoke. No toca `.env`, `.env.local` ni contenedores de otros proyectos.

**Resultado (21/12/2026)**

- Commit ejecutado: `9d15f5b` (rama `feat/p2-11-smoke`, basada en `feat/vox-evals`).
- Condiciones: Windows 11 Pro, Docker 29.1.3, Docker Compose v2.40.3-desktop.1, Python 3.13 (venv del backend), con caché de BuildKit; **Proveedor falso** determinista, sin red externa ni claves reales.
- Resultado: **12/12 verificaciones OK**, código de salida 0, 62,8 s (la primera ejecución, con construcción de imágenes sin caché de capas, tardó 133,2 s: 80,3 s de build). Proyecto `vox-smoke-t11` eliminado por completo al final (0 contenedores, redes, volúmenes e imágenes restantes; los contenedores de otros proyectos siguieron intactos).

**Re-verificación (23/12/2026)**

- Commit ejecutado: `46a43b6` (integración `feat/vox-evals`; el compose de producción ya incluye las variables OTel apagadas por defecto).
- Script y proyecto: `scripts/smoke_produccion.py` con `--proyecto vox-smoke-t11`, Proveedor falso determinista, sin red externa ni claves reales.
- Resultado: **12/12 verificaciones OK**, código de salida 0, **113,8 s** y limpieza total del proyecto `vox-smoke-t11`. Repetir este smoke tras nuevas correcciones puede cambiar los tiempos; la fecha y el commit quedan registrados en cada ejecución.

**Re-verificación final (23/12/2026, tras las correcciones de code-review/Codex)**

- Commit ejecutado: `f40b798` (integración `feat/vox-evals` con las correcciones de code-review y Codex mergeadas; `docker-compose.prod.yml` y `.env.production.example` sin cambios respecto de `46a43b6`).
- Resultado: **12/12 verificaciones OK**, código de salida 0, **126,1 s** y limpieza total del proyecto `vox-smoke-t11` (0 contenedores, redes, volúmenes e imágenes restantes).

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

- No cubre emisión/renovación de certificados TLS de Let's Encrypt (ACME), DNS, firewall de DonWeb, SSH, GitHub Actions ni la URL pública real: el smoke usa HTTP local en loopback y la activación sigue **pendiente de los servicios pagados y las credenciales del propietario** (sección 13).
- No usa OpenCode Console real (la **Clave** es ficticia y el upstream es el **Proveedor falso**): no valida saldo, modelos, voces ni búsqueda web reales.
- No abre un navegador: verifica el contrato HTTP/WebSocket; la UI, el micrófono y la reproducción de audio en navegador siguen cubiertos por las pruebas E2E y por la verificación manual de la sección 9.
- Se ejecutó en Windows 11 con Docker Desktop; el script es Python estándar y se apoya en `docker compose` v2 (`!override` requiere Compose ≥ 2.24), pero no se corrió en Linux/macOS en esta fecha.

## 12. Observabilidad opcional (OpenTelemetry)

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
- Guía completa (`docs/observabilidad.md`), árbol de spans, atributos `gen_ai.*`/`vox.*` de semconv-genai v0.1.0, huecos del estándar, traza de ejemplo sanitizada y comandos de regeneración: [`docs/observabilidad.md`](observabilidad.md) y [ADR 0009](adr/0009-otel-genai-opt-in.md).

## 13. Checklist final deploy-ready (2026-12-23)

### 13.1 Verificado en local y en CI-config

- [x] **Tests y documentación:** suite de backend (incluidos `test_documentacion.py`, `test_documentacion_en.py`, `test_observabilidad_documentacion.py`, `test_smoke_produccion.py` y `test_despliegue_documentacion.py`), frontend, E2E y build de imágenes Docker definidos en `.github/workflows/ci.yml` y verificados en local/CI-config; enlaces relativos de README ES/EN, `GLOSSARY.md` y `docs/` válidos.
- [x] **Evals deterministas:** bancos JSON versionados con manifiesto SHA-256, arnés y graders en verde (`tool_calling`, `memoria`, `interrupcion`, `latencia`), y reporte consolidado y tabla de resultados verificados con `python -m evals reporte --verificar` y `python -m evals tabla-resultados --verificar`; resultados publicados en `docs/evaluacion-voz.md` y en ambos README.
- [x] **Observabilidad OTel GenAI opt-in:** extra `[otel]`, no-op por defecto, árbol de spans, atributos y privacidad documentados en `docs/observabilidad.md` y en el ADR 0009; traza de ejemplo sanitizada (JSON + PNG), tests OTel, perfil Compose opcional `deploy/observabilidad/docker-compose.otel.yml` y variables OTel apagadas por defecto en `.env.production.example` y `docker-compose.prod.yml`.
- [x] **README bilingüe ES/EN:** `README.md` y `README.en.md` enlazados entre sí, con la tabla de resultados generada desde los JSON crudos, tres límites honestos arriba, enlaces a los ADRs 0001–0009 y estado «pendiente de activación» visible; `docs/portafolio.md` mantiene `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR` y ninguna URL inventada.
- [x] **Smoke local de producción:** `scripts/smoke_produccion.py` con `deploy/smoke/docker-compose.smoke.yml` ejecutado contra `docker-compose.prod.yml` real: 21/12/2026, commit `9d15f5b`, 12/12 verificaciones OK en 62,8 s; re-verificado el 23/12/2026 sobre el commit de integración `46a43b6` (proyecto `vox-smoke-t11`, ya con las variables OTel del compose de producción): 12/12 OK en 113,8 s; re-verificado de nuevo el 23/12/2026 tras las correcciones de code-review/Codex sobre `f40b798`: 12/12 OK en 126,1 s, con limpieza total del proyecto en cada corrida (sección 11). El script exige `--proyecto` con prefijo `vox-smoke-`.
- [x] **Wizard de activación validado estáticamente:** `scripts/wizard_activacion_vox.sh` es ejecutable (modo `100755`), pasa `bash -n` (y `shellcheck --shell=bash` si está instalado), captura secretos con entrada oculta, escribe `.env.production` de forma idempotente con `write_env`, no los imprime y sus `set_secret`/`set_var` coinciden exactamente con `secrets.*`/`vars.*` de `.github/workflows/deploy.yml`; no se ejecutó en Fase B (sección 0).
- [x] **Configuración de despliegue y CD listos:** `docker-compose.prod.yml` (solo Caddy publica 80/443; db, backend y frontend internos; healthchecks; límites de tasa; OTel apagado), `deploy/donweb/Caddyfile`, `.env.production.example` (cubre todas las variables de `Settings`), `.github/workflows/deploy.yml` conectado a `docs/deploy.md` y `.github/workflows/ci.yml`; el workflow Deploy se omite sin fallar mientras `DEPLOY_ENABLED` no sea `true`.
- [x] **Higiene de secretos:** `.env`, `.env.local` y `.env.production` están ignorados por Git; no hay secretos ni claves reales en archivos versionados (`.env.production.example` solo tiene placeholders) y la clave de OpenCode Console nunca se sube a GitHub.

### 13.2 Pendiente de servicios pagos y credenciales del propietario

- [ ] Contratar y pagar el **Cloud Server / Docker Hosting Cloud** en DonWeb (recomendado 4 vCPU / 4 GB / 20 GB, Ubuntu 24.04 + Docker) y el **dominio** — bloqueado: requiere pago y credenciales del propietario.
- [ ] Crear la cuenta de **OpenCode Console** con saldo, fijar presupuesto/límite de gasto y crear la clave de servicio `oc_sk_...` con permisos «Models only» — bloqueado: requiere pago y credenciales del propietario.
- [ ] Configurar **DNS** (registros A de `@` y `www` a la IP del servidor), **Firewall Virtual** (80/443 público, SSH solo IP del administrador) y preparar el servidor (llave SSH, UFW, swap, `/opt/vox`, clonar repo) — bloqueado: requiere el servidor activo.
- [ ] Crear y subir **`.env.production`** a `/opt/vox/.env.production` con **`chmod 600`** (`DOMAIN`, `CORS_ORIGINS`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `OPENAI_API_KEY=oc_sk_...`) sin versionarlo — bloqueado: requiere servidor activo y clave de servicio.
- [ ] Configurar los secretos y variables de **GitHub Actions** (`DONWEB_HOST`, `DONWEB_PORT`, `DONWEB_USER`, `DONWEB_SSH_PRIVATE_KEY` como secretos; `PUBLIC_URL`, `DONWEB_APP_DIR` y `DEPLOY_ENABLED=true` como variables) y hacer push de los commits locales a `origin/main` — bloqueado: requiere el servidor activo y credenciales.
- [ ] Ejecutar el **deploy real** (manual o workflow con `DEPLOY_ENABLED=true`) y ver el workflow Deploy en verde en GitHub — bloqueado: requiere servidor, secretos y clave de servicio.
- [ ] **Smoke público** en verde contra la URL pública (`/`, `/api/health` y `/api/ready`) con HTTPS/WSS válidos — bloqueado: requiere el despliegue activo.
- [ ] La **URL pública** sirve la SPA por HTTPS/WSS y muestra la cabina sin pedir ninguna clave al visitante — bloqueado: requiere el despliegue activo.
- [ ] Verificación manual con **Turno real** de Pulsar para hablar, Manos libres, Interrupción, búsqueda web y **voz** en español usando la clave del servidor — bloqueado: requiere URL pública activa y saldo en OpenCode Console.
- [ ] Añadir la URL pública real al **README** (ES/EN), a `docs/portafolio.md` y al ticket 15, reemplazando `DEMO_PUBLICA_PENDIENTE_DE_ACTIVAR` — bloqueado: requiere el despliegue activo.
