# Setup & Run — Week 1

> **You run these commands yourself.** Nothing here has been installed or executed for you.
> Two paths: **A) Docker** (recommended — matches the target architecture) or
> **B) Local Python** (no Docker; you run Postgres/Redis another way).

---

## Prerequisites

- **Docker Desktop** for Windows (for path A) — https://www.docker.com/products/docker-desktop/
- **Python 3.12** (for path B, or to run tests locally) — https://www.python.org/downloads/
- **Git** — https://git-scm.com/download/win

Check what you already have (PowerShell):

```powershell
docker --version
python --version
git --version
```

---

## First: create your .env files

This project uses **one .env per service** (Option B):

| File | For | Set this |
|---|---|---|
| `.env` (root) | Docker Compose + Postgres server container | leave defaults (DB name/user/password) |
| `backend/.env` | Django (web + worker) | `DJANGO_SECRET_KEY`, later `OPENAI_API_KEY` |
| `frontend/.env` | Vite (optional) | usually skip — defaults to `http://localhost:8000` |

```powershell
Copy-Item .env.example .env
Copy-Item backend\.env.example backend\.env
```

Then open `backend/.env` and set `DJANGO_SECRET_KEY` to a long random string.
`OPENAI_API_KEY` is not needed until Week 2 — leave the placeholder for now.

> ⚠️ The `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` values must be the
> **same** in root `.env` and `backend/.env`. Root configures the database *server*;
> `backend/.env` is how Django *connects* to it. The defaults already match.

---

## Path A — Docker (recommended)

Week 1 only needs three services: `db`, `redis`, `web`.

```powershell
# 1. Build images and start Postgres + Redis + Django
docker compose up --build db redis web
```

Leave that running. In a **second** PowerShell window:

```powershell
# 2. Create the database tables from the models
docker compose exec web python manage.py makemigrations incidents
docker compose exec web python manage.py migrate

# 3. Create an admin user (for the Django admin at /admin/)
docker compose exec web python manage.py createsuperuser

# 4. (optional) run the tests
docker compose exec web python manage.py test
```

Open http://localhost:8000/api/incidents/ (DRF browsable API) and
http://localhost:8000/admin/ (admin).

Stop everything with `Ctrl+C` in the first window, then `docker compose down`.

---

## Path B — Local Python (no Docker for the app)

You still need Postgres and Redis reachable. Easiest is to run **just** those two
via Docker and the Django app locally:

```powershell
# Start only the datastores in Docker
docker compose up db redis
```

Then, in another window, from the repo root:

```powershell
# 1. Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Week 1 dependencies
#    (requirements.txt lists Week 2/3 packages too; they install fine now,
#     or you can comment them out until you reach those weeks.)
pip install -r backend/requirements.txt

# 3. Point Django at localhost instead of the Docker hostnames.
#    In .env, set:  POSTGRES_HOST=localhost   (and CELERY_BROKER_URL=redis://localhost:6379/0)

# 4. Migrate + run
cd backend
python manage.py makemigrations incidents
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

---

## Frontend — React dashboard

Prerequisite: **Node.js 20+** — https://nodejs.org/

### Option A — with Docker (alongside the backend)

The `frontend` service is already in `docker-compose.yml`:

```powershell
docker compose up --build web frontend db redis
```

Open http://localhost:5173. The Vite proxy forwards `/api` to the `web` container.

### Option B — locally with npm (backend can be Docker or local)

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. By default it proxies `/api` to `http://localhost:8000`.
To point elsewhere: `Copy-Item .env.example .env` and set `VITE_API_TARGET`.

Type-check without building: `npm run lint`.

---

## Smoke test the API

With the server running (either path), in a new window:

```powershell
# Submit an incident
curl.exe -X POST http://localhost:8000/api/incidents/ `
  -H "Content-Type: application/json" `
  -d '{\"raw_error\": \"TypeError: NoneType has no attribute id\", \"service\": \"orders\"}'

# Poll it (use the id returned above, e.g. 1)
curl.exe http://localhost:8000/api/incidents/1/
```

Expected: the POST returns `201` with an `id`, `status: "received"`, and a note that
the pipeline is wired in Week 2. The GET returns the incident with an empty `steps`
list and `diagnosis: null` — those fill in once the agent pipeline lands.

---

## Troubleshooting

- **`web` can't reach the DB on first boot** — Postgres needs a moment; the compose
  healthcheck handles ordering, but if migrations run too early just re-run step 2.
- **Port already in use (5432 / 6379 / 8000)** — stop whatever else is using it, or
  change the host-side port in `docker-compose.yml`.
- **`psycopg` build errors on local install** — you're on Path B without build tools;
  prefer Path A (Docker), which uses the `psycopg[binary]` wheel in a clean image.

---

## What's next (Week 2)

1. Activate Celery: uncomment the two lines in `backend/incident_agent/__init__.py`.
2. Build the LangGraph pipeline under `backend/agents/` using the **add-agent-node** skill.
3. Start the worker + Chroma: `docker compose --profile agents up`.
