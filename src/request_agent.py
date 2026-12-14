import json
import re
from google import genai
from google.genai import types
from src.config import get_gemini_api_key
from src.models import Project, Task

STOP_WORDS = {"the", "and", "for", "with", "module", "system", "service", "core", "panel", "suite", "views", "engine"}


def _next_task_id(project: Project) -> int:
    return max((t.id for t in project.tasks), default=0) + 1


def _clean_title(clause: str, fallback_idx: int) -> str:
    text = re.sub(r"(?i)^(please\s+|kindly\s+|also\s+|then\s+|and\s+)?(we\s+need\s+to\s+|we\s+want\s+to\s+|we\s+need\s+|client\s+wants\s+|can\s+you\s+)?(add|build|create|implement|develop|include|integrate)\s+(a\s+|an\s+|the\s+)?", "", clause.strip())
    text = re.split(r"(?i)\b(?:taking|estimated\s+at|for\s+\d+\s*days?|in\s+\d+\s*days?|with\s+\d+\s*dev|using\s+\d+\s*dev|requiring\s+\d+\s*dev|after\s+|depending\s+on|once\s+|based\s+on)\b", text)[0]
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"[^A-Za-z0-9\s\-/]", " ", text)
    words = [w for w in text.split() if w]
    title = " ".join(words[:5]).strip()
    return title.title() if title else f"Client Feature {fallback_idx}"


def _match_predecessors(clause: str, project: Project) -> list[int]:
    dep_m = re.search(r"(?i)\b(?:after|depending\s+on|once|based\s+on)\s+(.+)$", clause)
    target = (dep_m.group(1) if dep_m else clause).lower()
    known_ids = {t.id for t in project.tasks}
    found = {int(m) for m in re.findall(r"(?i)(?:task|id|#)\s*(\d+)", target) if int(m) in known_ids}
    for task in project.tasks:
        if task.name.lower() in target:
            found.add(task.id)
    if found:
        return sorted(found)
    for task in project.tasks:
        tokens = [w for w in re.findall(r"[a-z0-9]+", task.name.lower()) if len(w) >= 4 and w not in STOP_WORDS]
        if tokens and any(tok in target for tok in tokens):
            found.add(task.id)
    return sorted(found)


def _parse_clause(clause: str, task_id: int, project: Project, prev_new_id: int | None) -> dict:
    max_devs = max(1, project.capacities[0])
    day_m = re.search(r"(?i)(\d+)\s*(?:-\s*)?days?", clause)
    wk_m = re.search(r"(?i)(\d+)\s*(?:-\s*)?weeks?", clause)
    if day_m:
        duration = max(1, int(day_m.group(1)))
    elif wk_m:
        duration = max(1, int(wk_m.group(1)) * 5)
    else:
        duration = 5 if re.search(r"(?i)payment|portal|analytics|oauth|mobile|redesign", clause) else 3
    dev_m = re.search(r"(?i)(\d+)\s*(?:developers?|devs?|engineers?)", clause)
    demand = int(dev_m.group(1)) if dev_m else (2 if re.search(r"(?i)urgent|parallel", clause) else 1)
    demand = max(1, min(max_devs, demand))
    preds = _match_predecessors(clause, project)
    if not preds and prev_new_id is not None and re.search(r"(?i)\b(then|after\s+that|followed\s+by)\b", clause):
        preds = [prev_new_id]
    idx = task_id - _next_task_id(project) + 1
    return {"id": task_id, "name": _clean_title(clause, idx), "duration": duration, "demand": demand, "predecessors": preds, "deadline": None}


def rule_based_extract(request_text: str, project: Project) -> list[dict]:
    if not request_text or not request_text.strip():
        raise ValueError("Client request text cannot be empty")
    parts = re.split(r"(?i)(?:[;\n]+|\.\s+|\s+and\s+also\s+|\s+followed\s+by\s+|\s+then\s+(?:add|build|create|implement)\s+|,\s*and\s+(?:add|build|create|implement)\s+)", request_text.strip())
    clauses = [p.strip() for p in parts if p and len(p.strip()) >= 4]
    if not clauses:
        clauses = [request_text.strip()]
    next_id = _next_task_id(project)
    items: list[dict] = []
    for offset, clause in enumerate(clauses):
        tid = next_id + offset
        prev_id = (tid - 1) if offset > 0 else None
        items.append(_parse_clause(clause, tid, project, prev_id))
    return items


def validate_extracted_items(raw_items: object, project: Project) -> list[dict]:
    if not isinstance(raw_items, list) or not raw_items:
        raise ValueError("Extracted payload must be a non-empty JSON list")
    max_devs = max(1, project.capacities[0])
    next_id = _next_task_id(project)
    allowed_ids = {t.id for t in project.tasks}
    validated: list[dict] = []
    for offset, entry in enumerate(raw_items):
        if not isinstance(entry, dict):
            raise ValueError("Each extracted task must be a JSON object")
        tid = int(entry.get("id") or (next_id + offset))
        if tid in allowed_ids:
            tid = max(allowed_ids) + 1
        name = str(entry.get("name") or "").strip()
        duration = int(entry.get("duration", 0))
        demand = int(entry.get("demand", 1))
        raw_preds = entry.get("predecessors", [])
        if not name or duration < 1 or not isinstance(raw_preds, list):
            raise ValueError("Invalid task fields in extracted JSON")
        demand = max(1, min(max_devs, demand))
        preds = sorted({int(p) for p in raw_preds if int(p) in allowed_ids and int(p) != tid})
        dl_val = entry.get("deadline")
        deadline = int(dl_val) if dl_val not in (None, "", 0) else None
        validated.append({"id": tid, "name": name, "duration": duration, "demand": demand, "predecessors": preds, "deadline": deadline})
        allowed_ids.add(tid)
    return validated


def _gemini_extract(request_text: str, project: Project, api_key: str) -> list[dict]:
    existing = [{"id": t.id, "name": t.name} for t in project.tasks]
    max_devs, next_id = max(1, project.capacities[0]), _next_task_id(project)
    prompt = (
        f"Extract new software project tasks from the client request.\n"
        f"Team capacity: {max_devs} developers. Time unit: days. Start new task IDs at {next_id}.\n"
        f"Existing tasks: {json.dumps(existing)}\nClient request: {request_text}\n"
        f"Return ONLY a JSON array of objects with keys: id (int), name (short string), duration (int >= 1), demand (int 1..{max_devs}), predecessors (array of int IDs)."
    )
    client = genai.Client(api_key=api_key)
    last_err: Exception | None = None
    for model_name in ("gemini-3.1-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest"):
        try:
            resp = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(temperature=0.0, response_mime_type="application/json"),
            )
            raw_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (resp.text or "").strip(), flags=re.IGNORECASE).strip()
            return validate_extracted_items(json.loads(raw_text), project)
        except Exception as exc:
            last_err = exc
    raise RuntimeError("Gemini unavailable") from last_err


def analyze_request(request_text: str, project: Project, use_gemini: bool = True) -> tuple[list[dict], str]:
    if not request_text or not request_text.strip():
        raise ValueError("Client request text cannot be empty")
    key = get_gemini_api_key() if use_gemini else ""
    if key:
        try:
            return _gemini_extract(request_text, project, key), "gemini"
        except Exception:
            pass
    return validate_extracted_items(rule_based_extract(request_text, project), project), "rule_based"


def confirm_extracted_tasks(reviewed_items: list[dict], project: Project) -> list[Task]:
    clean = validate_extracted_items(reviewed_items, project)
    pad = [0] * (len(project.capacities) - 1)
    return [Task(id=i["id"], name=i["name"], duration=i["duration"], demands=[i["demand"]] + pad, predecessors=i["predecessors"], deadline=i["deadline"]) for i in clean]
