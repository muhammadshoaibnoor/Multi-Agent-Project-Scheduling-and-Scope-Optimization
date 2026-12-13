from dataclasses import dataclass, field


@dataclass
class Task:
    id: int
    name: str
    duration: int
    demands: list[int] = field(default_factory=lambda: [1])
    predecessors: list[int] = field(default_factory=list)
    deadline: int | None = None
    started: bool = False


@dataclass
class Project:
    name: str
    tasks: list[Task]
    capacities: list[int] = field(default_factory=lambda: [3])
    deadline: int | None = None
    daily_rate: float = 150.0
    overtime_rate: float = 225.0
    source: str = "generated"
    id: int | None = None


@dataclass
class Schedule:
    method: str
    starts: dict[int, int]
    finishes: dict[int, int]
    makespan: int
    runtime: float = 0.0
    order: list[int] = field(default_factory=list)
    lanes: dict[int, list[int]] = field(default_factory=dict)
    history: list[float] = field(default_factory=list)
    id: int | None = None


@dataclass
class EvaluationResult:
    method: str
    makespan: int
    missed_deadlines: int
    violated_tasks: list[int]
    overtime_days: int
    overtime_cost: float
    regular_cost: float
    total_cost: float
    utilization: float
    tasks_moved: int = 0
    moved_task_ids: list[int] = field(default_factory=list)
    deadline_met_prob: float | None = None
    mc_avg_makespan: float | None = None


@dataclass
class ChangeOrder:
    request_text: str
    added_tasks: list[Task]
    extra_days: int
    extra_overtime_cost: float
    extra_work_cost: float
    extra_total_cost: float
    suggested_price: float
    margin: float
    old_deadline: int | None
    suggested_deadline: int
    slipped_tasks: list[int]
    reasoning: str
    draft_text: str
    status: str = "pending"
    id: int | None = None


def task_map(project: Project) -> dict[int, Task]:
    return {t.id: t for t in project.tasks}


def validate_project(project: Project) -> None:
    if not project.capacities or any(c <= 0 for c in project.capacities):
        raise ValueError("Project capacities must be positive integers")
    if project.daily_rate < 0 or project.overtime_rate < 0:
        raise ValueError("Project rates cannot be negative")
    ids = [t.id for t in project.tasks]
    if len(ids) != len(set(ids)):
        raise ValueError("Task IDs must be unique")
    known = set(ids)
    res_count = len(project.capacities)
    for task in project.tasks:
        if task.duration < 0:
            raise ValueError(f"Task {task.id} has negative duration")
        if len(task.demands) != res_count:
            raise ValueError(f"Task {task.id} demands do not match resource count")
        for d, cap in zip(task.demands, project.capacities):
            if d < 0 or d > cap:
                raise ValueError(f"Task {task.id} demand {d} exceeds capacity {cap}")
        for pred in task.predecessors:
            if pred not in known or pred == task.id:
                raise ValueError(f"Task {task.id} has invalid predecessor {pred}")


def clone_project_with_tasks(project: Project, extra_tasks: list[Task]) -> Project:
    combined = [
        Task(
            id=t.id,
            name=t.name,
            duration=t.duration,
            demands=list(t.demands),
            predecessors=list(t.predecessors),
            deadline=t.deadline,
            started=t.started,
        )
        for t in (project.tasks + extra_tasks)
    ]
    updated = Project(
        name=project.name,
        tasks=combined,
        capacities=list(project.capacities),
        deadline=project.deadline,
        daily_rate=project.daily_rate,
        overtime_rate=project.overtime_rate,
        source=project.source,
        id=project.id,
    )
    validate_project(updated)
    return updated
