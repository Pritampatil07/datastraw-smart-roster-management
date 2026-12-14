"""Internally consistent demo data for Northwind Commerce Ops.

The staffing pattern matches the assessment brief:
- 20 brands have one primary employee who handles every process on that brand.
- 5 brands have two employees.
- Pair partners are secondary backups, so a weekly off or leave can still be covered.
- Weekly offs are not uniformly Sunday. Every-day processes are what force weekend work.
"""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.audit import audit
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
    Pod,
    Process,
    Roster,
    RosterEntry,
    ScheduleConflict,
    WeeklyOff,
)
from app.services.coverage import default_settings
from app.services.roster import generate_roster

PEOPLE = [
    ("Aarav Mehta", "Pod Lead"),
    ("Ishaan Verma", "Brand Specialist"),
    ("Sara Qureshi", "Brand Specialist"),
    ("Neel Kulkarni", "Brand Specialist"),
    ("Anika Rao", "Brand Specialist"),
    ("Dev Malhotra", "Brand Specialist"),
    ("Diya Kapoor", "Pod Lead"),
    ("Rahul Menon", "Brand Specialist"),
    ("Priya Nair", "Brand Specialist"),
    ("Arjun Sethi", "Brand Specialist"),
    ("Leela Thomas", "Brand Specialist"),
    ("Vikram Joshi", "Brand Specialist"),
    ("Kabir Shah", "Pod Lead"),
    ("Myra Banerjee", "Brand Specialist"),
    ("Aditya Rao", "Brand Specialist"),
    ("Sana Iqbal", "Brand Specialist"),
    ("Harsh Vardhan", "Brand Specialist"),
    ("Tara Krishnan", "Brand Specialist"),
    ("Meera Iyer", "Pod Lead"),
    ("Nikhil Reddy", "Brand Specialist"),
    ("Pooja Bansal", "Process Specialist"),
    ("Farhan Ali", "Process Specialist"),
    ("Ritika Ghosh", "Process Specialist"),
    ("Yash Patel", "Process Specialist"),
    ("Rohan Desai", "Pod Lead"),
    ("Aisha Khan", "Process Specialist"),
    ("Kunal Dixit", "Process Specialist"),
    ("Sneha Pillai", "Process Specialist"),
    ("Imran Sheikh", "Process Specialist"),
    ("Lavanya Rao", "Process Specialist"),
]

BRANDS = [
    ("Northline Apparel", "NLN", "Direct-to-consumer apparel with Sunday dispatch."),
    ("Harbor Home", "HBH", "Home goods catalogue and replacement orders."),
    ("Velora Beauty", "VLB", "Beauty retail with a brand-specific inventory freeze."),
    ("Pebble & Pine", "PBP", "Outdoor living products shipped across the week."),
    ("Kite & Co", "KITE", "Youth apparel with a high ticket volume."),
    ("Marlow Goods", "MLG", "General merchandise and courier escalations."),
    ("Sable Studio", "SBL", "Design-led accessories."),
    ("Finch Outdoor", "FNO", "Camping equipment with seven-day dispatch."),
    ("Copperlane", "CPR", "Kitchenware, weekday customer care."),
    ("Aster Pantry", "AST", "Grocery marketplace seller, weekday coverage."),
    ("Brightloom Kids", "BLK", "Children's products, weekday support."),
    ("Oak & Ember", "OAK", "Furniture brand with planned weekday callbacks."),
    ("Nimbus Audio", "NIM", "Audio equipment and retention saves."),
    ("Fieldnote Paper", "FLD", "Stationery with a custom mid-week closure."),
    ("Solace Skincare", "SOL", "Skincare subscriptions and retention."),
    ("Rivermark", "RIV", "Apparel outlet and win-back campaigns."),
    ("Cinder Coffee", "CIN", "Coffee subscriptions on a custom weekday pattern."),
    ("Halcyon Travel", "HAL", "Travel kits and post-purchase retention."),
    ("Moss & Birch", "MOB", "Home fragrance, retention plus support."),
    ("Quill & Thread", "QLT", "Craft supplies and repeat-purchase care."),
    ("Lumen Labs", "LMN", "Multi-resource electronics brand."),
    ("Arca Fitness", "ARC", "Multi-resource fitness brand. Friday needs two people."),
    ("Vanta Electronics", "VAN", "Multi-resource brand whose support desk needs two people."),
    ("Willow & Rye", "WIL", "Multi-resource lifestyle brand with Sunday retention."),
    ("Summit Supply", "SUM", "Multi-resource industrial supply, including quality audit."),
]

PROCESSES = [
    ("CS", "Customer Support", "Inbound customer conversations and order questions."),
    ("ACC", "Abandoned Cart Conversion", "Follow-up on high-intent carts that did not check out."),
    ("NDR", "Non-Delivery Report", "Courier exceptions and reattempt coordination."),
    ("RET", "Retention", "Subscription saves, repeat purchase, and win-back."),
    ("QA", "Quality Audit", "Sample checks on fulfilled orders before dispatch."),
]

PODS = [
    ("Northstar", "Apparel and home brands that need weekend non-delivery cover."),
    ("Harbor", "Weekday lifestyle and grocery brands."),
    ("Meridian", "Retention brands with one custom calendar."),
    ("Apex", "Remaining dedicated brands plus shared fitness and electronics cover."),
    ("Lumen", "Multi-resource brands managed by paired specialists."),
]


def reset_demo_data(db: Session, *, actor: str = "Operations Manager", generate: bool = True) -> dict:
    from app.models import AuditLog

    for model in (
        ScheduleConflict,
        RosterEntry,
        Roster,
        AuditLog,
        Availability,
        LeaveRequest,
        WeeklyOff,
        HolidayTarget,
        Holiday,
        OperatingRule,
        Assignment,
        EmployeeSkill,
    ):
        db.execute(delete(model))
    from app.models import Pod as PodModel

    db.execute(PodModel.__table__.update().values(pod_lead_id=None))
    db.flush()
    db.execute(delete(Employee))
    db.execute(delete(PodModel))
    db.execute(delete(Brand))
    db.execute(delete(Process))
    db.execute(delete(AppSetting))
    db.commit()

    processes = {}
    for code, name, description in PROCESSES:
        row = Process(code=code, name=name, description=description, status="ACTIVE")
        db.add(row)
        db.flush()
        processes[code] = row

    brands = []
    for name, code, description in BRANDS:
        row = Brand(name=name, code=code, description=description, status="ACTIVE")
        db.add(row)
        db.flush()
        brands.append(row)

    pods = []
    for name, description in PODS:
        row = Pod(name=name, description=description)
        db.add(row)
        db.flush()
        pods.append(row)

    pod_for_index = []
    for index in range(30):
        if index < 6:
            pod_for_index.append(pods[0])
        elif index < 12:
            pod_for_index.append(pods[1])
        elif index < 18:
            pod_for_index.append(pods[2])
        elif index < 24:
            pod_for_index.append(pods[3])
        else:
            pod_for_index.append(pods[4])

    employees = []
    for index, (full_name, designation) in enumerate(PEOPLE):
        slug = full_name.lower().replace(" ", ".")
        employee = Employee(
            employee_code=f"SR-{index + 1:03d}",
            full_name=full_name,
            email=f"{slug}@northwind-ops.example",
            phone=None if index % 5 == 0 else f"+91 90000 {index + 1:05d}",
            designation=designation,
            pod_id=pod_for_index[index].id,
            employment_status="ACTIVE",
            joining_date=date(2023, 4, 1) + timedelta(days=index * 19),
        )
        db.add(employee)
        db.flush()
        employees.append(employee)

    lead_indexes = [0, 6, 12, 18, 24]
    for pod, lead_index in zip(pods, lead_indexes):
        pod.pod_lead_id = employees[lead_index].id

    def brand_processes(brand_index: int) -> list[str]:
        if brand_index < 8:
            return ["CS", "ACC", "NDR"]
        if brand_index < 12:
            return ["CS", "ACC"]
        if brand_index == 13:
            return ["CS", "RET"]
        if brand_index < 20:
            return ["CS", "RET"]
        return []

    # index 13 Fieldnote uses a custom CS calendar. It is inside the RET group.
    single_process = {index: brand_processes(index) for index in range(20)}
    single_process[13] = ["CS", "RET"]

    multi = {
        20: ["CS", "ACC"],
        21: ["CS"],
        22: ["CS", "NDR"],
        23: ["CS", "RET"],
        24: ["CS", "ACC", "NDR", "QA"],
    }
    multi_employees = {
        20: (24, 25),
        21: (26, 27),
        22: (22, 23),
        23: (20, 21),
        24: (28, 29),
    }

    seen_skills: set[tuple[int, int]] = set()

    def add_skill(employee_id: int, code: str) -> None:
        key = (employee_id, processes[code].id)
        if key in seen_skills:
            return
        seen_skills.add(key)
        db.add(EmployeeSkill(employee_id=employee_id, process_id=processes[code].id))

    def add_assignment(employee_index: int, brand_index: int, code: str, primary: bool, note: str) -> None:
        add_skill(employees[employee_index].id, code)
        db.add(
            Assignment(
                employee_id=employees[employee_index].id,
                brand_id=brands[brand_index].id,
                process_id=processes[code].id,
                effective_from=date(2026, 1, 1),
                is_primary=primary,
                assignment_status="ACTIVE",
                notes=note,
            )
        )

    def add_rule(brand_index: int, code: str, mode: str, min_staff: int = 1, days: list[int] | None = None, weekday_min: dict | None = None, notes: str = "") -> None:
        db.add(
            OperatingRule(
                brand_id=brands[brand_index].id,
                process_id=processes[code].id,
                operating_mode=mode,
                working_days=days or [],
                exclude_holidays=True,
                min_staff=min_staff,
                weekday_min_staff=weekday_min or {},
                effective_from=date(2026, 1, 1),
                notes=notes,
            )
        )

    for index in range(20):
        for code in single_process[index]:
            if code == "NDR":
                mode = "EVERY_DAY"
                note = "Dispatch exceptions run every day, including public holidays."
            elif code == "RET":
                mode = "EXCLUDE_PUBLIC_HOLIDAYS"
                note = "Retention runs every calendar day except public holidays."
            elif index == 13 and code == "CS":
                mode = "CUSTOM"
                note = "Fieldnote closes customer support on Wednesday."
            elif index == 16 and code == "CS":
                mode = "CUSTOM"
                note = "Cinder Coffee support runs Monday, Tuesday, Thursday, and Friday."
            else:
                mode = "WEEKDAYS_ONLY"
                note = "Operates Monday to Friday and closes on public holidays."
            days = None
            if index == 13 and code == "CS":
                days = [0, 1, 3, 4]
                mode = "CUSTOM"
            if index == 16 and code == "CS":
                days = [0, 1, 3, 4]
                mode = "CUSTOM"
            add_rule(index, code, mode, days=days, notes=note)
            add_assignment(index, index, code, True, "Primary owner for this brand.")

    # Mutual backups inside each dedicated pair, so a weekly off has a real cover.
    for left in range(0, 20, 2):
        right = left + 1
        for code in single_process[left]:
            add_assignment(right, left, code, False, "Backup for the paired brand.")
        for code in single_process[right]:
            add_assignment(left, right, code, False, "Backup for the paired brand.")

    for brand_index, codes in multi.items():
        first, second = multi_employees[brand_index]
        for code in codes:
            if code == "NDR":
                mode = "EVERY_DAY"
                note = "Seven-day non-delivery cover shared by two people."
                min_staff = 1
                weekday_min = None
            elif code == "RET":
                mode = "EXCLUDE_PUBLIC_HOLIDAYS"
                note = "Shared retention desk, closed only on public holidays."
                min_staff = 1
                weekday_min = None
            elif code == "QA":
                mode = "WEEKDAYS_ONLY"
                note = "Quality audit sample on weekdays."
                min_staff = 1
                weekday_min = None
            else:
                mode = "WEEKDAYS_ONLY"
                note = "Shared weekday desk."
                min_staff = 2 if brand_index == 22 and code == "CS" else 1
                weekday_min = {"4": 2} if brand_index == 21 and code == "CS" else None
            add_rule(brand_index, code, mode, min_staff=min_staff, weekday_min=weekday_min, notes=note)
            add_assignment(first, brand_index, code, True, "Primary on the shared desk.")
            add_assignment(second, brand_index, code, code != "CS" or brand_index == 22, "Partner on the shared desk.")

    # Weekly offs. Monday=0. Dedicated every-day brands take a midweek off so Sunday dispatch still has the owner.
    early_offs = [0, 1, 2, 3, 0, 1, 2, 3]
    for index, weekday in enumerate(early_offs):
        db.add(WeeklyOff(employee_id=employees[index].id, weekday=weekday, effective_from=date(2026, 1, 1)))
    for index in range(8, 12):
        db.add(WeeklyOff(employee_id=employees[index].id, weekday=6, effective_from=date(2026, 1, 1)))
    later_offs = [0, 1, 2, 3, 4, 0, 1, 2]
    for offset, weekday in enumerate(later_offs):
        db.add(WeeklyOff(employee_id=employees[12 + offset].id, weekday=weekday, effective_from=date(2026, 1, 1)))
    # Multi-resource partners take different days.
    multi_offs = {
        20: 5,
        21: 6,
        22: 5,
        23: 6,
        24: 2,
        25: 3,
        26: 6,
        27: 0,
        28: 0,
        29: 1,
    }
    for index, weekday in multi_offs.items():
        db.add(WeeklyOff(employee_id=employees[index].id, weekday=weekday, effective_from=date(2026, 1, 1)))

    db.add(
        LeaveRequest(
            employee_id=employees[4].id,
            start_date=date(2026, 12, 16),
            end_date=date(2026, 12, 18),
            leave_type="ANNUAL",
            approval_status="APPROVED",
            reason="Family travel. Dev Malhotra covers Kite & Co.",
        )
    )
    db.add(
        LeaveRequest(
            employee_id=employees[8].id,
            start_date=date(2026, 12, 2),
            end_date=date(2026, 12, 3),
            leave_type="SICK",
            approval_status="APPROVED",
            reason="Recovering from a fever. Arjun Sethi covers Copperlane.",
        )
    )
    db.add(
        LeaveRequest(
            employee_id=employees[11].id,
            start_date=date(2026, 12, 28),
            end_date=date(2026, 12, 30),
            leave_type="ANNUAL",
            approval_status="PENDING",
            reason="Year-end travel. Not yet approved, so the roster still schedules Vikram.",
        )
    )
    db.add(
        LeaveRequest(
            employee_id=employees[3].id,
            start_date=date(2026, 12, 21),
            end_date=date(2026, 12, 22),
            leave_type="ANNUAL",
            approval_status="REJECTED",
            reason="Overlaps a product launch. Request declined.",
        )
    )
    db.add(
        Availability(
            employee_id=employees[10].id,
            availability_date=date(2026, 12, 18),
            availability_status="COMP_OFF",
            reason="Comp-off for Sunday retention cover in November.",
        )
    )

    christmas = Holiday(
        holiday_date=date(2026, 12, 25),
        name="Christmas Day",
        scope="GLOBAL",
        notes="Company-wide public holiday. Every-day non-delivery desks still operate.",
    )
    db.add(christmas)
    db.flush()
    new_year = Holiday(holiday_date=date(2027, 1, 1), name="New Year's Day", scope="GLOBAL", notes="Company-wide.")
    republic = Holiday(holiday_date=date(2027, 1, 26), name="Republic Day", scope="GLOBAL", notes="Company-wide.")
    velora_freeze = Holiday(
        holiday_date=date(2026, 12, 24),
        name="Velora inventory freeze",
        scope="BRAND",
        notes="Velora Beauty closes support and cart conversion. Non-delivery still runs.",
    )
    db.add_all([new_year, republic, velora_freeze])
    db.flush()
    db.add(HolidayTarget(holiday_id=velora_freeze.id, brand_id=brands[2].id))

    for key, value in default_settings().items():
        db.add(AppSetting(key=key, value={"value": value}))

    audit(
        db,
        entity="demo",
        entity_id="seed",
        action="reset",
        new_values={"employees": 30, "brands": 25, "pods": 5},
        changed_by=actor,
    )
    db.commit()

    roster_id = None
    if generate:
        today = date.today()
        roster = generate_roster(db, year=today.year, month=today.month, generated_by=actor, engine="greedy")
        roster_id = roster.id
    return {
        "employees": len(employees),
        "brands": len(brands),
        "processes": len(processes),
        "pods": len(pods),
        "roster_id": roster_id,
    }
