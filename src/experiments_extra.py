import json
import time
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from src.config import has_gemini_key
from src.generator import generate_project
from src.metrics import evaluate_schedule, monte_carlo_simulation
from src.request_agent import analyze_request
from src.scheduler import cpsat_schedule, ga_schedule, greedy_schedule, schedule_fitness


def run_exp5_monte_carlo(out_dir: Path) -> pd.DataFrame:
    rows: list[dict] = []
    for tight in (0.85, 1.00, 1.15):
        proj = generate_project(num_tasks=30, num_developers=3, tightness=tight, seed=42)
        for name, sch in (("greedy", greedy_schedule(proj)), ("ga", ga_schedule(proj, seed=42)), ("cpsat", cpsat_schedule(proj, time_limit=3.0))):
            mc = monte_carlo_simulation(sch, proj, runs=200, variation=0.30, seed=42)
            rows.append({
                "tightness": tight,
                "deadline": proj.deadline,
                "solver": name,
                "base_makespan": sch.makespan,
                "mc_avg_makespan": mc["avg_makespan"],
                "mc_p90_makespan": mc["p90_makespan"],
                "deadline_met_prob": mc["deadline_met_prob"],
                "deadline_met_pct": mc["deadline_met_pct"],
            })
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "exp5_monte_carlo.csv", index=False)
    _plot_exp5(df, out_dir / "exp5_monte_carlo.png")
    return df


def _plot_exp5(df: pd.DataFrame, path: Path) -> None:
    tights = sorted(df["tightness"].unique())
    x = np.arange(len(tights))
    fig, ax = plt.subplots(figsize=(8, 4.3))
    for idx, solver in enumerate(("greedy", "ga", "cpsat")):
        vals = [float(df[(df["tightness"] == t) & (df["solver"] == solver)]["deadline_met_pct"].iloc[0]) for t in tights]
        ax.bar(x + (idx - 1) * 0.25, vals, width=0.25, label=solver.upper())
    ax.set_xticks(x, [f"Tightness {t:.2f}" for t in tights])
    ax.set_ylabel("Deadline-Met Probability (%)")
    ax.set_title("Experiment 5: Monte Carlo Robustness (200 Runs, ±30% Duration)")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run_exp6_ga_tuning(out_dir: Path) -> pd.DataFrame:
    proj = generate_project(num_tasks=60, num_developers=4, tightness=0.90, seed=42)
    rows: list[dict] = []
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    for pop_sz in (15, 30, 60):
        for mut in (0.05, 0.20, 0.40):
            cfg = {"population_size": pop_sz, "generations": 50, "mutation_rate": mut}
            sch = ga_schedule(proj, seed=42, config=cfg)
            ev = evaluate_schedule(sch, proj)
            fit = round(schedule_fitness(sch, proj), 2)
            rows.append({"population_size": pop_sz, "mutation_rate": mut, "best_fitness": fit, "makespan": ev.makespan, "missed_deadlines": ev.missed_deadlines, "overtime_cost": ev.overtime_cost, "runtime_sec": round(sch.runtime, 5)})
            if mut == 0.20 or pop_sz == 30:
                ax.plot(range(1, len(sch.history) + 1), sch.history, linewidth=1.6, label=f"Pop={pop_sz}, Mut={mut}")
    ax.set_xlabel("Generation")
    ax.set_ylabel("Best Fitness")
    ax.set_title("Experiment 6: GA Convergence Across Population & Mutation Settings")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_dir / "exp6_ga_convergence.png", dpi=150)
    plt.close(fig)
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "exp6_ga_tuning.csv", index=False)
    return df


def _score_extraction(expected: list[dict], extracted: list[dict]) -> dict:
    wrong_tasks = abs(len(extracted) - len(expected))
    pairs = min(len(expected), len(extracted))
    wrong_dur, wrong_dem, miss_dep, extra_dep = 0, 0, 0, 0
    for idx in range(pairs):
        exp_t, got_t = expected[idx], extracted[idx]
        if int(got_t["duration"]) != int(exp_t["duration"]):
            wrong_dur += 1
        if int(got_t["demand"]) != int(exp_t["demand"]):
            wrong_dem += 1
        exp_p, got_p = set(exp_t["predecessors"]), set(got_t["predecessors"])
        miss_dep += len(exp_p - got_p)
        extra_dep += len(got_p - exp_p)
    exact = int(wrong_tasks == 0 and wrong_dur == 0 and wrong_dem == 0 and miss_dep == 0 and extra_dep == 0)
    return {"wrong_tasks": wrong_tasks, "wrong_durations": wrong_dur, "wrong_demands": wrong_dem, "missing_dependencies": miss_dep, "extra_dependencies": extra_dep, "exact_match": exact}


def run_exp7_llm_accuracy(out_dir: Path) -> pd.DataFrame:
    proj = generate_project(num_tasks=15, num_developers=3, tightness=1.0, seed=42)
    cases = json.loads(Path("data/tests_requests.json").read_text(encoding="utf-8"))
    rows: list[dict] = []
    modes = [("rule_based_fallback", False)] + ([("gemini", True)] if has_gemini_key() else [])
    for label, use_llm in modes:
        for case in cases:
            items, actual_src = analyze_request(case["request"], proj, use_gemini=use_llm)
            if use_llm:
                time.sleep(0.35)
            tag = "gemini" if (use_llm and actual_src == "gemini") else "rule_based_fallback"
            sc = _score_extraction(case["expected_tasks"], items)
            rows.append({"request_id": case["id"], "evaluated_mode": label, "actual_parser": tag, "expected_tasks": len(case["expected_tasks"]), "extracted_tasks": len(items), **sc})
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "exp7_llm_accuracy.csv", index=False)
    _plot_exp7(df, out_dir / "exp7_llm_accuracy.png")
    return df


def _plot_exp7(df: pd.DataFrame, path: Path) -> None:
    agg = df.groupby("evaluated_mode", as_index=False)[["wrong_tasks", "wrong_durations", "missing_dependencies"]].sum()
    cats = ["wrong_tasks", "wrong_durations", "missing_dependencies"]
    x = np.arange(len(cats))
    fig, ax = plt.subplots(figsize=(7.8, 4.2))
    modes = agg["evaluated_mode"].tolist()
    for idx, mode in enumerate(modes):
        vals = [int(agg[agg["evaluated_mode"] == mode][c].iloc[0]) for c in cats]
        ax.bar(x + (idx - (len(modes) - 1) / 2.0) * 0.3, vals, width=0.3, label=mode)
    ax.set_xticks(x, ["Wrong Tasks", "Wrong Durations", "Missing Dependencies"])
    ax.set_ylabel("Total Error Count (across 18 requests)")
    ax.set_title("Experiment 7: Request Extraction Errors")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
