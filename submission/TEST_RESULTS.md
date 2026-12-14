# Test results

Source: the run recorded in `docs/TEST_EVIDENCE.md` on 14 December 2026. These commands were not repeated for this package.

## Backend

Command, from `backend`:

```text
.\.venv\Scripts\python.exe -m pytest -q
```

First recorded run: **17 passed**, 1 warning, **22.17 seconds**, exit code 0.

After the production reset guard, the same command on 15 December 2026: **18 passed**, 1 warning, **18.99 seconds**, exit code 0. The extra test is `test_production_reset_demo_cannot_alter_data`. It sets `APP_ENV` behaviour to production, calls reset, expects HTTP 404, and checks the employee row is unchanged. The development seed test still expects HTTP 200. Both runs use `smartroster_test` only.

The suite is `backend/tests/test_api_and_scheduling.py`. It includes health, employee and brand validation, duplicate assignments, weekday and holiday calendars, approved leave, weekly off, comp-off, pending leave, multi-resource coverage, locked regeneration, the full absence scenario, the brand cap, a small CP-SAT month, publish refusal, and the demo seed shape.

`backend/tests/conftest.py` sets `DATABASE_URL` to database `smartroster_test` on port 5433 before importing the application. The fixture drops and truncates that database only. The demo database name is `smartroster`.

Warning: Starlette’s `TestClient` imports `httpx` and emits `StarletteDeprecationWarning`. It does not fail a test.

## Frontend

`frontend/package.json` script `test` is `vitest run`.

**4 passed**, **17.47 seconds** on the first recorded run, and **4 passed** in **22.64 seconds** on 15 December 2026. Exit code 0. File: `frontend/src/test/app.test.tsx`. Fetch is mocked, so this suite checks navigation, employee form validation, a text status label, and the dashboard error state. It does not call PostgreSQL.

React Router printed two future-flag notices on stderr. They are not failures.

## Demo database

Read-only counts before and after pytest matched:

- Database: `smartroster`
- Employees: 30
- Brands: 25
- December 2026 roster id: 2
- Version: 2
- Status: DRAFT
- Entries: 1,473

Pytest did not connect to the running API process.
