# Smart Roster

Smart Roster is a workforce operations product for a company that runs many brands, a few shared processes, and small pods. Most brands have one owner. A minority share a desk between two people. Some processes run every day, some skip public holidays, and some run only on selected weekdays. The roster has to respect weekly offs, leave, and comp-off, and it has to say plainly when coverage is missing.

The sample workspace is **Northwind Commerce Ops**: 30 fictional employees, 25 fictional brands, 5 pods, and 5 processes. It is labelled as sample data in the interface. It does not contain real people.

Public source: https://github.com/Pritampatil07/datastraw-smart-roster-management

## Problem

Operations managers need one monthly roster across brands that do not share a calendar. A dedicated employee who is out on a required day creates a gap. A shared desk might still be covered. The product has to tell those cases apart, keep manual edits, and refuse to call an incomplete roster valid.

## Features

- Employees, brands, processes, pods, and dated assignments.
- Operating rules: every day, every day except public holidays, weekdays, or a custom set of weekdays, with a minimum headcount and optional weekday overrides.
- Weekly offs, leave approval, comp-off, and day-level availability. Changing them revalidates the roster.
- Monthly generation with OR-Tools CP-SAT and a deterministic fallback.
- Company, pod, brand, process, and employee roster views, manual locked edits, validation, and publish that blocks on critical gaps.
- A conflict centre with reasons and replacements who are actually assigned or skilled and available.
- A sample absence flow for a single-owner brand and for shared desks.
- Reports with CSV and Excel export, audit history, and a demo-data reset.
- Employee and brand records can be edited from their detail pages. Deactivation asks for confirmation.

## Architecture

```text
frontend/     React, TypeScript, Vite, Tailwind, React Router, TanStack Query
backend/app   FastAPI routes, SQLAlchemy models, coverage rules, solvers
backend/alembic
```

The browser talks only to the HTTP API. Roster rows, conflicts, and metrics are stored in PostgreSQL. The coverage module is the single definition of “can this person count.” The solver proposes entries. Validation decides whether the roster is complete.

## Technology

- React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, React Hook Form, Zod, Recharts, Lucide
- Python, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, OR-Tools CP-SAT, openpyxl
- Pytest, Vitest, Testing Library

UI primitives in `frontend/src/components/ui.tsx` follow the usual shadcn pattern (small typed components, one focus style, restrained colour) without copying a third-party theme.

## Folder structure

```text
backend/app/models.py              tables and constraints
backend/app/api.py                 REST routes
backend/app/services/coverage.py   hard rules and requirements
backend/app/services/solver.py     CP-SAT and deterministic builder
backend/app/services/roster.py     generate, validate, edit, grid
backend/app/services/seed.py       sample workspace
backend/tests                      API and scheduling tests
frontend/src/pages                 application screens
docs                               approach, demo script, testing
```

## Database

Main tables: `employees`, `pods`, `brands`, `processes`, `employee_skills`, `assignments`, `operating_rules`, `weekly_offs`, `availability`, `leave_requests`, `holidays`, `holiday_targets`, `rosters`, `roster_entries`, `schedule_conflicts`, `audit_logs`, `app_settings`.

Foreign keys point at parent rows. Active assignments are unique per employee, brand, and process. Roster entries are unique per person, date, brand, and process. Deleting a roster removes its entries and conflicts. Employees and brands are deactivated rather than deleted while other rows still point at them. Identity primary keys, `timestamptz` audit columns, and indexes on foreign keys and roster dates are in the Alembic migration.

## Scheduling engine

A requirement is one brand, one process, and one date where the operating rule says the desk is open. Minimum staff comes from the rule, with a weekday override when one is set.

**Hard constraints**

1. No schedule on an inactive employee, approved leave, comp-off, explicit unavailable day, or effective weekly off.
2. Only an active assignment for that brand and process counts.
3. A non-operating day creates no demand. Scheduling one anyway is a warning.
4. An employee covers at most `max_brands_per_day` brands. Extra processes on a brand they already cover do not use another brand slot.
5. Locked manual entries are kept. If a lock breaks a hard rule it stays visible and does not count as coverage, and the solver may still fill the slot with someone eligible.

**Soft preferences**

1. Prefer the primary owner over a backup.
2. Balance process-slot workload.
3. Prefer not to pile weekend work on the same people.
4. Penalise streaks longer than `max_consecutive_days`.
5. Prefer the person who already held the slot when regenerating.

CP-SAT minimises uncovered slots first, then those preferences, with a time limit. `OPTIMAL` means the model’s best tradeoff, which can still include gaps. The API field `coverage_complete` is the business result. If CP-SAT cannot run or covers less than the deterministic builder, the builder’s roster is stored and the note says so.

Weekly offs are chosen by managers. The engine does not move them. Fairness is in who works the days that remain.

## Assessment notes

1. **Model.** A pod has employees and one lead. A brand has many processes, each with its own operating rule. An assignment is the only thing that qualifies an employee for a brand/process, between two dates, as primary or secondary. Skills allow a manager to create a new assignment for a suggested backup. One person can hold several brands. One process on one brand can have several people.

2. **Generation and constraints.** Requirements are expanded from rules, holidays, and the month. Eligible candidates are filtered with the hard rules above. CP-SAT or the deterministic builder fills them. Validation recounts only legal entries and writes conflicts for gaps, leave clashes, weekly-off clashes, missing assignments, brand-cap breaches, and pending leave overlaps.

3. **Single-resource vs multi-resource.** A single-resource brand has one primary and, in the sample, a paired backup who is primary on a neighbouring brand. The solver uses the owner on ordinary days and the backup only when the owner is blocked, within the two-brand daily cap. A multi-resource brand lists two assignees. Arca needs one on most weekdays and two on Friday. Vanta customer support needs two whenever it operates. The same code path handles both; only `min_staff` changes.

4. **Owner unavailable.** Their existing entry stops counting. If nobody else eligible is scheduled, a critical coverage gap is stored with the brand, process, date, the reason, and backups who are assigned or skilled, available, and under the brand cap. The sample action on Northline does this with live rows.

5. **Conflicts and short staffing.** The best feasible partial roster is saved. Unfilled requirements stay listed. Publish returns 409 while any critical conflict or unfilled slot remains. Suggestions never include someone on leave, on their weekly off, or already at the brand cap.

6. **Automation vs people.** Generation, eligibility, coverage maths, conflict text, and revalidation are automatic. Weekly offs, leave decisions, operating rules, assignments, locks, and publish are human, because those are policy and accountability choices rather than arithmetic.

7. **If the company doubled.** Keep the same model. Add a real queue for generation, cache the month grid, and partition roster entries by month if the table grows. The current size (about 1,500 slots) solves in seconds. The first scaling risk is the grid payload and CP-SAT time, not the schema.

8. **One more week.** Add real sign-in with pod-lead permissions, intra-day shift times where a process needs them, and a regression pack of anonymised historical rosters. Authentication is the largest gap for a production rollout.

## Setup

Requirements: Python 3.10, Node 20+, PostgreSQL 16+.

The local demo user and password below are for a private database only. Change them before any shared deployment. Do not commit a real `.env`.

```powershell
copy .env.example .env
docker compose up -d
cd backend
py -3.10 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python seed_demo.py
.\.venv\Scripts\uvicorn app.main:app --reload --port 8000
```

In another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. API docs: http://localhost:8000/docs. Health: http://localhost:8000/api/v1/health.

If port 5432 is already taken on the machine, Compose publishes PostgreSQL on **5433**, which matches `.env.example`. Create `smartroster_test` once if you want the test suite:

```sql
CREATE DATABASE smartroster_test;
```

A developer machine in this workspace also has a gitignored `.pgdata` cluster on port 5433. `scripts/start-postgres.ps1` starts it when PostgreSQL 18’s `pg_ctl` is installed. Docker is the setup other people should use.

## Environment

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy URL, for example `postgresql+psycopg://smartroster:smartroster@localhost:5433/smartroster` |
| `CORS_ORIGINS` | Comma-separated browser origins |
| `APP_ENV` | `development` or `production` |
| `VITE_API_URL` | Empty in dev (Vite proxies `/api`). In production, the public API origin with no trailing slash |

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
cd ..\frontend
npm test
```

See `docs/TESTING.md` for the case list. Run the commands and keep the output. This repository does not claim a result it has not just produced.

## Production build

```powershell
cd frontend
$env:VITE_API_URL = "https://your-api-host"
npm run build
cd ..\backend
.\.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`frontend/dist` is a static SPA. `frontend/vercel.json` and `frontend/public/_redirects` send unknown paths to `index.html`. The API process is `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (`backend/Procfile`).

## Deployment

The public application is live.

- Frontend: https://pritam-datastraw-roster.onrender.com
- API: https://pritam-datastraw-roster-api.onrender.com
- Health: https://pritam-datastraw-roster-api.onrender.com/api/v1/health

`render.yaml` describes the free Render layout: PostgreSQL `pritam-datastraw-roster-db`, the Python API, and the static frontend. It does not point at the local database. Render’s `postgres://` URL is rewritten to `postgresql+psycopg://` at startup. If `APP_ENV=production` and the database host is localhost, the API refuses to start.

The free web plan has no pre-deploy command, so `alembic upgrade head` runs when the API process starts. That command only applies pending migrations. `seed_demo.py` is not part of the build or the start command. The hosted sample workspace has already been loaded once. Do not run the seed again.

`POST /api/v1/admin/reset-demo` returns HTTP 404 when `APP_ENV=production`, before it touches the database. In development it still replaces the sample workspace. There is no login. Other write routes remain open on the public API. The free PostgreSQL database expires on 13 January 2027 unless it is upgraded.

## Assumptions and limitations

- Coverage is by calendar day, not by clock time. That matches desks that own a process for the day.
- There is no end-user login. The actor recorded in the audit log defaults to “Operations Manager”.
- One roster is stored per month. Regenerating increments the version, returns the roster to draft, and keeps locked entries.
- Pending leave is visible but does not block. Only approved leave does.
- The brand cap is hard for generated rows. Locks that exceed it are kept and flagged.
- CP-SAT is preferred when it covers at least as much as the deterministic builder. A time limit can stop it short of proven optimality; the stored status says so.
- Demo phone numbers and emails are fictional. In development, resetting demo data deletes the sample workspace in that database. Production refuses that reset.
- There is no authentication or role-based access. A visitor can still create or change employees, leave, assignments, settings, and the roster, and can run the absence scenarios. Publish still returns 409 while a critical gap remains.
- The free hosted database expires on 13 January 2027.

## Manual steps before you submit

- Run the backend tests, frontend tests, and `npm run build`, and keep the output.
- Start both servers and click through the demo script once on your machine.
- If you publish the repository, confirm `.env` and `.pgdata` are not included.
- Replace the sample database password before any host that is not your own computer.
- Do not add a deployment URL unless you have opened it yourself.
