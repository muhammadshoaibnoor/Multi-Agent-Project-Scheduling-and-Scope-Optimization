import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st
from src.charts import plot_ga_convergence, plot_gantt_chart, plot_mc_distribution
from src.models import Project
from src.pipeline import extract_client_request, process_confirmed_change


def render_gantt_tab() -> None:
    proj: Project = st.session_state["project"]
    base: dict = st.session_state["baseline"]
    chg: dict | None = st.session_state.get("change_result")
    options = ["greedy", "ga", "cpsat"] + (["reschedule", "repair"] if chg else [])
    choice = st.segmented_control("Schedule to visualize", options, default="ga", key="gantt_choice") or "ga"
    target_proj = chg["updated_project"] if (chg and choice in ("reschedule", "repair")) else proj
    sched = chg["schedules"][choice] if (chg and choice in ("reschedule", "repair")) else base["schedules"][choice]
    fig = plot_gantt_chart(sched, target_proj)
    st.pyplot(fig)
    plt.close(fig)
    if sched.history:
        c_fig = plot_ga_convergence(sched.history)
        st.pyplot(c_fig)
        plt.close(c_fig)


def _parse_edited_rows(df: pd.DataFrame, project: Project) -> list[dict]:
    next_id = max((t.id for t in project.tasks), default=0) + 1
    out: list[dict] = []
    for idx, row in enumerate(df.to_dict("records")):
        name = str(row.get("name") or "").strip()
        if not name:
            continue
        preds_raw = str(row.get("predecessors") or "").strip()
        preds = [int(x.strip()) for x in preds_raw.split(",") if x.strip().isdigit()]
        out.append({
            "id": int(row.get("id") or (next_id + idx)),
            "name": name,
            "duration": max(1, int(row.get("duration") or 1)),
            "demand": max(1, int(row.get("demand") or 1)),
            "predecessors": preds,
            "deadline": None,
        })
    return out


def _render_candidate_review(cands: list[dict], proj: Project, base: dict) -> None:
    st.caption(f"Extracted via: {st.session_state.get('parser_source', 'rule_based').upper()} — Review and edit tasks below before confirming.")
    init_df = pd.DataFrame([{"id": c["id"], "name": c["name"], "duration": c["duration"], "demand": c["demand"], "predecessors": ",".join(map(str, c["predecessors"]))} for c in cands])
    edited_df = st.data_editor(init_df, num_rows="dynamic", key="candidate_editor", alt="Editable extracted tasks from client request")
    c1, c2, c3 = st.columns(3)
    ga_span = base["schedules"]["ga"].makespan
    curr_day = int(c1.number_input("Request arrival day", min_value=0, max_value=max(1, ga_span), value=min(6, ga_span // 3), key="inp_curr_day"))
    margin = float(c2.number_input("Price margin multiplier", min_value=1.0, max_value=3.0, value=1.25, step=0.05, key="inp_margin"))
    mode = c3.selectbox("Change order schedule mode", ["reschedule", "repair"], index=0, key="sel_change_mode")
    if st.button("Confirm edited tasks & run re-scheduling", key="btn_confirm_reschedule"):
        try:
            reviewed = _parse_edited_rows(edited_df, proj)
            if not reviewed:
                st.warning("At least one valid task row is required to re-schedule.")
                return
            st.session_state["extracted_candidates"], st.session_state["human_confirmed_tasks"] = reviewed, True
            st.session_state["change_result"] = process_confirmed_change(proj, base["schedules"]["ga"], st.session_state["request_text"], reviewed, current_day=curr_day, margin=margin, selected_mode=mode)
            st.success("Confirmed edited tasks, generated reschedule & repair plans, and drafted change order.")
        except ValueError as exc:
            st.error(f"Validation error in edited tasks: {exc}")


def render_client_request_tab() -> None:
    proj, base = st.session_state["project"], st.session_state["baseline"]
    default_req = "Please add a client analytics export portal taking 6 days with 2 developers after Reporting Engine."
    req_text = st.text_area("Paste client feature request", value=st.session_state.get("request_text", default_req), key="client_request_input")
    use_llm = st.checkbox("Use Gemini API (automatic rule-based fallback if unavailable)", value=True, key="chk_use_gemini")
    if st.button("Extract tasks with agent", key="btn_extract_request"):
        if not req_text or not req_text.strip():
            st.warning("Please enter a client feature request before extracting tasks.")
            return
        try:
            res = extract_client_request(req_text, proj, use_gemini=use_llm)
            st.session_state["request_text"], st.session_state["parser_source"] = req_text, res["source"]
            st.session_state["extracted_candidates"], st.session_state["change_result"], st.session_state["human_confirmed_tasks"] = res["candidates"], None, False
        except ValueError as exc:
            st.error(str(exc))
            return
    cands = st.session_state.get("extracted_candidates")
    if not cands:
        st.info("Step 1: Paste a client request and click 'Extract tasks with agent' to review candidate tasks.")
    else:
        _render_candidate_review(cands, proj, base)


def render_risk_tab() -> None:
    proj: Project = st.session_state["project"]
    base: dict = st.session_state["baseline"]
    chg: dict | None = st.session_state.get("change_result")
    mc_all = dict(base["monte_carlo"])
    if chg:
        mc_all.update(chg["monte_carlo"])
    rows = [
        {"Schedule": k.upper(), "Target deadline": v["target_deadline"], "Deadline-met prob (%)": v["deadline_met_pct"], "Avg makespan (days)": v["avg_makespan"], "P90 makespan (days)": v["p90_makespan"], "Std dev (days)": v["std_makespan"]}
        for k, v in mc_all.items()
    ]
    st.dataframe(pd.DataFrame(rows), alt="Monte Carlo 200-run schedule risk metrics")
    fig = plot_mc_distribution(mc_all, proj.deadline)
    st.pyplot(fig)
    plt.close(fig)


def render_cost_tab() -> None:
    proj: Project = st.session_state["project"]
    base: dict = st.session_state["baseline"]
    chg: dict | None = st.session_state.get("change_result")
    eval_all = dict(base["evaluations"])
    if chg:
        eval_all.update(chg["evaluations"])
    c1, c2 = st.columns(2)
    c1.metric("Regular rate", f"${proj.daily_rate:.2f} / dev-day")
    c2.metric("Overtime rate", f"${proj.overtime_rate:.2f} / dev-day")
    rows = [
        {"Schedule": k.upper(), "Makespan (days)": ev.makespan, "Regular cost ($)": ev.regular_cost, "Overtime dev-days": ev.overtime_days, "Overtime cost ($)": ev.overtime_cost, "Total cost ($)": ev.total_cost}
        for k, ev in eval_all.items()
    ]
    df = pd.DataFrame(rows)
    st.dataframe(df, alt="Regular and overtime cost breakdown across schedules")
    st.bar_chart(df, x="Schedule", y=["Regular cost ($)", "Overtime cost ($)"], alt="Regular versus overtime cost by schedule")
