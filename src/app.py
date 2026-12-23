import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import streamlit as st
from src.config import check_configuration
from src.generator import generate_project
from src.pipeline import persist_workflow, plan_and_evaluate_project
from src.ui_analysis_tabs import render_client_request_tab, render_cost_tab, render_gantt_tab, render_risk_tab
from src.ui_change_tabs import render_comparison_tab, render_history_tab
from src.ui_project_tabs import render_create_load_tab, render_dashboard_tab, render_developer_settings_tab, render_task_management_tab

st.set_page_config(page_title="Multi-Agent Project Scheduling & Scope Optimization", layout="wide")


def init_state() -> None:
    st.session_state.setdefault("db_prefix", "")
    if "project" not in st.session_state or "baseline" not in st.session_state:
        proj = generate_project(num_tasks=15, num_developers=3, tightness=0.95, seed=42, name="Company_Active_Project")
        st.session_state["project"] = proj
        st.session_state["baseline"] = plan_and_evaluate_project(proj, seed=42, mc_runs=200)
        st.session_state["extracted_candidates"] = None
        st.session_state["change_result"] = None


init_state()

with st.sidebar:
    st.header("System status")
    cfg = check_configuration()
    st.caption(cfg["mysql_message"])
    st.caption("Parser: Gemini enabled" if cfg["gemini_configured"] else "Parser: Rule-based fallback")
    proj_now = st.session_state["project"]
    st.caption(f"Active: {proj_now.name} ({len(proj_now.tasks)} tasks)")
    if st.button("Save baseline project to MySQL", key="btn_save_baseline"):
        saved = persist_workflow(st.session_state["baseline"], None, approve=False, prefix=st.session_state.get("db_prefix", ""))
        st.success(f"Saved project #{saved['project_id']} to MySQL.")

st.title("Multi-Agent Project Scheduling and Scope Optimization")
st.caption("RCPSP scheduling (Greedy, Genetic Algorithm, OR-Tools CP-SAT), Monte Carlo risk analysis, and human-approved change orders")

tabs = st.tabs([
    "Dashboard",
    "Create / load project",
    "Developer settings",
    "Task management",
    "Gantt chart",
    "Client request",
    "Risk analysis",
    "Cost analysis",
    "Before / after & change order",
    "Saved history",
])

with tabs[0]:
    render_dashboard_tab()
with tabs[1]:
    render_create_load_tab()
with tabs[2]:
    render_developer_settings_tab()
with tabs[3]:
    render_task_management_tab()
with tabs[4]:
    render_gantt_tab()
with tabs[5]:
    render_client_request_tab()
with tabs[6]:
    render_risk_tab()
with tabs[7]:
    render_cost_tab()
with tabs[8]:
    render_comparison_tab()
with tabs[9]:
    render_history_tab()
