# Setup and run

## Prerequisites

Python 3.10, Node.js 20 or newer, and PostgreSQL. OR-Tools is installed from `backend/requirements.txt` and needs Python 3.10, not the system 3.15 interpreter if that is the default.

## PostgreSQL

`docker-compose.yml` publishes PostgreSQL on host port **5433**. `.env.example` uses that port.

```powershell
copy .env.example .env
docker compose up -d
```

On the machine used for this assessment, a project-local cluster already exists at `.pgdata` and listens on 5433. Start it with `scripts/start-postgres.ps1` if that cluster is stopped. Do not commit `.pgdata` or `.env`.

Create the test database once:

```sql
CREATE DATABASE smartroster_test;
```

The demo database is `smartroster`. Tests must keep using `smartroster_test`.

## Environment

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy URL for the demo database |
| `CORS_ORIGINS` | Browser origins allowed to call the API |
| `APP_ENV` | `development` or `production` |
| `VITE_API_URL` | Empty in development so Vite proxies `/api`. In a production build, the public API origin with no trailing slash |

The local demo password is only for a private database. Replace it before any shared host. Do not commit a real `.env`.

## Backend

```powershell
cd backend
py -3.10 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python seed_demo.py
.\.venv\Scripts\uvicorn app.main:app --host 127.0.0.1 --port 8000
```

`seed_demo.py` replaces the sample workspace. Do not run it if you need to keep the current December roster.

## Frontend

```powershell
cd frontend
npm install
npm run dev
```

## URLs

Local:

- Application: http://127.0.0.1:5173
- API docs: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/api/v1/health

Public, verified on 15 December 2026:

- Application: https://pritam-datastraw-roster.onrender.com
- API: https://pritam-datastraw-roster-api.onrender.com
- Health: https://pritam-datastraw-roster-api.onrender.com/api/v1/health

The free hosted PostgreSQL database expires on 13 January 2027. Production returns HTTP 404 for `POST /api/v1/admin/reset-demo`. There is no login.

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
cd ..\frontend
npm test
```

Production build, without deploying:

```powershell
cd frontend
npm run build
```
