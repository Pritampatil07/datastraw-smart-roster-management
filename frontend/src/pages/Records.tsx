import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";
import { useForm } from "react-hook-form";
import { Link, useParams } from "react-router-dom";
import { z } from "zod";
import { Banner, Button, Empty, ErrorState, Field, Loading, Modal, StatusPill, controlClass } from "../components/ui";
import { api, downloadUrl } from "../lib/api";
import { useMonth } from "../lib/month";
import type { Assignment, Brand, Conflict, Employee, Leave, Pod, Process } from "../lib/types";

const employeeSchema = z.object({
  employee_code: z.string().min(2, "Enter a code"),
  full_name: z.string().min(2, "Enter a name"),
  email: z.string().email("Enter a valid email"),
  phone: z.string().optional(),
  designation: z.string().min(2, "Enter a designation"),
  pod_id: z.string().min(1, "Choose a pod"),
  joining_date: z.string().min(8, "Choose a joining date"),
  skills: z.string().optional(),
});

export function EmployeesPage() {
  const [search, setSearch] = useState("");
  const [podId, setPodId] = useState("");
  const [status, setStatus] = useState("");
  const [brandId, setBrandId] = useState("");
  const [processId, setProcessId] = useState("");
  const [open, setOpen] = useState(false);
  const queryClient = useQueryClient();
  const pods = useQuery({ queryKey: ["pods"], queryFn: () => api.get<{ items: Pod[] }>("/api/v1/pods") });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api.get<{ items: Brand[] }>("/api/v1/brands") });
  const processes = useQuery({ queryKey: ["processes"], queryFn: () => api.get<{ items: Process[] }>("/api/v1/processes") });
  const params = new URLSearchParams({ page_size: "100" });
  if (search) params.set("search", search);
  if (podId) params.set("pod_id", podId);
  if (status) params.set("status", status);
  if (brandId) params.set("brand_id", brandId);
  if (processId) params.set("process_id", processId);
  const employees = useQuery({
    queryKey: ["employees", params.toString()],
    queryFn: () => api.get<{ items: Employee[]; total: number }>(`/api/v1/employees?${params}`),
  });
  const form = useForm<z.infer<typeof employeeSchema>>({ resolver: zodResolver(employeeSchema) });
  const create = useMutation({
    mutationFn: (values: z.infer<typeof employeeSchema>) =>
      api.post("/api/v1/employees", {
        ...values,
        pod_id: Number(values.pod_id),
        skills: (values.skills || "").split(",").map((item) => item.trim()).filter(Boolean),
      }),
    onSuccess: async () => {
      setOpen(false);
      form.reset();
      await queryClient.invalidateQueries({ queryKey: ["employees"] });
    },
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="text-sm text-muted">People, pods, and the brands they are qualified to cover. Sample records only.</p>
        <Button onClick={() => setOpen(true)}>Add employee</Button>
      </div>
      <div className="flex flex-wrap gap-2">
        <input className={controlClass + " max-w-xs"} placeholder="Search name or code" value={search} onChange={(event) => setSearch(event.target.value)} aria-label="Search employees" />
        <select className={controlClass + " w-auto"} value={podId} onChange={(event) => setPodId(event.target.value)} aria-label="Pod filter"><option value="">All pods</option>{(pods.data?.items || []).map((pod) => <option key={pod.id} value={pod.id}>{pod.name}</option>)}</select>
        <select className={controlClass + " w-auto"} value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Status filter"><option value="">All statuses</option><option>ACTIVE</option><option>INACTIVE</option><option>ON_LEAVE</option></select>
        <select className={controlClass + " w-auto"} value={brandId} onChange={(event) => setBrandId(event.target.value)} aria-label="Brand filter"><option value="">All brands</option>{(brands.data?.items || []).map((brand) => <option key={brand.id} value={brand.id}>{brand.code}</option>)}</select>
        <select className={controlClass + " w-auto"} value={processId} onChange={(event) => setProcessId(event.target.value)} aria-label="Process filter"><option value="">All processes</option>{(processes.data?.items || []).map((process) => <option key={process.id} value={process.id}>{process.code}</option>)}</select>
      </div>
      {employees.isLoading ? <Loading /> : employees.error ? <ErrorState message={(employees.error as Error).message} /> : (
        <div className="overflow-auto rounded-lg border border-line bg-white">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="border-b border-line text-xs uppercase tracking-wide text-muted"><tr><th className="px-3 py-2">Employee</th><th>Pod</th><th>Designation</th><th>Skills</th><th>Status</th></tr></thead>
            <tbody>
              {(employees.data?.items || []).map((employee) => (
                <tr key={employee.id} className="border-b border-line last:border-0 hover:bg-canvas">
                  <td className="px-3 py-2"><Link className="font-medium text-accent" to={`/employees/${employee.id}`}>{employee.full_name}</Link><div className="text-xs text-muted">{employee.employee_code}</div></td>
                  <td>{employee.pod_name}</td>
                  <td>{employee.designation}</td>
                  <td className="text-xs text-muted">{employee.skills.join(", ") || "—"}</td>
                  <td><StatusPill status={employee.employment_status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
          {(employees.data?.items || []).length === 0 ? <div className="p-6 text-sm text-muted">No employees match these filters.</div> : null}
        </div>
      )}
      <Modal open={open} title="Add employee" onClose={() => setOpen(false)}>
        <form className="space-y-3" onSubmit={form.handleSubmit((values) => create.mutate(values))}>
          <Field label="Code" error={form.formState.errors.employee_code?.message}><input className={controlClass} {...form.register("employee_code")} /></Field>
          <Field label="Full name" error={form.formState.errors.full_name?.message}><input className={controlClass} {...form.register("full_name")} /></Field>
          <Field label="Email" error={form.formState.errors.email?.message}><input className={controlClass} {...form.register("email")} /></Field>
          <Field label="Phone"><input className={controlClass} {...form.register("phone")} /></Field>
          <Field label="Designation" error={form.formState.errors.designation?.message}><input className={controlClass} {...form.register("designation")} /></Field>
          <Field label="Pod" error={form.formState.errors.pod_id?.message}>
            <select className={controlClass} {...form.register("pod_id")}><option value="">Select</option>{(pods.data?.items || []).map((pod) => <option key={pod.id} value={pod.id}>{pod.name}</option>)}</select>
          </Field>
          <Field label="Joining date" error={form.formState.errors.joining_date?.message}><input type="date" className={controlClass} {...form.register("joining_date")} /></Field>
          <Field label="Skills"><input className={controlClass} placeholder="CS, NDR" {...form.register("skills")} /></Field>
          {create.error ? <Banner tone="bad">{(create.error as Error).message}</Banner> : null}
          <Button type="submit" disabled={create.isPending}>Save employee</Button>
        </form>
      </Modal>
    </div>
  );
}

export function EmployeeDetailPage() {
  const { id } = useParams();
  const month = useMonth();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["employee", id, month.year, month.month],
    queryFn: () => api.get<{ employee: Employee; assignments: Assignment[]; leaves: Leave[]; weekly_offs: { weekday_name: string }[]; availability: { date: string; status: string; reason: string }[]; schedule: { date: string; brand_code: string; process_code: string }[]; workload: { process_slots: number; working_days: number; brands: string[] } }>(`/api/v1/employees/${id}?year=${month.year}&month=${month.month}`),
  });
  const [editing, setEditing] = useState(false);
  const deactivate = useMutation({
    mutationFn: () => api.post(`/api/v1/employees/${id}/deactivate`, { confirm: true }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["employee", id] }),
  });
  const save = useMutation({
    mutationFn: (values: { full_name: string; email: string; phone: string; designation: string; pod_id: number; employment_status: string; skills: string }) =>
      api.patch(`/api/v1/employees/${id}`, {
        full_name: values.full_name,
        email: values.email,
        phone: values.phone,
        designation: values.designation,
        pod_id: values.pod_id,
        employment_status: values.employment_status,
        skills: values.skills.split(",").map((item) => item.trim()).filter(Boolean),
      }),
    onSuccess: async () => {
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: ["employee", id] });
      await queryClient.invalidateQueries({ queryKey: ["employees"] });
    },
  });
  const pods = useQuery({ queryKey: ["pods"], queryFn: () => api.get<{ items: Pod[] }>("/api/v1/pods") });
  if (query.isLoading) return <Loading />;
  if (query.error || !query.data) return <ErrorState message={(query.error as Error)?.message || "Employee not found"} />;
  const { employee, assignments, leaves, weekly_offs, schedule, workload, availability } = query.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">{employee.full_name}</h2>
          <p className="text-sm text-muted">{employee.employee_code} · {employee.designation} · {employee.pod_name}</p>
          <p className="text-sm text-muted">{employee.email}{employee.phone ? ` · ${employee.phone}` : ""}</p>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill status={employee.employment_status} />
          <Button variant="secondary" onClick={() => setEditing(true)}>Edit employee</Button>
          {employee.employment_status !== "INACTIVE" ? <Button variant="secondary" onClick={() => { if (confirm("Deactivate this employee?")) deactivate.mutate(); }}>Deactivate</Button> : null}
        </div>
      </div>
      <Modal open={editing} title="Edit employee" onClose={() => setEditing(false)}>
        <form
          className="space-y-3"
          onSubmit={(event) => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            save.mutate({
              full_name: String(data.get("full_name")),
              email: String(data.get("email")),
              phone: String(data.get("phone") || ""),
              designation: String(data.get("designation")),
              pod_id: Number(data.get("pod_id")),
              employment_status: String(data.get("employment_status")),
              skills: String(data.get("skills") || ""),
            });
          }}
        >
          <Field label="Full name"><input name="full_name" className={controlClass} defaultValue={employee.full_name} required /></Field>
          <Field label="Email"><input name="email" type="email" className={controlClass} defaultValue={employee.email} required /></Field>
          <Field label="Phone"><input name="phone" className={controlClass} defaultValue={employee.phone || ""} /></Field>
          <Field label="Designation"><input name="designation" className={controlClass} defaultValue={employee.designation} required /></Field>
          <Field label="Pod">
            <select name="pod_id" className={controlClass} defaultValue={employee.pod_id || ""}>
              {(pods.data?.items || []).map((pod) => <option key={pod.id} value={pod.id}>{pod.name}</option>)}
            </select>
          </Field>
          <Field label="Status">
            <select name="employment_status" className={controlClass} defaultValue={employee.employment_status}>
              <option>ACTIVE</option>
              <option>ON_LEAVE</option>
              <option>INACTIVE</option>
            </select>
          </Field>
          <Field label="Skills"><input name="skills" className={controlClass} defaultValue={employee.skills.join(", ")} /></Field>
          {save.error ? <Banner tone="bad">{(save.error as Error).message}</Banner> : null}
          <Button type="submit" disabled={save.isPending}>Save changes</Button>
        </form>
      </Modal>
      <div className="grid gap-3 sm:grid-cols-3">
        <Stat label="Working days" value={workload.working_days} />
        <Stat label="Process slots" value={workload.process_slots} />
        <Stat label="Brands this month" value={workload.brands.join(", ") || "—"} />
      </div>
      <Section title="Assignments">{assignments.map((item) => <p key={item.id} className="border-b border-line py-2 text-sm">{item.brand_name} · {item.process_name} · {item.is_primary ? "Primary" : "Secondary"} · {item.assignment_status}</p>)}</Section>
      <Section title="Weekly offs">{weekly_offs.map((item) => <span key={item.weekday_name} className="mr-2 text-sm">{item.weekday_name}</span>)}{weekly_offs.length === 0 ? <p className="text-sm text-muted">No weekly off configured.</p> : null}</Section>
      <Section title="Leave history">{leaves.map((item) => <p key={item.id} className="border-b border-line py-2 text-sm">{item.leave_type} · {item.start_date} to {item.end_date} · {item.approval_status}</p>)}{leaves.length === 0 ? <p className="text-sm text-muted">No leave requests.</p> : null}</Section>
      <Section title="Availability exceptions">{availability.map((item) => <p key={item.date} className="text-sm">{item.date} · {item.status} · {item.reason}</p>)}</Section>
      <Section title={`${month.label} schedule`}>{schedule.length === 0 ? <p className="text-sm text-muted">Nothing scheduled.</p> : schedule.slice(0, 40).map((item) => <span key={item.date + item.process_code} className="mb-1 mr-2 inline-block rounded bg-canvas px-2 py-1 text-xs">{item.date.slice(8)} {item.brand_code}/{item.process_code}</span>)}</Section>
    </div>
  );
}

export function BrandsPage() {
  const query = useQuery({ queryKey: ["brands"], queryFn: () => api.get<{ items: Brand[] }>("/api/v1/brands") });
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ name: "", code: "", description: "" });
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => api.post("/api/v1/brands", { ...form, status: "ACTIVE" }),
    onSuccess: async () => {
      setOpen(false);
      await queryClient.invalidateQueries({ queryKey: ["brands"] });
    },
  });
  if (query.isLoading) return <Loading />;
  if (query.error) return <ErrorState message={(query.error as Error).message} />;
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between"><p className="text-sm text-muted">Each brand can run different processes on different calendars.</p><Button onClick={() => setOpen(true)}>Add brand</Button></div>
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {(query.data?.items || []).map((brand) => (
          <Link key={brand.id} to={`/brands/${brand.id}`} className="rounded-lg border border-line bg-white p-4 hover:border-accent">
            <div className="flex items-center justify-between"><h2 className="font-semibold">{brand.name}</h2><StatusPill status={brand.status} /></div>
            <p className="mt-1 text-xs text-muted">{brand.code}</p>
            <p className="mt-2 text-sm text-muted">{brand.description}</p>
          </Link>
        ))}
      </div>
      <Modal open={open} title="Add brand" onClose={() => setOpen(false)}>
        <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
          <Field label="Name"><input className={controlClass} value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required /></Field>
          <Field label="Code"><input className={controlClass} value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} required /></Field>
          <Field label="Description"><textarea className={controlClass} value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} /></Field>
          {create.error ? <Banner tone="bad">{(create.error as Error).message}</Banner> : null}
          <Button type="submit">Save brand</Button>
        </form>
      </Modal>
    </div>
  );
}

export function BrandDetailPage() {
  const { id } = useParams();
  const month = useMonth();
  const query = useQuery({
    queryKey: ["brand", id, month.year, month.month],
    queryFn: () => api.get<{ brand: Brand; assignments: Assignment[]; rules: { id: number; process_name: string; operating_mode: string; min_staff: number; notes: string; weekday_min_staff: Record<string, number> }[]; coverage: { process_code: string; coverage_percentage: number; filled: number; required: number }[] }>(`/api/v1/brands/${id}?year=${month.year}&month=${month.month}`),
  });
  const queryClient = useQueryClient();
  const [editing, setEditing] = useState(false);
  const save = useMutation({
    mutationFn: (values: { name: string; code: string; description: string; status: string }) => api.patch(`/api/v1/brands/${id}`, values),
    onSuccess: async () => {
      setEditing(false);
      await queryClient.invalidateQueries({ queryKey: ["brand", id] });
      await queryClient.invalidateQueries({ queryKey: ["brands"] });
    },
  });
  const deactivate = useMutation({
    mutationFn: () => api.post(`/api/v1/brands/${id}/deactivate`, { confirm: true }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["brand", id] }),
  });
  if (query.isLoading) return <Loading />;
  if (query.error || !query.data) return <ErrorState message="Brand not found" />;
  const { brand, assignments, rules, coverage } = query.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div><h2 className="text-xl font-semibold tracking-tight">{brand.name}</h2><p className="text-sm text-muted">{brand.code} · {brand.description}</p></div>
        <div className="flex gap-2">
          <Button variant="secondary" onClick={() => setEditing(true)}>Edit brand</Button>
          {brand.status !== "INACTIVE" ? <Button variant="secondary" onClick={() => { if (confirm("Deactivate this brand?")) deactivate.mutate(); }}>Deactivate</Button> : null}
        </div>
      </div>
      <Modal open={editing} title="Edit brand" onClose={() => setEditing(false)}>
        <form className="space-y-3" onSubmit={(event) => { event.preventDefault(); const data = new FormData(event.currentTarget); save.mutate({ name: String(data.get("name")), code: String(data.get("code")), description: String(data.get("description") || ""), status: String(data.get("status")) }); }}>
          <Field label="Name"><input name="name" className={controlClass} defaultValue={brand.name} required /></Field>
          <Field label="Code"><input name="code" className={controlClass} defaultValue={brand.code} required /></Field>
          <Field label="Description"><textarea name="description" className={controlClass} defaultValue={brand.description} /></Field>
          <Field label="Status"><select name="status" className={controlClass} defaultValue={brand.status}><option>ACTIVE</option><option>INACTIVE</option></select></Field>
          {save.error ? <Banner tone="bad">{(save.error as Error).message}</Banner> : null}
          <Button type="submit" disabled={save.isPending}>Save brand</Button>
        </form>
      </Modal>
      <div className="grid gap-3 sm:grid-cols-3">{coverage.map((item) => <Stat key={item.process_code} label={item.process_code} value={`${item.coverage_percentage}%`} />)}</div>
      <Section title="Operating rules">{rules.map((rule) => <p key={rule.id} className="border-b border-line py-2 text-sm">{rule.process_name} · {rule.operating_mode.replaceAll("_", " ")} · minimum {rule.min_staff}{Object.keys(rule.weekday_min_staff || {}).length ? ` · weekday overrides ${JSON.stringify(rule.weekday_min_staff)}` : ""}<span className="block text-xs text-muted">{rule.notes}</span></p>)}</Section>
      <Section title="Assigned employees">{assignments.map((item) => <p key={item.id} className="border-b border-line py-2 text-sm">{item.employee_name} · {item.process_name} · {item.is_primary ? "Primary" : "Secondary"}</p>)}</Section>
      <Link className="text-sm font-medium text-accent" to="/roster">Open this month’s roster</Link>
    </div>
  );
}

export function ProcessesPage() {
  const query = useQuery({ queryKey: ["processes"], queryFn: () => api.get<{ items: Process[] }>("/api/v1/processes") });
  const [form, setForm] = useState({ name: "", code: "", description: "" });
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => api.post("/api/v1/processes", { ...form, status: "ACTIVE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["processes"] }),
  });
  if (query.isLoading) return <Loading />;
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">Processes carry their own staffing minimums through each brand’s operating rule.</p>
      <form className="grid gap-2 rounded-lg border border-line bg-white p-4 md:grid-cols-4" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
        <input className={controlClass} aria-label="Process name" placeholder="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
        <input className={controlClass} aria-label="Process code" placeholder="Code" value={form.code} onChange={(event) => setForm({ ...form, code: event.target.value })} required />
        <input className={controlClass} aria-label="Process description" placeholder="Description" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
        <Button type="submit">Add process</Button>
      </form>
      {create.error ? <Banner tone="bad">{(create.error as Error).message}</Banner> : null}
      <div className="overflow-auto rounded-lg border border-line bg-white">
        <table className="w-full text-left text-sm"><thead className="text-xs uppercase text-muted"><tr><th className="px-3 py-2">Process</th><th>Brands</th><th>Employees</th><th>Status</th></tr></thead>
          <tbody>{(query.data?.items || []).map((process) => <tr key={process.id} className="border-t border-line"><td className="px-3 py-2"><div className="font-medium">{process.name}</div><div className="text-xs text-muted">{process.code} · {process.description}</div></td><td>{process.brands}</td><td>{process.assigned_employees}</td><td><StatusPill status={process.status} /></td></tr>)}</tbody>
        </table>
      </div>
    </div>
  );
}

export function PodsPage() {
  const month = useMonth();
  const query = useQuery({ queryKey: ["pods"], queryFn: () => api.get<{ items: Pod[] }>("/api/v1/pods") });
  const [selected, setSelected] = useState<number | null>(null);
  const detail = useQuery({
    queryKey: ["pod", selected, month.year, month.month],
    queryFn: () => api.get<{ pod: Pod; employees: Employee[]; conflicts: Conflict[] }>(`/api/v1/pods/${selected}?year=${month.year}&month=${month.month}`),
    enabled: selected !== null,
  });
  const [form, setForm] = useState({ name: "", description: "" });
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => api.post("/api/v1/pods", form),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["pods"] }),
  });
  if (query.isLoading) return <Loading />;
  return (
    <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
      <div className="space-y-3">
        {(query.data?.items || []).map((pod) => (
          <button key={pod.id} className={`block w-full rounded-lg border bg-white p-4 text-left ${selected === pod.id ? "border-accent" : "border-line"}`} onClick={() => setSelected(pod.id)} type="button">
            <div className="font-semibold">{pod.name}</div>
            <div className="text-xs text-muted">Lead {pod.pod_lead_name || "unassigned"} · {pod.active_employees} active</div>
          </button>
        ))}
        <form className="space-y-2 rounded-lg border border-line bg-white p-4" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
          <h2 className="text-sm font-semibold">New pod</h2>
          <input className={controlClass} placeholder="Name" value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
          <input className={controlClass} placeholder="Description" value={form.description} onChange={(event) => setForm({ ...form, description: event.target.value })} />
          <Button type="submit">Create pod</Button>
        </form>
      </div>
      <div className="rounded-lg border border-line bg-white p-4">
        {!detail.data ? <p className="text-sm text-muted">Select a pod to see its people, roster membership, and open conflicts.</p> : (
          <div className="space-y-3">
            <h2 className="text-lg font-semibold">{detail.data.pod.name}</h2>
            <p className="text-sm text-muted">{detail.data.pod.description}</p>
            <label className="block text-sm">
              Pod lead
              <select
                className={controlClass + " mt-1"}
                value={detail.data.pod.pod_lead_id ?? ""}
                onChange={(event) => {
                  const pod = detail.data!.pod;
                  api.patch(`/api/v1/pods/${pod.id}`, {
                    name: pod.name,
                    description: pod.description,
                    pod_lead_id: event.target.value ? Number(event.target.value) : null,
                  }).then(() => queryClient.invalidateQueries({ queryKey: ["pod", selected] }));
                }}
              >
                <option value="">Unassigned</option>
                {detail.data.employees.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}
              </select>
            </label>
            {detail.data.employees.map((employee) => <p key={employee.id} className="text-sm"><Link className="text-accent" to={`/employees/${employee.id}`}>{employee.full_name}</Link> · {employee.designation}</p>)}
            <h3 className="pt-2 text-sm font-semibold">Open conflicts involving this pod</h3>
            {detail.data.conflicts.length === 0 ? <p className="text-sm text-muted">None.</p> : detail.data.conflicts.map((conflict) => <p key={conflict.id} className="text-sm">{conflict.description}</p>)}
          </div>
        )}
      </div>
    </div>
  );
}

export function AssignmentsPage() {
  const query = useQuery({ queryKey: ["assignments"], queryFn: () => api.get<{ items: Assignment[] }>("/api/v1/assignments?status=ACTIVE") });
  const employees = useQuery({ queryKey: ["employees"], queryFn: () => api.get<{ items: Employee[] }>("/api/v1/employees?page_size=100") });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api.get<{ items: Brand[] }>("/api/v1/brands") });
  const processes = useQuery({ queryKey: ["processes"], queryFn: () => api.get<{ items: Process[] }>("/api/v1/processes") });
  const [form, setForm] = useState({ employee_id: "", brand_id: "", process_id: "", effective_from: "2026-01-01", is_primary: false });
  const [warning, setWarning] = useState<string | null>(null);
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => api.post<Assignment>("/api/v1/assignments", { ...form, employee_id: Number(form.employee_id), brand_id: Number(form.brand_id), process_id: Number(form.process_id) }),
    onSuccess: async (result) => {
      setWarning(result.warnings?.[0] || null);
      await queryClient.invalidateQueries({ queryKey: ["assignments"] });
    },
  });
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">An assignment is permission to cover one process at one brand. Primary owners are preferred. A second active assignment for the same triple is rejected.</p>
      <form className="grid gap-2 rounded-lg border border-line bg-white p-4 md:grid-cols-3" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
        <select className={controlClass} required value={form.employee_id} onChange={(event) => setForm({ ...form, employee_id: event.target.value })} aria-label="Employee"><option value="">Employee</option>{(employees.data?.items || []).map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}</select>
        <select className={controlClass} required value={form.brand_id} onChange={(event) => setForm({ ...form, brand_id: event.target.value })} aria-label="Brand"><option value="">Brand</option>{(brands.data?.items || []).map((brand) => <option key={brand.id} value={brand.id}>{brand.name}</option>)}</select>
        <select className={controlClass} required value={form.process_id} onChange={(event) => setForm({ ...form, process_id: event.target.value })} aria-label="Process"><option value="">Process</option>{(processes.data?.items || []).map((process) => <option key={process.id} value={process.id}>{process.name}</option>)}</select>
        <input type="date" className={controlClass} value={form.effective_from} onChange={(event) => setForm({ ...form, effective_from: event.target.value })} aria-label="Effective from" />
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={form.is_primary} onChange={(event) => setForm({ ...form, is_primary: event.target.checked })} /> Primary responsibility</label>
        <Button type="submit">Assign</Button>
      </form>
      {create.error ? <Banner tone="bad">{(create.error as Error).message}</Banner> : null}
      {warning ? <Banner tone="warn">{warning}</Banner> : null}
      {query.isLoading ? <Loading /> : (
        <div className="overflow-auto rounded-lg border border-line bg-white">
          <table className="w-full min-w-[760px] text-left text-sm"><thead className="text-xs uppercase text-muted"><tr><th className="px-3 py-2">Employee</th><th>Brand</th><th>Process</th><th>From</th><th>Role</th></tr></thead>
            <tbody>{(query.data?.items || []).map((item) => <tr key={item.id} className="border-t border-line"><td className="px-3 py-2">{item.employee_name}</td><td>{item.brand_name}</td><td>{item.process_name}</td><td>{item.effective_from}</td><td>{item.is_primary ? "Primary" : "Secondary"}</td></tr>)}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function AvailabilityPage() {
  const [tab, setTab] = useState<"leave" | "offs" | "days">("leave");
  const leaves = useQuery({ queryKey: ["leaves"], queryFn: () => api.get<{ items: Leave[] }>("/api/v1/leaves") });
  const offs = useQuery({ queryKey: ["offs"], queryFn: () => api.get<{ items: { id: number; employee_name: string; weekday_name: string }[] }>("/api/v1/weekly-offs") });
  const days = useQuery({ queryKey: ["availability"], queryFn: () => api.get<{ items: { id: number; employee_name: string; date: string; availability_status: string; reason: string }[] }>("/api/v1/availability") });
  const employees = useQuery({ queryKey: ["employees"], queryFn: () => api.get<{ items: Employee[] }>("/api/v1/employees?page_size=100") });
  const queryClient = useQueryClient();
  const [leave, setLeave] = useState({ employee_id: "", start_date: "", end_date: "", leave_type: "ANNUAL", reason: "" });
  const [off, setOff] = useState({ employee_id: "", weekday: "0" });
  const [day, setDay] = useState({ employee_id: "", availability_date: "", availability_status: "UNAVAILABLE", reason: "" });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["leaves"] });
    queryClient.invalidateQueries({ queryKey: ["offs"] });
    queryClient.invalidateQueries({ queryKey: ["availability"] });
  };
  const createLeave = useMutation({ mutationFn: () => api.post("/api/v1/leaves", { ...leave, employee_id: Number(leave.employee_id), approval_status: "PENDING" }), onSuccess: refresh });
  const decide = useMutation({ mutationFn: ({ id, status }: { id: number; status: string }) => api.post(`/api/v1/leaves/${id}/decision`, { approval_status: status }), onSuccess: refresh });
  const createOff = useMutation({ mutationFn: () => api.post("/api/v1/weekly-offs", { employee_id: Number(off.employee_id), weekday: Number(off.weekday), effective_from: "2026-01-01" }), onSuccess: refresh });
  const createDay = useMutation({ mutationFn: () => api.post("/api/v1/availability", { ...day, employee_id: Number(day.employee_id) }), onSuccess: refresh });
  const people = employees.data?.items || [];
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">Weekly offs differ by person. Approved leave and comp-off block scheduling. Pending leave does not. A brand’s closed day is not the same thing as an employee being unavailable.</p>
      <div className="flex gap-2">{(["leave", "offs", "days"] as const).map((item) => <button key={item} className={`rounded-md px-3 py-1.5 text-sm ${tab === item ? "bg-navy text-white" : "border border-line bg-white"}`} onClick={() => setTab(item)} type="button">{item === "leave" ? "Leave" : item === "offs" ? "Weekly offs" : "Day exceptions"}</button>)}</div>
      {tab === "leave" ? (
        <div className="space-y-3">
          <form className="grid gap-2 rounded-lg border border-line bg-white p-4 md:grid-cols-3" onSubmit={(event) => { event.preventDefault(); createLeave.mutate(); }}>
            <PersonSelect people={people} value={leave.employee_id} onChange={(value) => setLeave({ ...leave, employee_id: value })} />
            <input type="date" className={controlClass} required value={leave.start_date} onChange={(event) => setLeave({ ...leave, start_date: event.target.value })} aria-label="Start" />
            <input type="date" className={controlClass} required value={leave.end_date} onChange={(event) => setLeave({ ...leave, end_date: event.target.value })} aria-label="End" />
            <select className={controlClass} value={leave.leave_type} onChange={(event) => setLeave({ ...leave, leave_type: event.target.value })}>{["ANNUAL", "SICK", "COMP_OFF", "UNPAID", "OTHER"].map((item) => <option key={item}>{item}</option>)}</select>
            <input className={controlClass} placeholder="Reason" value={leave.reason} onChange={(event) => setLeave({ ...leave, reason: event.target.value })} />
            <Button type="submit">Request leave</Button>
          </form>
          {createLeave.error ? <Banner tone="bad">{(createLeave.error as Error).message}</Banner> : null}
          {leaves.isLoading ? <Loading /> : (leaves.data?.items || []).map((item) => (
            <div key={item.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-line bg-white px-4 py-3 text-sm">
              <div>{item.employee_name} · {item.leave_type} · {item.start_date} to {item.end_date}<div className="text-xs text-muted">{item.reason}</div></div>
              <div className="flex items-center gap-2"><StatusPill status={item.approval_status} />{item.approval_status === "PENDING" ? <><Button onClick={() => decide.mutate({ id: item.id, status: "APPROVED" })}>Approve</Button><Button variant="secondary" onClick={() => decide.mutate({ id: item.id, status: "REJECTED" })}>Reject</Button></> : null}</div>
            </div>
          ))}
        </div>
      ) : null}
      {tab === "offs" ? (
        <div className="space-y-3">
          <form className="flex flex-wrap gap-2" onSubmit={(event) => { event.preventDefault(); createOff.mutate(); }}>
            <PersonSelect people={people} value={off.employee_id} onChange={(value) => setOff({ ...off, employee_id: value })} />
            <select className={controlClass + " w-auto"} value={off.weekday} onChange={(event) => setOff({ ...off, weekday: event.target.value })}>{["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"].map((name, index) => <option key={name} value={index}>{name}</option>)}</select>
            <Button type="submit">Add weekly off</Button>
          </form>
          {createOff.error ? <Banner tone="bad">{(createOff.error as Error).message}</Banner> : null}
          <div className="rounded-lg border border-line bg-white">{(offs.data?.items || []).map((item) => <p key={item.id} className="border-b border-line px-4 py-2 text-sm last:border-0">{item.employee_name} · {item.weekday_name}</p>)}</div>
        </div>
      ) : null}
      {tab === "days" ? (
        <div className="space-y-3">
          <form className="grid gap-2 md:grid-cols-4" onSubmit={(event) => { event.preventDefault(); createDay.mutate(); }}>
            <PersonSelect people={people} value={day.employee_id} onChange={(value) => setDay({ ...day, employee_id: value })} />
            <input type="date" className={controlClass} required value={day.availability_date} onChange={(event) => setDay({ ...day, availability_date: event.target.value })} />
            <select className={controlClass} value={day.availability_status} onChange={(event) => setDay({ ...day, availability_status: event.target.value })}><option>UNAVAILABLE</option><option>COMP_OFF</option><option>AVAILABLE</option></select>
            <input className={controlClass} placeholder="Reason" value={day.reason} onChange={(event) => setDay({ ...day, reason: event.target.value })} />
            <Button type="submit">Save exception</Button>
          </form>
          {createDay.error ? <Banner tone="bad">{(createDay.error as Error).message}</Banner> : null}
          <div className="rounded-lg border border-line bg-white">{(days.data?.items || []).map((item) => <p key={item.id} className="border-b border-line px-4 py-2 text-sm last:border-0">{item.date} · {item.employee_name} · {item.availability_status} · {item.reason}</p>)}</div>
        </div>
      ) : null}
    </div>
  );
}

function PersonSelect({ people, value, onChange }: { people: Employee[]; value: string; onChange: (value: string) => void }) {
  return <select className={controlClass} required value={value} onChange={(event) => onChange(event.target.value)} aria-label="Employee"><option value="">Employee</option>{people.map((employee) => <option key={employee.id} value={employee.id}>{employee.full_name}</option>)}</select>;
}

export function HolidaysPage() {
  const query = useQuery({ queryKey: ["holidays"], queryFn: () => api.get<{ items: { id: number; date: string; name: string; scope: string; notes: string; brand_ids: number[] }[] }>("/api/v1/holidays") });
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api.get<{ items: Brand[] }>("/api/v1/brands") });
  const [form, setForm] = useState({ holiday_date: "", name: "", scope: "GLOBAL", notes: "", brand_id: "" });
  const queryClient = useQueryClient();
  const create = useMutation({
    mutationFn: () => api.post("/api/v1/holidays", { holiday_date: form.holiday_date, name: form.name, scope: form.scope, notes: form.notes, brand_ids: form.brand_id ? [Number(form.brand_id)] : [] }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["holidays"] }),
  });
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted">Global holidays apply to every brand. A brand-scoped holiday closes only that brand’s holiday-aware processes. Every-day processes, such as non-delivery, keep running.</p>
      <form className="grid gap-2 rounded-lg border border-line bg-white p-4 md:grid-cols-3" onSubmit={(event) => { event.preventDefault(); create.mutate(); }}>
        <input type="date" className={controlClass} aria-label="Holiday date" required value={form.holiday_date} onChange={(event) => setForm({ ...form, holiday_date: event.target.value })} />
        <input className={controlClass} aria-label="Holiday name" placeholder="Name" required value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} />
        <select className={controlClass} value={form.scope} onChange={(event) => setForm({ ...form, scope: event.target.value })}><option>GLOBAL</option><option>BRAND</option></select>
        {form.scope === "BRAND" ? <select className={controlClass} value={form.brand_id} onChange={(event) => setForm({ ...form, brand_id: event.target.value })}>{(brands.data?.items || []).map((brand) => <option key={brand.id} value={brand.id}>{brand.name}</option>)}</select> : null}
        <Button type="submit">Add holiday</Button>
      </form>
      {query.isLoading ? <Loading /> : (query.data?.items || []).map((holiday) => (
        <div key={holiday.id} className="rounded-lg border border-line bg-white px-4 py-3 text-sm"><span className="font-medium">{holiday.date}</span> · {holiday.name} · {holiday.scope}<div className="text-xs text-muted">{holiday.notes}</div></div>
      ))}
    </div>
  );
}

export function ConflictsPage() {
  const month = useMonth();
  const queryClient = useQueryClient();
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("OPEN");
  const conflicts = useQuery({
    queryKey: ["conflicts", month.year, month.month, severity, status],
    queryFn: () => api.get<{ items: Conflict[] }>(`/api/v1/conflicts?year=${month.year}&month=${month.month}&status=${status}${severity ? `&severity=${severity}` : ""}`),
  });
  const [scenario, setScenario] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const run = useMutation({
    mutationFn: (path: string) => api.post<Record<string, unknown>>(path, { year: month.year, month: month.month }),
    onSuccess: async (result) => {
      setScenario(result);
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["conflicts"] });
      await queryClient.invalidateQueries({ queryKey: ["roster"] });
    },
    onError: (reason: Error) => setError(reason.message),
  });
  const resolve = useMutation({
    mutationFn: (id: number) => api.post(`/api/v1/conflicts/${id}/resolve`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["conflicts"] }),
    onError: (reason: Error) => setError(reason.message),
  });
  const place = useMutation({
    mutationFn: (body: { employee_id: number; brand_id: number; process_id: number; work_date: string; roster_id: number }) =>
      api.post(`/api/v1/rosters/${body.roster_id}/entries`, { ...body, locked: true, create_assignment_if_needed: true }),
    onSuccess: async () => {
      setError(null);
      await queryClient.invalidateQueries({ queryKey: ["conflicts"] });
      await queryClient.invalidateQueries({ queryKey: ["roster"] });
    },
    onError: (reason: Error) => setError(reason.message),
  });
  const roster = useQuery({ queryKey: ["roster", month.year, month.month], queryFn: () => api.get<{ roster: { id: number } | null }>(`/api/v1/rosters?year=${month.year}&month=${month.month}`) });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="max-w-3xl text-sm text-muted">Conflicts explain who is missing, why the hard constraint failed, and who can legally take the slot. Marking one resolved runs revalidation first.</p>
        <Button variant="ghost" onClick={() => api.post("/api/v1/scenarios/restore", { year: month.year, month: month.month }).then(() => queryClient.invalidateQueries({ queryKey: ["conflicts"] }))}>Restore scenario</Button>
      </div>
      <div className="rounded-lg border border-line bg-white p-4 text-sm">
        <p className="font-medium">Two ways to see an absence</p>
        <p className="mt-1 text-muted">Northline Apparel has one primary owner and a paired backup. Arca Fitness needs one person and has two. Vanta Electronics needs two people on customer support.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button variant="secondary" onClick={() => run.mutate("/api/v1/scenarios/single-resource")}>Make Northline owner unavailable</Button>
          <Button variant="secondary" onClick={() => api.post("/api/v1/scenarios/multi-resource", { year: month.year, month: month.month, brand_code: "ARC" }).then((result) => { setScenario(result as Record<string, unknown>); queryClient.invalidateQueries({ queryKey: ["conflicts"] }); }).catch((reason: Error) => setError(reason.message))}>Arca: one of two unavailable</Button>
          <Button variant="secondary" onClick={() => api.post("/api/v1/scenarios/multi-resource", { year: month.year, month: month.month, brand_code: "VAN" }).then((result) => { setScenario(result as Record<string, unknown>); queryClient.invalidateQueries({ queryKey: ["conflicts"] }); }).catch((reason: Error) => setError(reason.message))}>Vanta: coverage falls short</Button>
        </div>
      </div>
      {error ? <Banner tone="bad">{error}</Banner> : null}
      {scenario ? (
        <Banner tone={scenario.coverage_gap === false ? "good" : "warn"}>
          <div className="font-medium">{String(scenario.title || "Scenario")}</div>
          <p className="mt-1">{String(scenario.explanation || "")}</p>
        </Banner>
      ) : null}
      <div className="flex gap-2">
        <select className={controlClass + " w-auto"} value={severity} onChange={(event) => setSeverity(event.target.value)} aria-label="Severity"><option value="">All severities</option><option>CRITICAL</option><option>WARNING</option><option>INFO</option></select>
        <select className={controlClass + " w-auto"} value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Resolution"><option>OPEN</option><option>RESOLVED</option></select>
      </div>
      {conflicts.isLoading ? <Loading /> : conflicts.error ? <ErrorState message={(conflicts.error as Error).message} /> : (conflicts.data?.items || []).length === 0 ? <Empty title="No conflicts in this view" body="Generate a roster or run the sample scenario to see how an absence becomes a coverage gap." /> : (
        <div className="space-y-3" data-testid="conflict-list">
          {(conflicts.data?.items || []).map((conflict) => (
            <article key={conflict.id} className="rounded-lg border border-line bg-white p-4">
              <div className="flex flex-wrap items-center gap-2"><StatusPill status={conflict.severity} /><StatusPill status={conflict.resolution_status} /><span className="text-xs text-muted">{conflict.conflict_type.replaceAll("_", " ")}</span></div>
              <p className="mt-2 text-sm">{conflict.description}</p>
              <p className="mt-1 text-sm text-muted">{conflict.suggestion}</p>
              <p className="mt-1 text-xs text-muted">{[conflict.brand_name, conflict.process_name, conflict.date, conflict.employee_name].filter(Boolean).join(" · ")}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                {(conflict.suggestions || []).slice(0, 3).map((suggestion) => (
                  <Button
                    key={suggestion.employee_id}
                    variant="secondary"
                    onClick={() => roster.data?.roster && conflict.brand_id && conflict.process_id && conflict.date && place.mutate({ employee_id: suggestion.employee_id, brand_id: conflict.brand_id, process_id: conflict.process_id, work_date: conflict.date, roster_id: roster.data.roster.id })}
                  >
                    Assign {suggestion.full_name}
                  </Button>
                ))}
                {conflict.resolution_status === "OPEN" ? <Button onClick={() => resolve.mutate(conflict.id)}>Revalidate and resolve</Button> : null}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

export function ReportsPage() {
  const month = useMonth();
  const [kind, setKind] = useState("roster");
  const [brandId, setBrandId] = useState("");
  const brands = useQuery({ queryKey: ["brands"], queryFn: () => api.get<{ items: Brand[] }>("/api/v1/brands") });
  const report = useQuery({
    queryKey: ["report", kind, month.year, month.month, brandId],
    queryFn: () => api.get<{ columns: string[]; rows: (string | number)[][] }>(`/api/v1/reports/${kind}?year=${month.year}&month=${month.month}${brandId ? `&brand_id=${brandId}` : ""}`),
  });
  const kinds = [
    ["roster", "Monthly roster"],
    ["workload", "Employee workload"],
    ["brand-coverage", "Brand coverage"],
    ["process-coverage", "Process coverage"],
    ["pod-utilization", "Pod utilisation"],
    ["weekly-offs", "Weekly offs"],
    ["leaves", "Leave summary"],
    ["conflicts", "Conflicts"],
  ];
  const query = `year=${month.year}&month=${month.month}${brandId ? `&brand_id=${brandId}` : ""}`;
  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm text-muted">Each report reads the current month from the database. CSV and Excel use the same filters as the table.</p>
      <div className="flex flex-wrap gap-2">
        <select className={controlClass + " w-auto"} value={kind} onChange={(event) => setKind(event.target.value)} aria-label="Report">{kinds.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select>
        <select className={controlClass + " w-auto"} value={brandId} onChange={(event) => setBrandId(event.target.value)} aria-label="Brand"><option value="">All brands</option>{(brands.data?.items || []).map((brand) => <option key={brand.id} value={brand.id}>{brand.code}</option>)}</select>
        <a className="rounded-md border border-line bg-white px-3 py-2 text-sm" href={downloadUrl(`/api/v1/reports/${kind}/export?format=csv&${query}`)}>CSV</a>
        <a className="rounded-md border border-line bg-white px-3 py-2 text-sm" href={downloadUrl(`/api/v1/reports/${kind}/export?format=xlsx&${query}`)}>Excel</a>
      </div>
      {report.isLoading ? <Loading /> : report.error ? <ErrorState message={(report.error as Error).message} /> : (
        <div className="overflow-auto rounded-lg border border-line bg-white">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="text-xs uppercase text-muted"><tr>{(report.data?.columns || []).map((column) => <th key={column} className="px-3 py-2">{column}</th>)}</tr></thead>
            <tbody>{(report.data?.rows || []).slice(0, 200).map((row, index) => <tr key={index} className="border-t border-line">{row.map((cell, cellIndex) => <td key={cellIndex} className="px-3 py-1.5">{String(cell)}</td>)}</tr>)}</tbody>
          </table>
        </div>
      )}
    </div>
  );
}

export function SettingsPage() {
  const query = useQuery({ queryKey: ["settings"], queryFn: () => api.get<Record<string, string | number>>("/api/v1/settings") });
  const audit = useQuery({ queryKey: ["audit"], queryFn: () => api.get<{ items: { id: number; entity: string; action: string; changed_at: string | null; changed_by: string; new_values: unknown }[] }>("/api/v1/audit?limit=40") });
  const queryClient = useQueryClient();
  const [message, setMessage] = useState<string | null>(null);
  const save = useMutation({
    mutationFn: (values: Record<string, string | number>) => api.put("/api/v1/settings", values),
    onSuccess: async () => {
      setMessage("Settings saved.");
      await queryClient.invalidateQueries({ queryKey: ["settings"] });
    },
    onError: (error: Error) => setMessage(error.message),
  });
  const reset = useMutation({
    mutationFn: () => api.post("/api/v1/admin/reset-demo", { confirm: true }),
    onSuccess: async () => {
      setMessage("Demo data reset and the current month regenerated.");
      await queryClient.invalidateQueries();
    },
    onError: (error: Error) => setMessage(error.message),
  });
  if (query.isLoading || !query.data) return <Loading />;
  return (
    <div className="grid gap-4 lg:grid-cols-[360px_1fr]">
      <form
        className="space-y-3 rounded-lg border border-line bg-white p-4"
        onSubmit={(event) => {
          event.preventDefault();
          const data = new FormData(event.currentTarget);
          save.mutate({
            organization_name: String(data.get("organization_name")),
            max_brands_per_day: Number(data.get("max_brands_per_day")),
            max_consecutive_days: Number(data.get("max_consecutive_days")),
            solver_time_limit_seconds: Number(data.get("solver_time_limit_seconds")),
            solver_engine: String(data.get("solver_engine")),
          });
        }}
      >
        <h2 className="font-semibold">Scheduling policy</h2>
        <Field label="Organisation"><input name="organization_name" className={controlClass} defaultValue={query.data.organization_name} /></Field>
        <Field label="Max brands per employee per day"><input name="max_brands_per_day" type="number" className={controlClass} defaultValue={query.data.max_brands_per_day} /></Field>
        <Field label="Consecutive-day policy"><input name="max_consecutive_days" type="number" className={controlClass} defaultValue={query.data.max_consecutive_days} /></Field>
        <Field label="Solver time limit (seconds)"><input name="solver_time_limit_seconds" type="number" className={controlClass} defaultValue={query.data.solver_time_limit_seconds} /></Field>
        <Field label="Default engine"><select name="solver_engine" className={controlClass} defaultValue={String(query.data.solver_engine)}><option value="auto">auto</option><option value="cp-sat">cp-sat</option><option value="greedy">greedy</option></select></Field>
        <Button type="submit">Save settings</Button>
        {message ? <Banner>{message}</Banner> : null}
        <div className="border-t border-line pt-3">
          <h3 className="text-sm font-semibold">Demo data</h3>
          <p className="mt-1 text-xs text-muted">Replaces employees, brands, rules, and the current month’s roster with the sample workspace. This cannot be undone.</p>
          <Button className="mt-2" variant="danger" type="button" onClick={() => { if (confirm("Reset all demo data?")) reset.mutate(); }}>Reset demo data</Button>
        </div>
      </form>
      <section className="rounded-lg border border-line bg-white p-4">
        <h2 className="font-semibold">Change history</h2>
        <div className="mt-3 space-y-2">
          {(audit.data?.items || []).map((item) => (
            <p key={item.id} className="border-b border-line pb-2 text-sm">{item.changed_at?.slice(0, 16).replace("T", " ")} · {item.changed_by} · {item.entity} {item.action}</p>
          ))}
          {(audit.data?.items || []).length === 0 ? <p className="text-sm text-muted">No audit events yet.</p> : null}
        </div>
      </section>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return <div className="rounded-lg border border-line bg-white px-4 py-3"><div className="text-xs uppercase tracking-wide text-muted">{label}</div><div className="mt-1 text-lg font-semibold">{value}</div></div>;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="rounded-lg border border-line bg-white p-4"><h3 className="mb-2 text-sm font-semibold">{title}</h3>{children}</section>;
}
