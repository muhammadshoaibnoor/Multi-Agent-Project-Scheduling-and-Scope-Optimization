import argparse
import sys
from src.config import check_configuration
from src.generator import generate_project
from src.pipeline import extract_client_request, plan_and_evaluate_project, process_confirmed_change


def run_check() -> int:
    status = check_configuration()
    gemini_mode = "Gemini enabled" if status["gemini_configured"] else "Rule-based fallback mode"
    print("Multi-Agent Project Scheduling and Scope Optimization")
    print(f"Database status: {status['mysql_message']}")
    print(f"Request parser status: {gemini_mode}")
    return 0 if status["mysql_connected"] else 1


def run_demo() -> int:
    code = run_check()
    proj = generate_project(num_tasks=15, num_developers=3, tightness=0.95, seed=42, name="Demo_Software_Project")
    base = plan_and_evaluate_project(proj, seed=42, mc_runs=200)
    req = "Please add an analytics export feature estimated at 6 days with 2 developers after Reporting Engine."
    ext = extract_client_request(req, proj, use_gemini=True)
    chg = process_confirmed_change(proj, base["schedules"]["ga"], req, ext["candidates"], current_day=6, margin=1.25)
    order = chg["change_order"]
    print(f"Baseline makespans (days) -> Greedy: {base['schedules']['greedy'].makespan}, GA: {base['schedules']['ga'].makespan}, CP-SAT: {base['schedules']['cpsat'].makespan}")
    print(f"Parser used: {ext['source']} | Extracted task: {ext['candidates'][0]['name']} ({ext['candidates'][0]['duration']}d)")
    print(f"After change -> Reschedule: {chg['schedules']['reschedule'].makespan}d, Repair: {chg['schedules']['repair'].makespan}d")
    print(f"Draft Change Order -> Price: ${order.suggested_price:.2f}, New Deadline: Day {order.suggested_deadline}, Status: {order.status}")
    return code


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-Agent Project Scheduling and Scope Optimization")
    parser.add_argument("--demo", action="store_true", help="Run non-destructive end-to-end pipeline demo")
    args = parser.parse_args()
    return run_demo() if args.demo else run_check()


if __name__ == "__main__":
    sys.exit(main())
