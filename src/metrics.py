import numpy as np
from src.models import EvaluationResult, Project, Schedule, Task
from src.sgs import serial_sgs


def compute_overtime_days(schedule: Schedule, project: Project) -> int:
    if project.deadline is None:
        return 0
    ot_days = 0
    for task in project.tasks:
        st, fn = schedule.starts[task.id], schedule.finishes[task.id]
        if fn > project.deadline:
            late = max(0, fn - max(st, project.deadline))
            ot_days += late * (task.demands[0] if task.demands else 0)
    return ot_days


def find_deadline_violations(schedule: Schedule, project: Project) -> list[int]:
    violated: list[int] = []
    for task in project.tasks:
        eff_dl = task.deadline if task.deadline is not None else project.deadline
        if eff_dl is not None and schedule.finishes[task.id] > eff_dl:
            violated.append(task.id)
    return sorted(violated)


def compute_utilization(schedule: Schedule, project: Project) -> float:
    if schedule.makespan <= 0 or not project.capacities:
        return 0.0
    ratios: list[float] = []
    for r, cap in enumerate(project.capacities):
        if cap <= 0:
            continue
        used = sum(t.duration * t.demands[r] for t in project.tasks)
        ratios.append(used / (schedule.makespan * cap))
    return round((sum(ratios) / max(1, len(ratios))) * 100.0, 2)


def find_moved_tasks(old_schedule: Schedule | None, new_schedule: Schedule) -> list[int]:
    if old_schedule is None:
        return []
    return sorted(
        tid
        for tid, old_st in old_schedule.starts.items()
        if tid in new_schedule.starts and new_schedule.starts[tid] != old_st
    )


def evaluate_schedule(
    schedule: Schedule,
    project: Project,
    old_schedule: Schedule | None = None,
) -> EvaluationResult:
    violated = find_deadline_violations(schedule, project)
    ot_days = compute_overtime_days(schedule, project)
    ot_cost = round(ot_days * project.overtime_rate, 2)
    total_dev_days = sum(t.duration * (t.demands[0] if t.demands else 0) for t in project.tasks)
    reg_days = max(0, total_dev_days - ot_days)
    reg_cost = round(reg_days * project.daily_rate, 2)
    moved = find_moved_tasks(old_schedule, schedule)
    return EvaluationResult(
        method=schedule.method,
        makespan=schedule.makespan,
        missed_deadlines=len(violated),
        violated_tasks=violated,
        overtime_days=ot_days,
        overtime_cost=ot_cost,
        regular_cost=reg_cost,
        total_cost=round(reg_cost + ot_cost, 2),
        utilization=compute_utilization(schedule, project),
        tasks_moved=len(moved),
        moved_task_ids=moved,
    )


def compare_schedules(
    old_schedule: Schedule,
    old_project: Project,
    new_schedule: Schedule,
    new_project: Project,
) -> dict:
    old_eval = evaluate_schedule(old_schedule, old_project)
    new_eval = evaluate_schedule(new_schedule, new_project, old_schedule=old_schedule)
    slipped: list[int] = []
    for task in new_project.tasks:
        new_fn = new_schedule.finishes[task.id]
        old_fn = old_schedule.finishes.get(task.id)
        eff_dl = task.deadline if task.deadline is not None else old_project.deadline
        if (old_fn is not None and new_fn > old_fn) or (eff_dl is not None and new_fn > eff_dl):
            slipped.append(task.id)
    extra_ot = max(0.0, round(new_eval.overtime_cost - old_eval.overtime_cost, 2))
    extra_net = max(0.0, round(new_eval.total_cost - old_eval.total_cost, 2))
    extra_reg = max(0.0, round(extra_net - extra_ot, 2))
    return {
        "old_eval": old_eval,
        "new_eval": new_eval,
        "extra_days": max(0, new_eval.makespan - old_eval.makespan),
        "deadline_overrun": max(0, new_eval.makespan - (old_project.deadline or old_eval.makespan)),
        "extra_overtime_cost": extra_ot,
        "extra_work_cost": extra_reg,
        "extra_total_cost": extra_net,
        "slipped_tasks": sorted(set(slipped)),
    }


def _perturbed_project(project: Project, factors) -> Project:
    p_tasks = [
        Task(id=t.id, name=t.name, duration=0 if t.duration == 0 else max(1, int(round(t.duration * float(f)))), demands=t.demands, predecessors=t.predecessors, deadline=t.deadline)
        for t, f in zip(project.tasks, factors)
    ]
    return Project(name=project.name, tasks=p_tasks, capacities=project.capacities, deadline=project.deadline, daily_rate=project.daily_rate, overtime_rate=project.overtime_rate, source=project.source)


def monte_carlo_simulation(schedule: Schedule, project: Project, runs: int = 200, variation: float = 0.30, seed: int = 42) -> dict:
    rng = np.random.default_rng(seed)
    order = schedule.order or sorted(schedule.starts.keys(), key=lambda tid: (schedule.starts[tid], tid))
    target_dl = project.deadline if project.deadline is not None else schedule.makespan
    spans = [
        serial_sgs(order, _perturbed_project(project, rng.uniform(1.0 - variation, 1.0 + variation, size=len(project.tasks))), method=schedule.method).makespan
        for _ in range(max(1, runs))
    ]
    arr = np.array(spans, dtype=float)
    prob = float(np.mean(arr <= target_dl))
    return {
        "method": schedule.method, "runs": len(spans), "target_deadline": target_dl,
        "deadline_met_prob": round(prob, 4), "deadline_met_pct": round(prob * 100.0, 2),
        "avg_makespan": round(float(np.mean(arr)), 2), "std_makespan": round(float(np.std(arr)), 2),
        "p90_makespan": round(float(np.percentile(arr, 90)), 2), "makespans": spans,
    }
