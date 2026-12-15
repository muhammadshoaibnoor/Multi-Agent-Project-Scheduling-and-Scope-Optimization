import random
import time
from src.models import Project, Schedule
from src.sgs import assign_lanes, build_dependency_graph, repair_precedence_order, serial_sgs

GA_CONFIG = {
    "population_size": 40,
    "generations": 50,
    "mutation_rate": 0.2,
    "tournament_size": 3,
    "elite_count": 2,
}

FITNESS_WEIGHTS = {
    "makespan_weight": 1.0,
    "missed_deadline_penalty": 10.0,
    "overtime_cost_weight": 0.05,
}


def schedule_fitness(schedule: Schedule, project: Project, weights: dict | None = None) -> float:
    w = {**FITNESS_WEIGHTS, **(weights or {})}
    missed, ot_days, proj_dl = 0, 0, project.deadline
    for task in project.tasks:
        st, fn = schedule.starts[task.id], schedule.finishes[task.id]
        eff_dl = task.deadline if task.deadline is not None else proj_dl
        if eff_dl is not None and fn > eff_dl:
            missed += 1
        if proj_dl is not None and fn > proj_dl:
            ot_days += max(0, fn - max(st, proj_dl)) * (task.demands[0] if task.demands else 0)
    ot_cost = ot_days * project.overtime_rate
    return w["makespan_weight"] * schedule.makespan + w["missed_deadline_penalty"] * missed + w["overtime_cost_weight"] * ot_cost


def _random_topo_order(project: Project, rng: random.Random) -> list[int]:
    graph = build_dependency_graph(project)
    in_deg = {t.id: len(t.predecessors) for t in project.tasks}
    ready = [tid for tid, deg in in_deg.items() if deg == 0]
    order: list[int] = []
    while ready:
        curr = ready.pop(rng.randrange(len(ready)))
        order.append(curr)
        for nxt in graph[curr]:
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                ready.append(nxt)
    return order


def _tournament_select(pop: list[tuple[list[int], float, Schedule]], k: int, rng: random.Random) -> list[int]:
    sample = rng.sample(pop, min(k, len(pop)))
    return list(min(sample, key=lambda item: (item[1], item[2].makespan))[0])


def _order_crossover(p1: list[int], p2: list[int], project: Project, rng: random.Random) -> list[int]:
    if len(p1) <= 2:
        return list(p1)
    c1, c2 = sorted(rng.sample(range(len(p1)), 2))
    prefix = p1[:c1]
    used = set(prefix)
    middle: list[int] = []
    for gene in p2:
        if gene not in used:
            middle.append(gene)
            used.add(gene)
            if len(middle) >= max(1, c2 - c1):
                break
    suffix = [gene for gene in p1 if gene not in used]
    return repair_precedence_order(prefix + middle + suffix, project)


def _swap_mutate(chrom: list[int], rate: float, project: Project, rng: random.Random) -> list[int]:
    mutated = list(chrom)
    if len(mutated) >= 2 and rng.random() < rate:
        i, j = rng.sample(range(len(mutated)), 2)
        mutated[i], mutated[j] = mutated[j], mutated[i]
        return repair_precedence_order(mutated, project)
    return mutated


def _init_chromosomes(project: Project, greedy_order: list[int], pop_size: int, rng: random.Random) -> list[list[int]]:
    seed_order = repair_precedence_order(greedy_order, project)
    chroms = [seed_order]
    while len(chroms) < pop_size:
        nxt = _swap_mutate(seed_order, 1.0, project, rng) if len(chroms) < pop_size // 3 else _random_topo_order(project, rng)
        chroms.append(nxt)
    return chroms


def _eval_population(
    chroms: list[list[int]],
    project: Project,
    weights: dict | None,
    cache: dict[tuple[int, ...], tuple[float, Schedule]],
) -> list[tuple[list[int], float, Schedule]]:
    out: list[tuple[list[int], float, Schedule]] = []
    for ch in chroms:
        key = tuple(ch)
        if key not in cache:
            sch = serial_sgs(ch, project, method="ga")
            cache[key] = (schedule_fitness(sch, project, weights), sch)
        fit, sch = cache[key]
        out.append((ch, fit, sch))
    out.sort(key=lambda item: (item[1], item[2].makespan))
    return out


def run_genetic_algorithm(
    project: Project,
    greedy_order: list[int],
    seed: int = 42,
    config: dict | None = None,
    weights: dict | None = None,
) -> Schedule:
    t0 = time.perf_counter()
    if not project.tasks:
        return Schedule(method="ga", starts={}, finishes={}, makespan=0, runtime=0.0, history=[0.0])
    cfg = {**GA_CONFIG, **(config or {})}
    pop_size, gens = max(4, int(cfg["population_size"])), max(1, int(cfg["generations"]))
    mut_rate, tourn_k = float(cfg["mutation_rate"]), max(2, int(cfg["tournament_size"]))
    elites = max(1, min(pop_size - 1, int(cfg["elite_count"])))
    rng = random.Random(seed)
    cache: dict[tuple[int, ...], tuple[float, Schedule]] = {}
    pop = _eval_population(_init_chromosomes(project, greedy_order, pop_size, rng), project, weights, cache)
    history: list[float] = []
    for _ in range(gens):
        history.append(pop[0][1])
        nxt = [list(pop[i][0]) for i in range(elites)]
        while len(nxt) < pop_size:
            child = _order_crossover(_tournament_select(pop, tourn_k, rng), _tournament_select(pop, tourn_k, rng), project, rng)
            nxt.append(_swap_mutate(child, mut_rate, project, rng))
        pop = _eval_population(nxt, project, weights, cache)
    best = pop[0][2]
    best.method, best.runtime, best.history = "ga", time.perf_counter() - t0, history
    assign_lanes(best, project)
    return best
