import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from src.models import Project, Schedule


def plot_gantt_chart(schedule: Schedule, project: Project):
    active = sorted([t for t in project.tasks if t.duration > 0], key=lambda t: (schedule.starts[t.id], t.id))
    fig, ax = plt.subplots(figsize=(10, max(3.5, min(12.0, 0.35 * len(active) + 1.5))))
    colors = ["#2563eb", "#0891b2", "#059669", "#7c3aed", "#d97706", "#dc2626"]
    labels = [f"#{t.id} {t.name[:22]}" for t in active]
    for idx, task in enumerate(active):
        st, dur, lanes = schedule.starts[task.id], task.duration, schedule.lanes.get(task.id, [])
        lane_txt = ",".join(f"D{x}" for x in lanes) if lanes else "-"
        late = project.deadline is not None and schedule.finishes[task.id] > project.deadline
        col = "#dc2626" if late else colors[((lanes[0] - 1) if lanes else 0) % len(colors)]
        ax.barh(idx, dur, left=st, height=0.65, color=col, alpha=0.88, edgecolor="#1e293b")
        ax.text(st + dur / 2, idx, lane_txt, va="center", ha="center", color="white", fontsize=8, fontweight="bold")
    if project.deadline is not None:
        ax.axvline(project.deadline, color="#ef4444", linestyle="--", linewidth=1.6, label=f"Deadline (Day {project.deadline})")
        ax.legend(loc="lower right", fontsize=8)
    ax.set_yticks(list(range(len(active))), labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("Time (Days)")
    ax.set_title(f"Schedule ({schedule.method.upper()}) — Makespan: {schedule.makespan} days")
    ax.grid(axis="x", linestyle=":", alpha=0.5)
    fig.tight_layout()
    return fig


def plot_dependency_graph(project: Project):
    fig, ax = plt.subplots(figsize=(9, 4.5))
    levels: dict[int, int] = {}
    for task in project.tasks:
        levels[task.id] = max((levels.get(p, 0) + 1 for p in task.predecessors), default=0)
    layers: dict[int, list[int]] = {}
    for task in project.tasks:
        layers.setdefault(levels[task.id], []).append(task.id)
    coords: dict[int, tuple[float, float]] = {}
    for lvl, tids in layers.items():
        for row, tid in enumerate(tids):
            coords[tid] = (float(lvl), float(-(row - (len(tids) - 1) / 2.0)))
    for task in project.tasks:
        x2, y2 = coords[task.id]
        for pred in task.predecessors:
            if pred in coords:
                x1, y1 = coords[pred]
                ax.annotate("", xy=(x2 - 0.12, y2), xytext=(x1 + 0.12, y1), arrowprops=dict(arrowstyle="->", color="#64748b", lw=1.1))
    for tid, (x, y) in coords.items():
        ax.scatter([x], [y], s=420, color="#1d4ed8", zorder=3)
        ax.text(x, y, str(tid), color="white", ha="center", va="center", fontsize=8, fontweight="bold", zorder=4)
    ax.set_title(f"Task Dependency DAG ({len(project.tasks)} tasks)")
    ax.axis("off")
    fig.tight_layout()
    return fig


def plot_mc_distribution(mc_map: dict, deadline: int | None):
    fig, ax = plt.subplots(figsize=(8.5, 4.0))
    palette = {"greedy": "#d97706", "ga": "#2563eb", "cpsat": "#059669", "reschedule": "#7c3aed", "repair": "#0891b2"}
    for key, res in mc_map.items():
        ax.hist(res["makespans"], bins=15, alpha=0.45, label=f"{key.upper()} (avg={res['avg_makespan']}d)", color=palette.get(key, "#334155"))
    if deadline is not None:
        ax.axvline(deadline, color="#dc2626", linestyle="--", linewidth=1.8, label=f"Deadline ({deadline}d)")
    ax.set_xlabel("Simulated Makespan (Days)")
    ax.set_ylabel("Frequency (out of 200 runs)")
    ax.set_title("Monte Carlo Duration Uncertainty (±30%)")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    return fig


def plot_ga_convergence(history: list[float]):
    fig, ax = plt.subplots(figsize=(7.5, 3.5))
    gens = list(range(1, len(history) + 1))
    ax.plot(gens, history, marker="o", markersize=3, linewidth=1.8, color="#2563eb")
    ax.set_xlabel("Generation")
    ax.set_ylabel("Best Fitness")
    ax.set_title("Genetic Algorithm Convergence")
    ax.grid(alpha=0.35)
    fig.tight_layout()
    return fig
