"""Roster generation, validation, manual edits, and the calendar payload."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import audit
from app.models import Employee, Roster, RosterEntry, ScheduleConflict
from app.services.coverage import (
    ScheduleContext,
    assignment_for,
    block_reason,
    build_context,
    build_requirements,
    holiday_name,
    operates,
    pending_leave,
    rule_for,
    suggest_replacements,
)
from app.services.solver import solve

BLOCK_CONFLICT = {
    "LEAVE": "LEAVE_VIOLATION",
    "WEEKLY_OFF": "WEEKLY_OFF_VIOLATION",
    "COMP_OFF": "COMP_OFF_VIOLATION",
    "UNAVAILABLE": "UNAVAILABLE_VIOLATION",
    "INACTIVE": "UNAVAILABLE_VIOLATION",
    "MISSING": "UNQUALIFIED_ASSIGNMENT",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def get_or_create_roster(db: Session, year: int, month: int) -> Roster:
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    if roster:
        return roster
    roster = Roster(year=year, month=month, status="DRAFT", stats={})
    db.add(roster)
    db.flush()
    return roster


def generate_roster(
    db: Session,
    *,
    year: int,
    month: int,
    generated_by: str = "Operations Manager",
    engine: str = "auto",
) -> Roster:
    roster = get_or_create_roster(db, year, month)
    previous_rows = db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id)).all()
    previous = {
        (row.employee_id, row.work_date, row.brand_id, row.process_id)
        for row in previous_rows
        if not row.locked
    }
    locks = [
        (row.employee_id, row.work_date, row.brand_id, row.process_id)
        for row in previous_rows
        if row.locked
    ]
    db.execute(delete(RosterEntry).where(RosterEntry.roster_id == roster.id, RosterEntry.locked.is_(False)))
    db.flush()

    ctx = build_context(db, year, month)
    requirements = build_requirements(ctx)
    result = solve(ctx, requirements, locks, previous, engine=engine)
    locked_keys = {(employee_id, work_date, brand_id, process_id) for employee_id, work_date, brand_id, process_id in locks}
    seen = set(locked_keys)
    for employee_id, position in result.assignments:
        requirement = requirements[position]
        key = (employee_id, requirement.work_date, requirement.brand_id, requirement.process_id)
        if key in seen:
            continue
        seen.add(key)
        db.add(
            RosterEntry(
                roster_id=roster.id,
                employee_id=employee_id,
                work_date=requirement.work_date,
                brand_id=requirement.brand_id,
                process_id=requirement.process_id,
                status="WORKING",
                assignment_source="GENERATED",
                locked=False,
            )
        )
    roster.version += 1
    roster.status = "DRAFT"
    roster.generated_at = _now()
    roster.generated_by = generated_by
    roster.solver_engine = result.engine
    roster.solver_status = result.status
    roster.notes = result.notes
    db.flush()
    stats = validate_roster(db, roster, actor=generated_by, write_audit=False)
    stats.update(
        {
            "solver_penalty": result.penalty,
            "solver_notes": result.notes,
            "engine_filled_estimate": result.filled,
            "engine_shortfall_estimate": result.shortfall,
        }
    )
    roster.stats = stats
    audit(
        db,
        entity="roster",
        entity_id=roster.id,
        action="generated",
        new_values={
            "month": month,
            "year": year,
            "version": roster.version,
            "engine": result.engine,
            "solver_status": result.status,
            "coverage_percentage": stats.get("coverage_percentage"),
            "unfilled_slots": stats.get("unfilled_slots"),
        },
        changed_by=generated_by,
    )
    db.commit()
    db.refresh(roster)
    return roster


def _entry_problem(ctx: ScheduleContext, entry: RosterEntry) -> tuple[str, str, str] | None:
    assignment = assignment_for(ctx, entry.employee_id, entry.brand_id, entry.process_id, entry.work_date)
    if assignment is None:
        return (
            "EXPIRED_OR_MISSING_ASSIGNMENT",
            "CRITICAL",
            f"{ctx.employee_name(entry.employee_id)} is scheduled on {ctx.brand_name(entry.brand_id)} / "
            f"{ctx.process_name(entry.process_id)} on {entry.work_date.isoformat()} without an active assignment.",
        )
    blocked = block_reason(ctx, entry.employee_id, entry.work_date)
    if blocked:
        code, message = blocked
        return (
            BLOCK_CONFLICT.get(code, "UNAVAILABLE_VIOLATION"),
            "CRITICAL",
            f"{message} They are still scheduled on {ctx.brand_name(entry.brand_id)} / "
            f"{ctx.process_name(entry.process_id)}.",
        )
    rule = rule_for(ctx, entry.brand_id, entry.process_id, entry.work_date)
    holiday = holiday_name(ctx, entry.work_date, entry.brand_id, entry.process_id)
    if rule is None or not operates(rule, entry.work_date, holiday):
        return (
            "NON_OPERATING_ASSIGNMENT",
            "WARNING",
            f"{ctx.brand_name(entry.brand_id)} / {ctx.process_name(entry.process_id)} does not operate on "
            f"{entry.work_date.isoformat()}, but {ctx.employee_name(entry.employee_id)} is scheduled.",
        )
    return None


def validate_roster(db: Session, roster: Roster, *, actor: str, write_audit: bool = True) -> dict:
    ctx = build_context(db, roster.year, roster.month)
    requirements = build_requirements(ctx)
    entries = db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id)).all()
    problems: dict[int, tuple[str, str, str]] = {}
    for entry in entries:
        problem = _entry_problem(ctx, entry)
        if problem:
            problems[entry.id] = problem

    valid_entries = [entry for entry in entries if entry.id not in problems or problems[entry.id][1] != "CRITICAL"]
    # Non-operating warnings still should not count as useful coverage.
    countable = []
    for entry in entries:
        problem = problems.get(entry.id)
        if problem is None:
            countable.append(entry)
    by_slot: dict[tuple, list[RosterEntry]] = defaultdict(list)
    for entry in countable:
        by_slot[(entry.work_date, entry.brand_id, entry.process_id)].append(entry)

    brands_that_day: dict[int, dict] = defaultdict(lambda: defaultdict(set))
    for entry in countable:
        brands_that_day[entry.work_date][entry.employee_id].add(entry.brand_id)

    drafted: list[dict] = []
    max_brands = int(ctx.settings.get("max_brands_per_day", 2))
    seen_cap: set[tuple[int, date]] = set()
    for entry in entries:
        have = brands_that_day.get(entry.work_date, {}).get(entry.employee_id, set())
        # Count every scheduled brand, including invalid rows, so a manual overload is visible.
        scheduled = {row.brand_id for row in entries if row.employee_id == entry.employee_id and row.work_date == entry.work_date}
        if len(scheduled) > max_brands and (entry.employee_id, entry.work_date) not in seen_cap:
            seen_cap.add((entry.employee_id, entry.work_date))
            drafted.append(
                {
                    "employee_id": entry.employee_id,
                    "brand_id": None,
                    "process_id": None,
                    "work_date": entry.work_date,
                    "conflict_type": "BRAND_CAP_EXCEEDED",
                    "severity": "CRITICAL",
                    "description": (
                        f"{ctx.employee_name(entry.employee_id)} is scheduled on {len(scheduled)} brands on "
                        f"{entry.work_date.isoformat()}. The cap is {max_brands} brands per day."
                    ),
                    "suggestion": "Remove a brand or move one process to another available employee.",
                    "suggestions": [],
                    "fingerprint": f"BRAND_CAP_EXCEEDED:0:0:{entry.work_date.isoformat()}:{entry.employee_id}",
                }
            )
        problem = problems.get(entry.id)
        if problem:
            ctype, severity, description = problem
            drafted.append(
                {
                    "employee_id": entry.employee_id,
                    "brand_id": entry.brand_id,
                    "process_id": entry.process_id,
                    "work_date": entry.work_date,
                    "conflict_type": ctype,
                    "severity": severity,
                    "description": description,
                    "suggestion": "Remove this entry or replace the employee with someone who is eligible that day.",
                    "suggestions": suggest_replacements(
                        ctx,
                        brand_id=entry.brand_id,
                        process_id=entry.process_id,
                        day=entry.work_date,
                        brands_that_day={emp: brands for emp, brands in brands_that_day.get(entry.work_date, {}).items()},
                        exclude={entry.employee_id},
                    ),
                    "fingerprint": (
                        f"{ctype}:{entry.brand_id}:{entry.process_id}:{entry.work_date.isoformat()}:{entry.employee_id}"
                    ),
                }
            )
        pending = pending_leave(ctx, entry.employee_id, entry.work_date)
        if pending and problem is None:
            drafted.append(
                {
                    "employee_id": entry.employee_id,
                    "brand_id": entry.brand_id,
                    "process_id": entry.process_id,
                    "work_date": entry.work_date,
                    "conflict_type": "PENDING_LEAVE_OVERLAP",
                    "severity": "INFO",
                    "description": (
                        f"{ctx.employee_name(entry.employee_id)} is scheduled on {entry.work_date.isoformat()} "
                        f"while a {pending.leave_type.lower()} leave request is still pending."
                    ),
                    "suggestion": "Approve or reject the leave. Pending leave does not block scheduling.",
                    "suggestions": [],
                    "fingerprint": (
                        f"PENDING_LEAVE_OVERLAP:{entry.brand_id}:{entry.process_id}:{entry.work_date.isoformat()}:{entry.employee_id}"
                    ),
                }
            )

    filled_slots = 0
    required_slots = 0
    unfilled = []
    for requirement in requirements:
        required_slots += requirement.min_staff
        filled = len(by_slot.get(requirement.key, []))
        filled_slots += min(filled, requirement.min_staff)
        if filled >= requirement.min_staff:
            continue
        gap = requirement.min_staff - filled
        eligible_assigned = [
            row
            for row in ctx.assignments
            if row.brand_id == requirement.brand_id
            and row.process_id == requirement.process_id
            and row.assignment_status == "ACTIVE"
            and row.effective_from <= requirement.work_date
            and (row.effective_to is None or row.effective_to >= requirement.work_date)
            and block_reason(ctx, row.employee_id, requirement.work_date) is None
        ]
        suggestions = suggest_replacements(
            ctx,
            brand_id=requirement.brand_id,
            process_id=requirement.process_id,
            day=requirement.work_date,
            brands_that_day={emp: brands for emp, brands in brands_that_day.get(requirement.work_date, {}).items()},
            exclude=set(),
        )
        if not eligible_assigned and not suggestions:
            ctype = "NO_ELIGIBLE_STAFF"
            description = (
                f"{ctx.brand_name(requirement.brand_id)} / {ctx.process_name(requirement.process_id)} operates on "
                f"{requirement.work_date.isoformat()} and needs {requirement.min_staff}, but nobody assigned to it "
                "is available."
            )
            suggestion = "Assign a skilled employee who is not on leave, comp-off, or a weekly off, then regenerate or place them manually."
        else:
            ctype = "COVERAGE_GAP"
            names = ", ".join(item["full_name"] for item in suggestions) or "none currently"
            description = (
                f"{ctx.brand_name(requirement.brand_id)} / {ctx.process_name(requirement.process_id)} on "
                f"{requirement.work_date.isoformat()} needs {requirement.min_staff} and has {filled} valid "
                f"employee{'s' if filled != 1 else ''}. Short by {gap}."
            )
            suggestion = f"Eligible replacement options: {names}."
        drafted.append(
            {
                "employee_id": None,
                "brand_id": requirement.brand_id,
                "process_id": requirement.process_id,
                "work_date": requirement.work_date,
                "conflict_type": ctype,
                "severity": "CRITICAL",
                "description": description,
                "suggestion": suggestion,
                "suggestions": suggestions,
                "fingerprint": f"{ctype}:{requirement.brand_id}:{requirement.process_id}:{requirement.work_date.isoformat()}:0",
            }
        )
        unfilled.append(
            {
                "date": requirement.work_date.isoformat(),
                "brand_id": requirement.brand_id,
                "process_id": requirement.process_id,
                "required": requirement.min_staff,
                "filled": filled,
                "gap": gap,
            }
        )

    _sync_conflicts(db, roster, drafted, actor)
    workload: dict[int, int] = defaultdict(int)
    for entry in countable:
        workload[entry.employee_id] += 1
    distribution = [
        {
            "employee_id": employee_id,
            "full_name": ctx.employee_name(employee_id),
            "process_slots": slots,
        }
        for employee_id, slots in sorted(workload.items(), key=lambda item: (-item[1], item[0]))
    ]
    critical = sum(1 for item in drafted if item["severity"] == "CRITICAL")
    warning = sum(1 for item in drafted if item["severity"] == "WARNING")
    info = sum(1 for item in drafted if item["severity"] == "INFO")
    coverage_percentage = round((filled_slots / required_slots) * 100, 1) if required_slots else 100.0
    stats = {
        "required_slots": required_slots,
        "filled_slots": filled_slots,
        "unfilled_slots": required_slots - filled_slots,
        "coverage_percentage": coverage_percentage,
        "coverage_complete": required_slots == filled_slots and critical == 0,
        "critical_conflicts": critical,
        "warning_conflicts": warning,
        "info_conflicts": info,
        "employee_workload": distribution,
        "unfilled": unfilled[:50],
        "solver_engine": roster.solver_engine,
        "solver_status": roster.solver_status,
    }
    roster.stats = stats
    roster.validated_at = _now()
    if write_audit:
        audit(
            db,
            entity="roster",
            entity_id=roster.id,
            action="revalidated",
            new_values={
                "coverage_percentage": coverage_percentage,
                "critical_conflicts": critical,
                "unfilled_slots": stats["unfilled_slots"],
            },
            changed_by=actor,
        )
        db.commit()
        db.refresh(roster)
    return stats


def _sync_conflicts(db: Session, roster: Roster, drafted: list[dict], actor: str) -> None:
    existing = db.scalars(select(ScheduleConflict).where(ScheduleConflict.roster_id == roster.id)).all()
    open_rows = {row.fingerprint: row for row in existing if row.resolution_status == "OPEN"}
    incoming = {item["fingerprint"]: item for item in drafted}
    for fingerprint, row in open_rows.items():
        if fingerprint in incoming:
            item = incoming[fingerprint]
            row.description = item["description"]
            row.suggestion = item["suggestion"]
            row.suggestions = item["suggestions"]
            row.severity = item["severity"]
            row.conflict_type = item["conflict_type"]
        else:
            row.resolution_status = "RESOLVED"
            row.resolved_at = _now()
            row.resolved_by = actor
    for fingerprint, item in incoming.items():
        if fingerprint in open_rows:
            continue
        db.add(ScheduleConflict(roster_id=roster.id, resolution_status="OPEN", **item))
    db.flush()


def resolve_conflict(db: Session, conflict_id: int, actor: str) -> ScheduleConflict:
    conflict = db.get(ScheduleConflict, conflict_id)
    if conflict is None:
        raise LookupError("Conflict not found.")
    roster = db.get(Roster, conflict.roster_id)
    if roster is None:
        raise LookupError("Roster not found.")
    fingerprint = conflict.fingerprint
    validate_roster(db, roster, actor=actor, write_audit=True)
    db.expire_all()
    conflict = db.get(ScheduleConflict, conflict_id)
    if conflict is None:
        raise LookupError("Conflict not found after revalidation.")
    if conflict.resolution_status == "RESOLVED":
        audit(
            db,
            entity="schedule_conflict",
            entity_id=conflict.id,
            action="resolved",
            new_values={"fingerprint": fingerprint, "type": conflict.conflict_type},
            changed_by=actor,
        )
        db.commit()
        return conflict
    still = db.scalar(
        select(ScheduleConflict).where(
            ScheduleConflict.roster_id == roster.id,
            ScheduleConflict.fingerprint == fingerprint,
            ScheduleConflict.resolution_status == "OPEN",
        )
    )
    if still:
        raise ValueError("The conflict is still present after revalidation. Change the roster before resolving it.")
    conflict.resolution_status = "RESOLVED"
    conflict.resolved_at = _now()
    conflict.resolved_by = actor
    audit(
        db,
        entity="schedule_conflict",
        entity_id=conflict.id,
        action="resolved",
        new_values={"fingerprint": fingerprint},
        changed_by=actor,
    )
    db.commit()
    db.refresh(conflict)
    return conflict


def place_coverage(
    db: Session,
    roster: Roster,
    *,
    employee_id: int,
    brand_id: int,
    process_id: int,
    work_date: date,
    actor: str,
    locked: bool = True,
    replace_invalid: bool = True,
    notes: str = "",
) -> RosterEntry:
    ctx = build_context(db, roster.year, roster.month)
    if work_date < ctx.dates[0] or work_date > ctx.dates[-1]:
        raise ValueError("Date is outside the roster month.")
    assignment = assignment_for(ctx, employee_id, brand_id, process_id, work_date)
    if assignment is None:
        raise ValueError("That employee is not assigned to this brand and process on the selected date.")
    blocked = block_reason(ctx, employee_id, work_date)
    if blocked:
        raise ValueError(blocked[1])
    rule = rule_for(ctx, brand_id, process_id, work_date)
    holiday = holiday_name(ctx, work_date, brand_id, process_id)
    if rule is None or not operates(rule, work_date, holiday):
        raise ValueError("That brand and process does not operate on the selected date.")
    if replace_invalid:
        existing = db.scalars(
            select(RosterEntry).where(
                RosterEntry.roster_id == roster.id,
                RosterEntry.brand_id == brand_id,
                RosterEntry.process_id == process_id,
                RosterEntry.work_date == work_date,
            )
        ).all()
        fresh = build_context(db, roster.year, roster.month)
        for entry in existing:
            if entry.employee_id == employee_id:
                continue
            if _entry_problem(fresh, entry) and _entry_problem(fresh, entry)[1] == "CRITICAL":
                db.delete(entry)
        db.flush()
    entry = db.scalar(
        select(RosterEntry).where(
            RosterEntry.roster_id == roster.id,
            RosterEntry.employee_id == employee_id,
            RosterEntry.brand_id == brand_id,
            RosterEntry.process_id == process_id,
            RosterEntry.work_date == work_date,
        )
    )
    if entry is None:
        entry = RosterEntry(
            roster_id=roster.id,
            employee_id=employee_id,
            brand_id=brand_id,
            process_id=process_id,
            work_date=work_date,
            status="WORKING",
            assignment_source="MANUAL",
            locked=locked,
            notes=notes,
        )
        db.add(entry)
    else:
        entry.assignment_source = "MANUAL"
        entry.locked = locked
        entry.notes = notes
        entry.status = "WORKING"
    db.flush()
    audit(
        db,
        entity="roster_entry",
        entity_id=entry.id or "",
        action="manual_edit",
        new_values={
            "employee_id": employee_id,
            "brand_id": brand_id,
            "process_id": process_id,
            "date": work_date.isoformat(),
            "locked": locked,
        },
        changed_by=actor,
    )
    db.commit()
    db.refresh(entry)
    validate_roster(db, roster, actor=actor, write_audit=False)
    db.commit()
    return entry


def remove_entry(db: Session, entry_id: int, actor: str) -> None:
    entry = db.get(RosterEntry, entry_id)
    if entry is None:
        raise LookupError("Roster entry not found.")
    roster = db.get(Roster, entry.roster_id)
    audit(
        db,
        entity="roster_entry",
        entity_id=entry.id,
        action="manual_edit",
        old_values={
            "employee_id": entry.employee_id,
            "brand_id": entry.brand_id,
            "process_id": entry.process_id,
            "date": entry.work_date.isoformat(),
        },
        new_values={"removed": True},
        changed_by=actor,
    )
    db.delete(entry)
    db.commit()
    if roster:
        validate_roster(db, roster, actor=actor, write_audit=False)
        db.commit()


def publish_roster(db: Session, roster: Roster, actor: str) -> Roster:
    stats = validate_roster(db, roster, actor=actor, write_audit=False)
    if stats["critical_conflicts"] or stats["unfilled_slots"]:
        db.commit()
        raise ValueError(
            "This roster still has critical coverage gaps or conflicts. Resolve them before publishing."
        )
    roster.status = "PUBLISHED"
    audit(
        db,
        entity="roster",
        entity_id=roster.id,
        action="published",
        new_values={"version": roster.version, "coverage_percentage": stats["coverage_percentage"]},
        changed_by=actor,
    )
    db.commit()
    db.refresh(roster)
    return roster


def build_grid(
    db: Session,
    roster: Roster,
    *,
    pod_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    employee_id: int | None = None,
    status: str | None = None,
) -> dict:
    ctx = build_context(db, roster.year, roster.month)
    entries = db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id)).all()
    conflicts = db.scalars(
        select(ScheduleConflict).where(
            ScheduleConflict.roster_id == roster.id,
            ScheduleConflict.resolution_status == "OPEN",
        )
    ).all()
    entry_problems = {entry.id: _entry_problem(ctx, entry) for entry in entries}

    def relevant_employee_ids() -> set[int] | None:
        if employee_id:
            return {employee_id}
        ids = set(ctx.employees)
        if pod_id:
            ids = {item for item in ids if ctx.employees[item].pod_id == pod_id}
        if brand_id or process_id:
            assigned = set()
            for assignment in ctx.assignments:
                if assignment.assignment_status != "ACTIVE":
                    continue
                if brand_id and assignment.brand_id != brand_id:
                    continue
                if process_id and assignment.process_id != process_id:
                    continue
                assigned.add(assignment.employee_id)
            ids &= assigned
        return ids

    allowed = relevant_employee_ids()
    assert allowed is not None
    by_employee_date: dict[tuple[int, date], list[RosterEntry]] = defaultdict(list)
    for entry in entries:
        if entry.employee_id not in allowed:
            continue
        by_employee_date[(entry.employee_id, entry.work_date)].append(entry)

    conflicts_by_key: dict[tuple, list] = defaultdict(list)
    for conflict in conflicts:
        if conflict.employee_id and conflict.employee_id not in allowed:
            if brand_id and conflict.brand_id != brand_id:
                continue
        if brand_id and conflict.brand_id not in (None, brand_id):
            continue
        if process_id and conflict.process_id not in (None, process_id):
            continue
        if conflict.employee_id:
            conflicts_by_key[(conflict.employee_id, conflict.work_date)].append(conflict)

    def employee_processes(emp_id: int) -> set[int]:
        return {
            row.process_id
            for row in ctx.assignments
            if row.employee_id == emp_id and row.assignment_status == "ACTIVE" and (brand_id is None or row.brand_id == brand_id)
            and (process_id is None or row.process_id == process_id)
        }

    def day_is_closed_for_employee(emp_id: int, day: date) -> str | None:
        """PUBLIC_HOLIDAY or CLOSED when every relevant assigned process is non-operating."""
        pairs = [
            (row.brand_id, row.process_id)
            for row in ctx.assignments
            if row.employee_id == emp_id
            and row.assignment_status == "ACTIVE"
            and (brand_id is None or row.brand_id == brand_id)
            and (process_id is None or row.process_id == process_id)
            and row.effective_from <= day
            and (row.effective_to is None or row.effective_to >= day)
        ]
        if not pairs:
            return None
        states = []
        for pair_brand, pair_process in pairs:
            rule = rule_for(ctx, pair_brand, pair_process, day)
            holiday = holiday_name(ctx, day, pair_brand, pair_process)
            if rule and operates(rule, day, holiday):
                return None
            states.append(holiday)
        if any(states):
            return "PUBLIC_HOLIDAY"
        return "CLOSED"

    rows = []
    for emp_id in sorted(allowed, key=lambda item: ctx.employees[item].full_name):
        employee = ctx.employees[emp_id]
        cells = []
        for day in ctx.dates:
            day_entries = by_employee_date.get((emp_id, day), [])
            blocked = block_reason(ctx, emp_id, day)
            cell_conflicts = conflicts_by_key.get((emp_id, day), [])
            entry_payload = []
            has_hard = False
            for entry in day_entries:
                problem = entry_problems.get(entry.id)
                if problem and problem[1] == "CRITICAL":
                    has_hard = True
                entry_payload.append(
                    {
                        "id": entry.id,
                        "brand_id": entry.brand_id,
                        "brand_name": ctx.brands[entry.brand_id].name,
                        "brand_code": ctx.brands[entry.brand_id].code,
                        "process_id": entry.process_id,
                        "process_name": ctx.processes[entry.process_id].name,
                        "process_code": ctx.processes[entry.process_id].code,
                        "source": entry.assignment_source,
                        "locked": entry.locked,
                        "notes": entry.notes,
                        "violation": problem[0] if problem else None,
                    }
                )
            if has_hard or any(item.severity == "CRITICAL" and item.employee_id == emp_id for item in cell_conflicts):
                display = "CONFLICT"
            elif day_entries:
                display = "WORKING"
            elif blocked and blocked[0] == "LEAVE":
                display = "LEAVE"
            elif blocked and blocked[0] == "COMP_OFF":
                display = "COMP_OFF"
            elif blocked and blocked[0] == "WEEKLY_OFF":
                display = "WEEKLY_OFF"
            elif blocked and blocked[0] == "UNAVAILABLE":
                display = "UNAVAILABLE"
            else:
                closed = day_is_closed_for_employee(emp_id, day)
                display = closed or "UNASSIGNED"
            if status and display != status:
                continue
            cells.append(
                {
                    "date": day.isoformat(),
                    "display_status": display,
                    "block_reason": blocked[1] if blocked else None,
                    "entries": entry_payload,
                    "conflicts": [
                        {
                            "id": item.id,
                            "conflict_type": item.conflict_type,
                            "severity": item.severity,
                            "description": item.description,
                        }
                        for item in cell_conflicts
                    ],
                }
            )
        if status and not cells:
            continue
        rows.append(
            {
                "employee_id": employee.id,
                "full_name": employee.full_name,
                "employee_code": employee.employee_code,
                "designation": employee.designation,
                "pod_id": employee.pod_id,
                "cells": cells if not status else cells,
            }
        )
    # When a status filter is on, cells above were skipped, which shortens rows.
    # Rebuild is simpler if we filter rows that contain the status and keep all dates.
    if status:
        rows = _filter_rows_by_status(db, roster, ctx, entries, conflicts, allowed, brand_id, process_id, status)

    holiday_marks = []
    for day in ctx.dates:
        names = []
        if day in ctx.global_holidays:
            names.append(ctx.global_holidays[day])
        holiday_marks.append({"date": day.isoformat(), "names": names, "weekday": day.weekday()})

    coverage = []
    countable_slots: dict[tuple, int] = defaultdict(int)
    for entry in entries:
        if entry_problems.get(entry.id):
            continue
        if brand_id and entry.brand_id != brand_id:
            continue
        if process_id and entry.process_id != process_id:
            continue
        countable_slots[(entry.work_date, entry.brand_id, entry.process_id)] += 1
    for requirement in build_requirements(ctx):
        if brand_id and requirement.brand_id != brand_id:
            continue
        if process_id and requirement.process_id != process_id:
            continue
        filled = countable_slots.get(requirement.key, 0)
        coverage.append(
            {
                "date": requirement.work_date.isoformat(),
                "brand_id": requirement.brand_id,
                "brand_code": ctx.brands[requirement.brand_id].code,
                "process_id": requirement.process_id,
                "process_code": ctx.processes[requirement.process_id].code,
                "required": requirement.min_staff,
                "filled": filled,
                "gap": max(0, requirement.min_staff - filled),
            }
        )
    return {
        "roster": _roster_dict(roster),
        "dates": [day.isoformat() for day in ctx.dates],
        "holidays": holiday_marks,
        "rows": rows,
        "coverage": coverage,
    }


def _filter_rows_by_status(db, roster, ctx, entries, conflicts, allowed, brand_id, process_id, status):
    # Delegates to a second pass so filtered views still align every date column.
    full = build_grid(
        db,
        roster,
        brand_id=brand_id,
        process_id=process_id,
        status=None,
    )
    kept = []
    for row in full["rows"]:
        if row["employee_id"] not in allowed:
            continue
        if any(cell["display_status"] == status for cell in row["cells"]):
            kept.append(row)
    return kept


def _roster_dict(roster: Roster) -> dict:
    return {
        "id": roster.id,
        "month": roster.month,
        "year": roster.year,
        "status": roster.status,
        "generated_at": roster.generated_at.isoformat() if roster.generated_at else None,
        "generated_by": roster.generated_by,
        "version": roster.version,
        "solver_engine": roster.solver_engine,
        "solver_status": roster.solver_status,
        "validated_at": roster.validated_at.isoformat() if roster.validated_at else None,
        "notes": roster.notes,
        "stats": roster.stats or {},
    }


def employee_ids_for_brand(ctx: ScheduleContext, brand_id: int) -> list[int]:
    ids = {
        row.employee_id
        for row in ctx.assignments
        if row.brand_id == brand_id and row.assignment_status == "ACTIVE"
    }
    return sorted(ids)
