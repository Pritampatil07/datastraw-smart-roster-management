"""Constraint solvers for monthly roster generation.

The greedy builder is deterministic and is the safety net. OR-Tools CP-SAT
solves the same decision model when the library imports. The caller keeps the
result with the smaller coverage shortfall.

Decision: for each required (brand, process, date), which eligible employees
cover it.

Hard constraints inside the model:
- Ineligible employees have no variable, so they cannot be chosen.
- Distinct brand count per employee per day cannot exceed max_brands_per_day,
  except brands already fixed by manual locks.
- Locked entries stay assigned.

Soft objective (lower is better):
- Unfilled coverage, weighted far above every preference.
- Use of a non-primary employee.
- Higher individual workload and weekend load.
- Streaks beyond max_consecutive_days.
- Changes away from the previous roster.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from app.services.coverage import Requirement, ScheduleContext, candidates_for


@dataclass
class SolveResult:
    assignments: list[tuple[int, int, int]]  # employee_id, requirement index
    engine: str
    status: str
    required: int
    filled: int
    shortfall: int
    penalty: int
    notes: str = ""
    workload: dict[int, int] = field(default_factory=dict)


def _locks_by_requirement(
    requirements: list[Requirement],
    locks: list[tuple[int, object, int, int]],
) -> dict[int, list[int]]:
    index = {req.key: position for position, req in enumerate(requirements)}
    grouped: dict[int, list[int]] = defaultdict(list)
    for employee_id, work_date, brand_id, process_id in locks:
        position = index.get((work_date, brand_id, process_id))
        if position is not None:
            grouped[position].append(employee_id)
    return grouped


def _score_result(
    ctx: ScheduleContext,
    requirements: list[Requirement],
    chosen: dict[int, list[int]],
    previous: set[tuple[int, object, int, int]],
    candidate_primary: dict[tuple[int, int], bool],
) -> tuple[int, int, dict[int, int]]:
    required = sum(req.min_staff for req in requirements)
    filled = 0
    penalty = 0
    workload: dict[int, int] = defaultdict(int)
    worked: dict[int, set] = defaultdict(set)
    weekend: dict[int, int] = defaultdict(int)
    max_consecutive = int(ctx.settings.get("max_consecutive_days", 6))
    for position, req in enumerate(requirements):
        people = chosen.get(position, [])
        filled += min(len(people), req.min_staff)
        penalty += max(0, req.min_staff - len(people)) * 100000
        for employee_id in people:
            workload[employee_id] += 1
            worked[employee_id].add(req.work_date)
            if not candidate_primary.get((position, employee_id), False):
                penalty += 4
            if req.work_date.weekday() >= 5:
                weekend[employee_id] += 1
                penalty += 2
            if (employee_id, req.work_date, req.brand_id, req.process_id) not in previous:
                penalty += 1
    if workload:
        penalty += max(workload.values()) * 2
    for employee_id, days in worked.items():
        streak = 0
        cursor = min(days)
        last = max(days)
        while cursor <= last:
            if cursor in days:
                streak += 1
                if streak > max_consecutive:
                    penalty += 6
            else:
                streak = 0
            cursor += timedelta(days=1)
        penalty += weekend[employee_id]
    return required, filled, penalty, dict(workload)


def solve_greedy(
    ctx: ScheduleContext,
    requirements: list[Requirement],
    locks: list[tuple[int, object, int, int]],
    previous: set[tuple[int, object, int, int]] | None = None,
) -> SolveResult:
    previous = previous or set()
    max_brands = int(ctx.settings.get("max_brands_per_day", 2))
    max_consecutive = int(ctx.settings.get("max_consecutive_days", 6))
    by_req = {position: candidates_for(ctx, req) for position, req in enumerate(requirements)}
    primary_map = {
        (position, candidate.employee_id): candidate.is_primary
        for position, people in by_req.items()
        for candidate in people
    }
    chosen: dict[int, list[int]] = defaultdict(list)
    brands_on_day: dict[tuple[int, object], set[int]] = defaultdict(set)
    load: dict[int, int] = defaultdict(int)
    weekend_load: dict[int, int] = defaultdict(int)
    worked: dict[int, set] = defaultdict(set)

    def can_take(employee_id: int, brand_id: int, day) -> bool:
        have = brands_on_day[(employee_id, day)]
        return brand_id in have or len(have) < max_brands

    def place(position: int, employee_id: int, count_capacity: bool = True) -> None:
        req = requirements[position]
        if employee_id in chosen[position]:
            return
        chosen[position].append(employee_id)
        brands_on_day[(employee_id, req.work_date)].add(req.brand_id)
        if count_capacity:
            load[employee_id] += 1
            worked[employee_id].add(req.work_date)
            if req.work_date.weekday() >= 5:
                weekend_load[employee_id] += 1

    lock_map = _locks_by_requirement(requirements, locks)
    for position, employees in lock_map.items():
        for employee_id in employees:
            eligible = any(candidate.employee_id == employee_id for candidate in by_req[position])
            if eligible:
                place(position, employee_id)
            else:
                # Keep the locked row, but do not pretend it satisfies coverage.
                req = requirements[position]
                brands_on_day[(employee_id, req.work_date)].add(req.brand_id)

    day_groups: dict[object, list[int]] = defaultdict(list)
    for position, req in enumerate(requirements):
        day_groups[req.work_date].append(position)

    def streak_before(employee_id: int, day) -> int:
        streak = 0
        cursor = day - timedelta(days=1)
        while cursor in worked[employee_id]:
            streak += 1
            cursor -= timedelta(days=1)
        return streak

    for day in sorted(day_groups):
        positions = day_groups[day]
        brand_positions: dict[int, list[int]] = defaultdict(list)
        for position in positions:
            brand_positions[requirements[position].brand_id].append(position)

        def scarcity(brand_id: int) -> tuple:
            counts = []
            for position in brand_positions[brand_id]:
                remaining = requirements[position].min_staff - len(chosen[position])
                if remaining <= 0:
                    continue
                eligible = sum(
                    1
                    for candidate in by_req[position]
                    if candidate.employee_id not in chosen[position]
                    and can_take(candidate.employee_id, brand_id, day)
                )
                counts.append(eligible)
            if not counts:
                return (999, brand_id)
            return (min(counts), brand_id)

        for brand_id in sorted(brand_positions, key=scarcity):
            guard = 0
            exhausted: set[int] = set()
            while guard < 12:
                guard += 1
                remaining = {
                    position: requirements[position].min_staff - len(chosen[position])
                    for position in brand_positions[brand_id]
                    if requirements[position].min_staff - len(chosen[position]) > 0
                }
                if not remaining:
                    break
                best_key = None
                best: tuple[int, list[int]] | None = None
                employee_ids = {
                    candidate.employee_id
                    for position in remaining
                    for candidate in by_req[position]
                    if candidate.employee_id not in exhausted
                }
                for employee_id in employee_ids:
                    if not can_take(employee_id, brand_id, day):
                        continue
                    cover: list[int] = []
                    primary_count = 0
                    continuity = 0
                    for position in remaining:
                        if employee_id in chosen[position]:
                            continue
                        if any(candidate.employee_id == employee_id for candidate in by_req[position]):
                            cover.append(position)
                            if primary_map.get((position, employee_id)):
                                primary_count += 1
                            req = requirements[position]
                            if (employee_id, req.work_date, req.brand_id, req.process_id) in previous:
                                continuity += 1
                    if not cover:
                        continue
                    same_brand = 0 if brand_id in brands_on_day[(employee_id, day)] else 1
                    streak_penalty = max(0, streak_before(employee_id, day) + 1 - max_consecutive)
                    weekend_penalty = weekend_load[employee_id] if day.weekday() >= 5 else 0
                    key = (
                        -len(cover),
                        -primary_count,
                        -continuity,
                        same_brand,
                        load[employee_id],
                        weekend_penalty,
                        streak_penalty,
                        employee_id,
                    )
                    if best_key is None or key < best_key:
                        best_key = key
                        best = (employee_id, cover)
                if best is None:
                    break
                employee_id, cover = best
                added = 0
                for position in cover:
                    if requirements[position].min_staff - len(chosen[position]) <= 0:
                        continue
                    if employee_id in chosen[position]:
                        continue
                    place(position, employee_id)
                    added += 1
                if added == 0:
                    exhausted.add(employee_id)
                    continue

    required, filled, penalty, workload = _score_result(ctx, requirements, chosen, previous, primary_map)
    pairs: list[tuple[int, int, int]] = []
    for position, employees in chosen.items():
        for employee_id in employees:
            pairs.append((employee_id, position, 0))
    return SolveResult(
        assignments=[(employee_id, position) for employee_id, position, _ in pairs],
        engine="greedy",
        status="FEASIBLE" if required == filled else "PARTIAL",
        required=required,
        filled=min(filled, required),
        shortfall=max(0, required - filled),
        penalty=penalty,
        notes="Deterministic constraint builder.",
        workload=workload,
    )


def solve_cpsat(
    ctx: ScheduleContext,
    requirements: list[Requirement],
    locks: list[tuple[int, object, int, int]],
    previous: set[tuple[int, object, int, int]] | None = None,
) -> SolveResult:
    from ortools.sat.python import cp_model

    previous = previous or set()
    max_brands = int(ctx.settings.get("max_brands_per_day", 2))
    limit = float(ctx.settings.get("solver_time_limit_seconds", 8))
    by_req = {position: candidates_for(ctx, req) for position, req in enumerate(requirements)}
    primary_map = {
        (position, candidate.employee_id): candidate.is_primary
        for position, people in by_req.items()
        for candidate in people
    }
    lock_map = _locks_by_requirement(requirements, locks)
    model = cp_model.CpModel()
    variables: dict[tuple[int, int], object] = {}
    for position, people in by_req.items():
        for candidate in people:
            variables[(position, candidate.employee_id)] = model.new_bool_var(f"x_{position}_{candidate.employee_id}")

    # Preserve locks when the employee is still eligible. Ineligible locks are
    # left in the database and reported by validation instead of forcing the
    # model infeasible.
    for position, employees in lock_map.items():
        for employee_id in employees:
            var = variables.get((position, employee_id))
            if var is not None:
                model.add(var == 1)

    shortfalls = []
    for position, req in enumerate(requirements):
        involved = [variables[(position, candidate.employee_id)] for candidate in by_req[position]]
        shortfall = model.new_int_var(0, req.min_staff, f"short_{position}")
        model.add(sum(involved) + shortfall >= req.min_staff)
        shortfalls.append(shortfall)

    # Brand capacity. Locked brands are already reserved.
    day_brand_employees: dict[tuple, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for (position, employee_id), var in variables.items():
        req = requirements[position]
        day_brand_employees[(employee_id, req.work_date)][req.brand_id].append(var)

    for (employee_id, day), brands in day_brand_employees.items():
        locked_brands = set()
        for position, employees in lock_map.items():
            req = requirements[position]
            if req.work_date == day and employee_id in employees:
                locked_brands.add(req.brand_id)
        brand_flags = []
        for brand_id, vars_ in brands.items():
            if brand_id in locked_brands:
                continue
            flag = model.new_bool_var(f"b_{employee_id}_{day}_{brand_id}")
            model.add_max_equality(flag, vars_)
            brand_flags.append(flag)
        room = max(0, max_brands - len(locked_brands))
        if brand_flags:
            model.add(sum(brand_flags) <= room)

    objective = []
    for shortfall in shortfalls:
        objective.append(shortfall * 100000)
    for (position, employee_id), var in variables.items():
        if not primary_map.get((position, employee_id), False):
            objective.append(var * 4)
        req = requirements[position]
        if req.work_date.weekday() >= 5:
            objective.append(var * 2)
        if (employee_id, req.work_date, req.brand_id, req.process_id) not in previous:
            objective.append(var * 1)
    if objective:
        model.minimize(sum(objective))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = limit
    solver.parameters.num_search_workers = 8
    status_code = solver.solve(model)
    status_name = solver.status_name(status_code)
    if status_name not in {"OPTIMAL", "FEASIBLE"}:
        return SolveResult(
            assignments=[],
            engine="cp-sat",
            status=status_name,
            required=sum(req.min_staff for req in requirements),
            filled=0,
            shortfall=sum(req.min_staff for req in requirements),
            penalty=10**9,
            notes=f"CP-SAT returned {status_name}. The deterministic builder is used instead.",
        )

    chosen: dict[int, list[int]] = defaultdict(list)
    for (position, employee_id), var in variables.items():
        if solver.value(var) == 1:
            chosen[position].append(employee_id)
    required, filled, penalty, workload = _score_result(ctx, requirements, chosen, previous, primary_map)
    notes = "CP-SAT optimised coverage first, then fairness preferences."
    if status_name == "OPTIMAL" and required != filled:
        notes = (
            "CP-SAT status is OPTIMAL, which means the best tradeoff under the model was found. "
            "Coverage is still incomplete because there is not enough eligible capacity."
        )
    assignments = [(employee_id, position) for position, people in chosen.items() for employee_id in people]
    return SolveResult(
        assignments=assignments,
        engine="cp-sat",
        status="PARTIAL" if required != filled else status_name,
        required=required,
        filled=min(filled, required),
        shortfall=max(0, required - filled),
        penalty=penalty,
        notes=notes,
        workload=workload,
    )


def solve(
    ctx: ScheduleContext,
    requirements: list[Requirement],
    locks: list[tuple[int, object, int, int]],
    previous: set[tuple[int, object, int, int]] | None = None,
    engine: str = "auto",
) -> SolveResult:
    greedy = solve_greedy(ctx, requirements, locks, previous)
    if engine == "greedy":
        return greedy
    if engine == "cp-sat":
        try:
            cpsat = solve_cpsat(ctx, requirements, locks, previous)
        except Exception as exc:  # library or model failure must not invent a roster
            greedy.notes = f"CP-SAT could not run ({exc}). Used the deterministic builder."
            greedy.engine = "greedy"
            return greedy
        if cpsat.status in {"INFEASIBLE", "UNKNOWN", "MODEL_INVALID"} or cpsat.shortfall > greedy.shortfall:
            greedy.notes = cpsat.notes or "CP-SAT did not improve coverage. Used the deterministic builder."
            return greedy
        return cpsat
    try:
        cpsat = solve_cpsat(ctx, requirements, locks, previous)
    except Exception as exc:
        greedy.notes = f"CP-SAT could not run ({exc}). Used the deterministic builder."
        return greedy
    usable = cpsat.status not in {"INFEASIBLE", "UNKNOWN", "MODEL_INVALID"} and bool(cpsat.assignments)
    if usable and cpsat.shortfall <= greedy.shortfall:
        return cpsat
    if not usable:
        greedy.notes = cpsat.notes or greedy.notes
    return greedy
