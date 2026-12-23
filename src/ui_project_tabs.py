import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from src.charts import plot_dependency_graph
from src.generator import generate_project
from src.models import Project, Task, validate_project
from src.pipeline import plan_and_evaluate_project
from src.psplib_loader import list_psplib_files, load_best_known, load_psplib_sm


def refresh_baseline(project: Project) -> None:
    st.session_state["project"] = project
    st.session_state["baseline"] = plan_and_evaluate_project(project, seed=42, mc_runs=200)
    st.session_state["extracted_candidates"] = None
    st.session_state["change_result"] = None


def render_dashboard_tab() -> None:
    proj: Project = st.session_state["project"]
    base: dict = st.session_state["baseline"]
    ev_ga = base["evaluations"]["ga"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tasks", str(len(proj.tasks)))
    c2.metric("Team capacity", f"{proj.capacities[0]} devs")
    c3.metric("GA makespan", f"{ev_ga.makespan} days")
    c4.metric("Deadline-met probability", f"{round((ev_ga.deadline_met_prob or 0) * 100, 1)}%")
    rows = []
    for key in ("greedy", "ga", "cpsat"):
        sch = base["schedules"][key]
        ev = base["evaluations"][key]
        rows.append({
            "Solver": key.upper(),
            "Makespan (days)": ev.makespan,
            "Missed deadlines": ev.missed_deadlines,
            "Overtime cost ($)": ev.overtime_cost,
            "Total cost ($)": ev.total_cost,
            "Utilization (%)": ev.utilization,
            "Runtime (s)": round(sch.runtime, 4),
            "MC deadline prob (%)": round((ev.deadline_met_prob or 0) * 100, 1),
        })
    st.subheader("Baseline solver summary")
    st.dataframe(pd.DataFrame(rows), alt="Comparison of Greedy, GA, and CP-SAT baseline schedules")


def _render_generated_loader() -> None:
    with st.form("gen_project_form"):
        c1, c2, c3, c4 = st.columns(4)
        n_tasks = int(c1.selectbox("Number of tasks", [10, 15, 30, 60, 120], index=1))
        n_devs = int(c2.slider("Developers", 2, 6, 3))
        tight = float(c3.slider("Deadline tightness", 0.75, 1.35, 1.0, 0.05))
        seed = int(c4.number_input("Random seed", min_value=1, value=42, step=1))
        if st.form_submit_button("Generate & schedule project"):
            refresh_baseline(generate_project(n_tasks, n_devs, tight, seed))
            st.success(f"Generated project with {n_tasks} tasks and {n_devs} developers.")


def _render_psplib_loader() -> None:
    files = list_psplib_files("data")
    names = [str(p) for p in files]
    if not names:
        st.info("No .sm files found in data/.")
        return
    chosen = st.selectbox("Select PSPLIB .sm file", names, key="psplib_file_select")
    if st.button("Load PSPLIB benchmark", key="btn_load_psplib"):
        proj = load_psplib_sm(chosen)
        refresh_baseline(proj)
        bk = load_best_known().get(proj.name)
        msg = f"Loaded PSPLIB '{proj.name}' ({len(proj.tasks)} jobs, capacities={proj.capacities})."
        st.success(msg + (f" Best-known makespan: {bk} days." if bk else ""))


def _render_manual_loader() -> None:
    with st.form("manual_project_form"):
        name = st.text_input("Project name", value="Custom Software Project")
        c1, c2 = st.columns(2)
        devs = int(c1.number_input("Team developers", min_value=1, max_value=20, value=3))
        dl = int(c2.number_input("Project deadline (days)", min_value=5, max_value=365, value=20))
        if st.form_submit_button("Create starter manual project"):
            tasks = [
                Task(1, "Requirements & Design", 3, [1], [], dl // 3),
                Task(2, "Backend Implementation", 6, [min(2, devs)], [1], (2 * dl) // 3),
                Task(3, "Frontend UI", 5, [1], [1], (2 * dl) // 3),
                Task(4, "Testing & Release", 3, [1], [2, 3], dl),
            ]
            refresh_baseline(Project(name=name, tasks=tasks, capacities=[devs], deadline=dl, source="manual"))
            st.success(f"Created manual project '{name}'.")


def render_create_load_tab() -> None:
    mode = st.segmented_control("Project source", ["Generated", "PSPLIB", "Manual"], default="Generated", key="src_mode")
    if mode == "PSPLIB":
        _render_psplib_loader()
    elif mode == "Manual":
        _render_manual_loader()
    else:
        _render_generated_loader()


def render_developer_settings_tab() -> None:
    proj: Project = st.session_state["project"]
    with st.form("dev_settings_form"):
        max_dem = max((t.demands[0] for t in proj.tasks if t.demands), default=1)
        devs = int(st.number_input("Number of developers", min_value=max(1, max_dem), max_value=30, value=int(proj.capacities[0])))
        daily = float(st.number_input("Regular daily rate ($/developer-day)", min_value=0.0, value=float(proj.daily_rate), step=10.0))
        ot = float(st.number_input("Overtime rate ($/developer-day)", min_value=0.0, value=float(proj.overtime_rate), step=10.0))
        dl_val = int(proj.deadline or 30)
        dl = int(st.number_input("Project deadline (days, 0 for none)", min_value=0, value=dl_val if proj.deadline is not None else 0))
        if st.form_submit_button("Apply developer & rate settings"):
            proj.capacities[0] = devs
            proj.daily_rate, proj.overtime_rate = daily, ot
            proj.deadline = dl if dl > 0 else None
            refresh_baseline(proj)
            st.success("Updated team settings and recalculated schedules.")


def render_task_management_tab() -> None:
    proj: Project = st.session_state["project"]
    df = pd.DataFrame([
        {"ID": t.id, "Name": t.name, "Duration (days)": t.duration, "Devs": t.demands[0], "Predecessors": ",".join(map(str, t.predecessors)), "Deadline": t.deadline}
        for t in proj.tasks
    ])
    st.dataframe(df, alt="Current project tasks, durations, developer demands, and predecessors")
    with st.expander("Add a task manually"):
        with st.form("add_manual_task_form"):
            next_id = max((t.id for t in proj.tasks), default=0) + 1
            t_name = st.text_input("Task name", value=f"Feature Task {next_id}")
            c1, c2, c3 = st.columns(3)
            dur = int(c1.number_input("Duration (days)", min_value=1, max_value=90, value=3))
            dem = int(c2.number_input("Developer demand", min_value=1, max_value=max(1, proj.capacities[0]), value=1))
            preds = c3.multiselect("Predecessors", [t.id for t in proj.tasks])
            if st.form_submit_button("Add task & reschedule"):
                proj.tasks.append(Task(id=next_id, name=t_name.strip() or f"Task {next_id}", duration=dur, demands=[dem] + [0] * (len(proj.capacities) - 1), predecessors=sorted(preds), deadline=proj.deadline))
                validate_project(proj)
                refresh_baseline(proj)
                st.success(f"Added Task #{next_id} and updated schedules.")
    fig = plot_dependency_graph(proj)
    st.pyplot(fig)
    plt.close(fig)
