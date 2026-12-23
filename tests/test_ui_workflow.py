from pathlib import Path
from streamlit.testing.v1 import AppTest
from src import database as db


def test_full_streamlit_ui_workflow_on_test_tables() -> None:
    prefix = "test_ui_"
    app_path = Path(__file__).resolve().parent.parent / "src" / "app.py"
    real_before = len(db.list_projects(prefix=""))
    db.drop_test_tables(prefix)
    try:
        at = AppTest.from_file(app_path, default_timeout=25)
        at.session_state["db_prefix"] = prefix
        at.run()
        assert not at.exception
        assert len(at.tabs) == 10
        at.checkbox(key="chk_use_gemini").set_value(False).run()
        at.text_area(key="client_request_input").set_value(
            "Please add a client reporting widget taking 4 days with 2 developers after Reporting Engine."
        ).run()
        at.button(key="btn_extract_request").click().run()
        assert not at.exception
        assert at.session_state["extracted_candidates"] is not None
        assert at.session_state["change_result"] is None
        edited = list(at.session_state["extracted_candidates"])
        edited[0]["duration"] = 5
        at.session_state["extracted_candidates"] = edited
        at.button(key="btn_confirm_reschedule").click().run()
        assert not at.exception
        assert at.session_state["change_result"]["change_order"].status == "pending"
        assert len(db.load_change_requests(prefix=prefix)) == 0
        at.button(key="btn_approve_change_order").click().run()
        assert not at.exception
        assert at.session_state["change_result"]["change_order"].status == "approved"
        saved_crs = db.load_change_requests(prefix=prefix)
        assert len(saved_crs) == 1 and saved_crs[0]["status"] == "approved"
    finally:
        db.drop_test_tables(prefix)
    assert len(db.list_projects(prefix="")) == real_before
