# Vox — Asistente IA por voz

**Vox** es un asistente de voz para navegador: escucha por el micrófono, piensa con un modelo de lenguaje, responde en voz alta y recuerda lo que importa. Es un proyecto de portafolio construido como sistema final, con arquitectura, pruebas, CI y decisiones documentadas.

> Estado: en construcción por tickets. Completado: **01 — Fundación ejecutable** (stack local con Docker, CI, Perfil anónimo). Siguiente: 02 — Proveedor y Clave (BYOK).

## Stack

| Capa | Tecnología |
|---|---|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2 (async), Alembic, PostgreSQL 17 + pgvector |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS 4, Zustand, TanStack Query, i18next |
| Pruebas | pytest + httpx (backend), Vitest + Testing Library (frontend) |
| Operación | Docker multi-stage, Docker Compose, GitHub Actions |
| Calidad | Ruff, mypy (estricto), ESLint, TypeScript estricto |

## Arquitectura

```
Navegador (React SPA)
        │  HTTPS /api/*   +   WSS /ws/*
        ▼
   Nginx (frontend estático + proxy)
        │
        ▼
   FastAPI (API + WebSocket)  ──►  PostgreSQL 17 + pgvector
        │
        └──►  Proveedor de IA compatible con OpenAI (STT · LLM · TTS · embeddings)
```

- Las decisiones y el vocabulario del dominio viven en [`GLOSSARY.md`](GLOSSARY.md) y [`docs/adr/`](docs/adr/).
- La especificación completa del sistema está en [`.scratch/asistente-voz/spec.md`](.scratch/asistente-voz/spec.md) y los tickets en [`.scratch/asistente-voz/issues/`](.scratch/asistente-voz/issues/).

## Ejecutarlo en local con Docker

Requisitos: Docker Desktop (o Docker Engine + Compose v2).

```bash
cp .env.example .env
docker compose up --build
```

- App: <http://localhost:8080>
- Backend: <http://localhost:8000/api/health> y <http://localhost:8000/api/ready>
- Documentación interactiva de la API: <http://localhost:8000/docs>

`docker compose up` levanta PostgreSQL con pgvector, aplica las migraciones de Alembic y arranca backend y frontend. La primera vez descarga las imágenes base y las construye.

### Variables de entorno

Todas tienen valores por defecto en `docker-compose.yml`; `.env.example` las documenta.

| Variable | Por defecto | Uso |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `vox` | Credenciales de PostgreSQL |
| `POSTGRES_PORT` | `5432` (ejemplo: `5433`) | Puerto del host para PostgreSQL |
| `DATABASE_URL` | derivada de `POSTGRES_*` en Compose | Cadena del backend (`postgresql+asyncpg://…`); si se define, tiene prioridad |
| `BACKEND_PORT` | `8000` | Puerto del host para la API |
| `FRONTEND_PORT` | `8080` | Puerto del host para la app |
| `CORS_ORIGINS` | `http://localhost:8080` | Orígenes permitidos, separados por comas y con esquema `http(s)://` |
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` o `CRITICAL`; se valida al arrancar |

## Desarrollo sin Docker

**Backend** (requiere PostgreSQL con pgvector escuchando en `localhost:5432` o `DATABASE_URL`):

```bash
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"      # Linux/macOS: .venv/bin/python
$env:DATABASE_URL="postgresql+asyncpg://vox:vox@localhost:5432/vox"
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --reload
```

**Frontend** (Vite hace proxy de `/api` y `/ws` a `http://localhost:8000`):

```bash
cd frontend
npm install
npm run dev
```

## Pruebas y calidad

```bash
# Backend (necesita DATABASE_URL apuntando a un PostgreSQL con pgvector y migraciones aplicadas)
cd backend
.venv\Scripts\ruff check .
.venv\Scripts\ruff format --check .
.venv\Scripts\mypy app tests alembic
.venv\Scripts\pytest -q

# Frontend
cd frontend
npm run lint
npm run typecheck
npm test
npm run build
```

En cada push y en cada pull request, [`.github/workflows/ci.yml`](.github/workflows/ci.yml) ejecuta lint, tipos, pruebas, build del frontend y build de las imágenes Docker.

## Estructura del repositorio

```
├── backend/                 API FastAPI, dominio y adaptadores
│   ├── app/                 aplicación (config, db, modelos, routers)
│   ├── alembic/             migraciones de base de datos
│   ├── tests/               pruebas de la API pública (costura 1)
│   └── Dockerfile
├── frontend/                SPA React + Vite + TypeScript
│   ├── src/                 aplicación, i18n, cliente de API, estado
│   ├── nginx.conf           servidor estático + proxy /api y /ws
│   └── Dockerfile
├── docs/
│   ├── adr/                 decisiones de arquitectura
│   └── agents/              configuración de skills de ingeniería
├── .scratch/asistente-voz/  especificación y tickets
├── .github/workflows/       CI/CD
├── docker-compose.yml
├── GLOSSARY.md              vocabulario canónico del dominio
└── AGENTS.md
```

## Documentación

- [Glosario del dominio](GLOSSARY.md)
- ADRs: [pipeline de voz](docs/adr/0001-pipeline-de-voz-en-backend.md) · [BYOK sin demo](docs/adr/0002-sin-modo-demo-byok.md) · [despliegue público](docs/adr/0003-despliegue-publico-gestionado.md) · [FastAPI + React](docs/adr/0004-fastapi-react.md) · [Perfil anónimo](docs/adr/0005-perfil-anonimo-por-navegador.md)
- [Especificación del sistema](.scratch/asistente-voz/spec.md)
- [Tickets](.scratch/asistente-voz/issues/)
