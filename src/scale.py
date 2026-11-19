"""Scale run: solve the Harwell-Boeing instances with the order encoding.

  python src/scale.py --limit 60                  # every matrix/ instance, 60 s each
  python src/scale.py --limit 300 --only <name>   # second pass on the unfinished ones
  python src/scale.py --write-doc docs/SCALE.md   # rebuild the report from the CSV

For one instance the runner does, inside a forked process killed at limit + 10 s:

 1. lower bound   src.bounds.lower_bound (max of degree / density / ball / subgraph bounds)
 2. upper bound   connected components solved one by one and glued into consecutive label
                  blocks, then NILS local search; every labeling is re-measured with
                  cyclic_bandwidth before it is accepted
 3. proof         the decision problem F_k is solved for k = lb, lb+1, ... until either an
                  UNSAT at k proves k+1 optimal, or F_k is SAT (then k is optimal because
                  every smaller k was UNSAT), or the limit is reached

Statuses: OPTIMAL (k_lb = k_ub, proven), TIMEOUT (limit reached with a gap or no bound),
UB_ONLY (only an upper bound was computed, no decision problem was run), ERROR.

Nothing is called optimal without a proof: a label in k_ub alone is always an upper bound.
"""
import argparse
import csv
import json
import multiprocessing as mp
import os
import platform
import subprocess
import sys
import time
from collections import deque

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src import bounds  # noqa: E402
from src.baselines.local_search import cost, descend, solve_local_search  # noqa: E402
from src.benchmark import csv_header, load_rows, peak_mb  # noqa: E402  (shared CSV helpers)
from src.cyclic import cyclic_bandwidth, is_labeling  # noqa: E402
from src.instances import all_instances, matrix_instances  # noqa: E402
from src.preprocess import component_vertices, solve_components  # noqa: E402
from src.solve import solve_decision  # noqa: E402

SOLVER = "cadical195"
ENCODING = "order"
OPTIONS = {"edges": "window"}
SYMMETRY = "fix1"
OUT = "results/scale"
COMPONENT_CAP = 20        # components at most this large are solved exactly, larger ones get NILS
FIELDS = ["name", "family", "n", "m", "max_deg", "components", "k_lb_bound", "k_lb", "k_ub",
          "status", "gap", "n_vars", "n_clauses", "t_ub", "t_total", "peak_mb", "conflicts",
          "decisions", "limit", "note"]


def _ub_from_components(graph, deadline, limit):
    """Solve each component and glue the labelings; (None, None, "") if connected."""
    parts = component_vertices(graph)
    if len(parts) == 1:
        return None, None, ""
    budget = max(1.0, min(limit * 0.3, deadline - time.perf_counter()))
    per = max(0.5, budget / len(parts))

    def solve(sub):
        if sub.n <= COMPONENT_CAP:
            k = bounds.lower_bound(sub)
            while k <= sub.n // 2:
                r = solve_decision(sub, k, ENCODING, SOLVER, symmetry=SYMMETRY, **OPTIONS)
                if r.status == "SAT":
                    return k, r.labeling
                k += 1
            raise RuntimeError("no component labeling")
        r = solve_local_search(sub, per, seed=1)
        return r.k, r.labeling

    glued = solve_components(graph, solve)
    lab = glued["labeling"]
    k = cyclic_bandwidth(graph, lab)
    assert is_labeling(graph, lab)
    note = (f"{len(parts)} components, max component k={glued['k_components']}, "
            f"glued cb={k}")
    return k, lab, note


def _bfs_order(graph, start):
    """Reverse-Cuthill-McKee style breadth-first order, neighbours by increasing degree."""
    adj = graph.adjacency()
    deg = graph.degrees()
    seen, order, queue = {start}, [], deque([start])
    while queue:
        u = queue.popleft()
        order.append(u)
        for w in sorted(adj[u], key=lambda x: (deg[x], x)):
            if w not in seen:
                seen.add(w)
                queue.append(w)
    order += [v for v in range(graph.n) if v not in seen]   # disconnected leftovers
    return order


def _spectral_order(graph):
    """Vertices sorted by the Fiedler vector of the Laplacian (line/cycle-like layouts)."""
    import numpy as np
    n = graph.n
    L = np.zeros((n, n))
    for u, v in graph.edges:
        L[u, u] += 1.0
        L[v, v] += 1.0
        L[u, v] -= 1.0
        L[v, u] -= 1.0
    _, vec = np.linalg.eigh(L)
    return [int(i) for i in np.argsort(vec[:, 1], kind="stable")]


def structural_ub(graph, budget=3.0):
    """Cheap deterministic upper bound: BFS/RCM and spectral orderings, then 2-swap.

    Large sparse matrices are where a pure 2-swap search stalls; a layout computed from the
    graph structure gives it a much better starting point. Every candidate is measured with
    cost(), so the result is an upper bound on CB, never a claim about the optimum.
    """
    if not graph.edges:
        return 0, {v: v + 1 for v in range(graph.n)}
    deg = graph.degrees()
    starts = [min(range(graph.n), key=lambda v: (deg[v], v)),
              max(range(graph.n), key=lambda v: (deg[v], -v)), 0]
    layouts = [{v: i + 1 for i, v in enumerate(order)}
               for order in [_bfs_order(graph, s) for s in starts] + [_spectral_order(graph)]]
    lab = dict(min(layouts, key=lambda l: cost(graph, l)[0]))
    descend(graph, lab, time.perf_counter() + budget)
    return cost(graph, lab)[0], lab


def _decision(graph, k, budget):
    """solve_decision(F_k) in a child process killed at `budget` seconds (None = timeout).

    One F_k can take far longer than the whole per-instance budget, so the deadline has to
    be enforced inside the solve, not only between k values; otherwise the instance would be
    killed by the outer guard with no bounds to report at all.
    """
    ctx = mp.get_context("fork")
    q = ctx.Queue()

    def work():
        try:
            r = solve_decision(graph, k, ENCODING, SOLVER, use_timer=True,
                               symmetry=SYMMETRY, **OPTIONS)
            q.put(("ok", r))
        except Exception as e:
            q.put(("error", f"{type(e).__name__}: {e}"))

    p = ctx.Process(target=work)
    p.start()
    p.join(max(0.5, budget))
    if p.is_alive():
        p.kill()
        p.join()
        return None, "timeout"
    try:
        kind, payload = q.get(timeout=5)
    except Exception:
        return None, "worker died"
    if kind == "error":
        return None, payload
    return payload, ""


def solve_instance(graph, limit=60.0, use_nils=True):
    """One instance; returns a row dict plus the labeling (not written to the CSV)."""
    t0 = time.perf_counter()
    deadline = t0 + float(limit)
    parts = component_vertices(graph)
    lb_bound = bounds.lower_bound(graph)
    lb, ub, ub_lab, notes = lb_bound, None, None, []
    n_vars = n_clauses = ""
    conflicts = decisions = 0

    try:
        k, lab, note = _ub_from_components(graph, deadline, limit)
        if k is not None:
            ub, ub_lab = k, lab
            notes.append(note)
    except Exception as e:
        notes.append(f"components: {type(e).__name__}: {e}")

    if time.perf_counter() < deadline:
        budget = max(0.5, min(3.0, deadline - time.perf_counter()))
        k, lab = structural_ub(graph, budget)
        if ub is None or k < ub:
            ub, ub_lab = k, lab
            notes.append(f"layout {k}")

    if use_nils and time.perf_counter() < deadline:
        budget = max(0.5, min(15.0, deadline - time.perf_counter()))
        r = solve_local_search(graph, budget, seed=1)
        if ub is None or r.k < ub:
            if is_labeling(graph, r.labeling) and cyclic_bandwidth(graph, r.labeling) == r.k:
                ub, ub_lab = r.k, r.labeling
                notes.append(f"NILS {r.k} in {r.t_total:.1f}s")
            else:
                notes.append("NILS labeling failed verification")
    t_ub = time.perf_counter() - t0 if ub is not None else ""

    status = "UB_ONLY" if ub is None else "TIMEOUT"
    k = lb
    while time.perf_counter() < deadline and (ub is None or k < ub):
        left = deadline - time.perf_counter()
        res, why = _decision(graph, k, left)
        if res is None:
            notes.append(f"k={k}: {why} after {left:.0f}s")
            status = "TIMEOUT"
            break
        n_vars, n_clauses = res.n_vars, res.n_clauses
        conflicts += int((res.stats or {}).get("conflicts", 0))
        decisions += int((res.stats or {}).get("decisions", 0))
        if res.status == "SAT":
            ub, ub_lab = k, res.labeling
            lb = k
            break
        lb = k + 1                       # F_k UNSAT, so the optimum is at least k + 1
        status = "TIMEOUT"
        k += 1
    if ub is not None and lb >= ub:
        status = "OPTIMAL"

    gap = "" if ub is None else max(0, int(ub) - int(lb))
    row = {"n": graph.n, "m": graph.m, "max_deg": graph.max_degree(),
           "components": len(parts), "k_lb_bound": lb_bound, "k_lb": lb,
           "k_ub": "" if ub is None else ub, "status": status, "gap": gap,
           "n_vars": n_vars, "n_clauses": n_clauses,
           "t_ub": round(t_ub, 3) if t_ub != "" else "",
           "t_total": round(time.perf_counter() - t0, 3), "peak_mb": peak_mb(),
           "conflicts": conflicts, "decisions": decisions, "limit": limit,
           "note": "; ".join(notes)}
    return row, ub_lab


def _worker(q, graph, limit, use_nils):
    try:
        row, lab = solve_instance(graph, limit, use_nils)
        q.put(("ok", row, lab))
    except Exception as e:
        q.put(("error", f"{type(e).__name__}: {e}"))


def run_one(item, limit, use_nils=True):
    graph = item["graph"]
    ctx = mp.get_context("fork")
    q = ctx.Queue()
    p = ctx.Process(target=_worker, args=(q, graph, limit, use_nils))
    t0 = time.perf_counter()
    p.start()
    p.join(limit + 10.0)
    row = dict.fromkeys(FIELDS, "")
    row.update(name=item["name"], family=item["family"], n=graph.n, m=graph.m,
               max_deg=graph.max_degree(), status="TIMEOUT",
               t_total=round(time.perf_counter() - t0, 3), limit=limit,
               note="hard kill at limit + 10 s")
    if p.is_alive():
        p.kill()
        p.join()
        return row, None
    try:
        kind, payload, *rest = q.get(timeout=5)
    except Exception:
        row.update(status="ERROR", note="worker died without a result")
        return row, None
    if kind == "error":
        row.update(status="ERROR", note=payload)
        return row, None
    row.update(payload)
    return row, (rest[0] if rest else None)


def pending(rows, limit, include_synthetic=False):
    """A row is finished when it is optimal, or when a run at least this long timed out."""
    state = {r["name"]: r for r in rows}
    todo = []
    for item in (all_instances() if include_synthetic else matrix_instances()):
        r = state.get(item["name"])
        if r is not None:
            if r["status"] == "OPTIMAL":
                continue
            if r["status"] in ("TIMEOUT", "UB_ONLY") and float(r["limit"] or 0) >= limit:
                continue
        todo.append(item)
    return todo


def run(limit=60.0, out=OUT, only=None, use_nils=True, include_synthetic=False):
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "results.csv")
    rows = load_rows(path)
    header = csv_header(path, FIELDS)
    todo = pending(rows, limit, include_synthetic)
    if only:
        wanted = set(only)
        todo = [t for t in todo if t["name"] in wanted]
    with open(path, "a", newline="") as fh:
        w = csv.writer(fh)
        if not rows:
            w.writerow(header)
        for item in todo:
            row, _ = run_one(item, limit, use_nils)
            w.writerow([row.get(f, "") for f in header])
            fh.flush()
            k = f"lb={row['k_lb']} ub={row['k_ub']} gap={row['gap']}"
            print(f"{item['name']:16s} n={row['n']:>3} {row['status']:8s} {k:28s}"
                  f" {row['t_total']:>7.1f}s peak={row['peak_mb']}MB", flush=True)
    write_meta(limit, out)
    return load_rows(path)


def _cpu():
    try:
        with open("/proc/cpuinfo") as fh:
            for line in fh:
                if line.lower().startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor() or platform.machine()


def write_meta(limit, out=OUT):
    import pysat
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                                check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    items = [{"name": i["name"], "n": i["graph"].n, "m": i["graph"].m,
              "sha256": i["sha256"], "source": i["source"]} for i in all_instances()]
    path = os.path.join(out, "meta.json")
    old = {}
    if os.path.exists(path):
        with open(path) as fh:
            old = json.load(fh)
    meta = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "commit": commit,
            "python": platform.python_version(), "platform": platform.platform(),
            "cpu": _cpu(), "cpus": os.cpu_count(), "limit": limit,
            "limits": sorted(set(old.get("limits", [])) | {limit}),
            "encoding": ENCODING, "options": OPTIONS, "symmetry": SYMMETRY,
            "solver": SOLVER, "python-sat": pysat.__version__,
            "component_cap": COMPONENT_CAP, "instances": items}
    with open(path, "w") as fh:
        json.dump(meta, fh, indent=1, ensure_ascii=False)
        fh.write("\n")
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--limit", type=float, default=60.0)
    ap.add_argument("--out", default=OUT)
    ap.add_argument("--only", nargs="+", help="instance names")
    ap.add_argument("--no-nils", action="store_true", help="skip the NILS upper bound")
    ap.add_argument("--write-doc", nargs="?", const="docs/SCALE.md", default=None)
    ap.add_argument("--summary-only", action="store_true",
                    help="only rebuild the report from the existing CSV")
    ap.add_argument("--all", action="store_true",
                    help="also run the generated instances (default: only matrix/)")
    args = ap.parse_args(argv)
    if not args.summary_only:
        run(args.limit, args.out, args.only, not args.no_nils, args.all)
    if args.write_doc:
        from src.scale_doc import write_doc
        meta = {}
        meta_path = os.path.join(args.out, "meta.json")
        if os.path.exists(meta_path):
            with open(meta_path) as fh:
                meta = json.load(fh)
        print("wrote", write_doc(load_rows(os.path.join(args.out, "results.csv")), meta,
                                 args.write_doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
