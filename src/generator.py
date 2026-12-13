import math
import random
from src.models import Project, Task, validate_project

TASK_NAMES = [
    "Requirements Analysis",
    "System Architecture",
    "Database Schema",
    "Authentication Module",
    "Core Backend API",
    "Admin Panel Backend",
    "Frontend Wireframes",
    "UI Component Library",
    "Dashboard Views",
    "Reporting Engine",
    "Notification Service",
    "Third-Party Integration",
    "Unit Test Suite",
    "QA Integration Testing",
    "Deployment Pipeline",
]


def _earliest_finishes(tasks: list[Task]) -> dict[int, int]:
    ef: dict[int, int] = {}
    for task in tasks:
        est = max((ef[p] for p in task.predecessors), default=0)
        ef[task.id] = est + task.duration
    return ef


def _assign_deadlines(tasks: list[Task], num_devs: int, tightness: float) -> int:
    ef = _earliest_finishes(tasks)
    cp_len = max(ef.values(), default=1)
    total_work = sum(t.duration * t.demands[0] for t in tasks)
    work_bound = math.ceil(total_work / max(1, num_devs))
    base_span = max(cp_len, work_bound)
    proj_deadline = max(1, int(round(base_span * tightness * 1.1)))
    for task in tasks:
        ratio = ef[task.id] / max(1, cp_len)
        slack = max(1, int(round((proj_deadline - cp_len) * ratio)))
        raw_dl = int(round((ef[task.id] + max(0, slack)) * tightness))
        task.deadline = max(task.duration, min(proj_deadline, max(ef[task.id], raw_dl)))
    return proj_deadline


def _make_random_task(idx: int, num_tasks: int, num_devs: int, window: int, rng: random.Random) -> Task:
    base_name = TASK_NAMES[(idx - 1) % len(TASK_NAMES)]
    suffix = f" {(idx - 1) // len(TASK_NAMES) + 1}" if num_tasks > len(TASK_NAMES) else ""
    duration = rng.randint(2, 6)
    demand = 1 if rng.random() < 0.65 else rng.randint(1, min(2, num_devs))
    candidates = list(range(max(1, idx - window), idx))
    max_preds = min(len(candidates), 2 if rng.random() < 0.75 else 3)
    pred_count = rng.randint(1 if idx > 2 else 0, max_preds) if candidates else 0
    return Task(id=idx, name=f"{base_name}{suffix}", duration=duration, demands=[demand], predecessors=sorted(rng.sample(candidates, pred_count)))


def generate_project(
    num_tasks: int = 15, num_developers: int = 3, tightness: float = 1.0, seed: int = 42,
    daily_rate: float = 150.0, overtime_rate: float = 225.0, name: str | None = None,
) -> Project:
    if num_tasks < 1 or num_developers < 1 or tightness <= 0:
        raise ValueError("Invalid generator parameters")
    rng = random.Random(seed)
    window = max(3, num_tasks // 5)
    tasks = [_make_random_task(idx, num_tasks, num_developers, window, rng) for idx in range(1, num_tasks + 1)]
    proj_deadline = _assign_deadlines(tasks, num_developers, tightness)
    proj = Project(
        name=name or f"Generated_{num_tasks}T_{num_developers}D_S{seed}",
        tasks=tasks, capacities=[num_developers], deadline=proj_deadline,
        daily_rate=daily_rate, overtime_rate=overtime_rate, source="generated",
    )
    validate_project(proj)
    return proj
