"""HTTP API for Smart Roster."""

from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, Query, Response
from openpyxl import Workbook
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit import audit
from app.config import settings as app_settings
from app.database import get_db
from app.models import (
    AppSetting,
    Assignment,
    AuditLog,
    Availability,
    Brand,
    Employee,
    EmployeeSkill,
    Holiday,
    HolidayTarget,
    LeaveRequest,
    OperatingRule,
    Pod,
    Process,
    Roster,
    RosterEntry,
    ScheduleConflict,
    WeeklyOff,
)
from app.schemas import (
    AssignmentIn,
    AssignmentUpdate,
    AvailabilityIn,
    BrandIn,
    ConfirmIn,
    EmployeeIn,
    EmployeeUpdate,
    GenerateIn,
    HolidayIn,
    LeaveDecision,
    LeaveIn,
    OperatingRuleIn,
    PlaceIn,
    PodIn,
    ProcessIn,
    ScenarioIn,
    SettingIn,
    WeeklyOffIn,
)
from app.services.coverage import WEEKDAY_NAMES, default_settings, load_settings
from app.services.roster import (
    build_grid,
    generate_roster,
    get_or_create_roster,
    place_coverage,
    publish_roster,
    remove_entry,
    resolve_conflict,
    validate_roster,
    _roster_dict,
)
from app.services.scenarios import run_multi_resource, run_single_resource, restore_scenarios
from app.services.seed import reset_demo_data

router = APIRouter(prefix="/api/v1")

STATUSES = {"ACTIVE", "INACTIVE", "ON_LEAVE"}
MODES = {"EVERY_DAY", "EXCLUDE_PUBLIC_HOLIDAYS", "WEEKDAYS_ONLY", "CUSTOM"}


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        self.status = status
        self.message = message


def actor_name(actor: str | None) -> str:
    return actor or "Operations Manager"


def _dt(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _revalidate_span(db: Session, start: date, end: date, actor: str) -> None:
    rosters = db.scalars(select(Roster).where(Roster.version > 0)).all()
    for roster in rosters:
        first = date(roster.year, roster.month, 1)
        if roster.month == 12:
            last = date(roster.year, 12, 31)
        else:
            last = date(roster.year, roster.month + 1, 1).fromordinal(date(roster.year, roster.month + 1, 1).toordinal() - 1)
        if end >= first and start <= last:
            validate_roster(db, roster, actor=actor, write_audit=True)


def _employee_dict(db: Session, employee: Employee) -> dict:
    pod = db.get(Pod, employee.pod_id) if employee.pod_id else None
    skills = db.scalars(
        select(Process.code)
        .join(EmployeeSkill, EmployeeSkill.process_id == Process.id)
        .where(EmployeeSkill.employee_id == employee.id)
        .order_by(Process.code)
    ).all()
    return {
        "id": employee.id,
        "employee_code": employee.employee_code,
        "full_name": employee.full_name,
        "email": employee.email,
        "phone": employee.phone,
        "designation": employee.designation,
        "pod_id": employee.pod_id,
        "pod_name": pod.name if pod else None,
        "employment_status": employee.employment_status,
        "joining_date": employee.joining_date.isoformat(),
        "skills": list(skills),
        "created_at": _dt(employee.created_at),
        "updated_at": _dt(employee.updated_at),
    }


def _set_skills(db: Session, employee: Employee, codes: list[str]) -> None:
    processes = db.scalars(select(Process).where(Process.code.in_(codes))).all() if codes else []
    found = {row.code for row in processes}
    missing = [code for code in codes if code not in found]
    if missing:
        raise ApiError(400, f"Unknown process codes: {', '.join(missing)}")
    db.query(EmployeeSkill).filter(EmployeeSkill.employee_id == employee.id).delete()
    for process in processes:
        db.add(EmployeeSkill(employee_id=employee.id, process_id=process.id))


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(select(1))
    return {"status": "ok", "database": "ok", "service": "smart-roster"}


@router.get("/meta")
def meta(db: Session = Depends(get_db)) -> dict:
    settings = load_settings(db)
    return {
        "product": "Smart Roster",
        "organization": settings.get("organization_name"),
        "demo_data": True,
        "settings": settings,
        "weekday_names": WEEKDAY_NAMES,
    }


@router.get("/employees")
def list_employees(
    db: Session = Depends(get_db),
    search: str | None = None,
    pod_id: int | None = None,
    status: str | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
) -> dict:
    stmt = select(Employee)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Employee.full_name.ilike(like), Employee.email.ilike(like), Employee.employee_code.ilike(like)))
    if pod_id:
        stmt = stmt.where(Employee.pod_id == pod_id)
    if status:
        stmt = stmt.where(Employee.employment_status == status)
    if brand_id or process_id:
        stmt = stmt.join(Assignment, Assignment.employee_id == Employee.id).where(Assignment.assignment_status == "ACTIVE")
        if brand_id:
            stmt = stmt.where(Assignment.brand_id == brand_id)
        if process_id:
            stmt = stmt.where(Assignment.process_id == process_id)
        stmt = stmt.distinct()
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Employee.full_name).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [_employee_dict(db, row) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.post("/employees", status_code=201)
def create_employee(body: EmployeeIn, db: Session = Depends(get_db), x_actor: str | None = Query(None, alias="actor")) -> dict:
    if body.employment_status not in STATUSES:
        raise ApiError(400, "Employment status must be ACTIVE, INACTIVE, or ON_LEAVE.")
    if db.get(Pod, body.pod_id) is None:
        raise ApiError(400, "Pod does not exist.")
    employee = Employee(
        employee_code=body.employee_code.strip(),
        full_name=body.full_name.strip(),
        email=str(body.email).lower(),
        phone=body.phone,
        designation=body.designation.strip(),
        pod_id=body.pod_id,
        employment_status=body.employment_status,
        joining_date=body.joining_date,
    )
    db.add(employee)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Employee code or email already exists.") from exc
    _set_skills(db, employee, body.skills)
    audit(db, entity="employee", entity_id=employee.id, action="created", new_values={"full_name": employee.full_name, "employee_code": employee.employee_code}, changed_by=actor_name(x_actor))
    db.commit()
    db.refresh(employee)
    return _employee_dict(db, employee)


@router.get("/employees/{employee_id}")
def get_employee(employee_id: int, db: Session = Depends(get_db), year: int | None = None, month: int | None = None) -> dict:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ApiError(404, "Employee not found.")
    today = date.today()
    year = year or today.year
    month = month or today.month
    assignments = db.scalars(select(Assignment).where(Assignment.employee_id == employee_id).order_by(Assignment.effective_from.desc())).all()
    leaves = db.scalars(select(LeaveRequest).where(LeaveRequest.employee_id == employee_id).order_by(LeaveRequest.start_date.desc())).all()
    offs = db.scalars(select(WeeklyOff).where(WeeklyOff.employee_id == employee_id).order_by(WeeklyOff.weekday)).all()
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    schedule = []
    workload = {"process_slots": 0, "working_days": 0, "brands": []}
    if roster and roster.version:
        entries = db.scalars(select(RosterEntry).where(RosterEntry.roster_id == roster.id, RosterEntry.employee_id == employee_id)).all()
        days = {row.work_date for row in entries}
        brands = sorted({db.get(Brand, row.brand_id).code for row in entries if db.get(Brand, row.brand_id)})
        workload = {"process_slots": len(entries), "working_days": len(days), "brands": brands}
        for row in entries:
            brand = db.get(Brand, row.brand_id)
            process = db.get(Process, row.process_id)
            schedule.append(
                {
                    "id": row.id,
                    "date": row.work_date.isoformat(),
                    "brand_code": brand.code if brand else "",
                    "process_code": process.code if process else "",
                    "locked": row.locked,
                    "source": row.assignment_source,
                }
            )
    return {
        "employee": _employee_dict(db, employee),
        "assignments": [_assignment_dict(db, row) for row in assignments],
        "leaves": [_leave_dict(db, row) for row in leaves],
        "weekly_offs": [_off_dict(db, row) for row in offs],
        "availability": [
            {
                "id": row.id,
                "date": row.availability_date.isoformat(),
                "status": row.availability_status,
                "reason": row.reason,
            }
            for row in db.scalars(select(Availability).where(Availability.employee_id == employee_id).order_by(Availability.availability_date.desc())).all()
        ],
        "schedule": schedule,
        "workload": workload,
        "month": month,
        "year": year,
    }


@router.patch("/employees/{employee_id}")
def update_employee(employee_id: int, body: EmployeeUpdate, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ApiError(404, "Employee not found.")
    before = {"full_name": employee.full_name, "employment_status": employee.employment_status, "pod_id": employee.pod_id}
    data = body.model_dump(exclude_unset=True)
    skills = data.pop("skills", None)
    if "employment_status" in data and data["employment_status"] not in STATUSES:
        raise ApiError(400, "Employment status must be ACTIVE, INACTIVE, or ON_LEAVE.")
    if "pod_id" in data and data["pod_id"] is not None and db.get(Pod, data["pod_id"]) is None:
        raise ApiError(400, "Pod does not exist.")
    if "email" in data and data["email"]:
        data["email"] = str(data["email"]).lower()
    for key, value in data.items():
        setattr(employee, key, value)
    if skills is not None:
        _set_skills(db, employee, skills)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Employee code or email already exists.") from exc
    audit(db, entity="employee", entity_id=employee.id, action="updated", old_values=before, new_values=data, changed_by=actor_name(actor))
    db.commit()
    if data.get("employment_status") == "INACTIVE":
        _revalidate_span(db, date(2000, 1, 1), date(2100, 1, 1), actor_name(actor))
    db.refresh(employee)
    return _employee_dict(db, employee)


@router.post("/employees/{employee_id}/deactivate")
def deactivate_employee(employee_id: int, body: ConfirmIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if not body.confirm:
        raise ApiError(400, "Confirmation is required to deactivate an employee.")
    employee = db.get(Employee, employee_id)
    if employee is None:
        raise ApiError(404, "Employee not found.")
    employee.employment_status = "INACTIVE"
    audit(db, entity="employee", entity_id=employee.id, action="deactivated", new_values={"employment_status": "INACTIVE"}, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, date.today().replace(day=1), date(date.today().year, 12, 31), actor_name(actor))
    db.refresh(employee)
    return _employee_dict(db, employee)


def _brand_dict(row: Brand) -> dict:
    return {
        "id": row.id,
        "name": row.name,
        "code": row.code,
        "description": row.description,
        "status": row.status,
        "created_at": _dt(row.created_at),
        "updated_at": _dt(row.updated_at),
    }


@router.get("/brands")
def list_brands(db: Session = Depends(get_db), search: str | None = None, status: str | None = None) -> dict:
    stmt = select(Brand)
    if search:
        like = f"%{search.strip()}%"
        stmt = stmt.where(or_(Brand.name.ilike(like), Brand.code.ilike(like)))
    if status:
        stmt = stmt.where(Brand.status == status)
    rows = db.scalars(stmt.order_by(Brand.name)).all()
    return {"items": [_brand_dict(row) for row in rows], "total": len(rows)}


@router.post("/brands", status_code=201)
def create_brand(body: BrandIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.status not in {"ACTIVE", "INACTIVE"}:
        raise ApiError(400, "Status must be ACTIVE or INACTIVE.")
    row = Brand(name=body.name.strip(), code=body.code.strip().upper(), description=body.description.strip(), status=body.status)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Brand code already exists.") from exc
    audit(db, entity="brand", entity_id=row.id, action="created", new_values={"code": row.code, "name": row.name}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _brand_dict(row)


@router.get("/brands/{brand_id}")
def get_brand(brand_id: int, db: Session = Depends(get_db), year: int | None = None, month: int | None = None) -> dict:
    brand = db.get(Brand, brand_id)
    if brand is None:
        raise ApiError(404, "Brand not found.")
    today = date.today()
    year = year or today.year
    month = month or today.month
    assignments = db.scalars(select(Assignment).where(Assignment.brand_id == brand_id, Assignment.assignment_status == "ACTIVE")).all()
    rules = db.scalars(select(OperatingRule).where(OperatingRule.brand_id == brand_id)).all()
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    coverage = []
    if roster and roster.version:
        grid = build_grid(db, roster, brand_id=brand_id)
        by_process: dict[str, dict] = {}
        for item in grid["coverage"]:
            bucket = by_process.setdefault(item["process_code"], {"required": 0, "filled": 0})
            bucket["required"] += item["required"]
            bucket["filled"] += min(item["filled"], item["required"])
        coverage = [
            {"process_code": key, **value, "coverage_percentage": round(value["filled"] / value["required"] * 100, 1) if value["required"] else 100}
            for key, value in by_process.items()
        ]
    return {
        "brand": _brand_dict(brand),
        "assignments": [_assignment_dict(db, row) for row in assignments],
        "rules": [_rule_dict(db, row) for row in rules],
        "coverage": coverage,
        "month": month,
        "year": year,
    }


@router.patch("/brands/{brand_id}")
def update_brand(brand_id: int, body: BrandIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(Brand, brand_id)
    if row is None:
        raise ApiError(404, "Brand not found.")
    if body.status not in {"ACTIVE", "INACTIVE"}:
        raise ApiError(400, "Status must be ACTIVE or INACTIVE.")
    before = {"name": row.name, "status": row.status}
    row.name = body.name.strip()
    row.code = body.code.strip().upper()
    row.description = body.description.strip()
    row.status = body.status
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Brand code already exists.") from exc
    audit(db, entity="brand", entity_id=row.id, action="updated", old_values=before, new_values={"name": row.name, "status": row.status}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _brand_dict(row)


@router.post("/brands/{brand_id}/deactivate")
def deactivate_brand(brand_id: int, body: ConfirmIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if not body.confirm:
        raise ApiError(400, "Confirmation is required.")
    row = db.get(Brand, brand_id)
    if row is None:
        raise ApiError(404, "Brand not found.")
    row.status = "INACTIVE"
    audit(db, entity="brand", entity_id=row.id, action="deactivated", changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _brand_dict(row)


def _process_dict(row: Process) -> dict:
    return {"id": row.id, "name": row.name, "code": row.code, "description": row.description, "status": row.status}


@router.get("/processes")
def list_processes(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Process).order_by(Process.name)).all()
    items = []
    for row in rows:
        staff = db.scalar(select(func.count(func.distinct(Assignment.employee_id))).where(Assignment.process_id == row.id, Assignment.assignment_status == "ACTIVE")) or 0
        brands = db.scalar(select(func.count(func.distinct(OperatingRule.brand_id))).where(OperatingRule.process_id == row.id)) or 0
        items.append({**_process_dict(row), "assigned_employees": staff, "brands": brands})
    return {"items": items, "total": len(items)}


@router.post("/processes", status_code=201)
def create_process(body: ProcessIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = Process(name=body.name.strip(), code=body.code.strip().upper(), description=body.description.strip(), status=body.status if body.status in {"ACTIVE", "INACTIVE"} else "ACTIVE")
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Process code already exists.") from exc
    audit(db, entity="process", entity_id=row.id, action="created", new_values={"code": row.code}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _process_dict(row)


@router.patch("/processes/{process_id}")
def update_process(process_id: int, body: ProcessIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(Process, process_id)
    if row is None:
        raise ApiError(404, "Process not found.")
    row.name = body.name.strip()
    row.code = body.code.strip().upper()
    row.description = body.description.strip()
    row.status = body.status if body.status in {"ACTIVE", "INACTIVE"} else row.status
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "Process code already exists.") from exc
    audit(db, entity="process", entity_id=row.id, action="updated", new_values={"code": row.code, "status": row.status}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _process_dict(row)


def _pod_dict(db: Session, pod: Pod) -> dict:
    lead = db.get(Employee, pod.pod_lead_id) if pod.pod_lead_id else None
    headcount = db.scalar(select(func.count()).select_from(Employee).where(Employee.pod_id == pod.id, Employee.employment_status == "ACTIVE")) or 0
    return {
        "id": pod.id,
        "name": pod.name,
        "description": pod.description,
        "pod_lead_id": pod.pod_lead_id,
        "pod_lead_name": lead.full_name if lead else None,
        "active_employees": headcount,
    }


@router.get("/pods")
def list_pods(db: Session = Depends(get_db)) -> dict:
    rows = db.scalars(select(Pod).order_by(Pod.name)).all()
    return {"items": [_pod_dict(db, row) for row in rows], "total": len(rows)}


@router.post("/pods", status_code=201)
def create_pod(body: PodIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.pod_lead_id is not None and db.get(Employee, body.pod_lead_id) is None:
        raise ApiError(400, "Pod lead does not exist.")
    row = Pod(name=body.name.strip(), description=body.description.strip(), pod_lead_id=body.pod_lead_id)
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "A pod with that name already exists.") from exc
    audit(db, entity="pod", entity_id=row.id, action="created", new_values={"name": row.name}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _pod_dict(db, row)


@router.patch("/pods/{pod_id}")
def update_pod(pod_id: int, body: PodIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(Pod, pod_id)
    if row is None:
        raise ApiError(404, "Pod not found.")
    if body.pod_lead_id is not None and db.get(Employee, body.pod_lead_id) is None:
        raise ApiError(400, "Pod lead does not exist.")
    row.name = body.name.strip()
    row.description = body.description.strip()
    row.pod_lead_id = body.pod_lead_id
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "A pod with that name already exists.") from exc
    audit(db, entity="pod", entity_id=row.id, action="updated", new_values={"name": row.name, "pod_lead_id": row.pod_lead_id}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _pod_dict(db, row)


@router.get("/pods/{pod_id}")
def get_pod(pod_id: int, db: Session = Depends(get_db), year: int | None = None, month: int | None = None) -> dict:
    pod = db.get(Pod, pod_id)
    if pod is None:
        raise ApiError(404, "Pod not found.")
    today = date.today()
    year = year or today.year
    month = month or today.month
    people = db.scalars(select(Employee).where(Employee.pod_id == pod_id).order_by(Employee.full_name)).all()
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    conflicts = []
    if roster:
        member_ids = [person.id for person in people]
        rows = db.scalars(
            select(ScheduleConflict).where(
                ScheduleConflict.roster_id == roster.id,
                ScheduleConflict.resolution_status == "OPEN",
                ScheduleConflict.employee_id.in_(member_ids) if member_ids else ScheduleConflict.id == -1,
            )
        ).all()
        conflicts = [_conflict_out(db, row) for row in rows]
    return {"pod": _pod_dict(db, pod), "employees": [_employee_dict(db, person) for person in people], "conflicts": conflicts, "month": month, "year": year}


def _assignment_dict(db: Session, row: Assignment) -> dict:
    employee = db.get(Employee, row.employee_id)
    brand = db.get(Brand, row.brand_id)
    process = db.get(Process, row.process_id)
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "employee_name": employee.full_name if employee else None,
        "employee_code": employee.employee_code if employee else None,
        "brand_id": row.brand_id,
        "brand_name": brand.name if brand else None,
        "brand_code": brand.code if brand else None,
        "process_id": row.process_id,
        "process_name": process.name if process else None,
        "process_code": process.code if process else None,
        "effective_from": row.effective_from.isoformat(),
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
        "is_primary": row.is_primary,
        "assignment_status": row.assignment_status,
        "notes": row.notes,
    }


def _assignment_warnings(db: Session, employee_id: int) -> list[str]:
    rows = db.scalars(
        select(Assignment).where(Assignment.employee_id == employee_id, Assignment.assignment_status == "ACTIVE", Assignment.is_primary.is_(True))
    ).all()
    brands = {row.brand_id for row in rows}
    if len(brands) > 2:
        return [f"This employee is the primary owner of {len(brands)} brands. Same-day coverage is capped by the brand-per-day setting."]
    return []


@router.get("/assignments")
def list_assignments(
    db: Session = Depends(get_db),
    employee_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    status: str | None = None,
) -> dict:
    stmt = select(Assignment)
    if employee_id:
        stmt = stmt.where(Assignment.employee_id == employee_id)
    if brand_id:
        stmt = stmt.where(Assignment.brand_id == brand_id)
    if process_id:
        stmt = stmt.where(Assignment.process_id == process_id)
    if status:
        stmt = stmt.where(Assignment.assignment_status == status)
    rows = db.scalars(stmt.order_by(Assignment.id.desc())).all()
    return {"items": [_assignment_dict(db, row) for row in rows], "total": len(rows)}


@router.post("/assignments", status_code=201)
def create_assignment(body: AssignmentIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if db.get(Employee, body.employee_id) is None or db.get(Brand, body.brand_id) is None or db.get(Process, body.process_id) is None:
        raise ApiError(400, "Employee, brand, and process must all exist.")
    if body.effective_to and body.effective_to < body.effective_from:
        raise ApiError(400, "Effective end date cannot be before the start date.")
    existing = db.scalar(
        select(Assignment).where(
            Assignment.employee_id == body.employee_id,
            Assignment.brand_id == body.brand_id,
            Assignment.process_id == body.process_id,
            Assignment.assignment_status == "ACTIVE",
        )
    )
    if existing:
        raise ApiError(409, "An active assignment already exists for this employee, brand, and process.")
    row = Assignment(
        employee_id=body.employee_id,
        brand_id=body.brand_id,
        process_id=body.process_id,
        effective_from=body.effective_from,
        effective_to=body.effective_to,
        is_primary=body.is_primary,
        assignment_status="ACTIVE",
        notes=body.notes.strip(),
    )
    db.add(row)
    if not db.scalar(select(EmployeeSkill).where(EmployeeSkill.employee_id == body.employee_id, EmployeeSkill.process_id == body.process_id)):
        db.add(EmployeeSkill(employee_id=body.employee_id, process_id=body.process_id))
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "That active assignment already exists.") from exc
    audit(db, entity="assignment", entity_id=row.id, action="created", new_values={"employee_id": body.employee_id, "brand_id": body.brand_id, "process_id": body.process_id, "is_primary": body.is_primary}, changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    payload = _assignment_dict(db, row)
    payload["warnings"] = _assignment_warnings(db, body.employee_id)
    return payload


@router.patch("/assignments/{assignment_id}")
def update_assignment(assignment_id: int, body: AssignmentUpdate, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(Assignment, assignment_id)
    if row is None:
        raise ApiError(404, "Assignment not found.")
    data = body.model_dump(exclude_unset=True)
    if data.get("assignment_status") and data["assignment_status"] not in {"ACTIVE", "ENDED"}:
        raise ApiError(400, "Assignment status must be ACTIVE or ENDED.")
    for key, value in data.items():
        setattr(row, key, value)
    if row.effective_to and row.effective_to < row.effective_from:
        raise ApiError(400, "Effective end date cannot be before the start date.")
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "That change duplicates an active assignment.") from exc
    audit(db, entity="assignment", entity_id=row.id, action="updated", new_values=data, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, row.effective_from, row.effective_to or date(2100, 1, 1), actor_name(actor))
    db.refresh(row)
    payload = _assignment_dict(db, row)
    payload["warnings"] = _assignment_warnings(db, row.employee_id)
    return payload


def _rule_dict(db: Session, row: OperatingRule) -> dict:
    brand = db.get(Brand, row.brand_id)
    process = db.get(Process, row.process_id)
    return {
        "id": row.id,
        "brand_id": row.brand_id,
        "brand_name": brand.name if brand else None,
        "brand_code": brand.code if brand else None,
        "process_id": row.process_id,
        "process_name": process.name if process else None,
        "process_code": process.code if process else None,
        "operating_mode": row.operating_mode,
        "working_days": row.working_days or [],
        "exclude_holidays": row.exclude_holidays,
        "min_staff": row.min_staff,
        "weekday_min_staff": row.weekday_min_staff or {},
        "effective_from": row.effective_from.isoformat(),
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
        "notes": row.notes,
    }


@router.get("/operating-rules")
def list_rules(db: Session = Depends(get_db), brand_id: int | None = None, process_id: int | None = None) -> dict:
    stmt = select(OperatingRule)
    if brand_id:
        stmt = stmt.where(OperatingRule.brand_id == brand_id)
    if process_id:
        stmt = stmt.where(OperatingRule.process_id == process_id)
    rows = db.scalars(stmt.order_by(OperatingRule.brand_id, OperatingRule.process_id)).all()
    return {"items": [_rule_dict(db, row) for row in rows], "total": len(rows)}


@router.post("/operating-rules", status_code=201)
def create_rule(body: OperatingRuleIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.operating_mode not in MODES:
        raise ApiError(400, "Operating mode is not recognised.")
    if body.operating_mode == "CUSTOM" and not body.working_days:
        raise ApiError(400, "Custom mode needs at least one weekday.")
    if any(day < 0 or day > 6 for day in body.working_days):
        raise ApiError(400, "Weekdays must be between 0 (Monday) and 6 (Sunday).")
    row = OperatingRule(**body.model_dump())
    db.add(row)
    audit(db, entity="operating_rule", entity_id="new", action="created", new_values=body.model_dump(mode="json"), changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    return _rule_dict(db, row)


@router.patch("/operating-rules/{rule_id}")
def update_rule(rule_id: int, body: OperatingRuleIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(OperatingRule, rule_id)
    if row is None:
        raise ApiError(404, "Operating rule not found.")
    if body.operating_mode not in MODES:
        raise ApiError(400, "Operating mode is not recognised.")
    for key, value in body.model_dump().items():
        setattr(row, key, value)
    audit(db, entity="operating_rule", entity_id=row.id, action="updated", new_values={"operating_mode": row.operating_mode, "min_staff": row.min_staff}, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, row.effective_from, row.effective_to or date(2100, 1, 1), actor_name(actor))
    db.refresh(row)
    return _rule_dict(db, row)


def _off_dict(db: Session, row: WeeklyOff) -> dict:
    employee = db.get(Employee, row.employee_id)
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "employee_name": employee.full_name if employee else None,
        "weekday": row.weekday,
        "weekday_name": WEEKDAY_NAMES[row.weekday],
        "effective_from": row.effective_from.isoformat(),
        "effective_to": row.effective_to.isoformat() if row.effective_to else None,
    }


@router.get("/weekly-offs")
def list_offs(db: Session = Depends(get_db), employee_id: int | None = None) -> dict:
    stmt = select(WeeklyOff)
    if employee_id:
        stmt = stmt.where(WeeklyOff.employee_id == employee_id)
    rows = db.scalars(stmt.order_by(WeeklyOff.employee_id, WeeklyOff.weekday)).all()
    return {"items": [_off_dict(db, row) for row in rows], "total": len(rows)}


@router.post("/weekly-offs", status_code=201)
def create_off(body: WeeklyOffIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if db.get(Employee, body.employee_id) is None:
        raise ApiError(400, "Employee does not exist.")
    row = WeeklyOff(**body.model_dump())
    db.add(row)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ApiError(409, "That employee already has a weekly off on this weekday.") from exc
    audit(db, entity="weekly_off", entity_id=row.id, action="created", new_values={"employee_id": body.employee_id, "weekday": body.weekday}, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, body.effective_from, body.effective_to or date(2100, 1, 1), actor_name(actor))
    db.refresh(row)
    return _off_dict(db, row)


@router.delete("/weekly-offs/{off_id}")
def delete_off(off_id: int, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(WeeklyOff, off_id)
    if row is None:
        raise ApiError(404, "Weekly off not found.")
    start, end = row.effective_from, row.effective_to or date(2100, 1, 1)
    audit(db, entity="weekly_off", entity_id=row.id, action="deleted", old_values={"employee_id": row.employee_id, "weekday": row.weekday}, changed_by=actor_name(actor))
    db.delete(row)
    db.commit()
    _revalidate_span(db, start, end, actor_name(actor))
    return {"ok": True}


@router.get("/availability")
def list_availability(db: Session = Depends(get_db), employee_id: int | None = None, start: date | None = None, end: date | None = None) -> dict:
    stmt = select(Availability)
    if employee_id:
        stmt = stmt.where(Availability.employee_id == employee_id)
    if start:
        stmt = stmt.where(Availability.availability_date >= start)
    if end:
        stmt = stmt.where(Availability.availability_date <= end)
    rows = db.scalars(stmt.order_by(Availability.availability_date)).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "employee_name": db.get(Employee, row.employee_id).full_name if db.get(Employee, row.employee_id) else None,
                "date": row.availability_date.isoformat(),
                "availability_status": row.availability_status,
                "reason": row.reason,
            }
            for row in rows
        ],
        "total": len(rows),
    }


@router.post("/availability", status_code=201)
def upsert_availability(body: AvailabilityIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.availability_status not in {"AVAILABLE", "UNAVAILABLE", "COMP_OFF"}:
        raise ApiError(400, "Status must be AVAILABLE, UNAVAILABLE, or COMP_OFF.")
    if db.get(Employee, body.employee_id) is None:
        raise ApiError(400, "Employee does not exist.")
    row = db.scalar(
        select(Availability).where(
            Availability.employee_id == body.employee_id,
            Availability.availability_date == body.availability_date,
        )
    )
    if row is None:
        row = Availability(employee_id=body.employee_id, availability_date=body.availability_date, availability_status=body.availability_status, reason=body.reason.strip())
        db.add(row)
    else:
        row.availability_status = body.availability_status
        row.reason = body.reason.strip()
    audit(db, entity="availability", entity_id=body.employee_id, action="updated", new_values={"date": body.availability_date.isoformat(), "status": body.availability_status}, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, body.availability_date, body.availability_date, actor_name(actor))
    db.refresh(row)
    return {"id": row.id, "employee_id": row.employee_id, "date": row.availability_date.isoformat(), "availability_status": row.availability_status, "reason": row.reason}


def _leave_dict(db: Session, row: LeaveRequest) -> dict:
    employee = db.get(Employee, row.employee_id)
    return {
        "id": row.id,
        "employee_id": row.employee_id,
        "employee_name": employee.full_name if employee else None,
        "employee_code": employee.employee_code if employee else None,
        "start_date": row.start_date.isoformat(),
        "end_date": row.end_date.isoformat(),
        "leave_type": row.leave_type,
        "approval_status": row.approval_status,
        "reason": row.reason,
        "reviewed_at": _dt(row.reviewed_at),
    }


@router.get("/leaves")
def list_leaves(db: Session = Depends(get_db), status: str | None = None, employee_id: int | None = None) -> dict:
    stmt = select(LeaveRequest)
    if status:
        stmt = stmt.where(LeaveRequest.approval_status == status)
    if employee_id:
        stmt = stmt.where(LeaveRequest.employee_id == employee_id)
    rows = db.scalars(stmt.order_by(LeaveRequest.start_date.desc())).all()
    return {"items": [_leave_dict(db, row) for row in rows], "total": len(rows)}


@router.post("/leaves", status_code=201)
def create_leave(body: LeaveIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.end_date < body.start_date:
        raise ApiError(400, "Leave end date cannot be before the start date.")
    if body.leave_type not in {"ANNUAL", "SICK", "COMP_OFF", "UNPAID", "OTHER"}:
        raise ApiError(400, "Leave type is not recognised.")
    if body.approval_status not in {"PENDING", "APPROVED", "REJECTED"}:
        raise ApiError(400, "Approval status is not recognised.")
    if db.get(Employee, body.employee_id) is None:
        raise ApiError(400, "Employee does not exist.")
    row = LeaveRequest(**body.model_dump())
    if row.approval_status != "PENDING":
        row.reviewed_at = datetime.now(timezone.utc)
    db.add(row)
    audit(db, entity="leave_request", entity_id="new", action="created", new_values=body.model_dump(mode="json"), changed_by=actor_name(actor))
    db.commit()
    db.refresh(row)
    if row.approval_status == "APPROVED":
        _revalidate_span(db, row.start_date, row.end_date, actor_name(actor))
    return _leave_dict(db, row)


@router.post("/leaves/{leave_id}/decision")
def decide_leave(leave_id: int, body: LeaveDecision, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    row = db.get(LeaveRequest, leave_id)
    if row is None:
        raise ApiError(404, "Leave request not found.")
    if body.approval_status not in {"APPROVED", "REJECTED", "PENDING"}:
        raise ApiError(400, "Decision must be APPROVED, REJECTED, or PENDING.")
    before = row.approval_status
    row.approval_status = body.approval_status
    if body.reason is not None:
        row.reason = body.reason
    row.reviewed_at = datetime.now(timezone.utc)
    action = "approved" if body.approval_status == "APPROVED" else "rejected" if body.approval_status == "REJECTED" else "updated"
    audit(db, entity="leave_request", entity_id=row.id, action=action, old_values={"approval_status": before}, new_values={"approval_status": row.approval_status}, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, row.start_date, row.end_date, actor_name(actor))
    db.refresh(row)
    return _leave_dict(db, row)


def _holiday_dict(db: Session, row: Holiday) -> dict:
    targets = db.scalars(select(HolidayTarget).where(HolidayTarget.holiday_id == row.id)).all()
    return {
        "id": row.id,
        "date": row.holiday_date.isoformat(),
        "name": row.name,
        "scope": row.scope,
        "notes": row.notes,
        "brand_ids": [target.brand_id for target in targets if target.brand_id],
        "process_ids": [target.process_id for target in targets if target.process_id],
    }


@router.get("/holidays")
def list_holidays(db: Session = Depends(get_db), year: int | None = None) -> dict:
    stmt = select(Holiday)
    if year:
        stmt = stmt.where(func.extract("year", Holiday.holiday_date) == year)
    rows = db.scalars(stmt.order_by(Holiday.holiday_date)).all()
    return {"items": [_holiday_dict(db, row) for row in rows], "total": len(rows)}


@router.post("/holidays", status_code=201)
def create_holiday(body: HolidayIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.scope not in {"GLOBAL", "BRAND", "PROCESS"}:
        raise ApiError(400, "Scope must be GLOBAL, BRAND, or PROCESS.")
    row = Holiday(holiday_date=body.holiday_date, name=body.name.strip(), scope=body.scope, notes=body.notes.strip())
    db.add(row)
    db.flush()
    for brand_id in body.brand_ids:
        if db.get(Brand, brand_id) is None:
            raise ApiError(400, "Brand does not exist.")
        db.add(HolidayTarget(holiday_id=row.id, brand_id=brand_id))
    for process_id in body.process_ids:
        if db.get(Process, process_id) is None:
            raise ApiError(400, "Process does not exist.")
        db.add(HolidayTarget(holiday_id=row.id, process_id=process_id))
    audit(db, entity="holiday", entity_id=row.id, action="created", new_values={"name": row.name, "date": row.holiday_date.isoformat(), "scope": row.scope}, changed_by=actor_name(actor))
    db.commit()
    _revalidate_span(db, row.holiday_date, row.holiday_date, actor_name(actor))
    db.refresh(row)
    return _holiday_dict(db, row)


@router.delete("/holidays/{holiday_id}")
def delete_holiday(holiday_id: int, body: ConfirmIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if not body.confirm:
        raise ApiError(400, "Confirmation is required.")
    row = db.get(Holiday, holiday_id)
    if row is None:
        raise ApiError(404, "Holiday not found.")
    day = row.holiday_date
    audit(db, entity="holiday", entity_id=row.id, action="deleted", old_values={"name": row.name, "date": day.isoformat()}, changed_by=actor_name(actor))
    db.delete(row)
    db.commit()
    _revalidate_span(db, day, day, actor_name(actor))
    return {"ok": True}


@router.get("/rosters")
def get_roster(db: Session = Depends(get_db), year: int | None = None, month: int | None = None) -> dict:
    today = date.today()
    year = year or today.year
    month = month or today.month
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    if roster is None:
        return {"roster": None, "year": year, "month": month}
    return {"roster": _roster_dict(roster), "year": year, "month": month}


@router.post("/rosters/generate")
def generate(body: GenerateIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.engine not in {"auto", "greedy", "cp-sat"}:
        raise ApiError(400, "Engine must be auto, greedy, or cp-sat.")
    roster = generate_roster(db, year=body.year, month=body.month, generated_by=actor_name(actor), engine=body.engine)
    return {"roster": _roster_dict(roster)}


@router.post("/rosters/{roster_id}/validate")
def validate(roster_id: int, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    roster = db.get(Roster, roster_id)
    if roster is None:
        raise ApiError(404, "Roster not found.")
    stats = validate_roster(db, roster, actor=actor_name(actor))
    return {"roster": _roster_dict(roster), "stats": stats}


@router.post("/rosters/{roster_id}/publish")
def publish(roster_id: int, body: ConfirmIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if not body.confirm:
        raise ApiError(400, "Confirmation is required to publish.")
    roster = db.get(Roster, roster_id)
    if roster is None:
        raise ApiError(404, "Roster not found.")
    try:
        roster = publish_roster(db, roster, actor_name(actor))
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc
    return {"roster": _roster_dict(roster)}


@router.get("/rosters/{roster_id}/grid")
def grid(
    roster_id: int,
    db: Session = Depends(get_db),
    pod_id: int | None = None,
    brand_id: int | None = None,
    process_id: int | None = None,
    employee_id: int | None = None,
    status: str | None = None,
) -> dict:
    roster = db.get(Roster, roster_id)
    if roster is None:
        raise ApiError(404, "Roster not found.")
    return build_grid(db, roster, pod_id=pod_id, brand_id=brand_id, process_id=process_id, employee_id=employee_id, status=status or None)


@router.get("/rosters/{roster_id}/entries")
def list_entries(roster_id: int, db: Session = Depends(get_db), work_date: date | None = None, employee_id: int | None = None) -> dict:
    stmt = select(RosterEntry).where(RosterEntry.roster_id == roster_id)
    if work_date:
        stmt = stmt.where(RosterEntry.work_date == work_date)
    if employee_id:
        stmt = stmt.where(RosterEntry.employee_id == employee_id)
    rows = db.scalars(stmt.order_by(RosterEntry.work_date, RosterEntry.employee_id)).all()
    return {
        "items": [
            {
                "id": row.id,
                "employee_id": row.employee_id,
                "date": row.work_date.isoformat(),
                "brand_id": row.brand_id,
                "process_id": row.process_id,
                "status": row.status,
                "source": row.assignment_source,
                "locked": row.locked,
                "notes": row.notes,
            }
            for row in rows
        ],
        "total": len(rows),
    }


@router.post("/rosters/{roster_id}/entries", status_code=201)
def create_entry(roster_id: int, body: PlaceIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    roster = db.get(Roster, roster_id)
    if roster is None:
        raise ApiError(404, "Roster not found.")
    if body.create_assignment_if_needed:
        existing = db.scalar(
            select(Assignment).where(
                Assignment.employee_id == body.employee_id,
                Assignment.brand_id == body.brand_id,
                Assignment.process_id == body.process_id,
                Assignment.assignment_status == "ACTIVE",
            )
        )
        skilled = db.scalar(select(EmployeeSkill).where(EmployeeSkill.employee_id == body.employee_id, EmployeeSkill.process_id == body.process_id))
        if existing is None:
            if skilled is None:
                raise ApiError(400, "This employee does not have the process skill, so they cannot be assigned.")
            db.add(
                Assignment(
                    employee_id=body.employee_id,
                    brand_id=body.brand_id,
                    process_id=body.process_id,
                    effective_from=body.work_date,
                    is_primary=False,
                    assignment_status="ACTIVE",
                    notes="Created from a manual roster placement.",
                )
            )
            db.commit()
    try:
        entry = place_coverage(
            db,
            roster,
            employee_id=body.employee_id,
            brand_id=body.brand_id,
            process_id=body.process_id,
            work_date=body.work_date,
            actor=actor_name(actor),
            locked=body.locked,
            notes=body.notes,
        )
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc
    return {"id": entry.id, "employee_id": entry.employee_id, "date": entry.work_date.isoformat(), "locked": entry.locked}


@router.delete("/roster-entries/{entry_id}")
def delete_entry(entry_id: int, body: ConfirmIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if not body.confirm:
        raise ApiError(400, "Confirmation is required to remove a roster entry.")
    try:
        remove_entry(db, entry_id, actor_name(actor))
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc
    return {"ok": True}


def _conflict_out(db: Session, row: ScheduleConflict) -> dict:
    employee = db.get(Employee, row.employee_id) if row.employee_id else None
    brand = db.get(Brand, row.brand_id) if row.brand_id else None
    process = db.get(Process, row.process_id) if row.process_id else None
    return {
        "id": row.id,
        "roster_id": row.roster_id,
        "employee_id": row.employee_id,
        "employee_name": employee.full_name if employee else None,
        "brand_id": row.brand_id,
        "brand_name": brand.name if brand else None,
        "brand_code": brand.code if brand else None,
        "process_id": row.process_id,
        "process_name": process.name if process else None,
        "process_code": process.code if process else None,
        "date": row.work_date.isoformat() if row.work_date else None,
        "conflict_type": row.conflict_type,
        "severity": row.severity,
        "description": row.description,
        "suggestion": row.suggestion,
        "suggestions": row.suggestions or [],
        "resolution_status": row.resolution_status,
        "resolved_at": _dt(row.resolved_at),
        "resolved_by": row.resolved_by,
    }


@router.get("/conflicts")
def list_conflicts(
    db: Session = Depends(get_db),
    roster_id: int | None = None,
    year: int | None = None,
    month: int | None = None,
    severity: str | None = None,
    status: str = "OPEN",
    brand_id: int | None = None,
) -> dict:
    today = date.today()
    if roster_id is None:
        roster = db.scalar(select(Roster).where(Roster.year == (year or today.year), Roster.month == (month or today.month)))
        roster_id = roster.id if roster else None
    if roster_id is None:
        return {"items": [], "total": 0}
    stmt = select(ScheduleConflict).where(ScheduleConflict.roster_id == roster_id)
    if status:
        stmt = stmt.where(ScheduleConflict.resolution_status == status)
    if severity:
        stmt = stmt.where(ScheduleConflict.severity == severity)
    if brand_id:
        stmt = stmt.where(ScheduleConflict.brand_id == brand_id)
    rows = db.scalars(stmt.order_by(ScheduleConflict.work_date, ScheduleConflict.id)).all()
    return {"items": [_conflict_out(db, row) for row in rows], "total": len(rows), "roster_id": roster_id}


@router.post("/conflicts/{conflict_id}/resolve")
def resolve(conflict_id: int, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    try:
        row = resolve_conflict(db, conflict_id, actor_name(actor))
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(409, str(exc)) from exc
    return _conflict_out(db, row)


@router.post("/scenarios/single-resource")
def scenario_single(body: ScenarioIn, db: Session = Depends(get_db)) -> dict:
    try:
        return run_single_resource(db, year=body.year, month=body.month, work_date=body.work_date)
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc


@router.post("/scenarios/multi-resource")
def scenario_multi(body: ScenarioIn, db: Session = Depends(get_db)) -> dict:
    try:
        return run_multi_resource(db, year=body.year, month=body.month, brand_code=body.brand_code, work_date=body.work_date)
    except LookupError as exc:
        raise ApiError(404, str(exc)) from exc
    except ValueError as exc:
        raise ApiError(400, str(exc)) from exc


@router.post("/scenarios/restore")
def scenario_restore(body: ScenarioIn, db: Session = Depends(get_db)) -> dict:
    return restore_scenarios(db, year=body.year, month=body.month)


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), year: int | None = None, month: int | None = None) -> dict:
    today = date.today()
    year = year or today.year
    month = month or today.month
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    stats = roster.stats if roster else {}
    daily = []
    brand_coverage = []
    process_coverage = []
    if roster and roster.version:
        grid = build_grid(db, roster)
        by_date: dict[str, dict] = {}
        by_brand: dict[str, dict] = {}
        by_process: dict[str, dict] = {}
        for item in grid["coverage"]:
            bucket = by_date.setdefault(item["date"], {"required": 0, "filled": 0})
            bucket["required"] += item["required"]
            bucket["filled"] += min(item["filled"], item["required"])
            brand_bucket = by_brand.setdefault(item["brand_code"], {"required": 0, "filled": 0})
            brand_bucket["required"] += item["required"]
            brand_bucket["filled"] += min(item["filled"], item["required"])
            process_bucket = by_process.setdefault(item["process_code"], {"required": 0, "filled": 0})
            process_bucket["required"] += item["required"]
            process_bucket["filled"] += min(item["filled"], item["required"])
        daily = [{"date": key, **value} for key, value in by_date.items()]
        brand_coverage = [
            {"code": key, "coverage_percentage": round(value["filled"] / value["required"] * 100, 1) if value["required"] else 100, **value}
            for key, value in sorted(by_brand.items())
        ]
        process_coverage = [
            {"code": key, "coverage_percentage": round(value["filled"] / value["required"] * 100, 1) if value["required"] else 100, **value}
            for key, value in sorted(by_process.items())
        ]
    offs = db.execute(select(WeeklyOff.weekday, func.count()).group_by(WeeklyOff.weekday)).all()
    weekly = [{"weekday": WEEKDAY_NAMES[weekday], "employees": count} for weekday, count in sorted(offs)]
    upcoming = db.scalars(
        select(LeaveRequest).where(LeaveRequest.end_date >= today, LeaveRequest.approval_status.in_(["APPROVED", "PENDING"])).order_by(LeaveRequest.start_date).limit(6)
    ).all()
    critical = []
    if roster:
        critical_rows = db.scalars(
            select(ScheduleConflict)
            .where(ScheduleConflict.roster_id == roster.id, ScheduleConflict.resolution_status == "OPEN", ScheduleConflict.severity == "CRITICAL")
            .limit(6)
        ).all()
        critical = [_conflict_out(db, row) for row in critical_rows]
    activity = db.scalars(select(AuditLog).order_by(AuditLog.changed_at.desc()).limit(8)).all()
    pending = db.scalar(select(func.count()).select_from(LeaveRequest).where(LeaveRequest.approval_status == "PENDING")) or 0
    return {
        "year": year,
        "month": month,
        "demo_data": True,
        "metrics": {
            "active_employees": db.scalar(select(func.count()).select_from(Employee).where(Employee.employment_status == "ACTIVE")) or 0,
            "brands": db.scalar(select(func.count()).select_from(Brand).where(Brand.status == "ACTIVE")) or 0,
            "processes": db.scalar(select(func.count()).select_from(Process).where(Process.status == "ACTIVE")) or 0,
            "pods": db.scalar(select(func.count()).select_from(Pod)) or 0,
            "roster_status": roster.status if roster else "NOT_GENERATED",
            "roster_version": roster.version if roster else 0,
            "coverage_percentage": stats.get("coverage_percentage", 0),
            "critical_conflicts": stats.get("critical_conflicts", 0),
            "pending_leaves": pending,
            "filled_slots": stats.get("filled_slots", 0),
            "required_slots": stats.get("required_slots", 0),
            "unfilled_slots": stats.get("unfilled_slots", 0),
        },
        "daily_coverage": daily,
        "brand_coverage": brand_coverage,
        "process_coverage": process_coverage,
        "workload": (stats.get("employee_workload") or [])[:12],
        "weekly_offs": weekly,
        "upcoming_leaves": [_leave_dict(db, row) for row in upcoming],
        "critical": critical,
        "activity": [
            {
                "id": row.id,
                "entity": row.entity,
                "entity_id": row.entity_id,
                "action": row.action,
                "changed_at": _dt(row.changed_at),
                "changed_by": row.changed_by,
                "new_values": row.new_values,
            }
            for row in activity
        ],
    }


@router.get("/notifications")
def notifications(db: Session = Depends(get_db), year: int | None = None, month: int | None = None) -> dict:
    today = date.today()
    roster = db.scalar(select(Roster).where(Roster.year == (year or today.year), Roster.month == (month or today.month)))
    critical = 0
    items = []
    if roster:
        rows = db.scalars(
            select(ScheduleConflict).where(
                ScheduleConflict.roster_id == roster.id,
                ScheduleConflict.resolution_status == "OPEN",
                ScheduleConflict.severity == "CRITICAL",
            ).limit(8)
        ).all()
        critical = db.scalar(
            select(func.count()).select_from(ScheduleConflict).where(
                ScheduleConflict.roster_id == roster.id,
                ScheduleConflict.resolution_status == "OPEN",
                ScheduleConflict.severity == "CRITICAL",
            )
        ) or 0
        items.extend({"kind": "conflict", "text": row.description, "severity": row.severity} for row in rows)
    pending_rows = db.scalars(select(LeaveRequest).where(LeaveRequest.approval_status == "PENDING")).all()
    for leave in pending_rows:
        employee = db.get(Employee, leave.employee_id)
        items.append({"kind": "leave", "text": f"{employee.full_name if employee else 'Employee'} has a pending leave request.", "severity": "INFO"})
    return {"critical_conflicts": critical, "pending_leaves": len(pending_rows), "items": items[:10]}


@router.get("/search")
def search(q: str, db: Session = Depends(get_db)) -> dict:
    like = f"%{q.strip()}%"
    employees = db.scalars(select(Employee).where(or_(Employee.full_name.ilike(like), Employee.employee_code.ilike(like))).limit(6)).all()
    brands = db.scalars(select(Brand).where(or_(Brand.name.ilike(like), Brand.code.ilike(like))).limit(6)).all()
    return {
        "employees": [{"id": row.id, "label": f"{row.full_name} · {row.employee_code}"} for row in employees],
        "brands": [{"id": row.id, "label": f"{row.name} · {row.code}"} for row in brands],
    }


@router.get("/audit")
def audit_log(db: Session = Depends(get_db), entity: str | None = None, limit: int = Query(50, ge=1, le=200)) -> dict:
    stmt = select(AuditLog)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    rows = db.scalars(stmt.order_by(AuditLog.changed_at.desc()).limit(limit)).all()
    return {
        "items": [
            {
                "id": row.id,
                "entity": row.entity,
                "entity_id": row.entity_id,
                "action": row.action,
                "old_values": row.old_values,
                "new_values": row.new_values,
                "changed_at": _dt(row.changed_at),
                "changed_by": row.changed_by,
            }
            for row in rows
        ]
    }


@router.get("/settings")
def get_settings(db: Session = Depends(get_db)) -> dict:
    return load_settings(db)


@router.put("/settings")
def update_settings(body: SettingIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if body.solver_engine not in {"auto", "greedy", "cp-sat"}:
        raise ApiError(400, "Solver engine must be auto, greedy, or cp-sat.")
    for key, value in body.model_dump().items():
        row = db.get(AppSetting, key)
        if row is None:
            db.add(AppSetting(key=key, value={"value": value}))
        else:
            row.value = {"value": value}
    audit(db, entity="settings", entity_id="app", action="updated", new_values=body.model_dump(), changed_by=actor_name(actor))
    db.commit()
    return load_settings(db)


@router.post("/admin/reset-demo")
def reset_demo(body: ConfirmIn, db: Session = Depends(get_db), actor: str | None = None) -> dict:
    if app_settings.app_env.strip().lower() == "production":
        raise ApiError(404, "Not found.")
    if not body.confirm:
        raise ApiError(400, "Confirmation is required to reset demo data.")
    return reset_demo_data(db, actor=actor_name(actor), generate=True)


def _report_rows(db: Session, kind: str, year: int, month: int, brand_id: int | None, pod_id: int | None) -> tuple[list[str], list[list]]:
    roster = db.scalar(select(Roster).where(Roster.year == year, Roster.month == month))
    if kind == "leaves":
        header = ["Employee", "Code", "Type", "Status", "Start", "End", "Reason"]
        rows = []
        for leave in db.scalars(select(LeaveRequest).order_by(LeaveRequest.start_date)).all():
            employee = db.get(Employee, leave.employee_id)
            if pod_id and (employee is None or employee.pod_id != pod_id):
                continue
            rows.append([employee.full_name if employee else "", employee.employee_code if employee else "", leave.leave_type, leave.approval_status, leave.start_date.isoformat(), leave.end_date.isoformat(), leave.reason])
        return header, rows
    if kind == "weekly-offs":
        header = ["Employee", "Code", "Pod", "Weekly off"]
        rows = []
        for off in db.scalars(select(WeeklyOff).order_by(WeeklyOff.weekday)).all():
            employee = db.get(Employee, off.employee_id)
            if employee is None or (pod_id and employee.pod_id != pod_id):
                continue
            pod = db.get(Pod, employee.pod_id) if employee.pod_id else None
            rows.append([employee.full_name, employee.employee_code, pod.name if pod else "", WEEKDAY_NAMES[off.weekday]])
        return header, rows
    if roster is None or roster.version == 0:
        return ["Message"], [["Generate a roster for this month before exporting this report."]]
    grid = build_grid(db, roster, brand_id=brand_id, pod_id=pod_id)
    if kind == "roster":
        header = ["Employee", "Code", "Date", "Status", "Brands", "Processes", "Locked"]
        rows = []
        for person in grid["rows"]:
            for cell in person["cells"]:
                rows.append(
                    [
                        person["full_name"],
                        person["employee_code"],
                        cell["date"],
                        cell["display_status"],
                        ", ".join(sorted({entry["brand_code"] for entry in cell["entries"]})),
                        ", ".join(sorted({entry["process_code"] for entry in cell["entries"]})),
                        "Yes" if any(entry["locked"] for entry in cell["entries"]) else "",
                    ]
                )
        return header, rows
    if kind == "workload":
        header = ["Employee", "Process slots"]
        stats = roster.stats or {}
        rows = [[item["full_name"], item["process_slots"]] for item in stats.get("employee_workload") or []]
        return header, rows
    if kind in {"brand-coverage", "process-coverage", "pod-utilization"}:
        header = ["Name", "Required slots", "Filled slots", "Gap", "Coverage %"]
        grouped: dict[str, dict] = {}
        key_name = "brand_code" if kind == "brand-coverage" else "process_code"
        if kind == "pod-utilization":
            employee_pod = {row["employee_id"]: row["pod_id"] for row in grid["rows"]}
            pods = {pod.id: pod.name for pod in db.scalars(select(Pod)).all()}
            # Approximate pod utilisation by the coverage of brands whose primary sits in the pod.
            for item in grid["coverage"]:
                name = "Shared"
                grouped.setdefault(name, {"required": 0, "filled": 0})
                grouped[name]["required"] += item["required"]
                grouped[name]["filled"] += min(item["filled"], item["required"])
            # Replace the rough bucket with employee working days per pod, which is the useful view.
            grouped = {}
            for person in grid["rows"]:
                name = pods.get(person["pod_id"], "Unassigned")
                bucket = grouped.setdefault(name, {"required": 0, "filled": 0})
                for cell in person["cells"]:
                    if cell["display_status"] in {"WORKING", "CONFLICT"}:
                        bucket["filled"] += 1
                    if cell["display_status"] not in {"PUBLIC_HOLIDAY", "CLOSED"}:
                        bucket["required"] += 1
        else:
            for item in grid["coverage"]:
                name = item[key_name]
                bucket = grouped.setdefault(name, {"required": 0, "filled": 0})
                bucket["required"] += item["required"]
                bucket["filled"] += min(item["filled"], item["required"])
        rows = []
        for name, bucket in sorted(grouped.items()):
            gap = max(0, bucket["required"] - bucket["filled"])
            pct = round(bucket["filled"] / bucket["required"] * 100, 1) if bucket["required"] else 100
            rows.append([name, bucket["required"], bucket["filled"], gap, pct])
        return header, rows
    if kind == "conflicts":
        header = ["Severity", "Type", "Date", "Brand", "Process", "Employee", "Description", "Suggestion", "Status"]
        stmt = select(ScheduleConflict).where(ScheduleConflict.roster_id == roster.id)
        if brand_id:
            stmt = stmt.where(ScheduleConflict.brand_id == brand_id)
        rows = []
        for conflict in db.scalars(stmt.order_by(ScheduleConflict.severity, ScheduleConflict.work_date)).all():
            employee = db.get(Employee, conflict.employee_id) if conflict.employee_id else None
            if pod_id and employee and employee.pod_id != pod_id:
                continue
            brand = db.get(Brand, conflict.brand_id) if conflict.brand_id else None
            process = db.get(Process, conflict.process_id) if conflict.process_id else None
            rows.append(
                [
                    conflict.severity,
                    conflict.conflict_type,
                    conflict.work_date.isoformat() if conflict.work_date else "",
                    brand.name if brand else "",
                    process.name if process else "",
                    employee.full_name if employee else "",
                    conflict.description,
                    conflict.suggestion,
                    conflict.resolution_status,
                ]
            )
        return header, rows
    return ["Message"], [["Unknown report."]]


@router.get("/reports/{kind}")
def report_json(
    kind: str,
    db: Session = Depends(get_db),
    year: int | None = None,
    month: int | None = None,
    brand_id: int | None = None,
    pod_id: int | None = None,
) -> dict:
    today = date.today()
    header, rows = _report_rows(db, kind, year or today.year, month or today.month, brand_id, pod_id)
    return {"columns": header, "rows": rows, "total": len(rows)}


@router.get("/reports/{kind}/export")
def report_export(
    kind: str,
    db: Session = Depends(get_db),
    year: int | None = None,
    month: int | None = None,
    brand_id: int | None = None,
    pod_id: int | None = None,
    file_format: str = Query("csv", alias="format"),
) -> Response:
    today = date.today()
    year = year or today.year
    month = month or today.month
    header, rows = _report_rows(db, kind, year, month, brand_id, pod_id)
    filename = f"smart-roster-{kind}-{year}-{month:02d}"
    if file_format == "xlsx":
        book = Workbook()
        sheet = book.active
        sheet.title = kind[:31]
        sheet.append(header)
        for row in rows:
            sheet.append(row)
        buffer = io.BytesIO()
        book.save(buffer)
        return Response(
            content=buffer.getvalue(),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": f'attachment; filename="{filename}.xlsx"'},
        )
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    return Response(
        content="\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}.csv"'},
    )
