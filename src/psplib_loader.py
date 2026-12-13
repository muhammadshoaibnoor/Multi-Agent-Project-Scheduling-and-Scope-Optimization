import csv
from pathlib import Path
from src.models import Project, Task, validate_project


def _parse_sections(lines: list[str]) -> tuple[dict[int, list[int]], dict[int, tuple[int, list[int]]], list[int]]:
    preds: dict[int, list[int]] = {}
    reqs: dict[int, tuple[int, list[int]]] = {}
    caps: list[int] = []
    section = ""
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("*") or line.startswith("-"):
            if line.startswith("*"):
                section = ""
            continue
        if line.startswith("PRECEDENCE RELATIONS"):
            section = "pred"
            continue
        if line.startswith("REQUESTS/DURATIONS"):
            section = "req"
            continue
        if line.startswith("RESOURCEAVAILABILITIES"):
            section = "cap"
            continue
        if not line[0].isdigit():
            continue
        nums = [int(x) for x in line.split()]
        if section == "pred" and len(nums) >= 3:
            jid, count = nums[0], nums[2]
            preds.setdefault(jid, [])
            for succ in nums[3 : 3 + count]:
                preds.setdefault(succ, []).append(jid)
        elif section == "req" and len(nums) >= 4:
            reqs[nums[0]] = (nums[2], nums[3:])
        elif section == "cap":
            caps = nums
    return preds, reqs, caps


def load_psplib_sm(path: str | Path) -> Project:
    file_path = Path(path)
    if not file_path.exists():
        raise FileNotFoundError(f"PSPLIB file not found: {file_path}")
    lines = file_path.read_text(encoding="utf-8").splitlines()
    preds, reqs, caps = _parse_sections(lines)
    if not reqs or not caps:
        raise ValueError(f"Invalid PSPLIB .sm format in {file_path}")
    tasks: list[Task] = []
    for jid in sorted(reqs):
        duration, demands = reqs[jid]
        tasks.append(
            Task(
                id=jid,
                name=f"Job {jid}",
                duration=duration,
                demands=demands,
                predecessors=sorted(preds.get(jid, [])),
                deadline=None,
            )
        )
    proj = Project(
        name=file_path.stem,
        tasks=tasks,
        capacities=caps,
        deadline=None,
        daily_rate=0.0,
        overtime_rate=0.0,
        source="psplib",
    )
    validate_project(proj)
    return proj


def load_best_known(csv_path: str | Path = "data/psplib_best_known.csv") -> dict[str, int]:
    path = Path(csv_path)
    if not path.exists():
        return {}
    mapping: dict[str, int] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            inst = (row.get("instance") or "").strip()
            val = (row.get("best_known_makespan") or "").strip()
            if inst and val.isdigit():
                mapping[inst] = int(val)
    return mapping


def list_psplib_files(data_dir: str | Path = "data") -> list[Path]:
    root = Path(data_dir)
    if not root.exists():
        return []
    return sorted(root.rglob("*.sm"))
