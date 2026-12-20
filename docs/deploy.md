# Despliegue público de Vox

Arquitectura: **Vercel** (frontend estático) + **Render** (backend Docker) + **Neon** (PostgreSQL con pgvector), con despliegue continuo desde GitHub Actions (`.github/workflows/deploy.yml`). La instancia pública **no lleva ninguna Clave del dueño**: cada visitante introduce la suya en la app (BYOK).

> **Estado de la activación (2026-12-20):** los artefactos de despliegue y CD están listos en el repositorio, pero la activación pública está **pendiente de las cuentas y credenciales del propietario** (Vercel, Render y Neon). No hay ninguna URL pública verificada todavía: las URLs con `<tu-proyecto>` y `vox-backend.onrender.com` de esta guía son **ejemplos/placeholders**, no direcciones activas. El workflow `Deploy` se omite mientras `DEPLOY_ENABLED` no sea `true`. Consulta el checklist final en la sección 8.

## 1. Base de datos (Neon)

1. Crea un proyecto en Neon (PostgreSQL 17) y una base `vox`.
2. Copia la cadena de conexión y cámbiala al driver asíncrono:
   `postgresql+asyncpg://USUARIO:CONTRASEÑA@HOST/BASE?ssl=require`
3. Activa la extensión `vector` (la migración `0001` la crea con `CREATE EXTENSION IF NOT EXISTS vector`; si tu rol no puede, actívala una vez desde la consola de Neon).
4. No hace falta ejecutar migraciones a mano: el backend las aplica al arrancar en cada despliegue.

## 2. Backend (Render)

1. En Render: **New → Blueprint** y selecciona este repositorio. Se usa `render.yaml` (servicio `vox-backend`, Docker, `healthCheckPath: /api/ready`).
2. Variables del servicio:
   - `DATABASE_URL` = cadena de Neon del paso 1.
   - `CORS_ORIGINS` = `https://<tu-proyecto>.vercel.app` (el dominio público real del frontend; añade también el dominio de preview si lo usas).
   - `LOG_LEVEL=INFO`, `OPENAI_BASE_URL=https://api.openai.com/v1` (ya vienen en el blueprint).
   - **No** definas `OPENAI_API_KEY`: la instancia pública funciona con la Clave de cada visitante.
3. Al arrancar, el contenedor ejecuta `alembic upgrade head` y después `uvicorn`; por eso las migraciones se aplican en cada despliegue.
4. Copia la URL pública real del servicio una vez creado y crea un **Deploy Hook** (Settings → Deploy Hook). Su URL será el secreto `RENDER_DEPLOY_HOOK_URL`.

## 3. Frontend (Vercel)

1. Importa el repositorio en Vercel con **Root Directory** `frontend` (framework Vite; `frontend/vercel.json` fija build, rewrite SPA y cabeceras de seguridad).
2. El workflow de despliegue pasa en el build `VITE_API_URL` y `VITE_WS_URL` desde las variables `PUBLIC_BACKEND_URL` y `PUBLIC_WS_URL` (por ejemplo, `https://<tu-backend-real>` y `wss://<tu-backend-real>`). Si despliegas manualmente, defínelas en Project Settings → Environment Variables.
3. Anota el dominio real de producción: debe coincidir con `CORS_ORIGINS` del backend.

## 4. Secretos y variables en GitHub

En *Settings → Secrets and variables → Actions*:

| Tipo | Nombre | Valor |
|---|---|---|
| Secreto | `VERCEL_TOKEN` | Token de cuenta de Vercel |
| Secreto | `VERCEL_ORG_ID` | ID de tu equipo/cuenta en Vercel |
| Secreto | `VERCEL_PROJECT_ID` | ID del proyecto en Vercel |
| Secreto | `RENDER_DEPLOY_HOOK_URL` | URL del deploy hook de Render |
| Variable | `DEPLOY_ENABLED` | `true` para activar el workflow de despliegue |
| Variable | `PUBLIC_BACKEND_URL` | URL HTTPS real del backend de Render (sin barra final) |
| Variable | `PUBLIC_WS_URL` | URL WSS real del backend de Render (mismo host que `PUBLIC_BACKEND_URL`) |
| Variable | `PUBLIC_FRONTEND_URL` | URL HTTPS real del frontend en Vercel |

Mientras `DEPLOY_ENABLED` no sea `true`, los jobs del workflow `Deploy` se saltan sin fallar. Los secretos viven solo en GitHub, Render y Vercel; nunca en el repositorio.

## 5. Qué hace cada push a `main` (con el despliegue activado)

1. Job `backend`: dispara el deploy hook de Render, que reconstruye la imagen, ejecuta `alembic upgrade head` y arranca el backend; después hace un smoke test de `/api/ready` (reintentos durante ~5 minutos para cubrir el arranque en frío). Si el smoke test falla, el job falla.
2. Job `frontend`: despliega `frontend/` en Vercel con `VITE_API_URL` y `VITE_WS_URL` de producción.
3. Job `smoke`: comprueba que el frontend responde 200 y que `/api/health` y `/api/ready` del backend responden.

## 6. Verificación manual en la URL pública (pendiente tras activar)

1. Abre la URL pública: debe aparecer el onboarding de **Clave** (sin ninguna Clave del servidor configurada).
2. Pega tu Clave de OpenAI, valida y mantén pulsado **Hablar**: verás tu transcripción, la respuesta en streaming y oirás la voz.
3. Abre **Ajustes**: deben listarse las capacidades del Proveedor.
4. Prueba un cambio de idioma (interfaz/conversación) y el **Panel de memoria**; confirma que no hay errores de CORS ni de WebSocket en la consola del navegador.
5. Anota la URL pública real en el README y en el ticket 15 cuando la verificación esté hecha.

> En planes gratuitos, el primer Turno tras inactividad puede tardar por el arranque en frío de Render/Neon.

## 7. Rollback

- **Backend:** Render → servicio `vox-backend` → *Deploys* → elige un despliegue anterior → *Rollback*.
- **Frontend:** Vercel → proyecto → *Deployments* → despliegue anterior → *Promote to Production*.
- **Código:** revierte el commit en `main`; el siguiente push vuelve a desplegar.

## 8. Checklist final de activación (2026-12-20)

- [x] Artefactos de despliegue en el repositorio: `render.yaml` (backend Docker, health check `/api/ready`, migraciones al arrancar, sin `OPENAI_API_KEY`), `frontend/vercel.json` (build, rewrite SPA y cabeceras), `.github/workflows/deploy.yml` (Render deploy hook + smoke test `/api/ready`, Vercel con `VITE_API_URL`/`VITE_WS_URL`, smoke test público, activado con `DEPLOY_ENABLED=true`).
- [x] Guía de secretos, variables, verificación manual y rollback documentada en este archivo.
- [x] CORS y comprobación de `Origin` del WebSocket restringidos a los orígenes configurados; el backend no define `OPENAI_API_KEY` en la instancia pública.
- [x] CI documentado y verificado localmente en el repositorio (backend, frontend, E2E y build de imágenes según `.github/workflows/ci.yml`); el CD se omite sin fallar mientras `DEPLOY_ENABLED` no sea `true`.
- [ ] Crear los recursos reales en Vercel, Render y Neon y configurar sus secretos/variables en GitHub — **bloqueado: requiere credenciales reales del propietario**.
- [ ] Definir `DEPLOY_ENABLED=true` y `PUBLIC_BACKEND_URL`/`PUBLIC_WS_URL`/`PUBLIC_FRONTEND_URL` reales — **bloqueado: requiere la activación anterior**.
- [ ] La URL pública sirve la SPA, conecta por HTTPS/WSS con el backend y muestra el onboarding BYOK sin ninguna **Clave** del dueño configurada en el servidor — **bloqueado: requiere el despliegue activo**.
- [ ] Smoke test público (`/`, `/api/health` y `/api/ready`) en verde tras el primer despliegue — **bloqueado: requiere el despliegue activo**.
- [ ] Verificación manual de un **Turno** real de **Pulsar para hablar** con la **Clave** de un visitante en la URL pública — **bloqueado: requiere URL pública activa y una Clave real de prueba**.
- [ ] Añadir la URL pública real al README, a `docs/portafolio.md` y al ticket 15 — **bloqueado: requiere el despliegue activo**.
