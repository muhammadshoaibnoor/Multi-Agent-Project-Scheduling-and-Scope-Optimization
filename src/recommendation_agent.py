from src import database as db
from src.metrics import compare_schedules
from src.models import ChangeOrder, Project, Schedule, Task, task_map


def _format_task_list(tasks: list[Task]) -> str:
    lines: list[str] = []
    for task in tasks:
        devs = task.demands[0] if task.demands else 1
        deps = ", ".join(str(p) for p in task.predecessors) if task.predecessors else "None"
        lines.append(f"- Task #{task.id} {task.name}: {task.duration} days, {devs} developer(s), depends on [{deps}]")
    return "\n".join(lines)


def _build_reasoning(
    impact: dict,
    old_project: Project,
    new_project: Project,
    new_schedule: Schedule,
    suggested_deadline: int,
    margin: float,
    suggested_price: float,
) -> str:
    tmap = task_map(new_project)
    slipped_ids = impact["slipped_tasks"]
    slipped_names = ", ".join(f"#{tid} {tmap[tid].name}" for tid in slipped_ids[:8]) if slipped_ids else "None"
    old_dl_text = f"day {old_project.deadline}" if old_project.deadline is not None else "no fixed deadline"
    return (
        f"Adding the requested scope shifts completion by +{impact['extra_days']} day(s) to day {new_schedule.makespan} "
        f"using '{new_schedule.method}' ({impact['new_eval'].tasks_moved} existing task(s) moved). "
        f"Against the previous deadline ({old_dl_text}), slipped or delayed tasks: {slipped_names}. "
        f"Incremental delivery cost is ${impact['extra_total_cost']:.2f} "
        f"(${impact['extra_work_cost']:.2f} regular work + ${impact['extra_overtime_cost']:.2f} overtime). "
        f"Applying a {margin:.2f}x margin yields a suggested price of ${suggested_price:.2f} "
        f"and a recommended new deadline of day {suggested_deadline}."
    )


def _format_draft_order(
    project_name: str,
    request_text: str,
    added_tasks: list[Task],
    old_deadline: int | None,
    suggested_deadline: int,
    impact: dict,
    margin: float,
    suggested_price: float,
    reasoning: str,
) -> str:
    old_dl_str = f"Day {old_deadline}" if old_deadline is not None else "Unset"
    slipped_str = ", ".join(f"#{tid}" for tid in impact["slipped_tasks"]) or "None"
    return (
        f"CHANGE ORDER DRAFT — {project_name}\n"
        f"Status: PENDING OWNER APPROVAL\n\n"
        f"Client Request:\n{request_text.strip()}\n\n"
        f"Added Scope:\n{_format_task_list(added_tasks)}\n\n"
        f"Schedule & Cost Impact:\n"
        f"- Extra Project Days: +{impact['extra_days']} day(s)\n"
        f"- Tasks Slipped / Delayed: {slipped_str}\n"
        f"- Extra Base Work Cost: ${impact['extra_work_cost']:.2f}\n"
        f"- Extra Overtime Cost: ${impact['extra_overtime_cost']:.2f}\n"
        f"- Total Incremental Cost: ${impact['extra_total_cost']:.2f}\n"
        f"- Pricing Margin: {margin:.2f}x\n"
        f"- Suggested Change Order Price: ${suggested_price:.2f}\n"
        f"- Previous Deadline: {old_dl_str}\n"
        f"- Suggested New Deadline: Day {suggested_deadline}\n\n"
        f"Reasoning:\n{reasoning}\n"
    )


def generate_change_order(
    request_text: str, added_tasks: list[Task], old_project: Project, old_schedule: Schedule,
    new_project: Project, new_schedule: Schedule, margin: float = 1.25, risk_buffer_days: int = 0,
) -> ChangeOrder:
    if margin < 1.0:
        raise ValueError("Margin must be at least 1.0")
    impact = compare_schedules(old_schedule, old_project, new_schedule, new_project)
    price = round(impact["extra_total_cost"] * margin, 2)
    base_dl = old_project.deadline if old_project.deadline is not None else old_schedule.makespan
    new_dl = max(base_dl, new_schedule.makespan) + max(0, int(risk_buffer_days))
    reasoning = _build_reasoning(impact, old_project, new_project, new_schedule, new_dl, margin, price)
    draft = _format_draft_order(old_project.name, request_text, added_tasks, old_project.deadline, new_dl, impact, margin, price, reasoning)
    return ChangeOrder(
        request_text=request_text, added_tasks=added_tasks, extra_days=impact["extra_days"],
        extra_overtime_cost=impact["extra_overtime_cost"], extra_work_cost=impact["extra_work_cost"],
        extra_total_cost=impact["extra_total_cost"], suggested_price=price, margin=margin,
        old_deadline=old_project.deadline, suggested_deadline=new_dl, slipped_tasks=impact["slipped_tasks"],
        reasoning=reasoning, draft_text=draft, status="pending",
    )


def approve_change_order(
    order: ChangeOrder,
    project_id: int | None = None,
    prefix: str = "",
) -> ChangeOrder:
    order.status = "approved"
    order.draft_text = order.draft_text.replace("Status: PENDING OWNER APPROVAL", "Status: APPROVED BY OWNER")
    if project_id is not None:
        if order.id is None:
            db.save_change_request(project_id, order, prefix=prefix)
        else:
            db.update_change_request_status(order.id, "approved", prefix=prefix)
    return order
