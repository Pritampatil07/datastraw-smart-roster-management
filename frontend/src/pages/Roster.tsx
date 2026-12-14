import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { api, downloadUrl } from "../lib/api";
import { useMonth } from "../lib/month";
import type { Assignment, Brand, Employee, GridCell, GridRow, Process, RosterInfo } from "../lib/types";
import { STATUS_LABEL } from "../lib/types";
import { Banner, Button, Empty, ErrorState, Loading, Modal, StatusPill, controlClass } from "../components/ui";

const VIEWS = ["Company", "Pod", "Brand", "Process", "Employee"] as const;

export function RosterPage() {
  const month = useMonth();
  const queryClient = useQueryClient();
  const [view, setView] = useState<(typeof VIEWS)[number]>("Company");
  const [podId, setPodId] = useState("");
  const [brandId, setBrandId] = useState("");
  const [processId, setProcessId] = useState("");
  const [employeeId, setEmployeeId] = useState("");
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<{ row: GridRow; cell: GridCell } | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [confirmPublish, setConfirmPublish] = useState(false);
  const [engine, setEngine] = useState("auto");

  const rosterQuery = useQuery({
    queryKey: ["roster", month.year, month.month],
    queryFn: () => api.get<{ roster: RosterInfo | null }>(`/api/v1/rosters?year=${month.year}&month=${month.month}`),
  });
  const pods = useQuery({ queryKey: ["pods"], queryFn: () => api.get<{ items: { id: number; name: string }[] }>("/api/v1/pods") });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api.get<{ items: Brand[] }>("/api/v1/brands") });
  const processes = useQuery({ queryKey: ["processes"], queryFn: () => api.get<{ items: Process[] }>("/api/v1/processes") });
  const employees = useQuery({ queryKey: ["employees"], queryFn: () => api.get<{ items: Employee[] }>("/api/v1/employees?page_size=100") });
  const roster = rosterQuery.data?.roster;
  const params = new URLSearchParams();
  if (view === "Pod" && podId) params.set("pod_id", podId);
  if (view === "Brand" && brandId) params.set("brand_id", brandId);
  if (view === "Process" && processId) params.set("process_id", processId);
  if (view === "Employee" && employeeId) params.set("employee_id", employeeId);
  if (podId && view !== "Pod") params.set("pod_id", podId);
  if (brandId && view !== "Brand") params.set("brand_id", brandId);
  if (processId && view !== "Process") params.set("process_id", processId);
  if (status) params.set("status", status);
  const grid = useQuery({
    queryKey: ["grid", roster?.id, params.toString()],
    queryFn: () => api.get<{ dates: string[]; holidays: { date: string; names: string[] }[]; rows: GridRow[] }>(`/api/v1/rosters/${roster!.id}/grid?${params}`),
    enabled: Boolean(roster?.id && roster.version),
  });

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["roster"] });
    await queryClient.invalidateQueries({ queryKey: ["grid"] });
    await queryClient.invalidateQueries({ queryKey: ["dashboard"] });
    await queryClient.invalidateQueries({ queryKey: ["conflicts"] });
  };
  const generate = useMutation({
    mutationFn: () => api.post(`/api/v1/rosters/generate`, { year: month.year, month: month.month, engine }),
    onSuccess: async () => {
      setMessage("Roster generated. Coverage figures come from revalidation, not from the solver status alone.");
      await refresh();
    },
    onError: (error: Error) => setMessage(error.message),
  });
  const validate = useMutation({
    mutationFn: () => api.post(`/api/v1/rosters/${roster!.id}/validate`),
    onSuccess: async () => {
      setMessage("Roster revalidated.");
      await refresh();
    },
    onError: (error: Error) => setMessage(error.message),
  });
  const publish = useMutation({
    mutationFn: () => api.post(`/api/v1/rosters/${roster!.id}/publish`, { confirm: true }),
    onSuccess: async () => {
      setConfirmPublish(false);
      setMessage("Roster published.");
      await refresh();
    },
    onError: (error: Error) => setMessage(error.message),
  });

  const holidayByDate = useMemo(() => {
    const map = new Map<string, string>();
    for (const holiday of grid.data?.holidays || []) {
      if (holiday.names.length) map.set(holiday.date, holiday.names.join(", "));
    }
    return map;
  }, [grid.data]);

  const stats = roster?.stats;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <p className="max-w-3xl text-sm text-muted">Employees are rows and dates are columns. A working cell is a real database assignment. Closed means the brand or process does not operate; weekly off, leave, and comp-off are the employee’s own unavailability.</p>
        <div className="flex flex-wrap gap-2">
          <select className={controlClass + " w-auto"} value={engine} onChange={(event) => setEngine(event.target.value)} aria-label="Scheduling engine">
            <option value="auto">Engine: auto</option>
            <option value="cp-sat">Engine: CP-SAT</option>
            <option value="greedy">Engine: deterministic</option>
          </select>
          <Button onClick={() => generate.mutate()} disabled={generate.isPending}>{generate.isPending ? "Generating…" : "Generate roster"}</Button>
          <Button variant="secondary" onClick={() => validate.mutate()} disabled={!roster || validate.isPending}>Validate</Button>
          <a className="inline-flex items-center rounded-md border border-line bg-white px-3 py-2 text-sm" href={downloadUrl(`/api/v1/reports/roster/export?format=csv&year=${month.year}&month=${month.month}${brandId ? `&brand_id=${brandId}` : ""}${podId ? `&pod_id=${podId}` : ""}`)}>Export</a>
          <Button variant="secondary" onClick={() => setConfirmPublish(true)} disabled={!roster}>Publish</Button>
        </div>
      </div>
      {message ? <Banner tone={message.toLowerCase().includes("fail") || message.toLowerCase().includes("critical") || message.toLowerCase().includes("gap") ? "warn" : "info"}>{message}</Banner> : null}
      {stats ? (
        <div className="rounded-xl border border-line bg-white px-4 py-3 text-sm shadow-[0_1px_2px_rgba(18,26,43,0.04)]">
          <div className="flex flex-wrap items-center gap-3">
            <StatusPill status={roster?.status || "DRAFT"} />
            <span>{stats.filled_slots ?? 0} filled of {stats.required_slots ?? 0}</span>
            <span className="font-semibold">{stats.coverage_percentage ?? 0}% coverage</span>
            <span>{stats.critical_conflicts ?? 0} critical</span>
            <span className="text-muted">{roster?.solver_engine} · {roster?.solver_status} · v{roster?.version}</span>
            {stats.coverage_complete ? <span className="text-good">Coverage is complete.</span> : <span className="text-bad">Coverage is incomplete. Unfilled slots are listed in Conflicts.</span>}
          </div>
          <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-canvas" aria-hidden="true">
            <div className={`h-full rounded-full ${stats.coverage_complete ? "bg-good" : "bg-warn"}`} style={{ width: `${Math.min(100, Number(stats.coverage_percentage ?? 0))}%` }} />
          </div>
        </div>
      ) : null}
      {roster?.notes ? <p className="text-xs text-muted">{roster.notes}</p> : null}
      <div className="flex flex-wrap gap-2">
        {VIEWS.map((item) => (
          <button key={item} className={`rounded-md px-3 py-1.5 text-sm ${view === item ? "bg-navy text-white" : "bg-white text-ink border border-line"}`} onClick={() => setView(item)} type="button">{item}</button>
        ))}
        <select className={controlClass + " w-auto"} value={podId} onChange={(event) => setPodId(event.target.value)} aria-label="Filter by pod">
          <option value="">All pods</option>
          {(pods.data?.items || []).map((pod) => <option key={pod.id} value={pod.id}>{pod.name}</option>)}
        </select>
        <select className={controlClass + " w-auto"} value={brandId} onChange={(event) => setBrandId(event.target.value)} aria-label="Filter by brand">
          <option value="">All brands</option>
          {(brands.data?.items || []).map((brand) => <option key={brand.id} value={brand.id}>{brand.code}</option>)}
        </select>
        <select className={controlClass + " w-auto"} value={processId} onChange={(event) => setProcessId(event.target.value)} aria-label="Filter by process">
          <option value="">All processes</option>
          {(processes.data?.items || []).map((process) => <option key={process.id} value={process.id}>{process.code}</option>)}
        </select>
        <select className={controlClass + " w-auto"} value={employeeId} onChange={(event) => setEmployeeId(event.target.value)} aria-label="Filter by employee">
          <option value="">All employees</option>
          {(employees.data?.items || []).map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
        </select>
        <select className={controlClass + " w-auto"} value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Filter by status">
          <option value="">All statuses</option>
          {Object.entries(STATUS_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </div>
      {rosterQuery.isLoading || grid.isLoading ? <Loading label="Loading roster" /> : null}
      {rosterQuery.error ? <ErrorState message={(rosterQuery.error as Error).message} /> : null}
      {grid.error ? <ErrorState message={(grid.error as Error).message} /> : null}
      {!roster || roster.version === 0 ? <Empty title="No roster for this month" body="Generate the month. The engine schedules only assigned, available employees onto operating days and records anything it cannot fill." /> : null}
      {grid.data ? (
        <div className="overflow-auto rounded-xl border border-line bg-white shadow-[0_1px_2px_rgba(18,26,43,0.04)]" data-testid="roster-grid" style={{ maxHeight: "calc(100vh - 320px)" }}>
          <table className="border-separate border-spacing-0 text-left text-xs">
            <thead>
              <tr>
                <th className="sticky left-0 top-0 z-20 min-w-48 border-b border-r border-line bg-white px-3 py-2">Employee</th>
                {grid.data.dates.map((day) => (
                  <th key={day} className={`sticky top-0 z-10 min-w-12 border-b border-line px-1 py-2 text-center font-medium ${holidayByDate.has(day) ? "bg-[#fbf6ea]" : isWeekend(day) ? "bg-[#f6f7fa]" : "bg-white"}`} title={holidayByDate.get(day) || ""}>
                    <div>{Number(day.slice(8))}</div>
                    <div className="text-[10px] font-normal text-muted">{["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"][new Date(day + "T00:00:00").getDay() === 0 ? 6 : new Date(day + "T00:00:00").getDay() - 1]}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {grid.data.rows.map((row) => (
                <tr key={row.employee_id}>
                  <th className="sticky left-0 z-10 border-b border-r border-line bg-white px-3 py-2 font-medium">
                    <div>{row.full_name}</div>
                    <div className="text-[11px] font-normal text-muted">{row.employee_code}</div>
                  </th>
                  {row.cells.map((cell) => (
                    <td key={cell.date} className="border-b border-line p-0.5">
                      <button
                        type="button"
                        onClick={() => setSelected({ row, cell })}
                        className={`relative flex h-11 w-full flex-col items-center justify-center rounded-sm px-0.5 text-[10px] leading-tight ${cellClass(cell.display_status)} ${cell.entries.some((entry) => entry.locked) ? "ring-1 ring-inset ring-[#24357a]/30" : ""}`}
                        aria-label={`${row.full_name} ${cell.date} ${STATUS_LABEL[cell.display_status] || cell.display_status}${cell.entries.some((entry) => entry.locked) ? " locked" : ""}`}
                      >
                        <span>{shortLabel(cell)}</span>
                        {cell.entries.some((entry) => entry.locked) ? <span className="absolute right-0.5 top-0.5 text-[8px] font-semibold">L</span> : null}
                      </button>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {grid.data.rows.length === 0 ? <div className="p-6 text-sm text-muted">No employees match these filters.</div> : null}
        </div>
      ) : null}
      <div className="flex flex-wrap gap-2 text-[11px] text-muted">
        {Object.entries(STATUS_LABEL).map(([key, label]) => <span key={key} className={`rounded px-2 py-1 ${cellClass(key)}`}>{label}</span>)}
      </div>
      {selected ? <CellPanel selection={selected} rosterId={roster!.id} onClose={() => setSelected(null)} onChanged={refresh} /> : null}
      <Modal open={confirmPublish} title="Publish this roster?" onClose={() => setConfirmPublish(false)}>
        <p className="text-sm text-muted">Publishing is blocked while critical gaps or conflicts remain. Confirm only if revalidation is clean.</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="secondary" onClick={() => setConfirmPublish(false)}>Cancel</Button>
          <Button onClick={() => publish.mutate()} disabled={publish.isPending}>Publish</Button>
        </div>
      </Modal>
    </div>
  );
}

function isWeekend(day: string) {
  const weekday = new Date(day + "T00:00:00").getDay();
  return weekday === 0 || weekday === 6;
}

function cellClass(status: string) {
  if (status === "WORKING") return "bg-[#eef2ff] text-[#24357a]";
  if (status === "CONFLICT") return "bg-[#fdecec] text-bad";
  if (status === "LEAVE" || status === "UNAVAILABLE") return "bg-[#fdecec] text-bad";
  if (status === "COMP_OFF") return "bg-[#f4f1fb] text-[#5b4b8a]";
  if (status === "WEEKLY_OFF") return "bg-[#f2f4f7] text-[#475467]";
  if (status === "PUBLIC_HOLIDAY") return "bg-[#fbf6ea] text-[#8a5a10]";
  if (status === "CLOSED") return "bg-[#f7f8fa] text-[#98a2b3]";
  return "bg-white text-[#c5cad3]";
}

function shortLabel(cell: GridCell) {
  if (cell.display_status === "WORKING" || cell.display_status === "CONFLICT") {
    const codes = [...new Set(cell.entries.map((entry) => entry.brand_code))].slice(0, 2);
    return codes.join(" ") || "Work";
  }
  if (cell.display_status === "WEEKLY_OFF") return "Off";
  if (cell.display_status === "LEAVE") return "Leave";
  if (cell.display_status === "COMP_OFF") return "Comp";
  if (cell.display_status === "PUBLIC_HOLIDAY") return "Hol";
  if (cell.display_status === "CLOSED") return "—";
  if (cell.display_status === "UNAVAILABLE") return "Away";
  return "";
}

function CellPanel({
  selection,
  rosterId,
  onClose,
  onChanged,
}: {
  selection: { row: GridRow; cell: GridCell };
  rosterId: number;
  onClose: () => void;
  onChanged: () => Promise<void>;
}) {
  const { row, cell } = selection;
  const assignments = useQuery({
    queryKey: ["assignments", row.employee_id],
    queryFn: () => api.get<{ items: Assignment[] }>(`/api/v1/assignments?employee_id=${row.employee_id}&status=ACTIVE`),
  });
  const [brandId, setBrandId] = useState("");
  const [processId, setProcessId] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<number | null>(null);
  const options = assignments.data?.items || [];
  const processes = options.filter((item) => !brandId || String(item.brand_id) === brandId);
  const place = useMutation({
    mutationFn: () =>
      api.post(`/api/v1/rosters/${rosterId}/entries`, {
        employee_id: row.employee_id,
        brand_id: Number(brandId),
        process_id: Number(processId),
        work_date: cell.date,
        locked: true,
      }),
    onSuccess: async () => {
      setError(null);
      await onChanged();
      onClose();
    },
    onError: (reason: Error) => setError(reason.message),
  });
  const remove = useMutation({
    mutationFn: (id: number) => api.del(`/api/v1/roster-entries/${id}`, { confirm: true }),
    onSuccess: async () => {
      await onChanged();
      onClose();
    },
    onError: (reason: Error) => setError(reason.message),
  });
  return (
    <aside className="fixed inset-y-0 right-0 z-40 w-full max-w-md overflow-auto border-l border-line bg-white p-5 shadow-[0_0_40px_rgba(18,26,43,0.12)]" aria-label="Roster entry">
      <div className="flex items-start justify-between">
        <div>
          <h2 className="text-lg font-semibold">{row.full_name}</h2>
          <p className="text-sm text-muted">{cell.date} · {row.employee_code}</p>
        </div>
        <button className="text-sm text-muted" onClick={onClose} type="button">Close</button>
      </div>
      <div className="mt-3"><StatusPill status={cell.display_status} /></div>
      {cell.block_reason ? <p className="mt-3 text-sm">{cell.block_reason}</p> : null}
      <div className="mt-4 space-y-2">
        {cell.entries.length === 0 ? <p className="text-sm text-muted">No working assignment on this date.</p> : null}
        {cell.entries.map((entry) => (
          <div key={entry.id} className="rounded-md border border-line p-3 text-sm">
            <div className="font-medium">{entry.brand_name} · {entry.process_name}</div>
            <div className="text-xs text-muted">{entry.source}{entry.locked ? " · locked" : ""}{entry.violation ? ` · ${entry.violation}` : ""}</div>
            {confirmId === entry.id ? (
              <div className="mt-2 flex gap-2">
                <Button variant="danger" onClick={() => remove.mutate(entry.id)}>Remove entry</Button>
                <Button variant="secondary" onClick={() => setConfirmId(null)}>Keep</Button>
              </div>
            ) : (
              <button className="mt-2 text-xs text-bad" type="button" onClick={() => setConfirmId(entry.id)}>Remove…</button>
            )}
          </div>
        ))}
        {cell.conflicts.map((conflict) => <p key={conflict.id} className="text-xs text-bad">{conflict.description}</p>)}
      </div>
      <form
        className="mt-5 space-y-3 border-t border-line pt-4"
        onSubmit={(event) => {
          event.preventDefault();
          place.mutate();
        }}
      >
        <h3 className="text-sm font-semibold">Manual placement</h3>
        <p className="text-xs text-muted">The employee must already be assigned, available, and the process must operate that day. The change is locked and revalidated.</p>
        <select className={controlClass} value={brandId} onChange={(event) => setBrandId(event.target.value)} required aria-label="Brand">
          <option value="">Brand</option>
          {[...new Map(options.map((item) => [item.brand_id, item])).values()].map((item) => (
            <option key={item.brand_id} value={item.brand_id}>{item.brand_name}</option>
          ))}
        </select>
        <select className={controlClass} value={processId} onChange={(event) => setProcessId(event.target.value)} required aria-label="Process">
          <option value="">Process</option>
          {processes.map((item) => <option key={item.id} value={item.process_id}>{item.process_name}</option>)}
        </select>
        {error ? <Banner tone="bad">{error}</Banner> : null}
        <Button type="submit" disabled={place.isPending}>Save and revalidate</Button>
      </form>
    </aside>
  );
}
