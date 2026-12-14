"""Relational model for workforce rostering.

Employees belong to pods. An assignment grants an employee the right to cover
one process at one brand between two dates. Operating rules say when that
brand/process needs coverage. Roster entries are the dated result.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def pk() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class Pod(Base, TimestampMixin):
    __tablename__ = "pods"

    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    pod_lead_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employees.id", use_alter=True, name="fk_pods_pod_lead_id"))

    lead: Mapped["Employee | None"] = relationship(foreign_keys=[pod_lead_id], post_update=True)
    employees: Mapped[list["Employee"]] = relationship(
        back_populates="pod", foreign_keys="Employee.pod_id"
    )


class Employee(Base, TimestampMixin):
    __tablename__ = "employees"
    __table_args__ = (
        CheckConstraint(
            "employment_status IN ('ACTIVE', 'INACTIVE', 'ON_LEAVE')",
            name="ck_employees_status",
        ),
    )

    id: Mapped[int] = pk()
    employee_code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(Text, nullable=False)
    email: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    phone: Mapped[str | None] = mapped_column(Text)
    designation: Mapped[str] = mapped_column(Text, nullable=False)
    pod_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("pods.id"), index=True)
    employment_status: Mapped[str] = mapped_column(Text, nullable=False, default="ACTIVE")
    joining_date: Mapped[date] = mapped_column(Date, nullable=False)

    pod: Mapped[Pod | None] = relationship(back_populates="employees", foreign_keys=[pod_id])
    skills: Mapped[list["EmployeeSkill"]] = relationship(back_populates="employee", cascade="all, delete-orphan")
    assignments: Mapped[list["Assignment"]] = relationship(back_populates="employee")


class EmployeeSkill(Base):
    __tablename__ = "employee_skills"

    employee_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("employees.id", ondelete="CASCADE"), primary_key=True
    )
    process_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("processes.id", ondelete="RESTRICT"), primary_key=True, index=True
    )

    employee: Mapped[Employee] = relationship(back_populates="skills")
    process: Mapped["Process"] = relationship()


class Brand(Base, TimestampMixin):
    __tablename__ = "brands"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_brands_status"),
    )

    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="ACTIVE")


class Process(Base, TimestampMixin):
    __tablename__ = "processes"
    __table_args__ = (
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_processes_status"),
    )

    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    code: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(Text, nullable=False, default="ACTIVE")


class Assignment(Base, TimestampMixin):
    __tablename__ = "assignments"
    __table_args__ = (
        CheckConstraint(
            "assignment_status IN ('ACTIVE', 'ENDED')",
            name="ck_assignments_status",
        ),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_assignments_dates"),
        Index(
            "uq_assignments_active_triple",
            "employee_id",
            "brand_id",
            "process_id",
            unique=True,
            postgresql_where=text("assignment_status = 'ACTIVE'"),
        ),
        Index("ix_assignments_brand_process", "brand_id", "process_id"),
    )

    id: Mapped[int] = pk()
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), nullable=False, index=True)
    brand_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("brands.id"), nullable=False, index=True)
    process_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("processes.id"), nullable=False, index=True)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    assignment_status: Mapped[str] = mapped_column(Text, nullable=False, default="ACTIVE")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    employee: Mapped[Employee] = relationship(back_populates="assignments")
    brand: Mapped[Brand] = relationship()
    process: Mapped[Process] = relationship()


class OperatingRule(Base, TimestampMixin):
    __tablename__ = "operating_rules"
    __table_args__ = (
        CheckConstraint(
            "operating_mode IN ('EVERY_DAY', 'EXCLUDE_PUBLIC_HOLIDAYS', 'WEEKDAYS_ONLY', 'CUSTOM')",
            name="ck_operating_mode",
        ),
        CheckConstraint("min_staff >= 1", name="ck_operating_min_staff"),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_operating_dates"),
        Index("ix_operating_rules_brand_process", "brand_id", "process_id"),
    )

    id: Mapped[int] = pk()
    brand_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("brands.id"), nullable=False)
    process_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("processes.id"), nullable=False)
    operating_mode: Mapped[str] = mapped_column(Text, nullable=False)
    working_days: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    exclude_holidays: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    min_staff: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    weekday_min_staff: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    brand: Mapped[Brand] = relationship()
    process: Mapped[Process] = relationship()


class WeeklyOff(Base, TimestampMixin):
    __tablename__ = "weekly_offs"
    __table_args__ = (
        UniqueConstraint("employee_id", "weekday", name="uq_weekly_off_employee_weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="ck_weekly_off_weekday"),
        CheckConstraint("effective_to IS NULL OR effective_to >= effective_from", name="ck_weekly_off_dates"),
    )

    id: Mapped[int] = pk()
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), nullable=False, index=True)
    weekday: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date)


class Availability(Base, TimestampMixin):
    __tablename__ = "availability"
    __table_args__ = (
        UniqueConstraint("employee_id", "availability_date", name="uq_availability_employee_date"),
        CheckConstraint(
            "availability_status IN ('AVAILABLE', 'UNAVAILABLE', 'COMP_OFF')",
            name="ck_availability_status",
        ),
    )

    id: Mapped[int] = pk()
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), nullable=False, index=True)
    availability_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    availability_status: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")


class LeaveRequest(Base, TimestampMixin):
    __tablename__ = "leave_requests"
    __table_args__ = (
        CheckConstraint("end_date >= start_date", name="ck_leave_dates"),
        CheckConstraint(
            "leave_type IN ('ANNUAL', 'SICK', 'COMP_OFF', 'UNPAID', 'OTHER')",
            name="ck_leave_type",
        ),
        CheckConstraint(
            "approval_status IN ('PENDING', 'APPROVED', 'REJECTED')",
            name="ck_leave_status",
        ),
        Index("ix_leave_employee_dates", "employee_id", "start_date", "end_date"),
    )

    id: Mapped[int] = pk()
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    leave_type: Mapped[str] = mapped_column(Text, nullable=False)
    approval_status: Mapped[str] = mapped_column(Text, nullable=False, default="PENDING")
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Holiday(Base, TimestampMixin):
    __tablename__ = "holidays"
    __table_args__ = (
        CheckConstraint("scope IN ('GLOBAL', 'BRAND', 'PROCESS')", name="ck_holiday_scope"),
    )

    id: Mapped[int] = pk()
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(Text, nullable=False, default="GLOBAL")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")

    targets: Mapped[list["HolidayTarget"]] = relationship(back_populates="holiday", cascade="all, delete-orphan")


class HolidayTarget(Base):
    __tablename__ = "holiday_targets"

    id: Mapped[int] = pk()
    holiday_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("holidays.id", ondelete="CASCADE"), nullable=False, index=True
    )
    brand_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("brands.id"), index=True)
    process_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("processes.id"), index=True)

    holiday: Mapped[Holiday] = relationship(back_populates="targets")


class Roster(Base, TimestampMixin):
    __tablename__ = "rosters"
    __table_args__ = (
        UniqueConstraint("year", "month", name="uq_roster_month"),
        CheckConstraint("month BETWEEN 1 AND 12", name="ck_roster_month"),
        CheckConstraint("status IN ('DRAFT', 'PUBLISHED')", name="ck_roster_status"),
    )

    id: Mapped[int] = pk()
    month: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    year: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="DRAFT")
    generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    generated_by: Mapped[str] = mapped_column(Text, nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    solver_engine: Mapped[str] = mapped_column(Text, nullable=False, default="")
    solver_status: Mapped[str] = mapped_column(Text, nullable=False, default="")
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    stats: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class RosterEntry(Base, TimestampMixin):
    __tablename__ = "roster_entries"
    __table_args__ = (
        UniqueConstraint(
            "roster_id",
            "employee_id",
            "work_date",
            "brand_id",
            "process_id",
            name="uq_roster_entry_slot_employee",
        ),
        CheckConstraint("status IN ('WORKING')", name="ck_roster_entry_status"),
        CheckConstraint("assignment_source IN ('GENERATED', 'MANUAL')", name="ck_roster_entry_source"),
        Index("ix_roster_entries_roster_date", "roster_id", "work_date"),
        Index("ix_roster_entries_employee_date", "employee_id", "work_date"),
    )

    id: Mapped[int] = pk()
    roster_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rosters.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("employees.id"), nullable=False)
    work_date: Mapped[date] = mapped_column(Date, nullable=False)
    brand_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("brands.id"), nullable=False, index=True)
    process_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("processes.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, default="WORKING")
    assignment_source: Mapped[str] = mapped_column(Text, nullable=False, default="GENERATED")
    locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")


class ScheduleConflict(Base):
    __tablename__ = "schedule_conflicts"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('CRITICAL', 'WARNING', 'INFO')",
            name="ck_conflict_severity",
        ),
        CheckConstraint(
            "resolution_status IN ('OPEN', 'RESOLVED')",
            name="ck_conflict_resolution",
        ),
        Index("ix_conflicts_roster_status", "roster_id", "resolution_status"),
        Index("ix_conflicts_fingerprint", "roster_id", "fingerprint"),
    )

    id: Mapped[int] = pk()
    roster_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("rosters.id", ondelete="CASCADE"), nullable=False
    )
    employee_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("employees.id"), index=True)
    brand_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("brands.id"), index=True)
    process_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("processes.id"), index=True)
    work_date: Mapped[date | None] = mapped_column(Date, index=True)
    conflict_type: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    suggestion: Mapped[str] = mapped_column(Text, nullable=False, default="")
    suggestions: Mapped[list] = mapped_column(JSONB, nullable=False, default=list)
    fingerprint: Mapped[str] = mapped_column(Text, nullable=False)
    resolution_status: Mapped[str] = mapped_column(Text, nullable=False, default="OPEN")
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (Index("ix_audit_entity", "entity", "entity_id"),)

    id: Mapped[int] = pk()
    entity: Mapped[str] = mapped_column(Text, nullable=False)
    entity_id: Mapped[str] = mapped_column(Text, nullable=False, default="")
    action: Mapped[str] = mapped_column(Text, nullable=False)
    old_values: Mapped[dict | None] = mapped_column(JSONB)
    new_values: Mapped[dict | None] = mapped_column(JSONB)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )
    changed_by: Mapped[str] = mapped_column(Text, nullable=False, default="system")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
