# Automated test evidence

Executed 14 December 2026. Application source, configuration, and the `smartroster` demo database were not changed. No migration, seed, roster generation, publish, deployment, commit, or push was run.

## Safety checks before pytest

`backend/tests/conftest.py` sets `DATABASE_URL` to `postgresql+psycopg://…@localhost:5433/smartroster_test` before the application is imported. The database name is `smartroster_test`, not `smartroster`.

Both databases exist on port 5433. The API process (uvicorn, no `--reload`) uses the `.env` URL, whose database name is `smartroster`. Pytest uses a separate process and the test URL only. The suite may drop and truncate `smartroster_test`.

Demo snapshot before tests: database `smartroster`, 30 employees, 25 brands, December 2026 roster id 2, version 2, status `DRAFT`, 1,473 entries.

## Backend

Command, from `backend`:

```text
.\.venv\Scripts\python.exe -m pytest -q
```

Result: **17 passed**, 1 warning, **22.17s**. Exit code 0. No failures.

```text
.................                                                        [100%]
============================== warnings summary ===============================
.venv\lib\site-packages\fastapi\testclient.py:1
  D:\smart-roster-management\backend\.venv\lib\site-packages\fastapi\testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
17 passed, 1 warning in 22.17s
```

Quiet mode prints one dot per test and does not print names when every test passes. The 17 tests in `backend/tests/test_api_and_scheduling.py` are:

- `test_health`
- `test_employee_and_brand_crud`
- `test_duplicate_assignment_rejected`
- `test_weekdays_skip_sunday_and_holiday`
- `test_every_day_includes_sunday_and_holiday`
- `test_exclude_holidays_works_sunday_not_holiday`
- `test_approved_leave_and_weekly_off_are_not_scheduled`
- `test_pending_leave_does_not_block_scheduling`
- `test_comp_off_blocks_and_backup_covers`
- `test_multi_resource_gap_and_sufficient_cover`
- `test_manual_lock_survives_regeneration`
- `test_full_absence_scenario`
- `test_employee_cannot_cover_two_conflicting_brands_beyond_cap`
- `test_custom_days_and_brand_holiday`
- `test_cpsat_covers_a_small_month`
- `test_publish_blocked_when_gap_exists`
- `test_demo_seed_shape_and_complete_roster`

The warning is from Starlette’s test client importing `httpx`. It is not a test failure.

## Frontend

`frontend/package.json` script `test` is `vitest run`. No packages were installed.

Result: **4 passed**, **17.47s**. Exit code 0. No failures.

```text
> smart-roster@1.0.0 test
> vitest run

 RUN  v2.1.9 D:/smart-roster-management/frontend

stderr | src/test/app.test.tsx > navigation reaches every primary section
⚠️ React Router Future Flag Warning: React Router will begin wrapping state updates in `React.startTransition` in v7. You can use the `v7_startTransition` future flag to opt-in early. For more information, see https://reactrouter.com/v6/upgrading/future#v7_starttransition.
⚠️ React Router Future Flag Warning: Relative route resolution within Splat routes is changing in v7. You can use the `v7_relativeSplatPath` future flag to opt-in early. For more information, see https://reactrouter.com/v6/upgrading/future#v7_relativesplatpath.

 ✓ src/test/app.test.tsx (4 tests) 1569ms
   ✓ navigation reaches every primary section 369ms
   ✓ loading and error states render 1053ms

 Test Files  1 passed (1)
      Tests  4 passed (4)
   Start at  18:56:54
   Duration  17.47s (transform 763ms, setup 1.58s, collect 7.04s, tests 1.57s, environment 6.25s, prepare 684ms)
```

The React Router lines are future-flag notices on stderr. The file’s other two tests are employee-form validation and the readable weekly-off label. Vitest names only the slower tests in this summary.

## Demo database after tests

Same read-only query: database `smartroster`, 30 employees, 25 brands, roster id 2, version 2, status `DRAFT`, 1,473 entries. Those figures match the snapshot taken before pytest.

## Git

Before and after, `git status` in `D:\smart-roster-management` reported that the directory is not a git repository. No commit or push was possible, and none was attempted.
