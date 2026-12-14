from datetime import date

from pydantic import BaseModel, EmailStr, Field


class EmployeeIn(BaseModel):
    employee_code: str = Field(min_length=2, max_length=32)
    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: str | None = None
    designation: str = Field(min_length=2, max_length=80)
    pod_id: int
    employment_status: str = "ACTIVE"
    joining_date: date
    skills: list[str] = []


class EmployeeUpdate(BaseModel):
    full_name: str | None = None
    email: EmailStr | None = None
    phone: str | None = None
    designation: str | None = None
    pod_id: int | None = None
    employment_status: str | None = None
    joining_date: date | None = None
    skills: list[str] | None = None


class BrandIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=12)
    description: str = ""
    status: str = "ACTIVE"


class ProcessIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=2, max_length=12)
    description: str = ""
    status: str = "ACTIVE"


class PodIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str = ""
    pod_lead_id: int | None = None


class AssignmentIn(BaseModel):
    employee_id: int
    brand_id: int
    process_id: int
    effective_from: date
    effective_to: date | None = None
    is_primary: bool = False
    notes: str = ""


class AssignmentUpdate(BaseModel):
    effective_from: date | None = None
    effective_to: date | None = None
    is_primary: bool | None = None
    assignment_status: str | None = None
    notes: str | None = None


class OperatingRuleIn(BaseModel):
    brand_id: int
    process_id: int
    operating_mode: str
    working_days: list[int] = []
    exclude_holidays: bool = True
    min_staff: int = Field(ge=1, le=20)
    weekday_min_staff: dict[str, int] = {}
    effective_from: date
    effective_to: date | None = None
    notes: str = ""


class WeeklyOffIn(BaseModel):
    employee_id: int
    weekday: int = Field(ge=0, le=6)
    effective_from: date
    effective_to: date | None = None


class AvailabilityIn(BaseModel):
    employee_id: int
    availability_date: date
    availability_status: str
    reason: str = ""


class LeaveIn(BaseModel):
    employee_id: int
    start_date: date
    end_date: date
    leave_type: str
    reason: str = ""
    approval_status: str = "PENDING"


class LeaveDecision(BaseModel):
    approval_status: str
    reason: str | None = None


class HolidayIn(BaseModel):
    holiday_date: date
    name: str = Field(min_length=2, max_length=120)
    scope: str = "GLOBAL"
    notes: str = ""
    brand_ids: list[int] = []
    process_ids: list[int] = []


class GenerateIn(BaseModel):
    year: int
    month: int = Field(ge=1, le=12)
    engine: str = "auto"


class PlaceIn(BaseModel):
    employee_id: int
    brand_id: int
    process_id: int
    work_date: date
    locked: bool = True
    notes: str = ""
    create_assignment_if_needed: bool = False


class ScenarioIn(BaseModel):
    year: int | None = None
    month: int | None = None
    brand_code: str | None = None
    work_date: date | None = None


class SettingIn(BaseModel):
    max_brands_per_day: int = Field(ge=1, le=6)
    max_consecutive_days: int = Field(ge=3, le=14)
    solver_time_limit_seconds: int = Field(ge=1, le=30)
    organization_name: str = Field(min_length=2, max_length=80)
    solver_engine: str = "auto"


class ConfirmIn(BaseModel):
    confirm: bool = False
