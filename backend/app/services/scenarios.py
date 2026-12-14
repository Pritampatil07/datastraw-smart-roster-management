"""Sample scenarios that mutate real roster data and revalidate it."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Assignment, Availability, Brand, Employee, Process, Roster, RosterEntry, ScheduleConflict
from app.services.coverage import block_reason, build_context, operates, rule_for, holiday_name
from app.services.roster import generate_roster, get_or_create_roster, validate_roster, _roster_dict

SAMPLE_REASON = "Sample scenario: unplanned absence"


def _month(year: int | None, month: int | None) -> tuple[int, int]:
    today = date.today()
    return year or today.year, month or today.month


def _ensure_roster(db: Session, year: int, month: int):
    roster = get_or_create_roster(db, year, month)
    if roster.version == 0:
        roster = generate_roster(db, year=year, month=month, generated_by="Operations Manager", engine="greedy")
    return roster


def _primary(db: Session, brand_id: int, process_id: int) -> Assignment | None:
    return db.scalar(
        select(Assignment)
        .where(
            Assignment.brand_id == brand_id,
            Assignment.process_id == process_id,
            Assignment.is_primary.is_(True),
            Assignment.assignment_status == "ACTIVE",
        )
        .order_by(Assignment.employee_id)
    )


def run_single_resource(db: Session, *, year: int | None, month: int | None, work_date: date | None) -> dict:
    year, month = _month(year, month)
    brand = db.scalar(select(Brand).where(Brand.code == "NLN"))
    process = db.scalar(select(Process).where(Process.code == "CS"))
    if brand is None or process is None:
        raise LookupError("Demo brand Northline Apparel is not loaded. Reset demo data first.")
    roster = _ensure_roster(db, year, month)
    before = dict(roster.stats or {})
    primary = _primary(db, brand.id, process.id)
    if primary is None:
        raise LookupError("Northline Apparel has no primary customer-support assignment.")
    ctx = build_context(db, year, month)
    target = work_date
    if target is None:
        for day in ctx.dates:
            if day.weekday() >= 5:
                continue
            if block_reason(ctx, primary.employee_id, day):
                continue
            rule = rule_for(ctx, brand.id, process.id, day)
            holiday = holiday_name(ctx, day, brand.id, process.id)
            if rule and operates(rule, day, holiday):
                scheduled = db.scalar(
                    select(RosterEntry).where(
                        RosterEntry.roster_id == roster.id,
                        RosterEntry.employee_id == primary.employee_id,
                        RosterEntry.brand_id == brand.id,
                        RosterEntry.process_id == process.id,
                        RosterEntry.work_date == day,
                    )
                )
                if scheduled:
                    target = day
                    break
    if target is None:
        raise ValueError("Could not find a scheduled working day for the Northline owner in this month.")
    existing = db.scalar(
        select(Availability).where(
            Availability.employee_id == primary.employee_id,
            Availability.availability_date == target,
        )
    )
    if existing is None:
        db.add(
            Availability(
                employee_id=primary.employee_id,
                availability_date=target,
                availability_status="UNAVAILABLE",
                reason=SAMPLE_REASON,
            )
        )
    else:
        existing.availability_status = "UNAVAILABLE"
        existing.reason = SAMPLE_REASON
    db.commit()
    stats = validate_roster(db, roster, actor="Operations Manager")
    conflicts = db.scalars(
        select(ScheduleConflict).where(
            ScheduleConflict.roster_id == roster.id,
            ScheduleConflict.resolution_status == "OPEN",
            ScheduleConflict.work_date == target,
            ScheduleConflict.brand_id == brand.id,
        )
    ).all()
    employee = db.get(Employee, primary.employee_id)
    return {
        "title": "Single-resource absence",
        "brand": {"id": brand.id, "name": brand.name, "code": brand.code},
        "process": {"id": process.id, "name": process.name, "code": process.code},
        "employee": {"id": employee.id, "full_name": employee.full_name, "employee_code": employee.employee_code},
        "date": target.isoformat(),
        "before": {
            "coverage_percentage": before.get("coverage_percentage"),
            "unfilled_slots": before.get("unfilled_slots"),
            "critical_conflicts": before.get("critical_conflicts"),
        },
        "after": stats,
        "conflicts": [_conflict_dict(row) for row in conflicts],
        "explanation": (
            f"{employee.full_name} is the primary owner of {brand.name}. "
            f"Marking them unavailable on {target.isoformat()} removes them from valid coverage. "
            "Customer support still operates that day, so the roster now has a coverage gap unless a backup is scheduled."
        ),
    }


def run_multi_resource(
    db: Session, *, year: int | None, month: int | None, brand_code: str | None, work_date: date | None
) -> dict:
    year, month = _month(year, month)
    code = brand_code or "ARC"
    brand = db.scalar(select(Brand).where(Brand.code == code))
    process = db.scalar(select(Process).where(Process.code == "CS"))
    if brand is None or process is None:
        raise LookupError("That multi-resource brand is not loaded.")
    roster = _ensure_roster(db, year, month)
    assignments = db.scalars(
        select(Assignment).where(
            Assignment.brand_id == brand.id,
            Assignment.process_id == process.id,
            Assignment.assignment_status == "ACTIVE",
        )
    ).all()
    if len(assignments) < 2:
        raise ValueError("This brand does not have two customer-support assignees.")
    ctx = build_context(db, year, month)
    target = None
    absent = None
    for day in ctx.dates:
        if work_date and day != work_date:
            continue
        available = []
        for assignment in assignments:
            if block_reason(ctx, assignment.employee_id, day):
                continue
            scheduled = db.scalar(
                select(RosterEntry).where(
                    RosterEntry.roster_id == roster.id,
                    RosterEntry.employee_id == assignment.employee_id,
                    RosterEntry.brand_id == brand.id,
                    RosterEntry.process_id == process.id,
                    RosterEntry.work_date == day,
                )
            )
            if scheduled:
                available.append(assignment)
        rule = rule_for(ctx, brand.id, process.id, day)
        holiday = holiday_name(ctx, day, brand.id, process.id)
        if not rule or not operates(rule, day, holiday):
            continue
        if len(available) >= 2:
            absent = available[0]
            target = day
            break
        if len(available) == 1 and work_date:
            absent = available[0]
            target = day
            break
    if target is None or absent is None:
        raise ValueError("Could not find a day where this shared desk is staffed.")
    rule = rule_for(ctx, brand.id, process.id, target)
    from app.services.coverage import required_staff

    needed = required_staff(rule, target) if rule else 1
    existing = db.scalar(
        select(Availability).where(
            Availability.employee_id == absent.employee_id,
            Availability.availability_date == target,
        )
    )
    if existing is None:
        db.add(
            Availability(
                employee_id=absent.employee_id,
                availability_date=target,
                availability_status="UNAVAILABLE",
                reason=SAMPLE_REASON,
            )
        )
    else:
        existing.availability_status = "UNAVAILABLE"
        existing.reason = SAMPLE_REASON
    db.commit()
    stats = validate_roster(db, roster, actor="Operations Manager")
    gap = db.scalar(
        select(ScheduleConflict).where(
            ScheduleConflict.roster_id == roster.id,
            ScheduleConflict.resolution_status == "OPEN",
            ScheduleConflict.brand_id == brand.id,
            ScheduleConflict.process_id == process.id,
            ScheduleConflict.work_date == target,
            ScheduleConflict.conflict_type.in_(["COVERAGE_GAP", "NO_ELIGIBLE_STAFF"]),
        )
    )
    employee = db.get(Employee, absent.employee_id)
    remaining = needed - 1
    if gap is None:
        explanation = (
            f"{brand.name} needs {needed} person on {process.name} for {target.isoformat()}. "
            f"{employee.full_name} is now unavailable, and the remaining assignee still covers the desk. "
            "There is no coverage gap. Their old roster entry is flagged because an unavailable employee cannot stay scheduled."
        )
    else:
        explanation = (
            f"{brand.name} needs {needed} people on {process.name} for {target.isoformat()}. "
            f"After {employee.full_name} became unavailable, valid coverage falls short. "
            "The conflict names the exact gap and lists people who can legally take it."
        )
    conflicts = db.scalars(
        select(ScheduleConflict).where(
            ScheduleConflict.roster_id == roster.id,
            ScheduleConflict.resolution_status == "OPEN",
            ScheduleConflict.work_date == target,
            ScheduleConflict.brand_id == brand.id,
        )
    ).all()
    return {
        "title": "Multi-resource absence",
        "brand": {"id": brand.id, "name": brand.name, "code": brand.code},
        "process": {"id": process.id, "name": process.name, "code": process.code},
        "employee": {"id": employee.id, "full_name": employee.full_name},
        "date": target.isoformat(),
        "minimum_staff": needed,
        "coverage_gap": gap is not None,
        "after": stats,
        "conflicts": [_conflict_dict(row) for row in conflicts],
        "explanation": explanation,
        "remaining_if_partner_stays": max(0, needed - 1) if False else remaining,
    }


def restore_scenarios(db: Session, *, year: int | None, month: int | None) -> dict:
    year, month = _month(year, month)
    rows = db.scalars(select(Availability).where(Availability.reason == SAMPLE_REASON)).all()
    removed = len(rows)
    for row in rows:
        db.delete(row)
    db.commit()
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    stats = None
    if roster and roster.version:
        stats = validate_roster(db, roster, actor="Operations Manager")
    return {"removed_availability_rows": removed, "stats": stats, "roster": _roster_dict(roster) if roster else None}


def _conflict_dict(row: ScheduleConflict) -> dict:
    return {
        "id": row.id,
        "conflict_type": row.conflict_type,
        "severity": row.severity,
        "description": row.description,
        "suggestion": row.suggestion,
        "suggestions": row.suggestions or [],
        "employee_id": row.employee_id,
        "brand_id": row.brand_id,
        "process_id": row.process_id,
        "date": row.work_date.isoformat() if row.work_date else None,
        "resolution_status": row.resolution_status,
    }
