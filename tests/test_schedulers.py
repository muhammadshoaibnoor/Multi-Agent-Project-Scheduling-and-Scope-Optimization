import pytest
from src.generator import generate_project
from src.models import Task
from src.psplib_loader import list_psplib_files, load_best_known, load_psplib_sm
from src.scheduler import (
    cpsat_schedule,
    ga_schedule,
    greedy_priority_order,
    greedy_schedule,
    is_valid,
    repair_precedence_order,
    repair_schedule,
    reschedule_from_scratch,
    schedule_fitness,
    serial_sgs,
)


@pytest.mark.parametrize("num_tasks,num_devs", [(10, 2), (30, 3), (60, 4), (120, 6)])
def test_generator_produces_no_cycles(num_tasks: int, num_devs: int) -> None:
    proj = generate_project(num_tasks=num_tasks, num_developers=num_devs, tightness=1.0, seed=42)
    assert len(proj.tasks) == num_tasks
    for task in proj.tasks:
        for pred in task.predecessors:
            assert pred < task.id
    topo = repair_precedence_order([t.id for t in reversed(proj.tasks)], proj)
    assert len(topo) == num_tasks


@pytest.mark.parametrize("seed", [1, 7, 42, 99])
def test_sgs_output_is_always_valid(seed: int) -> None:
    proj = generate_project(num_tasks=25, num_developers=3, tightness=0.95, seed=seed)
    rev_ids = [t.id for t in reversed(proj.tasks)]
    sched = serial_sgs(rev_ids, proj)
    assert is_valid(sched, proj)


@pytest.mark.parametrize("seed", [11, 22, 42, 77])
def test_ga_never_returns_invalid_schedule_and_never_worse_than_greedy(seed: int) -> None:
    proj = generate_project(num_tasks=30, num_developers=3, tightness=0.9, seed=seed)
    gr = greedy_schedule(proj)
    ga = ga_schedule(proj, seed=seed)
    assert is_valid(gr, proj)
    assert is_valid(ga, proj)
    assert schedule_fitness(ga, proj) <= schedule_fitness(gr, proj) + 1e-9
    assert len(ga.history) >= 1
    assert ga.history[-1] <= ga.history[0] + 1e-9


def test_psplib_loader_and_solvers_valid() -> None:
    files = list_psplib_files("data")
    best_known = load_best_known("data/psplib_best_known.csv")
    assert len(files) >= 1
    proj = load_psplib_sm("data/sample_j30.sm")
    assert proj.name in best_known
    gr = greedy_schedule(proj)
    ga = ga_schedule(proj, seed=42)
    cp = cpsat_schedule(proj, time_limit=5.0)
    assert is_valid(gr, proj) and is_valid(ga, proj) and is_valid(cp, proj)
    assert ga.makespan <= gr.makespan
    assert cp.makespan == best_known[proj.name]


def test_reschedule_and_repair_preserve_validity_and_frozen_tasks() -> None:
    proj = generate_project(num_tasks=15, num_developers=3, tightness=0.95, seed=42)
    old_sched = ga_schedule(proj, seed=42)
    extra = [Task(id=16, name="Extra Feature", duration=6, demands=[2], predecessors=[5])]
    p_res, s_res = reschedule_from_scratch(proj, extra, seed=42)
    p_rep, s_rep = repair_schedule(proj, old_sched, extra, current_day=6)
    assert is_valid(s_res, p_res)
    assert is_valid(s_rep, p_rep)
    for tid, st in old_sched.starts.items():
        if st < 6:
            assert s_rep.starts[tid] == st
    assert len(greedy_priority_order(p_res)) == 16
