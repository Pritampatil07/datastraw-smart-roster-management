import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  BarChart3,
  Bell,
  Boxes,
  CalendarOff,
  CalendarRange,
  ChevronLeft,
  ChevronRight,
  LayoutDashboard,
  Link2,
  Menu,
  Palmtree,
  PanelLeft,
  Search,
  Settings,
  Tags,
  Users,
  Workflow,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useMonth } from "../lib/month";

const GROUPS = [
  {
    label: "Operate",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
      { to: "/roster", label: "Roster", icon: CalendarRange },
      { to: "/conflicts", label: "Conflicts", icon: AlertTriangle },
    ],
  },
  {
    label: "Organisation",
    items: [
      { to: "/employees", label: "Employees", icon: Users },
      { to: "/brands", label: "Brands", icon: Tags },
      { to: "/processes", label: "Processes", icon: Workflow },
      { to: "/pods", label: "Pods & Teams", icon: Boxes },
      { to: "/assignments", label: "Assignments", icon: Link2 },
    ],
  },
  {
    label: "Calendar",
    items: [
      { to: "/availability", label: "Availability", icon: CalendarOff },
      { to: "/holidays", label: "Holidays", icon: Palmtree },
    ],
  },
  {
    label: "Insight",
    items: [
      { to: "/reports", label: "Reports", icon: BarChart3 },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

const TITLES: Record<string, string> = {
  "/": "Overview",
  "/roster": "Roster",
  "/employees": "Employees",
  "/brands": "Brands",
  "/processes": "Processes",
  "/pods": "Pods & Teams",
  "/assignments": "Assignments",
  "/availability": "Availability",
  "/holidays": "Holidays",
  "/conflicts": "Conflicts",
  "/reports": "Reports",
  "/settings": "Settings",
};

export function Shell() {
  const location = useLocation();
  const navigate = useNavigate();
  const month = useMonth();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("sr-sidebar") === "collapsed");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [notesOpen, setNotesOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const path = "/" + location.pathname.split("/")[1];
  const title = location.pathname.startsWith("/employees/") ? "Employee" : location.pathname.startsWith("/brands/") ? "Brand" : TITLES[path] || "Smart Roster";
  const parent = location.pathname.startsWith("/employees/") ? { to: "/employees", label: "Employees" } : location.pathname.startsWith("/brands/") ? { to: "/brands", label: "Brands" } : null;
  const showMonth = ["/", "/roster", "/conflicts", "/reports", "/brands", "/pods"].includes(path) || location.pathname.startsWith("/brands/") || location.pathname.startsWith("/employees/");

  useEffect(() => {
    setMobileOpen(false);
    setSearchOpen(false);
    setNotesOpen(false);
    setProfileOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setSearchOpen(false);
        setNotesOpen(false);
        setProfileOpen(false);
        setMobileOpen(false);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const notifications = useQuery({
    queryKey: ["notifications", month.year, month.month],
    queryFn: () => api.get<{ critical_conflicts: number; pending_leaves: number; items: { kind: string; text: string; severity: string }[] }>(`/api/v1/notifications?year=${month.year}&month=${month.month}`),
  });
  const search = useQuery({
    queryKey: ["search", query],
    queryFn: () => api.get<{ employees: { id: number; label: string }[]; brands: { id: number; label: string }[] }>(`/api/v1/search?q=${encodeURIComponent(query)}`),
    enabled: query.trim().length > 1,
  });
  const count = (notifications.data?.critical_conflicts || 0) + (notifications.data?.pending_leaves || 0);

  function toggleCollapsed() {
    const next = !collapsed;
    setCollapsed(next);
    localStorage.setItem("sr-sidebar", next ? "collapsed" : "open");
  }

  return (
    <div className="flex h-full min-h-screen bg-canvas text-ink">
      {mobileOpen ? <button className="fixed inset-0 z-30 bg-[#121a2b]/50 lg:hidden" aria-label="Close menu" onClick={() => setMobileOpen(false)} /> : null}
      <aside className={`fixed inset-y-0 left-0 z-40 flex flex-col border-r border-white/5 bg-navy text-white transition-all lg:static ${collapsed ? "w-[76px]" : "w-[248px]"} ${mobileOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"}`}>
        <div className="flex h-[68px] items-center gap-3 px-4">
          <div className="grid h-8 w-8 shrink-0 place-items-center rounded-md bg-accent text-[11px] font-bold tracking-wide">SR</div>
          {collapsed ? null : (
            <div className="min-w-0">
              <div className="font-display truncate text-[17px] leading-none text-white">Smart Roster</div>
              <div className="mt-1 text-[11px] text-white/50">Northwind Commerce Ops</div>
            </div>
          )}
        </div>
        <nav className="flex-1 space-y-4 overflow-auto px-2 pb-4" aria-label="Primary">
          {GROUPS.map((group) => (
            <div key={group.label}>
              {collapsed ? null : <div className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-[0.14em] text-white/35">{group.label}</div>}
              <div className="space-y-0.5">
                {group.items.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.end}
                    title={item.label}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-md px-3 py-2 text-[13px] font-medium ${isActive ? "bg-white/12 text-white shadow-[inset_2px_0_0_#3d5afe]" : "text-white/65 hover:bg-white/6 hover:text-white"}`
                    }
                  >
                    <item.icon size={17} strokeWidth={1.75} />
                    {collapsed ? <span className="sr-only">{item.label}</span> : <span>{item.label}</span>}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>
        <button className="hidden items-center gap-2 border-t border-white/10 px-4 py-3 text-xs text-white/55 hover:text-white lg:flex" onClick={toggleCollapsed} type="button">
          <PanelLeft size={16} />
          {collapsed ? <span className="sr-only">Expand sidebar</span> : "Collapse"}
        </button>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-[68px] items-center gap-3 border-b border-line bg-white/95 px-4 backdrop-blur">
          <button className="rounded-md p-2 text-muted lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation" type="button">
            <Menu size={18} />
          </button>
          <div className="min-w-0">
            <nav className="flex items-center gap-1 text-[11px] text-muted" aria-label="Breadcrumb">
              <span>Smart Roster</span>
              {parent ? (
                <>
                  <span aria-hidden="true">/</span>
                  <button className="hover:text-ink" type="button" onClick={() => navigate(parent.to)}>{parent.label}</button>
                </>
              ) : null}
              <span aria-hidden="true">/</span>
              <span className="text-ink">{title}</span>
            </nav>
            <h1 className="truncate text-[17px] font-semibold tracking-tight" data-testid="page-title">{title}</h1>
          </div>
          {showMonth ? (
            <div className="ml-1 hidden items-center gap-1 rounded-md border border-line bg-canvas px-1 sm:flex">
              <button className="rounded p-1 hover:bg-white" aria-label="Previous month" onClick={() => month.shift(-1)} type="button">
                <ChevronLeft size={16} />
              </button>
              <span className="min-w-32 text-center text-sm font-semibold">{month.label}</span>
              <button className="rounded p-1 hover:bg-white" aria-label="Next month" onClick={() => month.shift(1)} type="button">
                <ChevronRight size={16} />
              </button>
            </div>
          ) : null}
          <div className="relative ml-auto hidden w-72 md:block">
            <Search size={15} className="pointer-events-none absolute left-3 top-2.5 text-muted" />
            <input
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setSearchOpen(true);
              }}
              onFocus={() => setSearchOpen(true)}
              placeholder="Search employees or brands"
              className="w-full rounded-md border border-line bg-canvas py-2 pl-9 pr-3 text-sm outline-none focus:border-accent focus:bg-white"
              aria-label="Search"
            />
            {searchOpen && query.trim().length > 1 ? (
              <div className="absolute right-0 top-11 z-30 w-80 rounded-lg border border-line bg-white p-2 shadow-[0_16px_40px_rgba(18,26,43,0.12)]">
                <div className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wide text-muted">People</div>
                {(search.data?.employees || []).map((item) => (
                  <button key={`e-${item.id}`} className="block w-full rounded px-2 py-1.5 text-left text-sm hover:bg-canvas" type="button" onClick={() => navigate(`/employees/${item.id}`)}>
                    {item.label}
                  </button>
                ))}
                <div className="px-2 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-wide text-muted">Brands</div>
                {(search.data?.brands || []).map((item) => (
                  <button key={`b-${item.id}`} className="block w-full rounded px-2 py-1.5 text-left text-sm hover:bg-canvas" type="button" onClick={() => navigate(`/brands/${item.id}`)}>
                    {item.label}
                  </button>
                ))}
                {!search.data?.employees.length && !search.data?.brands.length ? <div className="px-2 py-2 text-sm text-muted">No matches</div> : null}
              </div>
            ) : null}
          </div>
          <div className="relative">
            <button className="relative rounded-md border border-line p-2 hover:bg-canvas" aria-label="Notifications" aria-expanded={notesOpen} onClick={() => { setNotesOpen((open) => !open); setProfileOpen(false); }} type="button">
              <Bell size={16} />
              {count > 0 ? <span className="absolute -right-1 -top-1 grid h-4 min-w-4 place-items-center rounded-full bg-bad px-1 text-[10px] font-semibold text-white">{count}</span> : null}
            </button>
            {notesOpen ? (
              <div className="absolute right-0 top-12 z-30 w-80 rounded-lg border border-line bg-white p-3 shadow-[0_16px_40px_rgba(18,26,43,0.12)]">
                <div className="mb-2 text-sm font-semibold">Alerts for {month.label}</div>
                {(notifications.data?.items || []).length === 0 ? <p className="text-sm text-muted">No open alerts for this month.</p> : null}
                {(notifications.data?.items || []).map((item, index) => (
                  <button key={index} className="mb-1 block w-full rounded px-2 py-2 text-left text-xs text-ink hover:bg-canvas" type="button" onClick={() => navigate(item.kind === "leave" ? "/availability" : "/conflicts")}>
                    <span className={`mr-2 inline-block h-1.5 w-1.5 rounded-full ${item.severity === "CRITICAL" ? "bg-bad" : "bg-warn"}`} />
                    {item.text}
                  </button>
                ))}
              </div>
            ) : null}
          </div>
          <div className="relative">
            <button className="flex items-center gap-2 rounded-md border border-line px-2 py-1.5 text-sm hover:bg-canvas" aria-label="Workspace menu" aria-expanded={profileOpen} onClick={() => { setProfileOpen((open) => !open); setNotesOpen(false); }} type="button">
              <span className="grid h-7 w-7 place-items-center rounded-full bg-navy text-[11px] font-semibold text-white">OM</span>
              <span className="hidden text-left leading-tight sm:block">
                <span className="block text-xs font-semibold">Operations Manager</span>
                <span className="block text-[11px] text-muted">Sample workspace</span>
              </span>
            </button>
            {profileOpen ? (
              <div className="absolute right-0 top-12 z-30 w-56 rounded-lg border border-line bg-white p-2 text-sm shadow-[0_16px_40px_rgba(18,26,43,0.12)]">
                <p className="px-2 py-1 text-xs text-muted">Signed in as the sample operations manager. There is no login on this assessment workspace.</p>
                <button className="mt-1 block w-full rounded px-2 py-1.5 text-left hover:bg-canvas" type="button" onClick={() => navigate("/settings")}>Workspace settings</button>
              </div>
            ) : null}
          </div>
        </header>
        <main className="min-w-0 flex-1 px-4 py-5 sm:px-6 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
