# Demo recording script (about 4 minutes)

No video file was created. Screen recording could not be automated from this session, and a generated video would not be genuine application footage.

Record the live site once it exists. Until that URL is verified, record the local workspace at http://127.0.0.1:5173 with the month set to December 2026. That local workspace is the verified demo: 30 employees, 25 brands, roster 2, version 2, draft, 1,473 of 1,473 slots filled.

Save the finished file as `submission/DataStraw_Demo_Video.mp4`.

On Windows, open the app in the browser, press Win+Alt+R to start Xbox Game Bar recording, follow the times below, then press Win+Alt+R again. Move the saved clip to the path above. Do not reset demo data before recording.

| Time | Do this | Say this |
| --- | --- | --- |
| 0:00–0:30 | Dashboard for December 2026. Point at employees, brands, pods, and 100% coverage. | Smart Roster builds one monthly roster across brands that do not share a calendar. These figures come from PostgreSQL. December is fully covered: 1,473 of 1,473 slots, with no open critical conflict. |
| 0:30–1:10 | Employees, filter to the Northstar pod, open Aarav Mehta. Then Brands, open Northline. | Aarav owns Northline and backs up Harbor Home. Northline customer support and abandoned cart run on weekdays. Non-delivery runs every day. Other brands use a custom weekday set. Christmas is a company holiday. Velora’s inventory freeze is brand-only. |
| 1:10–1:50 | Roster grid. Switch to Brand, choose Northline, then switch to Pod. | Each cell is a person on a date. Weekly off, closed, and public holiday are different states. A closed day is not a gap. |
| 1:50–2:20 | Leave. Show Anika Rao’s approved leave and Vikram Joshi’s pending request. | Approved leave blocks scheduling. Pending leave stays visible and does not block. Weekly offs are chosen by the manager. The solver does not move them. |
| 2:20–3:10 | Conflicts. Use “Make Northline owner unavailable” only if you are willing to restore afterwards. Show the gap, the backup, and Assign. Then show Arca still covered and Vanta short by one. | When the only eligible owner is out, the slot stops counting and a critical gap names the brand, process, and date. A shared desk can still meet its minimum. Vanta customer support needs two people, so one absence leaves it short. |
| 3:10–3:40 | If you ran the absence actions, click Restore scenario. Open Reports and the export. | Publish stays blocked while any critical gap remains. Reports export the stored rows to CSV and Excel. |
| 3:40–4:20 | Stay on the dashboard or the roster coverage line. | The engine prefers OR-Tools CP-SAT, keeps locked edits, and falls back to a deterministic builder when that covers more. Solver status and business coverage are separate. An optimal solve can still contain a gap, and the product says so. |

Leave the sample employee records unchanged. Do not publish during the recording unless the open critical count is zero and you intend to change the draft status.
