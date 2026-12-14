# Testing

Backend tests use PostgreSQL database `smartroster_test` on the same server as the app. They create the schema, truncate between tests, and call the HTTP API.

```powershell
cd backend
.\.venv\Scripts\python -m pytest -q
```

What the suite covers:

- Health check and employee, brand, and assignment validation, including duplicate assignments.
- Weekday-only rules skip Sunday and a public holiday.
- Every-day rules include Sunday and the holiday.
- Exclude-public-holidays rules work on Sunday and stop on the holiday.
- Custom weekdays and a brand-scoped holiday.
- Approved leave, weekly off, and comp-off are not scheduled; a paired backup is.
- Pending leave does not block scheduling and is reported as information.
- A two-person minimum opens a coverage gap when one person is unavailable.
- A one-person minimum on a shared brand stays covered.
- The daily brand cap leaves a gap instead of triple-booking one person.
- A locked manual entry survives regeneration.
- Full scenario: generate, mark the primary unavailable, observe the gap and a legal backup, place that backup, revalidate, and see the gap resolved.
- CP-SAT produces a complete roster on the small fixture.
- Publish is rejected while a critical gap remains.
- Demo seed creates 30 employees, 25 brands, and a complete current-month roster.

Frontend tests render the shell with a mocked API:

```powershell
cd frontend
npm test
```

They check primary navigation, employee form validation, a text status label, conflict copy, and the dashboard error state.

Last executed in this workspace after the interface polish: backend `17 passed` in 39.92s, frontend `4 passed`, and `npm run build` completed (`tsc --noEmit` plus Vite). The December sample workspace was then checked in the browser: 30 employees, 25 brands, 1,473 of 1,473 slots, and no critical conflicts after the absence scenario was restored. Re-run both commands before a submission and keep that output.
