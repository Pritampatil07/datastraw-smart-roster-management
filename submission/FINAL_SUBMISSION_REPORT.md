# Smart Roster — final submission report

Assessment project for Datastraw Technologies Pvt. Ltd. This report describes the application as implemented and verified in this workspace.

Public source: https://github.com/Pritampatil07/datastraw-smart-roster-management

Public application: https://pritam-datastraw-roster.onrender.com

Public API: https://pritam-datastraw-roster-api.onrender.com

Health: https://pritam-datastraw-roster-api.onrender.com/api/v1/health

The hosted December 2026 workspace, read on 15 December 2026 after the production reset fix was deployed, is 30 employees, 25 brands, 5 processes, 5 pods, roster version 1, DRAFT, 1,473 of 1,473 slots, 100% coverage, and 0 critical conflicts. The free PostgreSQL database expires on 13 January 2027.

There is no authentication. `POST /api/v1/admin/reset-demo` returns HTTP 404 in production and was checked with `confirm` false after deploy `c262456`. The same dashboard read afterwards was unchanged. Other write routes remain open. They are listed in the checklist.

## Project overview

Smart Roster is a workforce operations application for a multi-brand commerce operation. It assigns eligible employees to brand and process coverage for a calendar month, records gaps, and keeps the result in PostgreSQL.

The sample organisation is Northwind Commerce Ops. December 2026 is the verified demo month.

## Problem statement

About 80% of brands are owned by one employee who covers every process on that brand. Other brands have two or three people. Processes do not share one calendar: some run every day, some skip public holidays, some run weekdays only, and some use a custom set of weekdays. Weekly offs differ by person. A roster that ignores leave, weekly offs, or a non-operating day will either overstaff a closed desk or leave a required day empty.

## Features implemented

- Employees, brands, processes, pods, pod leads, and dated assignments.
- Operating rules with minimum staff and optional weekday overrides.
- Weekly offs, leave requests, comp-off, public holidays, and day-level availability.
- Monthly generation with OR-Tools CP-SAT and a deterministic fallback.
- Validation that is separate from solver status. `coverage_complete` is the business result.
- Company, pod, brand, process, and employee roster views, locked manual edits, and publish that returns 409 while a critical gap remains.
- Conflict centre with reasons and replacements who are assigned or skilled, available, and under the daily brand cap.
- Sample absence actions for a single-owner brand and for shared desks.
- Reports with CSV and Excel export, audit history, and a confirmed demo-data reset.
- Executive dashboard whose figures come from the database.

## Technology stack

- Frontend: React 18, TypeScript, Vite 6, Tailwind CSS 4, TanStack Query, React Hook Form, Zod, Recharts, Lucide, React Router 6.
- Backend: Python 3.10, FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, OR-Tools CP-SAT 9.15, openpyxl.
- Tests: Pytest, Vitest, Testing Library.

## System architecture

The browser talks only to the HTTP API. Roster rows, conflicts, and metrics are stored in PostgreSQL. `backend/app/services/coverage.py` is the single definition of whether a person can count toward coverage. The solver proposes entries. Validation writes conflicts and statistics. The frontend does not invent roster state.

## Database design

Identity primary keys, timestamps, foreign keys, and a partial unique index on active assignments `(employee, brand, process)`. One roster row per year and month. Roster entries are unique per employee, date, brand, and process. Operating rules, weekly offs, leave, holidays, conflicts, and audit logs are separate tables. Pod leads use a circular foreign key that is applied after insert.

## Scheduling algorithm

A requirement is one brand, one process, and one date on which the operating rule says the desk is open, with that rule’s minimum staff. Eligible people are active, assigned for that brand and process on that date, and not blocked by approved leave, comp-off, explicit unavailability, or their weekly off. CP-SAT treats shortfall as a soft penalty with a very high weight and treats eligibility and the daily brand cap as hard. Locked manual entries stay. If CP-SAT is unavailable, infeasible, or leaves more gaps than the deterministic builder, the builder is stored. The builder fills scarce brand-days first, prefers a primary owner, and does not stop after placing the first person when the minimum is two.

The verified December roster is id 2, version 2, status DRAFT, engine `greedy`, status `FEASIBLE`, 1,473 of 1,473 slots, 100% coverage, 0 critical conflicts.

## Hard and soft constraints

Hard: unavailable, approved leave, approved comp-off, weekly off, assignment required, minimum coverage recorded rather than silently ignored, no incompatible overlap beyond the brand cap, one person is not placed twice on the same slot, non-operating days create no demand, locks are preserved and ineligible locks do not count as coverage.

Soft: prefer primary, balance workload, spread weekend work, penalise streaks beyond the configured consecutive-day policy, and avoid needless changes on regeneration. Weekly offs are manager inputs. The solver does not move them.

## Conflict detection

Validation recounts only legal entries. It records critical gaps, leave and weekly-off clashes, missing or expired assignments, brand-cap breaches, and informational pending-leave overlaps. A conflict explains the brand, process, date, people, and reason. Suggestions exclude people who are blocked or already at the brand cap. Marking a conflict resolved revalidates first and returns 409 if it is still open.

## Leave and weekly offs

Approved leave and comp-off block scheduling. Pending leave does not, and is reported as information. Rejected leave does not block. Weekly offs differ by employee. A brand holiday or closed day is not the same state as an employee being away. Verified December data: Priya Nair’s approved sick leave (2–3 Dec) and Anika Rao’s approved annual leave (16–18 Dec) have no roster entries. Vikram Joshi’s pending leave (28–30 Dec) remains scheduled and produces six open informational conflicts.

## Dashboard and reporting

The dashboard reads `GET /api/v1/dashboard`. Verified December figures: 30 active employees, 25 brands, 5 processes, 5 pods, 100% coverage, 0 critical conflicts, 1 pending leave, roster DRAFT. Charts use daily coverage, weekly-off distribution, brand coverage, and workload from that response. Reports cover roster, workload, brand coverage, process coverage, pod utilisation, weekly offs, leave, and conflicts, with CSV and Excel using the same filters.

## Testing results

Recorded in `docs/TEST_EVIDENCE.md` and `submission/TEST_RESULTS.md`.

- Backend: 17 passed in 22.17s against `smartroster_test`.
- Frontend: 4 passed in 17.47s with a mocked API.
- After pytest, `smartroster` was still 30 employees, 25 brands, roster id 2, version 2, DRAFT, 1,473 entries.

## Known limitations

- Coverage is by day, not by clock time.
- There is no login. The audit actor defaults to “Operations Manager”.
- One roster is stored per month. Regeneration returns it to draft and keeps locks.
- CP-SAT has a time limit. An optimal solve can still contain gaps; `coverage_complete` is the business result.
- The project has not been deployed.

## Future improvements

The README already names the first extra week: real sign-in with pod-lead permissions, intra-day shift times where a process needs them, and a regression pack of anonymised historical rosters. Those are not part of this submission.
