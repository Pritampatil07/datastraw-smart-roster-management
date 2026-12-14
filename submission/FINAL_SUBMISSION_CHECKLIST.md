# Final submission checklist

## Mandatory requirements

- [x] Employees, brands, processes, pods, assignments, operating rules.
- [x] Availability, leave, comp-off, holidays, weekly offs.
- [x] Monthly roster with hard and soft constraints and a deterministic fallback.
- [x] Coverage validation, conflicts, eligible replacements, manual locks.
- [x] Publish refused while a critical gap remains.
- [x] Company, pod, brand, process, and employee views.
- [x] Reports with CSV and Excel, audit history.
- [x] December demo: 30 employees, 25 brands, 5 processes, 5 pods, 1,473/1,473, 0 critical conflicts.
- [x] README answers to the eight assessment questions.
- [x] `.env.example` without a committed secret file requirement beyond the local demo password documented as local-only.

## Testing evidence

- [x] Backend 17 passed in 22.17s on `smartroster_test`.
- [x] Backend 18 passed in 18.99s on `smartroster_test` after the production reset guard, including `test_production_reset_demo_cannot_alter_data`.
- [x] Frontend 4 passed in 22.64s on 15 December 2026. Fetch is mocked.
- [x] Demo database `smartroster` unchanged after pytest (30, 25, roster 2, version 2, DRAFT, 1,473).
- [x] Evidence copied in `docs/TEST_EVIDENCE.md` and `submission/TEST_RESULTS.md`.

## Documentation

- [x] `README.md`, `docs/APPROACH.md`, `docs/DEMO_SCRIPT.md`, `docs/TESTING.md`.
- [x] `submission/FINAL_SUBMISSION_REPORT.md`
- [x] `submission/FUNCTIONAL_FEATURES.md`
- [x] `submission/TEST_RESULTS.md`
- [x] `submission/SETUP_AND_RUN.md`
- [x] `submission/DEMONSTRATION_GUIDE.md`

## Publication

- [x] Public GitHub repository: https://github.com/Pritampatil07/datastraw-smart-roster-management
- [x] Security fix `c262456` is on `main` and the Render deploy of that commit is Live.
- [x] Frontend: https://pritam-datastraw-roster.onrender.com
- [x] Health: https://pritam-datastraw-roster-api.onrender.com/api/v1/health returned `database: ok`.
- [x] Production `POST /api/v1/admin/reset-demo` with `confirm: false` returned HTTP 404. Dashboard counts were unchanged afterwards.
- [ ] Demo video file. The capture steps are in `submission/DEMO_RECORDING_SCRIPT.md`. No recording was fabricated.

## Application startup

- [x] Health returned `database: ok` on 14 December 2026 during packaging.
- [x] Frontend responded on http://127.0.0.1:5173 during packaging.
- [x] Backend tests were run again after the production database guard: 17 passed in 44.71s against `smartroster_test`.
- [x] Live frontend and API were opened on 15 December 2026. Roster status remained DRAFT.

## Known limitations

- [x] Day-level coverage, no login, one roster per month, CP-SAT time limit.
- [x] Production blocks only the full demo reset. Other writes stay public: records, leave decisions, roster generation and edits, publish, conflict resolution, scenario buttons, and settings.
- [x] Free hosted PostgreSQL expires on 13 January 2027.
- [x] Pending-leave conflict text says “a annual”. Wording only.

## Screenshots

Genuine captures from the running December workspace, saved under `submission/screenshots/`:

- [x] `01-dashboard.png`
- [x] `02-employees.png`
- [x] `03-roster.png`
- [x] `04-leave.png`
- [x] `05-conflicts.png`
- [x] `06-reports.png`

No demo data was changed to take them.

## Readiness

The mandatory product requirements and the automated tests are complete. External portal submission was not performed. The presenter still runs the demo from this machine or their own host.
