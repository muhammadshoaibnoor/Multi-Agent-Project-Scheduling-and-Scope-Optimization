import json
import re
import mysql.connector
from src.config import get_mysql_config
from src.models import ChangeOrder, Project, Schedule, Task, task_map


def _tbl(base: str, prefix: str = "") -> str:
    if not re.fullmatch(r"[A-Za-z0-9_]*", prefix):
        raise ValueError("Invalid table prefix")
    return f"`{prefix}{base}`"


def get_connection():
    return mysql.connector.connect(**get_mysql_config())


def init_tables(prefix: str = "") -> None:
    p_tbl, t_tbl = _tbl("projects", prefix), _tbl("tasks", prefix)
    s_tbl, c_tbl = _tbl("schedules", prefix), _tbl("change_requests", prefix)
    stmts = [
        f"CREATE TABLE IF NOT EXISTS {p_tbl} (id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, name VARCHAR(200), source VARCHAR(30), capacities VARCHAR(100), deadline INT, daily_rate DOUBLE, overtime_rate DOUBLE, created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP)",
        f"CREATE TABLE IF NOT EXISTS {t_tbl} (id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, project_id INT, task_id INT, name VARCHAR(200), duration INT, demands VARCHAR(100), predecessors VARCHAR(500), deadline INT, FOREIGN KEY (project_id) REFERENCES {p_tbl}(id) ON DELETE CASCADE)",
        f"CREATE TABLE IF NOT EXISTS {s_tbl} (id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, project_id INT, method VARCHAR(50), makespan INT, runtime DOUBLE, starts TEXT, lanes TEXT, created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (project_id) REFERENCES {p_tbl}(id) ON DELETE CASCADE)",
        f"CREATE TABLE IF NOT EXISTS {c_tbl} (id INT NOT NULL AUTO_INCREMENT PRIMARY KEY, project_id INT, request_text TEXT, new_tasks TEXT, change_order TEXT, extra_cost DOUBLE, price DOUBLE, new_deadline INT, status VARCHAR(20), created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP, FOREIGN KEY (project_id) REFERENCES {p_tbl}(id) ON DELETE CASCADE)",
    ]
    conn = get_connection()
    try:
        cur = conn.cursor()
        for sql in stmts:
            cur.execute(sql)
        conn.commit()
    finally:
        conn.close()


def drop_test_tables(prefix: str = "test_") -> None:
    if not prefix.startswith("test_"):
        raise ValueError("Only test_ prefixed tables can be dropped")
    for base in ("change_requests", "schedules", "tasks", "projects"):
        _exec_write(f"DROP TABLE IF EXISTS {_tbl(base, prefix)}")


def save_project(project: Project, prefix: str = "") -> int:
    init_tables(prefix)
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(
            f"INSERT INTO {_tbl('projects', prefix)} (name, source, capacities, deadline, daily_rate, overtime_rate) VALUES (%s, %s, %s, %s, %s, %s)",
            (project.name, project.source, json.dumps(project.capacities), project.deadline, project.daily_rate, project.overtime_rate),
        )
        pid = int(cur.lastrowid)
        rows = [(pid, t.id, t.name, t.duration, json.dumps(t.demands), json.dumps(t.predecessors), t.deadline) for t in project.tasks]
        if rows:
            cur.executemany(f"INSERT INTO {_tbl('tasks', prefix)} (project_id, task_id, name, duration, demands, predecessors, deadline) VALUES (%s, %s, %s, %s, %s, %s, %s)", rows)
        conn.commit()
        project.id = pid
        return pid
    finally:
        conn.close()


def list_projects(prefix: str = "") -> list[dict]:
    init_tables(prefix)
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(f"SELECT id, name, source, capacities, deadline, daily_rate, overtime_rate, created_at FROM {_tbl('projects', prefix)} ORDER BY id DESC")
        return list(cur.fetchall())
    finally:
        conn.close()


def load_project(project_id: int, prefix: str = "") -> Project | None:
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(f"SELECT * FROM {_tbl('projects', prefix)} WHERE id = %s", (project_id,))
        prow = cur.fetchone()
        if not prow:
            return None
        cur.execute(f"SELECT * FROM {_tbl('tasks', prefix)} WHERE project_id = %s ORDER BY task_id ASC", (project_id,))
        tasks = [Task(id=int(r["task_id"]), name=r["name"] or f"Task {r['task_id']}", duration=int(r["duration"]), demands=json.loads(r["demands"]), predecessors=json.loads(r["predecessors"]), deadline=int(r["deadline"]) if r["deadline"] is not None else None) for r in cur.fetchall()]
        return Project(id=int(prow["id"]), name=prow["name"] or "Project", tasks=tasks, capacities=json.loads(prow["capacities"]), deadline=int(prow["deadline"]) if prow["deadline"] is not None else None, daily_rate=float(prow["daily_rate"] or 0.0), overtime_rate=float(prow["overtime_rate"] or 0.0), source=prow["source"] or "manual")
    finally:
        conn.close()


def _exec_write(sql: str, params: tuple = ()) -> int:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        conn.commit()
        return int(cur.lastrowid or 0)
    finally:
        conn.close()


def save_schedule(project_id: int, schedule: Schedule, prefix: str = "") -> int:
    sql = f"INSERT INTO {_tbl('schedules', prefix)} (project_id, method, makespan, runtime, starts, lanes) VALUES (%s, %s, %s, %s, %s, %s)"
    schedule.id = _exec_write(sql, (project_id, schedule.method, schedule.makespan, schedule.runtime, json.dumps(schedule.starts), json.dumps(schedule.lanes)))
    return schedule.id


def load_schedules(project: int | Project, prefix: str = "") -> list[Schedule]:
    pid = project if isinstance(project, int) else int(project.id or 0)
    proj = load_project(pid, prefix) if isinstance(project, int) else project
    tmap = task_map(proj) if proj else {}
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute(f"SELECT * FROM {_tbl('schedules', prefix)} WHERE project_id = %s ORDER BY id DESC", (pid,))
        out: list[Schedule] = []
        for r in cur.fetchall():
            starts = {int(k): int(v) for k, v in json.loads(r["starts"] or "{}").items()}
            finishes = {tid: st + (tmap[tid].duration if tid in tmap else 0) for tid, st in starts.items()}
            lanes = {int(k): [int(x) for x in v] for k, v in json.loads(r["lanes"] or "{}").items()}
            out.append(Schedule(id=int(r["id"]), method=r["method"], starts=starts, finishes=finishes, makespan=int(r["makespan"]), runtime=float(r["runtime"] or 0.0), lanes=lanes))
        return out
    finally:
        conn.close()


def save_change_request(project_id: int, order: ChangeOrder, prefix: str = "") -> int:
    payload = [{"id": t.id, "name": t.name, "duration": t.duration, "demands": t.demands, "predecessors": t.predecessors, "deadline": t.deadline} for t in order.added_tasks]
    sql = f"INSERT INTO {_tbl('change_requests', prefix)} (project_id, request_text, new_tasks, change_order, extra_cost, price, new_deadline, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)"
    order.id = _exec_write(sql, (project_id, order.request_text, json.dumps(payload), order.draft_text, order.extra_total_cost, order.suggested_price, order.suggested_deadline, order.status))
    return order.id


def update_change_request_status(change_id: int, status: str, prefix: str = "") -> None:
    _exec_write(f"UPDATE {_tbl('change_requests', prefix)} SET status = %s WHERE id = %s", (status, change_id))


def load_change_requests(project_id: int | None = None, prefix: str = "") -> list[dict]:
    init_tables(prefix)
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        sql = f"SELECT * FROM {_tbl('change_requests', prefix)}" + (" WHERE project_id = %s" if project_id is not None else "") + " ORDER BY id DESC"
        cur.execute(sql, (project_id,) if project_id is not None else ())
        return list(cur.fetchall())
    finally:
        conn.close()
