import time
from ortools.sat.python import cp_model
from src.ga_solver import FITNESS_WEIGHTS, GA_CONFIG, run_genetic_algorithm, schedule_fitness
from src.models import Project, Schedule, Task, clone_project_with_tasks, task_map, validate_project
from src.sgs import assign_lanes, backward_latest_finish, build_dependency_graph, is_valid, repair_precedence_order, serial_sgs


def greedy_priority_order(project: Project) -> list[int]:
    validate_project(project)
    graph = build_dependency_graph(project)
    lft = backward_latest_finish(project)
    tmap = task_map(project)
    in_deg = {t.id: len(t.predecessors) for t in project.tasks}
    ready = [tid for tid, deg in in_deg.items() if deg == 0]
    order: list[int] = []
    while ready:
        ready.sort(key=lambda tid: (tmap[tid].deadline if tmap[tid].deadline is not None else lft[tid], lft[tid], tid))
        curr = ready.pop(0)
        order.append(curr)
        for nxt in graph[curr]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                ready.append(nxt)
    return order


def greedy_schedule(project: Project) -> Schedule:
    t0 = time.perf_counter()
    order = greedy_priority_order(project)
    sched = serial_sgs(order, project, method="greedy")
    sched.runtime = time.perf_counter() - t0
    assign_lanes(sched, project)
    return sched


def ga_schedule(project: Project, seed: int = 42, config: dict | None = None, weights: dict | None = None) -> Schedule:
    return run_genetic_algorithm(project, greedy_priority_order(project), seed=seed, config=config, weights=weights)


def _build_cpsat_model(project: Project):
    horizon = max(1, sum(t.duration for t in project.tasks))
    model = cp_model.CpModel()
    s_vars, e_vars, ivals = {}, {}, {}
    for t in project.tasks:
        s, e = model.NewIntVar(0, horizon, f"s_{t.id}"), model.NewIntVar(0, horizon, f"e_{t.id}")
        s_vars[t.id], e_vars[t.id], ivals[t.id] = s, e, model.NewIntervalVar(s, t.duration, e, f"i_{t.id}")
    for t in project.tasks:
        for pred in t.predecessors:
            model.Add(s_vars[t.id] >= e_vars[pred])
    for r, cap in enumerate(project.capacities):
        active = [t for t in project.tasks if t.demands[r] > 0 and t.duration > 0]
        if active:
            model.AddCumulative([ivals[t.id] for t in active], [t.demands[r] for t in active], cap)
    makespan = model.NewIntVar(0, horizon, "makespan")
    model.AddMaxEquality(makespan, list(e_vars.values()))
    model.Minimize(makespan)
    return model, s_vars, e_vars


def cpsat_schedule(project: Project, time_limit: float = 5.0) -> Schedule:
    validate_project(project)
    t0 = time.perf_counter()
    if not project.tasks:
        return Schedule(method="cpsat", starts={}, finishes={}, makespan=0, runtime=0.0)
    model, s_vars, e_vars = _build_cpsat_model(project)
    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = max(0.5, float(time_limit))
    solver.parameters.random_seed = 42
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        fb = greedy_schedule(project)
        fb.method = "cpsat"
        return fb
    starts = {t.id: int(solver.Value(s_vars[t.id])) for t in project.tasks}
    finishes = {t.id: int(solver.Value(e_vars[t.id])) for t in project.tasks}
    order = sorted(starts.keys(), key=lambda tid: (starts[tid], tid))
    sched = Schedule(method="cpsat", starts=starts, finishes=finishes, makespan=int(solver.ObjectiveValue()), runtime=time.perf_counter() - t0, order=order)
    assign_lanes(sched, project)
    return sched


def reschedule_from_scratch(project: Project, new_tasks: list[Task], seed: int = 42, config: dict | None = None, weights: dict | None = None) -> tuple[Project, Schedule]:
    updated = clone_project_with_tasks(project, new_tasks)
    sched = ga_schedule(updated, seed=seed, config=config, weights=weights)
    sched.method = "reschedule"
    return updated, sched


def _collect_frozen_starts(project: Project, old_schedule: Schedule, cutoff: int) -> dict[int, int]:
    tmap = task_map(project)
    frozen = {t.id for t in project.tasks if t.id in old_schedule.starts and (t.started or old_schedule.starts[t.id] < cutoff)}
    stack = list(frozen)
    while stack:
        for pred in tmap[stack.pop()].predecessors:
            if pred in old_schedule.starts and pred not in frozen:
                frozen.add(pred)
                stack.append(pred)
    return {tid: old_schedule.starts[tid] for tid in frozen}


def repair_schedule(project: Project, old_schedule: Schedule, new_tasks: list[Task], current_day: int | None = None) -> tuple[Project, Schedule]:
    t0 = time.perf_counter()
    updated = clone_project_with_tasks(project, new_tasks)
    cutoff = max(0, old_schedule.makespan // 3) if current_day is None else max(0, int(current_day))
    frozen = _collect_frozen_starts(project, old_schedule, cutoff)
    old_order = old_schedule.order or sorted(old_schedule.starts.keys(), key=lambda tid: (old_schedule.starts[tid], tid))
    combined = repair_precedence_order(old_order + [t.id for t in new_tasks], updated)
    sched = serial_sgs(combined, updated, frozen_starts=frozen, min_start=cutoff, method="repair")
    sched.runtime = time.perf_counter() - t0
    assign_lanes(sched, updated)
    return updated, sched
