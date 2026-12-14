"""Shared coverage rules.

Hard constraints (must hold for a roster entry to count as coverage):
1. The employee is active.
2. The employee is not on an approved leave that covers the date.
3. The employee is not on an approved comp-off or an explicit unavailable day.
4. The date is not one of the employee's effective weekly offs.
5. An active assignment covers that employee, brand, and process on that date.
6. The brand/process operating rule says the date is a working day.
7. The employee is not already covering more brands that day than the configured cap.
   Extra processes of a brand they already cover do not consume another slot.
8. A non-operating day does not create demand and must not be treated as a gap.

Soft preferences (the solver optimises these; they never block a feasible cover):
1. Prefer the primary assignee over a backup.
2. Balance process-slot workload.
3. Spread weekend work.
4. Avoid streaks longer than the configured consecutive-day policy.
5. Keep the previous assignee when regenerating.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    AppSetting,
    Assignment,
    Availability,
    Brand,
    Employee,
    EmployeeSkill,
    Holiday,
    HolidayTarget,
    LeaveRequest,
    OperatingRule,
    Process,
    WeeklyOff,
)

WEEKDAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def month_dates(year: int, month: int) -> list[date]:
    start = date(year, month, 1)
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    days: list[date] = []
    cursor = start
    while cursor < nxt:
        days.append(cursor)
        cursor += timedelta(days=1)
    return days


def default_settings() -> dict:
    return {
        "max_brands_per_day": 2,
        "max_consecutive_days": 6,
        "solver_time_limit_seconds": 8,
        "organization_name": "Northwind Commerce Ops",
        "solver_engine": "auto",
    }


def load_settings(db: Session) -> dict:
    values = default_settings()
    rows = db.scalars(select(AppSetting)).all()
    for row in rows:
        if isinstance(row.value, dict) and "value" in row.value:
            values[row.key] = row.value["value"]
        else:
            values[row.key] = row.value
    return values


@dataclass
class Requirement:
    work_date: date
    brand_id: int
    process_id: int
    min_staff: int
    rule_id: int

    @property
    def key(self) -> tuple:
        return (self.work_date, self.brand_id, self.process_id)


@dataclass
class Candidate:
    employee_id: int
    is_primary: bool


@dataclass
class ScheduleContext:
    dates: list[date]
    employees: dict[int, Employee]
    brands: dict[int, Brand]
    processes: dict[int, Process]
    rules: list[OperatingRule]
    assignments: list[Assignment]
    weekly_off: dict[int, set[int]] = field(default_factory=dict)
    weekly_off_bounds: dict[tuple[int, int], tuple[date, date | None]] = field(default_factory=dict)
    leaves: dict[int, list[LeaveRequest]] = field(default_factory=dict)
    availability: dict[tuple[int, date], Availability] = field(default_factory=dict)
    skills: set[tuple[int, int]] = field(default_factory=set)
    global_holidays: dict[date, str] = field(default_factory=dict)
    brand_holidays: dict[tuple[int, date], str] = field(default_factory=dict)
    process_holidays: dict[tuple[int, date], str] = field(default_factory=dict)
    settings: dict = field(default_factory=dict)

    def employee_name(self, employee_id: int | None) -> str:
        if employee_id is None or employee_id not in self.employees:
            return "Unassigned"
        return self.employees[employee_id].full_name

    def brand_name(self, brand_id: int | None) -> str:
        if brand_id is None or brand_id not in self.brands:
            return "Unknown brand"
        brand = self.brands[brand_id]
        return f"{brand.name} ({brand.code})"

    def process_name(self, process_id: int | None) -> str:
        if process_id is None or process_id not in self.processes:
            return "Unknown process"
        process = self.processes[process_id]
        return f"{process.name} ({process.code})"


def build_context(db: Session, year: int, month: int) -> ScheduleContext:
    dates = month_dates(year, month)
    employees = {row.id: row for row in db.scalars(select(Employee)).all()}
    brands = {row.id: row for row in db.scalars(select(Brand)).all()}
    processes = {row.id: row for row in db.scalars(select(Process)).all()}
    rules = list(db.scalars(select(OperatingRule)).all())
    assignments = list(db.scalars(select(Assignment)).all())
    ctx = ScheduleContext(
        dates=dates,
        employees=employees,
        brands=brands,
        processes=processes,
        rules=rules,
        assignments=assignments,
        settings=load_settings(db),
    )
    for off in db.scalars(select(WeeklyOff)).all():
        ctx.weekly_off.setdefault(off.employee_id, set()).add(off.weekday)
        ctx.weekly_off_bounds[(off.employee_id, off.weekday)] = (off.effective_from, off.effective_to)
    start, end = dates[0], dates[-1]
    leave_rows = db.scalars(
        select(LeaveRequest).where(LeaveRequest.start_date <= end, LeaveRequest.end_date >= start)
    ).all()
    for leave in leave_rows:
        ctx.leaves.setdefault(leave.employee_id, []).append(leave)
    for row in db.scalars(
        select(Availability).where(Availability.availability_date >= start, Availability.availability_date <= end)
    ).all():
        ctx.availability[(row.employee_id, row.availability_date)] = row
    for skill in db.scalars(select(EmployeeSkill)).all():
        ctx.skills.add((skill.employee_id, skill.process_id))
    holidays = db.scalars(select(Holiday)).all()
    targets = db.scalars(select(HolidayTarget)).all()
    targets_by_holiday: dict[int, list[HolidayTarget]] = defaultdict(list)
    for target in targets:
        targets_by_holiday[target.holiday_id].append(target)
    for holiday in holidays:
        if holiday.scope == "GLOBAL" or not targets_by_holiday.get(holiday.id):
            ctx.global_holidays.setdefault(holiday.holiday_date, holiday.name)
            continue
        for target in targets_by_holiday.get(holiday.id, []):
            if holiday.scope == "BRAND" and target.brand_id:
                ctx.brand_holidays[(target.brand_id, holiday.holiday_date)] = holiday.name
            elif holiday.scope == "PROCESS" and target.process_id:
                ctx.process_holidays[(target.process_id, holiday.holiday_date)] = holiday.name
            elif target.brand_id:
                ctx.brand_holidays[(target.brand_id, holiday.holiday_date)] = holiday.name
    return ctx


def _covers(start: date, end: date | None, day: date) -> bool:
    return start <= day and (end is None or day <= end)


def holiday_name(ctx: ScheduleContext, day: date, brand_id: int, process_id: int) -> str | None:
    if day in ctx.global_holidays:
        return ctx.global_holidays[day]
    if (brand_id, day) in ctx.brand_holidays:
        return ctx.brand_holidays[(brand_id, day)]
    if (process_id, day) in ctx.process_holidays:
        return ctx.process_holidays[(process_id, day)]
    return None


def rule_for(ctx: ScheduleContext, brand_id: int, process_id: int, day: date) -> OperatingRule | None:
    matches = [
        rule
        for rule in ctx.rules
        if rule.brand_id == brand_id
        and rule.process_id == process_id
        and _covers(rule.effective_from, rule.effective_to, day)
        and ctx.brands[brand_id].status == "ACTIVE"
        and ctx.processes[process_id].status == "ACTIVE"
    ]
    if not matches:
        return None
    matches.sort(key=lambda rule: rule.effective_from, reverse=True)
    return matches[0]


def operates(rule: OperatingRule, day: date, holiday: str | None) -> bool:
    """Whether a brand/process creates coverage demand on this date."""
    if rule.operating_mode == "EVERY_DAY":
        return True
    if rule.operating_mode == "EXCLUDE_PUBLIC_HOLIDAYS":
        return holiday is None
    if rule.operating_mode == "WEEKDAYS_ONLY":
        return day.weekday() < 5 and holiday is None
    days = {int(value) for value in (rule.working_days or [])}
    if day.weekday() not in days:
        return False
    if rule.exclude_holidays and holiday is not None:
        return False
    return True


def required_staff(rule: OperatingRule, day: date) -> int:
    overrides = rule.weekday_min_staff or {}
    key = str(day.weekday())
    if key in overrides:
        return int(overrides[key])
    return int(rule.min_staff)


def assignment_for(
    ctx: ScheduleContext, employee_id: int, brand_id: int, process_id: int, day: date
) -> Assignment | None:
    matches = [
        row
        for row in ctx.assignments
        if row.employee_id == employee_id
        and row.brand_id == brand_id
        and row.process_id == process_id
        and row.assignment_status == "ACTIVE"
        and _covers(row.effective_from, row.effective_to, day)
    ]
    if not matches:
        return None
    matches.sort(key=lambda row: (row.is_primary, row.effective_from), reverse=True)
    return matches[0]


def block_reason(ctx: ScheduleContext, employee_id: int, day: date) -> tuple[str, str] | None:
    """Why an employee cannot take any work on this date. None means they can work.

    The code is a stable hard-constraint identifier. The message is for people.
    """
    employee = ctx.employees.get(employee_id)
    if employee is None:
        return ("MISSING", "Employee record does not exist.")
    if employee.employment_status != "ACTIVE":
        return (
            "INACTIVE",
            f"{employee.full_name} is {employee.employment_status.lower().replace('_', ' ')}.",
        )
    availability = ctx.availability.get((employee_id, day))
    if availability and availability.availability_status == "UNAVAILABLE":
        detail = availability.reason or "marked unavailable"
        return ("UNAVAILABLE", f"{employee.full_name} is unavailable ({detail}).")
    if availability and availability.availability_status == "COMP_OFF":
        detail = availability.reason or "approved comp-off"
        return ("COMP_OFF", f"{employee.full_name} has a comp-off ({detail}).")
    for leave in ctx.leaves.get(employee_id, []):
        if leave.approval_status == "APPROVED" and leave.start_date <= day <= leave.end_date:
            return (
                "LEAVE",
                (
                    f"{employee.full_name} has approved {leave.leave_type.lower().replace('_', ' ')} leave"
                    f" from {leave.start_date.isoformat()} to {leave.end_date.isoformat()}."
                ),
            )
    if day.weekday() in ctx.weekly_off.get(employee_id, set()):
        bounds = ctx.weekly_off_bounds.get((employee_id, day.weekday()))
        if bounds is None or _covers(bounds[0], bounds[1], day):
            return ("WEEKLY_OFF", f"{employee.full_name} has a weekly off on {WEEKDAY_NAMES[day.weekday()]}.")
    return None


def pending_leave(ctx: ScheduleContext, employee_id: int, day: date) -> LeaveRequest | None:
    for leave in ctx.leaves.get(employee_id, []):
        if leave.approval_status == "PENDING" and leave.start_date <= day <= leave.end_date:
            return leave
    return None


def build_requirements(ctx: ScheduleContext) -> list[Requirement]:
    requirements: list[Requirement] = []
    seen: set[tuple[int, int]] = set()
    pairs = [(rule.brand_id, rule.process_id) for rule in ctx.rules]
    for brand_id, process_id in pairs:
        if (brand_id, process_id) in seen:
            continue
        seen.add((brand_id, process_id))
        for day in ctx.dates:
            rule = rule_for(ctx, brand_id, process_id, day)
            if rule is None:
                continue
            holiday = holiday_name(ctx, day, brand_id, process_id)
            if not operates(rule, day, holiday):
                continue
            requirements.append(
                Requirement(
                    work_date=day,
                    brand_id=brand_id,
                    process_id=process_id,
                    min_staff=required_staff(rule, day),
                    rule_id=rule.id,
                )
            )
    return requirements


def candidates_for(ctx: ScheduleContext, requirement: Requirement) -> list[Candidate]:
    found: list[Candidate] = []
    for assignment in ctx.assignments:
        if assignment.brand_id != requirement.brand_id or assignment.process_id != requirement.process_id:
            continue
        if assignment.assignment_status != "ACTIVE":
            continue
        if not _covers(assignment.effective_from, assignment.effective_to, requirement.work_date):
            continue
        if block_reason(ctx, assignment.employee_id, requirement.work_date):
            continue
        found.append(Candidate(employee_id=assignment.employee_id, is_primary=assignment.is_primary))
    found.sort(key=lambda item: (not item.is_primary, item.employee_id))
    return found


def suggest_replacements(
    ctx: ScheduleContext,
    *,
    brand_id: int,
    process_id: int,
    day: date,
    brands_that_day: dict[int, set[int]],
    exclude: set[int],
    limit: int = 4,
) -> list[dict]:
    """Eligible backups: assigned and available, or skilled and permitted to be assigned."""
    max_brands = int(ctx.settings.get("max_brands_per_day", 2))
    suggestions: list[dict] = []
    assigned_ids = set()
    for assignment in ctx.assignments:
        if (
            assignment.brand_id == brand_id
            and assignment.process_id == process_id
            and assignment.assignment_status == "ACTIVE"
            and _covers(assignment.effective_from, assignment.effective_to, day)
        ):
            assigned_ids.add(assignment.employee_id)
            if assignment.employee_id in exclude:
                continue
            if block_reason(ctx, assignment.employee_id, day):
                continue
            have = brands_that_day.get(assignment.employee_id, set())
            if brand_id not in have and len(have) >= max_brands:
                continue
            employee = ctx.employees[assignment.employee_id]
            suggestions.append(
                {
                    "employee_id": employee.id,
                    "full_name": employee.full_name,
                    "employee_code": employee.employee_code,
                    "already_assigned": True,
                    "is_primary": assignment.is_primary,
                    "brands_that_day": len(have),
                    "reason": "Already assigned to this brand and process, and available that day.",
                }
            )
    for employee in ctx.employees.values():
        if employee.id in exclude or employee.id in assigned_ids:
            continue
        if employee.employment_status != "ACTIVE":
            continue
        if (employee.id, process_id) not in ctx.skills:
            continue
        if block_reason(ctx, employee.id, day):
            continue
        have = brands_that_day.get(employee.id, set())
        if brand_id not in have and len(have) >= max_brands:
            continue
        suggestions.append(
            {
                "employee_id": employee.id,
                "full_name": employee.full_name,
                "employee_code": employee.employee_code,
                "already_assigned": False,
                "is_primary": False,
                "brands_that_day": len(have),
                "reason": "Has this process skill and spare brand capacity, so they can be assigned and scheduled.",
            }
        )
    suggestions.sort(key=lambda item: (not item["already_assigned"], not item["is_primary"], item["brands_that_day"], item["full_name"]))
    return suggestions[:limit]
