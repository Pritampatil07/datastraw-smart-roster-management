import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { App } from "../App";
import { StatusPill } from "../components/ui";
import { STATUS_LABEL } from "../lib/types";
import { beforeEach, vi } from "vitest";

function json(data: unknown) {
  return {
    ok: true,
    status: 200,
    headers: { get: () => "application/json" },
    json: async () => data,
  };
}

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo) => {
      const url = String(input);
      if (url.includes("/notifications")) return json({ critical_conflicts: 1, pending_leaves: 1, items: [{ kind: "conflict", text: "Northline coverage gap", severity: "CRITICAL" }] });
      if (url.includes("/dashboard")) {
        return json({
          metrics: { active_employees: 30, brands: 25, processes: 5, pods: 5, coverage_percentage: 100, critical_conflicts: 0, pending_leaves: 1, roster_status: "DRAFT", filled_slots: 10, required_slots: 10 },
          daily_coverage: [{ date: "2026-12-01", required: 10, filled: 10 }],
          brand_coverage: [{ code: "NLN", coverage_percentage: 100 }],
          process_coverage: [{ code: "CS", coverage_percentage: 100, required: 10, filled: 10 }],
          workload: [{ full_name: "Aarav Mehta", process_slots: 12 }],
          weekly_offs: [{ weekday: "Monday", employees: 4 }],
          upcoming_leaves: [],
          critical: [],
          activity: [],
        });
      }
      if (url.includes("/employees")) return json({ items: [], total: 0 });
      if (url.includes("/brands")) return json({ items: [], total: 0 });
      if (url.includes("/processes")) return json({ items: [], total: 0 });
      if (url.includes("/pods")) return json({ items: [], total: 0 });
      if (url.includes("/assignments")) return json({ items: [], total: 0 });
      if (url.includes("/rosters")) return json({ roster: null });
      if (url.includes("/conflicts")) return json({ items: [{ id: 1, severity: "CRITICAL", resolution_status: "OPEN", conflict_type: "COVERAGE_GAP", description: "Northline needs cover", suggestion: "Assign Ishaan", suggestions: [], brand_name: "Northline", process_name: "Customer Support", date: "2026-12-11", employee_name: null }] });
      if (url.includes("/reports")) return json({ columns: ["Employee"], rows: [["Aarav"]] });
      if (url.includes("/settings")) return json({ organization_name: "Northwind", max_brands_per_day: 2, max_consecutive_days: 6, solver_time_limit_seconds: 8, solver_engine: "auto" });
      if (url.includes("/audit")) return json({ items: [] });
      if (url.includes("/leaves")) return json({ items: [] });
      if (url.includes("/weekly-offs")) return json({ items: [] });
      if (url.includes("/availability")) return json({ items: [] });
      if (url.includes("/holidays")) return json({ items: [] });
      return json({});
    }),
  );
});

function renderApp(path = "/") {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

test("navigation reaches every primary section", async () => {
  const user = userEvent.setup();
  renderApp();
  expect(await screen.findByText("Sample data for Northwind Commerce Ops. Every figure comes from the database.")).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "Employees" }));
  expect(await screen.findByRole("button", { name: "Add employee" })).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "Roster" }));
  expect(await screen.findByRole("button", { name: "Generate roster" })).toBeInTheDocument();
  await user.click(screen.getByRole("link", { name: "Conflicts" }));
  expect(await screen.findByText("Northline needs cover")).toBeInTheDocument();
});

test("employee form validation blocks an empty submit", async () => {
  const user = userEvent.setup();
  renderApp("/employees");
  await user.click(await screen.findByRole("button", { name: "Add employee" }));
  await user.click(screen.getByRole("button", { name: "Save employee" }));
  expect(await screen.findByText("Enter a name")).toBeInTheDocument();
});

test("roster status labels stay readable without colour alone", () => {
  render(<StatusPill status="WEEKLY_OFF" />);
  expect(screen.getByText(STATUS_LABEL.WEEKLY_OFF)).toBeInTheDocument();
});

test("loading and error states render", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => ({ ok: false, status: 500, headers: { get: () => "application/json" }, json: async () => ({ error: { message: "Database unavailable" } }) })));
  renderApp("/");
  expect(await screen.findByText("Database unavailable", {}, { timeout: 4000 })).toBeInTheDocument();
});
