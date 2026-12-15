from src.models import Project, Schedule, Task, task_map, validate_project


def build_dependency_graph(project: Project) -> dict[int, list[int]]:
    validate_project(project)
    graph: dict[int, list[int]] = {t.id: [] for t in project.tasks}
    for task in project.tasks:
        for pred in task.predecessors:
            graph[pred].append(task.id)
    for uid in graph:
        graph[uid].sort()
    return graph


def repair_precedence_order(order: list[int], project: Project) -> list[int]:
    graph = build_dependency_graph(project)
    rank = {tid: idx for idx, tid in enumerate(order)}
    default_rank = len(order)
    in_deg = {t.id: len(t.predecessors) for t in project.tasks}
    ready = [tid for tid, deg in in_deg.items() if deg == 0]
    repaired: list[int] = []
    while ready:
        ready.sort(key=lambda tid: (rank.get(tid, default_rank), tid))
        curr = ready.pop(0)
        repaired.append(curr)
        for nxt in graph[curr]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                ready.append(nxt)
    if len(repaired) != len(project.tasks):
        raise ValueError("Cycle detected in task dependencies")
    return repaired


def backward_latest_finish(project: Project) -> dict[int, int]:
    topo = repair_precedence_order([t.id for t in project.tasks], project)
    graph = build_dependency_graph(project)
    tmap = task_map(project)
    horizon = max(1, sum(t.duration for t in project.tasks))
    lft: dict[int, int] = {}
    for tid in reversed(topo):
        succs = graph[tid]
        lft[tid] = min((lft[s] - tmap[s].duration for s in succs), default=horizon)
    return lft


def _fits_resources(usage: list[list[int]], caps: list[int], demands: list[int], start: int, dur: int) -> bool:
    for r, cap in enumerate(caps):
        dem = demands[r]
        if dem == 0:
            continue
        row = usage[r]
        for day in range(start, start + dur):
            if row[day] + dem > cap:
                return False
    return True


def _book_resources(usage: list[list[int]], demands: list[int], start: int, dur: int) -> None:
    for r, dem in enumerate(demands):
        if dem == 0:
            continue
        row = usage[r]
        for day in range(start, start + dur):
            row[day] += dem


def serial_sgs(
    order: list[int],
    project: Project,
    frozen_starts: dict[int, int] | None = None,
    min_start: int = 0,
    method: str = "sgs",
) -> Schedule:
    clean_order = repair_precedence_order(order, project)
    tmap = task_map(project)
    frozen = frozen_starts or {}
    horizon = sum(t.duration for t in project.tasks) + max(frozen.values(), default=0) + min_start + 5
    usage = [[0] * max(10, horizon) for _ in project.capacities]
    starts: dict[int, int] = {}
    finishes: dict[int, int] = {}
    for tid, fst in frozen.items():
        dur = tmap[tid].duration
        starts[tid], finishes[tid] = fst, fst + dur
        if dur > 0:
            _book_resources(usage, tmap[tid].demands, fst, dur)
    for tid in clean_order:
        if tid in starts:
            continue
        task = tmap[tid]
        est = max([min_start] + [finishes[p] for p in task.predecessors])
        t = est
        if task.duration > 0:
            while not _fits_resources(usage, project.capacities, task.demands, t, task.duration):
                t += 1
            _book_resources(usage, task.demands, t, task.duration)
        starts[tid], finishes[tid] = t, t + task.duration
    makespan = max(finishes.values(), default=0)
    return Schedule(method=method, starts=starts, finishes=finishes, makespan=makespan, order=clean_order)


def is_valid(schedule: Schedule, project: Project) -> bool:
    try:
        validate_project(project)
    except ValueError:
        return False
    tmap = task_map(project)
    if set(schedule.starts.keys()) != set(tmap.keys()) or set(schedule.finishes.keys()) != set(tmap.keys()):
        return False
    expected_span = max(schedule.finishes.values(), default=0)
    if schedule.makespan != expected_span:
        return False
    usage = [[0] * max(1, expected_span) for _ in project.capacities]
    for tid, task in tmap.items():
        st, fn = schedule.starts[tid], schedule.finishes[tid]
        if st < 0 or fn != st + task.duration:
            return False
        if any(st < schedule.finishes[p] for p in task.predecessors):
            return False
        for r, dem in enumerate(task.demands):
            for day in range(st, fn):
                usage[r][day] += dem
                if usage[r][day] > project.capacities[r]:
                    return False
    return True


def assign_lanes(schedule: Schedule, project: Project) -> dict[int, list[int]]:
    num_devs = max(1, project.capacities[0])
    tmap = task_map(project)
    busy: dict[int, set[int]] = {lane: set() for lane in range(1, num_devs + 1)}
    lanes: dict[int, list[int]] = {}
    ordered_ids = sorted(tmap.keys(), key=lambda tid: (schedule.starts[tid], -tmap[tid].duration, tid))
    for tid in ordered_ids:
        task = tmap[tid]
        need = task.demands[0] if task.demands else 0
        st, fn = schedule.starts[tid], schedule.finishes[tid]
        if need <= 0 or task.duration <= 0:
            lanes[tid] = []
            continue
        span = set(range(st, fn))
        ranked = sorted(range(1, num_devs + 1), key=lambda ln: (len(busy[ln] & span), len(busy[ln]), ln))
        chosen = ranked[:need]
        for ln in chosen:
            busy[ln].update(span)
        lanes[tid] = sorted(chosen)
    schedule.lanes = lanes
    return lanes
