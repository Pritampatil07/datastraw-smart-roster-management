import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./components/Shell";
import { MonthProvider } from "./lib/month";
import { DashboardPage } from "./pages/Dashboard";
import { RosterPage } from "./pages/Roster";
import {
  AssignmentsPage,
  AvailabilityPage,
  BrandDetailPage,
  BrandsPage,
  ConflictsPage,
  EmployeeDetailPage,
  EmployeesPage,
  HolidaysPage,
  PodsPage,
  ProcessesPage,
  ReportsPage,
  SettingsPage,
} from "./pages/Records";

const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <MonthProvider>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<DashboardPage />} />
            <Route path="roster" element={<RosterPage />} />
            <Route path="employees" element={<EmployeesPage />} />
            <Route path="employees/:id" element={<EmployeeDetailPage />} />
            <Route path="brands" element={<BrandsPage />} />
            <Route path="brands/:id" element={<BrandDetailPage />} />
            <Route path="processes" element={<ProcessesPage />} />
            <Route path="pods" element={<PodsPage />} />
            <Route path="assignments" element={<AssignmentsPage />} />
            <Route path="availability" element={<AvailabilityPage />} />
            <Route path="holidays" element={<HolidaysPage />} />
            <Route path="conflicts" element={<ConflictsPage />} />
            <Route path="reports" element={<ReportsPage />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </MonthProvider>
    </QueryClientProvider>
  );
}
