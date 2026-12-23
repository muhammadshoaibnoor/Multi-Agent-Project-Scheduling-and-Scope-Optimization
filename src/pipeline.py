from src import database as db
from src.metrics import compare_schedules, evaluate_schedule, monte_carlo_simulation
from src.models import ChangeOrder, Project, Schedule
from src.recommendation_agent import approve_change_order, generate_change_order
from src.request_agent import analyze_request, confirm_extracted_tasks
from src.scheduler import build_dependency_graph, cpsat_schedule, ga_schedule, greedy_schedule, repair_schedule, reschedule_from_scratch


def plan_and_evaluate_project(
    project: Project,
    seed: int = 42,
    mc_runs: int = 200,
    cpsat_limit: float = 5.0,
) -> dict:
    graph = build_dependency_graph(project)
    schedules = {
        "greedy": greedy_schedule(project),
        "ga": ga_schedule(project, seed=seed),
        "cpsat": cpsat_schedule(project, time_limit=cpsat_limit),
    }
    evaluations = {}
    monte_carlo = {}
    for key, sched in schedules.items():
        ev = evaluate_schedule(sched, project)
        mc = monte_carlo_simulation(sched, project, runs=mc_runs, seed=seed)
        ev.deadline_met_prob = mc["deadline_met_prob"]
        ev.mc_avg_makespan = mc["avg_makespan"]
        evaluations[key] = ev
        monte_carlo[key] = mc
    return {"project": project, "graph": graph, "schedules": schedules, "evaluations": evaluations, "monte_carlo": monte_carlo}


def extract_client_request(request_text: str, project: Project, use_gemini: bool = True) -> dict:
    candidates, source = analyze_request(request_text, project, use_gemini=use_gemini)
    return {"request_text": request_text, "candidates": candidates, "source": source}


def process_confirmed_change(
    project: Project, base_schedule: Schedule, request_text: str, reviewed_items: list[dict],
    current_day: int | None = None, margin: float = 1.25, selected_mode: str = "reschedule", seed: int = 42, mc_runs: int = 200,
) -> dict:
    added_tasks = confirm_extracted_tasks(reviewed_items, project)
    modes = {
        "reschedule": reschedule_from_scratch(project, added_tasks, seed=seed),
        "repair": repair_schedule(project, base_schedule, added_tasks, current_day=current_day),
    }
    comparisons, evals, mc_map = {}, {}, {}
    for mode, (u_proj, u_sched) in modes.items():
        cmp_res = compare_schedules(base_schedule, project, u_sched, u_proj)
        mc = monte_carlo_simulation(u_sched, u_proj, runs=mc_runs, seed=seed)
        cmp_res["new_eval"].deadline_met_prob, cmp_res["new_eval"].mc_avg_makespan = mc["deadline_met_prob"], mc["avg_makespan"]
        comparisons[mode], evals[mode], mc_map[mode] = cmp_res, cmp_res["new_eval"], mc
    chosen_key = "repair" if selected_mode == "repair" else "reschedule"
    c_proj, c_sched = modes[chosen_key]
    order = generate_change_order(request_text, added_tasks, project, base_schedule, c_proj, c_sched, margin=margin)
    return {"added_tasks": added_tasks, "updated_project": c_proj, "schedules": {k: v[1] for k, v in modes.items()}, "evaluations": evals, "comparisons": comparisons, "monte_carlo": mc_map, "selected_mode": chosen_key, "change_order": order}


def persist_workflow(
    baseline_state: dict,
    change_state: dict | None = None,
    approve: bool = False,
    prefix: str = "",
) -> dict:
    project: Project = baseline_state["project"]
    pid = project.id if project.id is not None else db.save_project(project, prefix=prefix)
    saved_schedules: dict[str, int] = {}
    for key, sched in baseline_state["schedules"].items():
        saved_schedules[key] = db.save_schedule(pid, sched, prefix=prefix)
    change_id = None
    if change_state is not None:
        for key, sched in change_state["schedules"].items():
            saved_schedules[key] = db.save_schedule(pid, sched, prefix=prefix)
        order: ChangeOrder = change_state["change_order"]
        change_id = db.save_change_request(pid, order, prefix=prefix)
        if approve:
            approve_change_order(order, project_id=pid, prefix=prefix)
    return {"project_id": pid, "schedule_ids": saved_schedules, "change_request_id": change_id}
