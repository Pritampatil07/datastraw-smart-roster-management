# Functional features

Mandatory Datastraw requirements and where they live. Status is from the implemented code and the verified December 2026 workspace.

## Mandatory requirements

| Requirement | Where | Status |
| --- | --- | --- |
| Employees, brands, processes, pods, assignments | `backend/app/models.py`, `backend/app/api.py` | Implemented |
| Operating modes EVERY_DAY, EXCLUDE_PUBLIC_HOLIDAYS, WEEKDAYS_ONLY, CUSTOM | `backend/app/services/coverage.py` | Implemented |
| Weekly offs, leave, comp-off, holidays, availability | Availability, leave, and holiday routes | Implemented |
| Monthly roster generation | `POST /api/v1/rosters/generate`, `backend/app/services/solver.py` | Implemented and covered by pytest |
| Coverage validation separate from solver status | `validate_roster` and `coverage_complete` | Implemented |
| Views: company, pod, brand, process, employee | Roster page and `GET /rosters/{id}/grid` | Implemented |
| Manual edits, locks, revalidation | Roster entry routes | Implemented |
| Single-resource and multi-resource behaviour | Seed plus `backend/app/services/scenarios.py` | Implemented |
| Conflicts with severity and eligible replacements | Conflict routes | Implemented |
| Publish blocked while critical gaps remain | `POST /rosters/{id}/publish` returns 409 | Implemented and tested |
| Reports, CSV, Excel, audit | Report and audit routes | Implemented |
| At least 30 employees and 25 brands | December demo | Verified |
| Tests for the absence scenario | `test_full_absence_scenario` | Passed on `smartroster_test` |
| README answers to the eight assessment questions | `README.md` assessment notes | Written |

Authentication, named roles, and leave balances were not in the original brief and are not implemented.

## API

REST under `/api/v1`. Health, meta, employees, brands, processes, pods, assignments, operating rules, weekly offs, availability, leaves and decisions, holidays, roster generate, validate, publish, grid, and entries, conflicts, scenarios, dashboard, notifications, search, audit, settings, demo reset, and reports including CSV and Excel. Swagger is at `/docs`.

## Frontend modules

Overview, Roster, Employees, Brands, Processes, Pods & Teams, Assignments, Availability, Holidays, Conflicts, Reports, and Settings. Each route renders a working page. The shell has a collapsible sidebar, month context, search, notifications from the API, and a sample workspace menu.

## Scheduling scenarios

- Northline Apparel: one primary owner. Making that owner unavailable on a required day creates a coverage gap and offers a legal backup.
- Arca Fitness: two people, minimum one on a normal weekday. One absence does not open a gap.
- Vanta Electronics: customer support minimum two. One absence leaves a shortfall.
- Restore scenario removes only availability rows tagged as the sample absence and revalidates.

## Validation

The validator checks unfilled requirements, scheduling a person who is on leave, weekly off, comp-off, or unavailable, missing assignments, brand-cap breaches, and pending leave. Duplicate active assignments for the same employee, brand, and process are rejected by a partial unique index. Duplicate roster slots for the same employee, date, brand, and process are rejected by a unique constraint.
