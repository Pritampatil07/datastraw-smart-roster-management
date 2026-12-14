# Demonstration guide

About four minutes. Use the public application at https://pritam-datastraw-roster.onrender.com with December 2026. Do not publish the roster. Do not press Reset demo data. That button calls an endpoint which now returns HTTP 404 in production, but the other write buttons still change the shared sample. The absence buttons change availability. The verified public state is roster id 1, version 1, DRAFT, 1,473 of 1,473 slots, 0 critical conflicts. The local database can still show an older roster id.

## Sequence

1. **Dashboard.** Open Overview. Point at 30 active employees, 25 brands, 5 processes, 5 pods, 100% coverage, 1,473 of 1,473 slots, 0 critical conflicts, 1 pending leave, and status DRAFT. The charts and the activity list come from `GET /api/v1/dashboard`.

2. **Employees.** Open Employees. Filter to the Northstar pod. Open Aarav Mehta. He owns Northline Apparel and is the backup for Harbor Home. Leave the record unchanged.

3. **Brands.** Open Northline. Customer Support and Abandoned Cart run on weekdays. Non-Delivery runs every day, including the Christmas holiday. Mention Cinder or Fieldnote for a custom weekday pattern, and Velora’s 24 December brand holiday versus the global Christmas holiday.

4. **Roster.** Show the employee-by-date grid. Switch to Brand and choose Northline, then to a pod. Weekly off, Closed, and Public holiday are different states. The stored engine is the deterministic builder (`greedy`, `FEASIBLE`). Generate only if you intend to replace the current draft. Locked cells survive regeneration.

5. **Leave.** Open Availability. Show Anika Rao’s approved annual leave, Priya Nair’s approved sick leave, Neel Kulkarni’s rejected request, and Vikram Joshi’s pending request. Approved leave is not scheduled. Pending leave still is.

6. **Conflicts.** The open list is six informational overlaps for Vikram’s pending leave. Explain that these do not block publish. If you run “Make Northline owner unavailable”, the new critical gap names the date, brand, and process and offers a legal backup. “Arca: one of two unavailable” stays covered. “Vanta: coverage falls short” because customer support needs two people. Restore scenario when you are finished.

7. **Reports.** Open Reports, show brand or roster coverage, and use CSV or Excel. The export uses the same month and brand filter as the table. Settings shows the audit history. Publish only when critical conflicts are zero; otherwise the API returns 409.

## Points to explain

- A requirement exists only on a day the operating rule says the desk is open.
- Solver status and `coverage_complete` are different. An optimal CP-SAT result can still contain gaps. This month the deterministic builder filled every slot.
- Single-resource brands have one primary and a paired backup. Multi-resource brands change only the minimum headcount.
- Weekly offs, leave decisions, locks, and publish stay with the manager.
