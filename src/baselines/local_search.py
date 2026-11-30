import random
import time

from ..cyclic import cyc_dist, cyclic_bandwidth, is_labeling
from ..solve import lower_bound
from .base import BaselineResult


def cost(graph, lab):
    n = graph.n
    best, count = 0, 0
    for u, v in graph.edges:
        d = cyc_dist(lab[u], lab[v], n)
        if d > best:
            best, count = d, 1
        elif d == best:
            count += 1
    return best, count


def greedy(graph, rng):
    n = graph.n
    deg = graph.degrees()
    order = sorted(range(n), key=lambda v: (-deg[v], rng.random()))
    nb = {v: [] for v in range(n)}
    for u, v in graph.edges:
        nb[u].append(v)
        nb[v].append(u)
    free = list(range(1, n + 1))
    lab = {}
    for v in order:
        placed = [u for u in nb[v] if u in lab]
        if not placed:
            pick = free[len(free) // 2]    
        else:
            scored = []
            for i in free:
                ds = [cyc_dist(i, lab[u], n) for u in placed]
                scored.append((max(ds), sum(ds), rng.random(), i))
            scored.sort()
            pick = scored[0][3]
        lab[v] = pick
        free.remove(pick)
    return lab


def descend(graph, lab, deadline):
    n = graph.n
    cur = cost(graph, lab)
    improved = True
    while improved and time.perf_counter() < deadline:
        improved = False
        for i in range(n):
            if time.perf_counter() >= deadline:
                break
            for j in range(i + 1, n):
                lab[i], lab[j] = lab[j], lab[i]
                cand = cost(graph, lab)
                if cand < cur:
                    cur = cand
                    improved = True
                else:
                    lab[i], lab[j] = lab[j], lab[i]
    return cur


def _perturb(lab, rng, strength):
    out = dict(lab)
    n = len(out)
    for _ in range(strength):
        i, j = rng.sample(range(n), 2)
        out[i], out[j] = out[j], out[i]
    return out


def solve_local_search(graph, limit=30.0, seed=0):
    n = graph.n
    rng = random.Random(int(seed))
    t0 = time.perf_counter()
    deadline = t0 + float(limit)
    lb = lower_bound(graph)
    if not graph.edges:
        return BaselineResult("local_search", 0, "OPTIMAL", time.perf_counter() - t0,
                              time.perf_counter() - t0, {v: v + 1 for v in range(n)}, True)

    best_lab, best_k, t_best = None, None, None
    restarts = evals = 0
    cur_lab = greedy(graph, rng)
    cur_val = descend(graph, cur_lab, deadline)
    restarts += 1
    if best_k is None or cur_val[0] < best_k:
        best_k, best_lab, t_best = cur_val[0], dict(cur_lab), time.perf_counter() - t0

    strength = max(2, min(n // 3, 6))
    stall = 0
    while time.perf_counter() < deadline and best_k > lb:
        cand = _perturb(cur_lab, rng, strength)
        val = descend(graph, cand, deadline)
        evals += 1
        if val < cur_val:
            cur_lab, cur_val = cand, val
            stall = 0
        else:
            stall += 1
        if val[0] < best_k:
            best_k, best_lab, t_best = val[0], dict(cand), time.perf_counter() - t0
        if stall >= 40:
            cur_lab = greedy(graph, rng)
            cur_val = descend(graph, cur_lab, deadline)
            restarts += 1
            stall = 0
            if cur_val[0] < best_k:
                best_k, best_lab, t_best = cur_val[0], dict(cur_lab), time.perf_counter() - t0

    res = BaselineResult("local_search", best_k, "OPTIMAL" if best_k <= lb else "FEASIBLE",
                         time.perf_counter() - t0, t_best, best_lab)
    res.valid = is_labeling(graph, best_lab) and cyclic_bandwidth(graph, best_lab) == best_k
    res.extra = {"restarts": restarts, "perturbations": evals, "lower_bound": lb,
                 "proven": best_k <= lb}
    return res
