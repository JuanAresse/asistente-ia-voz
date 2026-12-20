# Despliegue público de Vox

Arquitectura: **Vercel** (frontend estático) + **Render** (backend Docker) + **Neon** (PostgreSQL con pgvector), con despliegue continuo desde GitHub Actions (`.github/workflows/deploy.yml`). La instancia pública **no lleva ninguna Clave del dueño**: cada visitante introduce la suya en la app (BYOK).

## 1. Base de datos (Neon)

1. Crea un proyecto en Neon (PostgreSQL 17) y una base `vox`.
2. Copia la cadena de conexión y cámbiala al driver asíncrono:
   `postgresql+asyncpg://USUARIO:CONTRASEÑA@HOST/BASE?ssl=require`
3. Activa la extensión `vector` (la migración `0001` la crea con `CREATE EXTENSION IF NOT EXISTS vector`; si tu rol no puede, actívala una vez desde la consola de Neon).

## 2. Backend (Render)

1. En Render: **New → Blueprint** y selecciona este repositorio. Se usa `render.yaml` (servicio `vox-backend`, Docker, `healthCheckPath: /api/ready`).
2. Variables del servicio:
   - `DATABASE_URL` = cadena de Neon del paso 1.
   - `CORS_ORIGINS` = `https://<tu-proyecto>.vercel.app` (el dominio público del frontend; añade también el dominio de preview si lo usas).
   - `LOG_LEVEL=INFO`, `OPENAI_BASE_URL=https://api.openai.com/v1` (ya vienen en el blueprint).
   - **No** definas `OPENAI_API_KEY`: la instancia pública funciona con la Clave de cada visitante.
3. Al arrancar, el contenedor ejecuta `alembic upgrade head` y después `uvicorn`; por eso las migraciones se aplican en cada despliegue.
4. Copia la URL pública del servicio (p. ej. `https://vox-backend.onrender.com`) y crea un **Deploy Hook** (Settings → Deploy Hook). Su URL será el secreto `RENDER_DEPLOY_HOOK_URL`.

## 3. Frontend (Vercel)

1. Importa el repositorio en Vercel con **Root Directory** `frontend` (framework Vite; `frontend/vercel.json` fija build y rewrite SPA).
2. El workflow de despliegue pasa en el build `VITE_API_URL=https://vox-backend.onrender.com` y `VITE_WS_URL=wss://vox-backend.onrender.com`. Si despliegas manualmente, defínelas en Project Settings → Environment Variables.
3. Anota el dominio de producción (`https://<tu-proyecto>.vercel.app`): debe coincidir con `CORS_ORIGINS` del backend.

## 4. Secretos y variables en GitHub

En *Settings → Secrets and variables → Actions*:

| Tipo | Nombre | Valor |
|---|---|---|
| Secreto | `VERCEL_TOKEN` | Token de cuenta de Vercel |
| Secreto | `VERCEL_ORG_ID` | ID de tu equipo/cuenta en Vercel |
| Secreto | `VERCEL_PROJECT_ID` | ID del proyecto en Vercel |
| Secreto | `RENDER_DEPLOY_HOOK_URL` | URL del deploy hook de Render |
| Variable | `DEPLOY_ENABLED` | `true` para activar el workflow de despliegue |
| Variable | `PUBLIC_BACKEND_URL` | `https://vox-backend.onrender.com` |
| Variable | `PUBLIC_WS_URL` | `wss://vox-backend.onrender.com` |
| Variable | `PUBLIC_FRONTEND_URL` | `https://<tu-proyecto>.vercel.app` |

Mientras `DEPLOY_ENABLED` no sea `true`, el workflow `Deploy` se salta sus jobs sin fallar.

## 5. Qué hace cada push a `main`

1. Job `backend`: dispara el deploy hook de Render, que reconstruye la imagen, ejecuta `alembic upgrade head` y arranca el backend; después hace un smoke test de `/api/ready` (reintentos durante ~5 minutos para cubrir el arranque en frío).
2. Job `frontend`: despliega `frontend/` en Vercel con `VITE_API_URL` y `VITE_WS_URL` de producción.
3. Job `smoke`: comprueba que el frontend responde 200 y que `/api/health` y `/api/ready` del backend responden.

## 6. Verificación manual

1. Abre la URL pública: debe aparecer el onboarding de **Clave** (sin ninguna Clave del servidor configurada).
2. Pega tu Clave de OpenAI, valida y mantén pulsado **Hablar**: verás tu transcripción, la respuesta en streaming y oír la voz.
3. Abre **Ajustes**: deben listarse las capacidades del Proveedor.

> En planes gratuitos, el primer Turno tras inactividad puede tardar por el arranque en frío de Render/Neon.

## 7. Rollback

- **Backend:** Render → servicio `vox-backend` → *Deploys* → elige un despliegue anterior → *Rollback*.
- **Frontend:** Vercel → proyecto → *Deployments* → despliegue anterior → *Promote to Production*.
- **Código:** revierte el commit en `main`; el siguiente push vuelve a desplegar.
