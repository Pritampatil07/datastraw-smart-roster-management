export type Employee = {
  id: number;
  employee_code: string;
  full_name: string;
  email: string;
  phone: string | null;
  designation: string;
  pod_id: number | null;
  pod_name: string | null;
  employment_status: string;
  joining_date: string;
  skills: string[];
};

export type Brand = { id: number; name: string; code: string; description: string; status: string };
export type Process = { id: number; name: string; code: string; description: string; status: string; assigned_employees?: number; brands?: number };
export type Pod = { id: number; name: string; description: string; pod_lead_id: number | null; pod_lead_name: string | null; active_employees: number };

export type Assignment = {
  id: number;
  employee_id: number;
  employee_name: string | null;
  brand_id: number;
  brand_name: string | null;
  brand_code: string | null;
  process_id: number;
  process_name: string | null;
  process_code: string | null;
  effective_from: string;
  effective_to: string | null;
  is_primary: boolean;
  assignment_status: string;
  notes: string;
  warnings?: string[];
};

export type RosterInfo = {
  id: number;
  month: number;
  year: number;
  status: string;
  version: number;
  solver_engine: string;
  solver_status: string;
  notes: string;
  generated_at: string | null;
  generated_by: string;
  stats: {
    required_slots?: number;
    filled_slots?: number;
    unfilled_slots?: number;
    coverage_percentage?: number;
    coverage_complete?: boolean;
    critical_conflicts?: number;
    info_conflicts?: number;
    solver_notes?: string;
  };
};

export type GridCell = {
  date: string;
  display_status: string;
  block_reason: string | null;
  entries: {
    id: number;
    brand_id: number;
    brand_name: string;
    brand_code: string;
    process_id: number;
    process_name: string;
    process_code: string;
    source: string;
    locked: boolean;
    notes: string;
    violation: string | null;
  }[];
  conflicts: { id: number; conflict_type: string; severity: string; description: string }[];
};

export type GridRow = {
  employee_id: number;
  full_name: string;
  employee_code: string;
  designation: string;
  pod_id: number | null;
  cells: GridCell[];
};

export type Conflict = {
  id: number;
  employee_id: number | null;
  employee_name: string | null;
  brand_id: number | null;
  brand_name: string | null;
  brand_code: string | null;
  process_id: number | null;
  process_name: string | null;
  process_code: string | null;
  date: string | null;
  conflict_type: string;
  severity: string;
  description: string;
  suggestion: string;
  suggestions: { employee_id: number; full_name: string; already_assigned: boolean; reason: string }[];
  resolution_status: string;
};

export type Leave = {
  id: number;
  employee_id: number;
  employee_name: string | null;
  employee_code?: string | null;
  start_date: string;
  end_date: string;
  leave_type: string;
  approval_status: string;
  reason: string;
};

export const STATUS_LABEL: Record<string, string> = {
  WORKING: "Working",
  WEEKLY_OFF: "Weekly off",
  PUBLIC_HOLIDAY: "Public holiday",
  CLOSED: "Closed",
  LEAVE: "Leave",
  COMP_OFF: "Comp-off",
  UNAVAILABLE: "Unavailable",
  UNASSIGNED: "Unassigned",
  CONFLICT: "Conflict",
};
