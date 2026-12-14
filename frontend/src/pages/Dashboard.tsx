import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../lib/api";
import { useMonth } from "../lib/month";
import { ErrorState, Loading, StatusPill } from "../components/ui";

type DashboardData = {
  demo_data: boolean;
  metrics: Record<string, number | string>;
  daily_coverage: { date: string; required: number; filled: number }[];
  brand_coverage: { code: string; coverage_percentage: number }[];
  process_coverage: { code: string; coverage_percentage: number; required: number; filled: number }[];
  workload: { full_name: string; process_slots: number }[];
  weekly_offs: { weekday: string; employees: number }[];
  upcoming_leaves: { id: number; employee_name: string | null; start_date: string; end_date: string; approval_status: string; leave_type: string }[];
  critical: { id: number; description: string; severity: string }[];
  activity: { id: number; entity: string; action: string; changed_at: string | null; changed_by: string }[];
};

const METRICS = [
  ["active_employees", "Active employees", "/employees", "People available to be scheduled"],
  ["brands", "Brands", "/brands", "Accounts with operating rules"],
  ["processes", "Processes", "/processes", "Desks such as support and retention"],
  ["pods", "Operational pods", "/pods", "Teams and their leads"],
  ["coverage_percentage", "Coverage", "/roster", "Filled operating slots this month"],
  ["critical_conflicts", "Critical conflicts", "/conflicts", "Gaps that block publication"],
  ["pending_leaves", "Pending leave", "/availability", "Requests that do not block yet"],
  ["roster_status", "Roster status", "/roster", "Draft until a manager publishes"],
] as const;

export function DashboardPage() {
  const month = useMonth();
  const query = useQuery({
    queryKey: ["dashboard", month.year, month.month],
    queryFn: () => api.get<DashboardData>(`/api/v1/dashboard?year=${month.year}&month=${month.month}`),
  });
  if (query.isLoading) return <Loading label="Loading operations overview" />;
  if (query.error) return <ErrorState message={(query.error as Error).message} />;
  const data = query.data!;
  const daily = data.daily_coverage.map((item) => ({
    day: item.date.slice(8),
    coverage: item.required ? Math.round((item.filled / item.required) * 100) : 100,
  }));
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="max-w-2xl text-sm leading-relaxed text-muted">Sample data for Northwind Commerce Ops. Every figure comes from the database.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link to="/roster" className="rounded-md bg-accent px-3 py-2 text-sm font-semibold text-white">Open roster</Link>
          <Link to="/conflicts" className="rounded-md border border-line bg-white px-3 py-2 text-sm font-semibold">Review conflicts</Link>
          <Link to="/reports" className="rounded-md border border-line bg-white px-3 py-2 text-sm font-semibold">Export reports</Link>
        </div>
      </div>
      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {METRICS.map(([key, label, href, hint]) => (
          <Link key={key} to={href} className="rounded-xl border border-line bg-white px-4 py-3.5 shadow-[0_1px_2px_rgba(18,26,43,0.04)] transition-colors hover:border-[#c9d2f8]">
            <div className="text-[11px] font-semibold uppercase tracking-[0.08em] text-muted">{label}</div>
            <div className="mt-2 text-[28px] font-semibold leading-none tracking-tight">
              {key === "coverage_percentage" ? `${data.metrics[key] ?? 0}%` : key === "roster_status" ? <StatusPill status={String(data.metrics[key] || "NOT_GENERATED")} /> : data.metrics[key] ?? 0}
            </div>
            <div className="mt-2 text-xs text-muted">
              {key === "coverage_percentage" ? `${data.metrics.filled_slots ?? 0} of ${data.metrics.required_slots ?? 0} slots` : hint}
            </div>
          </Link>
        ))}
      </section>
      <section className="grid gap-4 xl:grid-cols-3">
        <ChartCard title="Daily staffing coverage" className="xl:col-span-2">
          {daily.length === 0 ? <p className="text-sm text-muted">Generate the monthly roster to plot coverage.</p> : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={daily}>
                <CartesianGrid stroke="#e7eaf0" vertical={false} />
                <XAxis dataKey="day" tick={{ fontSize: 11, fill: "#667085" }} />
                <YAxis domain={[0, 100]} tick={{ fontSize: 11, fill: "#667085" }} />
                <Tooltip />
                <Bar dataKey="coverage" fill="#3d5afe" radius={[3, 3, 0, 0]} name="Coverage %" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
        <ChartCard title="Weekly off distribution">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data.weekly_offs}>
              <CartesianGrid stroke="#e7eaf0" vertical={false} />
              <XAxis dataKey="weekday" tick={{ fontSize: 10, fill: "#667085" }} interval={0} />
              <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: "#667085" }} />
              <Tooltip />
                <Bar dataKey="employees" fill="#121a2b" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </section>
      <section className="grid gap-4 xl:grid-cols-2">
        <ChartCard title="Brand coverage">
          {data.brand_coverage.length === 0 ? <p className="text-sm text-muted">No roster yet.</p> : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={data.brand_coverage} layout="vertical" margin={{ left: 16 }}>
                <XAxis type="number" domain={[0, 100]} hide />
                <YAxis type="category" dataKey="code" width={48} tick={{ fontSize: 11, fill: "#667085" }} />
                <Tooltip />
                <Bar dataKey="coverage_percentage" fill="#16845b" name="Coverage %" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
        <ChartCard title="Workload, highest first">
          {data.workload.length === 0 ? <p className="text-sm text-muted">No scheduled work yet.</p> : (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={data.workload.slice(0, 8)}>
                <CartesianGrid stroke="#e7eaf0" vertical={false} />
                <XAxis dataKey="full_name" tick={{ fontSize: 10, fill: "#667085" }} interval={0} angle={-25} height={60} />
                <YAxis tick={{ fontSize: 11, fill: "#667085" }} />
                <Tooltip />
                <Bar dataKey="process_slots" fill="#3d5afe" name="Process slots" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </ChartCard>
      </section>
      <section className="grid gap-4 lg:grid-cols-3">
        <ListCard title="Critical coverage warnings" href="/conflicts">
          {data.critical.length === 0 ? <p className="text-sm text-muted">No critical conflicts.</p> : data.critical.map((item) => <p key={item.id} className="border-b border-line py-2 text-sm last:border-0">{item.description}</p>)}
        </ListCard>
        <ListCard title="Upcoming leave" href="/availability">
          {data.upcoming_leaves.length === 0 ? <p className="text-sm text-muted">Nothing upcoming.</p> : data.upcoming_leaves.map((item) => (
            <div key={item.id} className="flex items-center justify-between gap-2 border-b border-line py-2 text-sm last:border-0">
              <span>{item.employee_name}<span className="block text-xs text-muted">{item.start_date} to {item.end_date}</span></span>
              <StatusPill status={item.approval_status} />
            </div>
          ))}
        </ListCard>
        <ListCard title="Recent activity" href="/settings">
          {data.activity.length === 0 ? <p className="text-sm text-muted">No recorded changes yet.</p> : data.activity.map((item) => (
            <p key={item.id} className="border-b border-line py-2 text-sm last:border-0">
              <span className="font-medium">{item.entity}</span> {item.action}
              <span className="block text-xs text-muted">{item.changed_by} · {item.changed_at?.slice(0, 16).replace("T", " ")}</span>
            </p>
          ))}
        </ListCard>
      </section>
      <section className="rounded-lg border border-line bg-white p-4">
        <h2 className="text-sm font-semibold">Process coverage</h2>
        <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {data.process_coverage.map((item) => (
            <Link key={item.code} to="/processes" className="rounded-lg border border-line px-3 py-3 hover:border-[#c9d2f8]">
              <div className="flex items-baseline justify-between">
                <span className="text-xs font-semibold text-muted">{item.code}</span>
                <span className="text-lg font-semibold">{item.coverage_percentage}%</span>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-canvas">
                <div className="h-full rounded-full bg-accent" style={{ width: `${Math.min(100, item.coverage_percentage)}%` }} />
              </div>
              <div className="mt-2 text-xs text-muted">{item.filled} / {item.required}</div>
            </Link>
          ))}
          {data.process_coverage.length === 0 ? <p className="text-sm text-muted">Generate a roster to compare processes.</p> : null}
        </div>
      </section>
    </div>
  );
}

function ChartCard({ title, children, className = "" }: { title: string; children: ReactNode; className?: string }) {
  return (
    <section className={`rounded-xl border border-line bg-white p-4 shadow-[0_1px_2px_rgba(18,26,43,0.04)] ${className}`}>
      <h2 className="mb-3 text-sm font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function ListCard({ title, href, children }: { title: string; href: string; children: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-white p-4 shadow-[0_1px_2px_rgba(18,26,43,0.04)]">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold">{title}</h2>
        <Link to={href} className="text-xs font-medium text-accent">View</Link>
      </div>
      {children}
    </section>
  );
}
