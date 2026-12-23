from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from src.generator import generate_project
from src.metrics import evaluate_schedule
from src.models import Task
from src.psplib_loader import list_psplib_files, load_best_known, load_psplib_sm
from src.scheduler import cpsat_schedule, ga_schedule, greedy_schedule, repair_schedule, reschedule_from_scratch


def run_exp1_and_exp3(out_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict] = []
    for n_tasks in (10, 30, 60, 120):
        for seed in (42, 43, 44):
            proj = generate_project(num_tasks=n_tasks, num_developers=4, tightness=0.95, seed=seed)
            for name, sch in (("greedy", greedy_schedule(proj)), ("ga", ga_schedule(proj, seed=seed)), ("cpsat", cpsat_schedule(proj, time_limit=3.0))):
                ev = evaluate_schedule(sch, proj)
                rows.append({"num_tasks": n_tasks, "seed": seed, "solver": name, "makespan": ev.makespan, "missed_deadlines": ev.missed_deadlines, "overtime_cost": ev.overtime_cost, "utilization": ev.utilization, "runtime_sec": round(sch.runtime, 5)})
    df1 = pd.DataFrame(rows)
    df1.to_csv(out_dir / "exp1_solver_comparison.csv", index=False)
    df3 = df1.groupby(["num_tasks", "solver"], as_index=False)[["makespan", "missed_deadlines", "overtime_cost", "utilization", "runtime_sec"]].mean().round(4)
    df3.to_csv(out_dir / "exp3_scalability.csv", index=False)
    _plot_exp1(df3, out_dir / "exp1_solver_makespan.png")
    _plot_exp3(df3, out_dir / "exp3_scalability.png")
    return df1, df3


def _plot_exp1(agg: pd.DataFrame, path: Path) -> None:
    sizes = sorted(agg["num_tasks"].unique())
    x = np.arange(len(sizes))
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for idx, solver in enumerate(("greedy", "ga", "cpsat")):
        vals = [float(agg[(agg["num_tasks"] == s) & (agg["solver"] == solver)]["makespan"].iloc[0]) for s in sizes]
        ax.bar(x + (idx - 1) * 0.25, vals, width=0.25, label=solver.upper())
    ax.set_xticks(x, [f"{s} tasks" for s in sizes])
    ax.set_ylabel("Mean Makespan (Days)")
    ax.set_title("Experiment 1: Mean Makespan by Project Size")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def _plot_exp3(agg: pd.DataFrame, path: Path) -> None:
    sizes = sorted(agg["num_tasks"].unique())
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for solver, marker in (("greedy", "o"), ("ga", "s"), ("cpsat", "^")):
        vals = [float(agg[(agg["num_tasks"] == s) & (agg["solver"] == solver)]["runtime_sec"].iloc[0]) for s in sizes]
        ax.plot(sizes, vals, marker=marker, linewidth=2, label=solver.upper())
    ax.set_xlabel("Number of Tasks")
    ax.set_ylabel("Mean Runtime (Seconds)")
    ax.set_title("Experiment 3: Solver Runtime Scalability")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run_exp2_psplib(out_dir: Path) -> pd.DataFrame:
    best_known = load_best_known("data/psplib_best_known.csv")
    rows: list[dict] = []
    for sm_path in list_psplib_files("data"):
        proj = load_psplib_sm(sm_path)
        bk = best_known.get(proj.name)
        if not bk:
            continue
        set_tag = "j60" if len(proj.tasks) > 40 else "j30"
        for name, sch in (("greedy", greedy_schedule(proj)), ("ga", ga_schedule(proj, seed=42)), ("cpsat", cpsat_schedule(proj, time_limit=4.0))):
            gap = round(((sch.makespan - bk) / bk) * 100.0, 2)
            rows.append({"instance": proj.name, "set": set_tag, "best_known": bk, "solver": name, "makespan": sch.makespan, "gap_pct": gap, "runtime_sec": round(sch.runtime, 5)})
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "exp2_psplib_gap.csv", index=False)
    _plot_exp2(df, out_dir / "exp2_psplib_gap.png")
    return df


def _plot_exp2(df: pd.DataFrame, path: Path) -> None:
    insts = list(dict.fromkeys(df["instance"].tolist()))
    x = np.arange(len(insts))
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for idx, solver in enumerate(("greedy", "ga", "cpsat")):
        vals = [float(df[(df["instance"] == i) & (df["solver"] == solver)]["gap_pct"].iloc[0]) for i in insts]
        ax.bar(x + (idx - 1) * 0.25, vals, width=0.25, label=solver.upper())
    ax.set_xticks(x, insts, rotation=25, ha="right")
    ax.set_ylabel("Gap to Best-Known Makespan (%)")
    ax.set_title("Experiment 2: PSPLIB j30 & j60 Optimality Gap")
    ax.legend()
    ax.grid(axis="y", alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run_exp4_change_strategies(out_dir: Path) -> pd.DataFrame:
    rows: list[dict] = []
    for n_tasks in (15, 30, 60):
        for seed in (42, 43):
            proj = generate_project(num_tasks=n_tasks, num_developers=3, tightness=0.95, seed=seed)
            base_sch = ga_schedule(proj, seed=seed)
            t1_id = n_tasks + 1
            extra = [
                Task(id=t1_id, name="New Feature API", duration=5, demands=[2], predecessors=[max(1, n_tasks // 3)]),
                Task(id=t1_id + 1, name="New Feature QA", duration=3, demands=[1], predecessors=[t1_id]),
            ]
            cutoff = base_sch.makespan // 3
            p_res, s_res = reschedule_from_scratch(proj, extra, seed=seed)
            p_rep, s_rep = repair_schedule(proj, base_sch, extra, current_day=cutoff)
            for label, u_proj, u_sch in (("reschedule", p_res, s_res), ("repair", p_rep, s_rep)):
                ev = evaluate_schedule(u_sch, u_proj, old_schedule=base_sch)
                rows.append({"num_tasks": n_tasks, "seed": seed, "strategy": label, "old_makespan": base_sch.makespan, "new_makespan": ev.makespan, "missed_deadlines": ev.missed_deadlines, "overtime_cost": ev.overtime_cost, "tasks_moved": ev.tasks_moved, "runtime_sec": round(u_sch.runtime, 5)})
    df = pd.DataFrame(rows)
    df.to_csv(out_dir / "exp4_reschedule_vs_repair.csv", index=False)
    _plot_exp4(df, out_dir / "exp4_reschedule_vs_repair.png")
    return df


def _plot_exp4(df: pd.DataFrame, path: Path) -> None:
    agg = df.groupby(["num_tasks", "strategy"], as_index=False)[["new_makespan", "tasks_moved"]].mean()
    sizes = sorted(agg["num_tasks"].unique())
    x = np.arange(len(sizes))
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(9.5, 4.2))
    for idx, strat in enumerate(("reschedule", "repair")):
        spans = [float(agg[(agg["num_tasks"] == s) & (agg["strategy"] == strat)]["new_makespan"].iloc[0]) for s in sizes]
        moved = [float(agg[(agg["num_tasks"] == s) & (agg["strategy"] == strat)]["tasks_moved"].iloc[0]) for s in sizes]
        ax1.bar(x + (idx - 0.5) * 0.32, spans, width=0.32, label=strat.upper())
        ax2.bar(x + (idx - 0.5) * 0.32, moved, width=0.32, label=strat.upper())
    ax1.set_xticks(x, [f"{s}T" for s in sizes])
    ax1.set_ylabel("Mean New Makespan (Days)")
    ax1.set_title("Makespan After Change")
    ax1.legend()
    ax2.set_xticks(x, [f"{s}T" for s in sizes])
    ax2.set_ylabel("Mean Existing Tasks Moved")
    ax2.set_title("Schedule Disruption (Tasks Moved)")
    ax2.legend()
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
