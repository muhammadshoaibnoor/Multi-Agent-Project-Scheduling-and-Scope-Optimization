import pandas as pd
import streamlit as st
from src import database as db
from src.models import ChangeOrder, Project
from src.pipeline import persist_workflow
from src.ui_project_tabs import refresh_baseline


def _comparison_rows(old_ev, ev_res, ev_rep) -> list[dict]:
    return [
        {"Metric": "Makespan (days)", "Before (GA)": old_ev.makespan, "Reschedule (GA)": ev_res.makespan, "Repair (Frozen)": ev_rep.makespan},
        {"Metric": "Missed deadlines", "Before (GA)": old_ev.missed_deadlines, "Reschedule (GA)": ev_res.missed_deadlines, "Repair (Frozen)": ev_rep.missed_deadlines},
        {"Metric": "Overtime cost ($)", "Before (GA)": old_ev.overtime_cost, "Reschedule (GA)": ev_res.overtime_cost, "Repair (Frozen)": ev_rep.overtime_cost},
        {"Metric": "Total cost ($)", "Before (GA)": old_ev.total_cost, "Reschedule (GA)": ev_res.total_cost, "Repair (Frozen)": ev_rep.total_cost},
        {"Metric": "Existing tasks moved", "Before (GA)": 0, "Reschedule (GA)": ev_res.tasks_moved, "Repair (Frozen)": ev_rep.tasks_moved},
        {"Metric": "MC deadline-met (%)", "Before (GA)": round((old_ev.deadline_met_prob or 0) * 100, 1), "Reschedule (GA)": round((ev_res.deadline_met_prob or 0) * 100, 1), "Repair (Frozen)": round((ev_rep.deadline_met_prob or 0) * 100, 1)},
    ]


def _render_approval_controls(base: dict, chg: dict, order: ChangeOrder) -> None:
    prefix = st.session_state.get("db_prefix", "")
    if not st.session_state.get("human_confirmed_tasks", True):
        st.warning("Human review required: confirm the extracted tasks in the 'Client request' tab first.")
        return
    if order.status == "pending":
        c_ok, c_rej = st.columns(2)
        if c_ok.button("Approve change order & save to MySQL", key="btn_approve_change_order", type="primary"):
            saved = persist_workflow(base, chg, approve=True, prefix=prefix)
            st.session_state["last_saved"] = saved
            st.success(f"Approved change order #{saved['change_request_id']} and saved project #{saved['project_id']} to MySQL.")
        if c_rej.button("Reject draft & request revision", key="btn_reject_change_order"):
            order.status = "rejected"
            st.warning("Change order marked as rejected. Adjust tasks or margin in the 'Client request' tab.")
    elif order.status == "approved":
        st.success("Change order has been approved by owner and saved to MySQL.")
    else:
        st.warning("Change order was rejected. Edit tasks or margin in 'Client request' to draft a revised order.")


def render_comparison_tab() -> None:
    base, chg = st.session_state["baseline"], st.session_state.get("change_result")
    if not chg:
        st.info("Extract and confirm a client request in the 'Client request' tab to compare before/after schedules and review the draft change order.")
        return
    rows = _comparison_rows(base["evaluations"]["ga"], chg["evaluations"]["reschedule"], chg["evaluations"]["repair"])
    st.subheader("Before vs. after schedule comparison")
    st.dataframe(pd.DataFrame(rows), alt="Comparison of baseline GA schedule against reschedule from scratch and schedule repair")
    order: ChangeOrder = chg["change_order"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Extra days", f"+{order.extra_days} days")
    c2.metric("Extra cost", f"${order.extra_total_cost:.2f}")
    c3.metric("Suggested price", f"${order.suggested_price:.2f}")
    c4.metric("Suggested deadline", f"Day {order.suggested_deadline}")
    st.subheader(f"Draft change order ({order.status.upper()})")
    st.code(order.draft_text, language="text")
    _render_approval_controls(base, chg, order)


def render_history_tab() -> None:
    prefix = st.session_state.get("db_prefix", "")
    try:
        projects = db.list_projects(prefix=prefix)
        changes = db.load_change_requests(prefix=prefix)
    except Exception:
        st.error("Unable to query MySQL history. Check MYSQL_* environment variables and MySQL service.")
        return
    st.subheader("Saved projects in MySQL")
    if not projects:
        st.info("No projects saved in MySQL yet.")
    else:
        st.dataframe(pd.DataFrame(projects), alt="Projects stored in MySQL database")
        pids = [int(p["id"]) for p in projects]
        chosen_id = int(st.selectbox("Select saved project ID to reload", pids, key="sel_reload_pid"))
        if st.button("Load selected project from MySQL", key="btn_reload_mysql"):
            loaded: Project | None = db.load_project(chosen_id, prefix=prefix)
            if loaded is not None:
                refresh_baseline(loaded)
                st.success(f"Reloaded project #{chosen_id} ('{loaded.name}') from MySQL.")
    st.subheader("Saved change orders in MySQL")
    if not changes:
        st.info("No change requests saved in MySQL yet.")
    else:
        view_cols = [
            {"ID": r["id"], "Project ID": r["project_id"], "Status": r["status"], "Extra Cost ($)": r["extra_cost"], "Price ($)": r["price"], "New Deadline": r["new_deadline"], "Request": (r["request_text"] or "")[:70]}
            for r in changes
        ]
        st.dataframe(pd.DataFrame(view_cols), alt="Saved change orders and approval statuses from MySQL")
