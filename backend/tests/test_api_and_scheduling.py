"""Coverage rules, roster generation, and the absence scenario."""

from datetime import date

from app.database import SessionLocal
from app.models import Roster
from sqlalchemy import select


def _world(client, *, mode="WEEKDAYS_ONLY", min_staff=1, weekday_min=None, offs=(6, 6)):
    pod = client.post("/api/v1/pods", json={"name": "Test Pod", "description": "Test"}).json()
    process = client.post(
        "/api/v1/processes",
        json={"name": "Customer Support", "code": "CS", "description": "Support"},
    ).json()
    brand = client.post(
        "/api/v1/brands",
        json={"name": "Northline", "code": "NLN", "description": "Test brand"},
    ).json()
    people = []
    for index, name in enumerate(("Aarav Mehta", "Ishaan Verma")):
        employee = client.post(
            "/api/v1/employees",
            json={
                "employee_code": f"T-{index+1}",
                "full_name": name,
                "email": f"person{index}@example.com",
                "designation": "Specialist",
                "pod_id": pod["id"],
                "joining_date": "2024-01-01",
                "skills": ["CS"],
            },
        )
        assert employee.status_code == 201, employee.text
        people.append(employee.json())
        client.post(
            "/api/v1/assignments",
            json={
                "employee_id": people[-1]["id"],
                "brand_id": brand["id"],
                "process_id": process["id"],
                "effective_from": "2026-01-01",
                "is_primary": index == 0,
            },
        )
        client.post(
            "/api/v1/weekly-offs",
            json={"employee_id": people[-1]["id"], "weekday": offs[index], "effective_from": "2026-01-01"},
        )
    rule = client.post(
        "/api/v1/operating-rules",
        json={
            "brand_id": brand["id"],
            "process_id": process["id"],
            "operating_mode": mode,
            "working_days": [0, 1, 3, 4] if mode == "CUSTOM" else [],
            "min_staff": min_staff,
            "weekday_min_staff": weekday_min or {},
            "effective_from": "2026-01-01",
        },
    )
    assert rule.status_code == 201, rule.text
    return {"pod": pod, "process": process, "brand": brand, "people": people}


def _generate(client, engine="greedy", month=3, year=2026):
    response = client.post("/api/v1/rosters/generate", json={"year": year, "month": month, "engine": engine})
    assert response.status_code == 200, response.text
    return response.json()["roster"]


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_employee_and_brand_crud(client):
    pod = client.post("/api/v1/pods", json={"name": "Harbor", "description": "Pod"}).json()
    created = client.post(
        "/api/v1/employees",
        json={
            "employee_code": "SR-900",
            "full_name": "Test Person",
            "email": "test.person@example.com",
            "designation": "Specialist",
            "pod_id": pod["id"],
            "joining_date": "2025-05-01",
            "skills": [],
        },
    )
    assert created.status_code == 201
    employee_id = created.json()["id"]
    listed = client.get("/api/v1/employees", params={"search": "Test Person", "pod_id": pod["id"]})
    assert listed.json()["total"] == 1
    updated = client.patch(f"/api/v1/employees/{employee_id}", json={"designation": "Pod Lead"})
    assert updated.json()["designation"] == "Pod Lead"
    missing = client.post(
        "/api/v1/employees",
        json={
            "employee_code": "SR-900",
            "full_name": "Duplicate",
            "email": "other@example.com",
            "designation": "Specialist",
            "pod_id": pod["id"],
            "joining_date": "2025-05-01",
        },
    )
    assert missing.status_code == 409
    deactivated = client.post(f"/api/v1/employees/{employee_id}/deactivate", json={"confirm": True})
    assert deactivated.json()["employment_status"] == "INACTIVE"
    brand = client.post("/api/v1/brands", json={"name": "Velora", "code": "VLB", "description": "Beauty"}).json()
    assert client.patch(f"/api/v1/brands/{brand['id']}", json={"name": "Velora Beauty", "code": "VLB", "description": "Beauty", "status": "ACTIVE"}).json()["name"] == "Velora Beauty"


def test_duplicate_assignment_rejected(client):
    world = _world(client)
    again = client.post(
        "/api/v1/assignments",
        json={
            "employee_id": world["people"][0]["id"],
            "brand_id": world["brand"]["id"],
            "process_id": world["process"]["id"],
            "effective_from": "2026-02-01",
            "is_primary": True,
        },
    )
    assert again.status_code == 409


def test_weekdays_skip_sunday_and_holiday(client):
    world = _world(client, mode="WEEKDAYS_ONLY")
    client.post(
        "/api/v1/holidays",
        json={"holiday_date": "2026-03-06", "name": "Test holiday", "scope": "GLOBAL"},
    )
    roster = _generate(client)
    grid = client.get(f"/api/v1/rosters/{roster['id']}/grid").json()
    by_date = {}
    for cell in grid["rows"][0]["cells"]:
        by_date[cell["date"]] = cell
    assert by_date["2026-03-01"]["display_status"] == "WEEKLY_OFF"
    assert by_date["2026-03-04"]["display_status"] == "WORKING"
    assert by_date["2026-03-06"]["display_status"] == "PUBLIC_HOLIDAY"
    assert roster["stats"]["coverage_complete"] is True


def test_every_day_includes_sunday_and_holiday(client):
    _world(client, mode="EVERY_DAY", offs=(0, 1))
    client.post("/api/v1/holidays", json={"holiday_date": "2026-03-06", "name": "Test holiday", "scope": "GLOBAL"})
    roster = _generate(client)
    entries = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-01"}).json()
    holiday_entries = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-06"}).json()
    assert entries["total"] == 1
    assert holiday_entries["total"] == 1
    assert roster["stats"]["unfilled_slots"] == 0


def test_exclude_holidays_works_sunday_not_holiday(client):
    _world(client, mode="EXCLUDE_PUBLIC_HOLIDAYS", offs=(2, 3))
    client.post("/api/v1/holidays", json={"holiday_date": "2026-03-06", "name": "Test holiday", "scope": "GLOBAL"})
    roster = _generate(client)
    sunday = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-01"}).json()
    holiday = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-06"}).json()
    assert sunday["total"] == 1
    assert holiday["total"] == 0
    assert roster["stats"]["unfilled_slots"] == 0


def test_approved_leave_and_weekly_off_are_not_scheduled(client):
    world = _world(client)
    primary = world["people"][0]["id"]
    client.post(
        "/api/v1/leaves",
        json={
            "employee_id": primary,
            "start_date": "2026-03-03",
            "end_date": "2026-03-03",
            "leave_type": "ANNUAL",
            "approval_status": "APPROVED",
            "reason": "Away",
        },
    )
    roster = _generate(client)
    tuesday = client.get(
        f"/api/v1/rosters/{roster['id']}/entries",
        params={"work_date": "2026-03-03", "employee_id": primary},
    ).json()
    assert tuesday["total"] == 0
    backup = client.get(
        f"/api/v1/rosters/{roster['id']}/entries",
        params={"work_date": "2026-03-03", "employee_id": world["people"][1]["id"]},
    ).json()
    assert backup["total"] == 1
    assert roster["stats"]["coverage_complete"] is True


def test_pending_leave_does_not_block_scheduling(client):
    world = _world(client)
    client.post(
        "/api/v1/leaves",
        json={
            "employee_id": world["people"][0]["id"],
            "start_date": "2026-03-04",
            "end_date": "2026-03-04",
            "leave_type": "ANNUAL",
            "approval_status": "PENDING",
            "reason": "Not approved",
        },
    )
    roster = _generate(client)
    entries = client.get(
        f"/api/v1/rosters/{roster['id']}/entries",
        params={"work_date": "2026-03-04", "employee_id": world["people"][0]["id"]},
    ).json()
    assert entries["total"] == 1
    conflicts = client.get("/api/v1/conflicts", params={"severity": "INFO", "year": 2026, "month": 3}).json()
    assert any(item["conflict_type"] == "PENDING_LEAVE_OVERLAP" for item in conflicts["items"])


def test_comp_off_blocks_and_backup_covers(client):
    world = _world(client)
    client.post(
        "/api/v1/availability",
        json={
            "employee_id": world["people"][0]["id"],
            "availability_date": "2026-03-05",
            "availability_status": "COMP_OFF",
            "reason": "Earned day",
        },
    )
    roster = _generate(client)
    primary = client.get(
        f"/api/v1/rosters/{roster['id']}/entries",
        params={"work_date": "2026-03-05", "employee_id": world["people"][0]["id"]},
    ).json()
    backup = client.get(
        f"/api/v1/rosters/{roster['id']}/entries",
        params={"work_date": "2026-03-05", "employee_id": world["people"][1]["id"]},
    ).json()
    assert primary["total"] == 0
    assert backup["total"] == 1


def test_multi_resource_gap_and_sufficient_cover(client):
    world = _world(client, min_staff=2, offs=(6, 6))
    roster = _generate(client)
    assert roster["stats"]["unfilled_slots"] == 0
    client.post(
        "/api/v1/availability",
        json={
            "employee_id": world["people"][0]["id"],
            "availability_date": "2026-03-04",
            "availability_status": "UNAVAILABLE",
            "reason": "Out",
        },
    )
    conflicts = client.get("/api/v1/conflicts", params={"severity": "CRITICAL", "year": 2026, "month": 3}).json()
    assert any(item["conflict_type"] == "COVERAGE_GAP" and item["date"] == "2026-03-04" for item in conflicts["items"])

    # A second brand with one required person stays covered when one of two is absent.
    brand = client.post("/api/v1/brands", json={"name": "Arca", "code": "ARC", "description": "Shared"}).json()
    for index, person in enumerate(world["people"]):
        client.post(
            "/api/v1/assignments",
            json={
                "employee_id": person["id"],
                "brand_id": brand["id"],
                "process_id": world["process"]["id"],
                "effective_from": "2026-01-01",
                "is_primary": True,
            },
        )
    client.post(
        "/api/v1/operating-rules",
        json={
            "brand_id": brand["id"],
            "process_id": world["process"]["id"],
            "operating_mode": "WEEKDAYS_ONLY",
            "min_staff": 1,
            "effective_from": "2026-01-01",
        },
    )
    roster = _generate(client, month=4)
    assert roster["stats"]["coverage_complete"] is True


def test_manual_lock_survives_regeneration(client):
    world = _world(client)
    roster = _generate(client)
    placed = client.post(
        f"/api/v1/rosters/{roster['id']}/entries",
        json={
            "employee_id": world["people"][1]["id"],
            "brand_id": world["brand"]["id"],
            "process_id": world["process"]["id"],
            "work_date": "2026-03-04",
            "locked": True,
            "notes": "Manager lock",
        },
    )
    assert placed.status_code == 201, placed.text
    regenerated = _generate(client)
    entries = client.get(
        f"/api/v1/rosters/{regenerated['id']}/entries",
        params={"work_date": "2026-03-04", "employee_id": world["people"][1]["id"]},
    ).json()
    assert entries["total"] == 1
    assert entries["items"][0]["locked"] is True


def test_full_absence_scenario(client):
    world = _world(client)
    roster = _generate(client)
    primary = world["people"][0]["id"]
    backup = world["people"][1]["id"]
    before = client.get(
        f"/api/v1/rosters/{roster['id']}/entries",
        params={"work_date": "2026-03-04", "employee_id": primary},
    ).json()
    assert before["total"] == 1

    client.post(
        "/api/v1/availability",
        json={
            "employee_id": primary,
            "availability_date": "2026-03-04",
            "availability_status": "UNAVAILABLE",
            "reason": "Unplanned absence",
        },
    )
    conflicts = client.get("/api/v1/conflicts", params={"status": "OPEN", "severity": "CRITICAL", "year": 2026, "month": 3}).json()
    gap = next(item for item in conflicts["items"] if item["conflict_type"] == "COVERAGE_GAP" and item["date"] == "2026-03-04")
    assert any(item["employee_id"] == backup for item in gap["suggestions"])

    placed = client.post(
        f"/api/v1/rosters/{roster['id']}/entries",
        json={
            "employee_id": backup,
            "brand_id": world["brand"]["id"],
            "process_id": world["process"]["id"],
            "work_date": "2026-03-04",
            "locked": True,
        },
    )
    assert placed.status_code == 201, placed.text
    resolved = client.post(f"/api/v1/conflicts/{gap['id']}/resolve")
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["resolution_status"] == "RESOLVED"
    remaining = client.get("/api/v1/conflicts", params={"status": "OPEN", "severity": "CRITICAL", "year": 2026, "month": 3}).json()
    assert not any(item["date"] == "2026-03-04" and item["conflict_type"] == "COVERAGE_GAP" for item in remaining["items"])
    stats = client.post(f"/api/v1/rosters/{roster['id']}/validate").json()["stats"]
    assert stats["unfilled_slots"] == 0


def test_employee_cannot_cover_two_conflicting_brands_beyond_cap(client):
    world = _world(client, offs=(6, 6))
    second = client.post("/api/v1/brands", json={"name": "Other", "code": "OTH", "description": "Second"}).json()
    third = client.post("/api/v1/brands", json={"name": "Third", "code": "TRD", "description": "Third"}).json()
    client.put(
        "/api/v1/settings",
        json={
            "max_brands_per_day": 1,
            "max_consecutive_days": 6,
            "solver_time_limit_seconds": 2,
            "organization_name": "Test Ops",
            "solver_engine": "greedy",
        },
    )
    for brand in (second, third):
        client.post(
            "/api/v1/operating-rules",
            json={
                "brand_id": brand["id"],
                "process_id": world["process"]["id"],
                "operating_mode": "WEEKDAYS_ONLY",
                "min_staff": 1,
                "effective_from": "2026-01-01",
            },
        )
        client.post(
            "/api/v1/assignments",
            json={
                "employee_id": world["people"][0]["id"],
                "brand_id": brand["id"],
                "process_id": world["process"]["id"],
                "effective_from": "2026-01-01",
                "is_primary": True,
            },
        )
    roster = _generate(client)
    assert roster["stats"]["unfilled_slots"] > 0
    conflicts = client.get("/api/v1/conflicts", params={"severity": "CRITICAL", "year": 2026, "month": 3}).json()
    assert any(item["conflict_type"] in {"COVERAGE_GAP", "NO_ELIGIBLE_STAFF"} for item in conflicts["items"])


def test_custom_days_and_brand_holiday(client):
    world = _world(client, mode="CUSTOM")
    client.post(
        "/api/v1/holidays",
        json={
            "holiday_date": "2026-03-05",
            "name": "Brand freeze",
            "scope": "BRAND",
            "brand_ids": [world["brand"]["id"]],
        },
    )
    roster = _generate(client)
    # Wednesday is not a custom working day. Thursday is a brand holiday.
    wednesday = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-04"}).json()
    thursday = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-05"}).json()
    monday = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-02"}).json()
    assert wednesday["total"] == 0
    assert thursday["total"] == 0
    assert monday["total"] == 1


def test_cpsat_covers_a_small_month(client):
    _world(client)
    roster = _generate(client, engine="cp-sat")
    assert roster["solver_engine"] == "cp-sat"
    assert roster["stats"]["coverage_complete"] is True


def test_publish_blocked_when_gap_exists(client):
    world = _world(client, offs=(6, 2))
    # Backup is off Wednesday, primary becomes unavailable, nobody can cover.
    roster = _generate(client)
    client.post(
        "/api/v1/availability",
        json={
            "employee_id": world["people"][0]["id"],
            "availability_date": "2026-03-04",
            "availability_status": "UNAVAILABLE",
            "reason": "Out",
        },
    )
    # Remove the invalid generated entry so the only issue is the gap.
    entries = client.get(f"/api/v1/rosters/{roster['id']}/entries", params={"work_date": "2026-03-04"}).json()
    for item in entries["items"]:
        client.request("DELETE", f"/api/v1/roster-entries/{item['id']}", json={"confirm": True})
    blocked = client.post(f"/api/v1/rosters/{roster['id']}/publish", json={"confirm": True})
    assert blocked.status_code == 409


def test_production_reset_demo_cannot_alter_data(client, monkeypatch):
    from app.config import settings

    monkeypatch.setattr(settings, "app_env", "production")
    pod = client.post("/api/v1/pods", json={"name": "Kept Pod", "description": "Must survive"}).json()
    created = client.post(
        "/api/v1/employees",
        json={
            "employee_code": "KEEP-1",
            "full_name": "Kept Person",
            "email": "kept@example.com",
            "designation": "Specialist",
            "pod_id": pod["id"],
            "joining_date": "2024-01-01",
            "skills": [],
        },
    )
    assert created.status_code == 201, created.text
    before = client.get("/api/v1/employees", params={"page_size": 100}).json()
    refused = client.post("/api/v1/admin/reset-demo", json={"confirm": True})
    assert refused.status_code == 404
    after = client.get("/api/v1/employees", params={"page_size": 100}).json()
    assert after["total"] == before["total"] == 1
    assert after["items"][0]["employee_code"] == "KEEP-1"


def test_demo_seed_shape_and_complete_roster(client):
    response = client.post("/api/v1/admin/reset-demo", json={"confirm": True})
    assert response.status_code == 200, response.text
    assert response.json()["employees"] == 30
    assert response.json()["brands"] == 25
    employees = client.get("/api/v1/employees", params={"page_size": 100}).json()
    brands = client.get("/api/v1/brands").json()
    assert employees["total"] == 30
    assert brands["total"] == 25
    db = SessionLocal()
    roster = db.scalar(select(Roster))
    db.close()
    assert roster.stats["coverage_complete"] is True
    assert roster.stats["critical_conflicts"] == 0
