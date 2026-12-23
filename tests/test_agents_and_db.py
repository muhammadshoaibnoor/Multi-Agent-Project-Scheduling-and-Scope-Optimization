import json
from pathlib import Path
import pytest
from src import database as db
from src.generator import generate_project
from src.metrics import compare_schedules, evaluate_schedule, monte_carlo_simulation
from src.models import Task
from src.pipeline import extract_client_request, persist_workflow, plan_and_evaluate_project, process_confirmed_change
from src.recommendation_agent import approve_change_order, generate_change_order
from src.request_agent import analyze_request, confirm_extracted_tasks, validate_extracted_items
from src.scheduler import ga_schedule, repair_schedule


def test_fallback_parser_works_without_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    proj = generate_project(num_tasks=15, num_developers=3, tightness=1.0, seed=42)
    req = "Please add a Stripe checkout module taking 4 days with 2 developers after Core Backend API."
    items, source = analyze_request(req, proj, use_gemini=True)
    assert source == "rule_based"
    assert len(items) == 1
    assert items[0]["duration"] == 4
    assert items[0]["demand"] == 2
    assert 5 in items[0]["predecessors"]
    tasks = confirm_extracted_tasks(items, proj)
    assert len(tasks) == 1 and tasks[0].id == 16


def test_json_validation_rejects_bad_payload_and_requests_dataset_valid() -> None:
    proj = generate_project(num_tasks=15, num_developers=3, tightness=1.0, seed=42)
    with pytest.raises(ValueError):
        validate_extracted_items("not-a-list", proj)
    with pytest.raises(ValueError):
        validate_extracted_items([{"name": "", "duration": 0}], proj)
    dataset = json.loads(Path("data/tests_requests.json").read_text(encoding="utf-8"))
    assert 15 <= len(dataset) <= 20


def test_metrics_monte_carlo_and_recommendation() -> None:
    proj = generate_project(num_tasks=15, num_developers=3, tightness=0.95, seed=42)
    base_sched = ga_schedule(proj, seed=42)
    ev = evaluate_schedule(base_sched, proj)
    assert ev.makespan == base_sched.makespan and 0.0 <= ev.utilization <= 100.0
    mc1 = monte_carlo_simulation(base_sched, proj, runs=200, seed=42)
    mc2 = monte_carlo_simulation(base_sched, proj, runs=200, seed=42)
    assert mc1["avg_makespan"] == mc2["avg_makespan"]
    assert 0.0 <= mc1["deadline_met_prob"] <= 1.0
    extra = [Task(id=16, name="Analytics Portal", duration=6, demands=[2], predecessors=[10])]
    u_proj, u_sched = repair_schedule(proj, base_sched, extra, current_day=6)
    cmp_res = compare_schedules(base_sched, proj, u_sched, u_proj)
    assert cmp_res["extra_total_cost"] >= cmp_res["extra_overtime_cost"]
    order = generate_change_order("Add analytics portal", extra, proj, base_sched, u_proj, u_sched, margin=1.25)
    assert order.status == "pending"
    assert order.suggested_price == round(order.extra_total_cost * 1.25, 2)


def test_mysql_crud_isolated_on_test_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "")
    real_projects_before = db.list_projects(prefix="")
    real_changes_before = db.load_change_requests(prefix="")
    prefix = "test_pytest_"
    db.drop_test_tables(prefix)
    try:
        proj = generate_project(num_tasks=10, num_developers=3, tightness=0.95, seed=42)
        base = plan_and_evaluate_project(proj, seed=42, mc_runs=50)
        ext = extract_client_request("Add PDF report export taking 3 days with 1 developer after Database Schema.", proj, use_gemini=False)
        chg = process_confirmed_change(proj, base["schedules"]["ga"], ext["request_text"], ext["candidates"], current_day=4, margin=1.2, mc_runs=50)
        saved = persist_workflow(base, chg, approve=False, prefix=prefix)
        pid, cid = saved["project_id"], saved["change_request_id"]
        loaded_proj = db.load_project(pid, prefix=prefix)
        assert loaded_proj is not None and len(loaded_proj.tasks) == 10
        assert len(db.load_schedules(loaded_proj, prefix=prefix)) == 5
        approve_change_order(chg["change_order"], project_id=pid, prefix=prefix)
        crs = db.load_change_requests(pid, prefix=prefix)
        assert len(crs) == 1 and crs[0]["id"] == cid and crs[0]["status"] == "approved"
    finally:
        db.drop_test_tables(prefix)
    assert len(db.list_projects(prefix="")) == len(real_projects_before)
    assert len(db.load_change_requests(prefix="")) == len(real_changes_before)
