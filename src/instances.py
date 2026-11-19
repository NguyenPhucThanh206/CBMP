"""One registry for every graph this project solves: the 24 generated instances and every
Matrix Market file in matrix/ (the Harwell-Boeing subset used by the paper).

  python src/instances.py                 # list every instance with n, m and sha256
  python src/instances.py --write-optima  # regenerate benchmarks/known_optima.csv

Each entry is a dict:

  name      canonical, unique, used in every CSV and report
  family    generated family name (path, mesh2d, ...) or "hb" for a matrix file
  graph     src.graph.Graph
  source    "generated" or the path of the .mtx file
  sha256    hash of the .mtx file (None for generated graphs)

Names of matrix files are normalised: the Harwell-Boeing file `can___24.mtx` becomes
`can_24`, which is what the legacy table called `hb/can_24`. Legacy `hb/<name>` spellings
are accepted by `instance()` through ALIASES, so a name copied from an old script keeps
working instead of silently missing the file.
"""
import argparse
import csv
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.graph import (Graph, caterpillar, complete_graph, cycle_graph, hypercube, kary_tree,  # noqa: E402
                       mesh2d, mesh3d, path_graph, random_graph, read_graph)

MATRIX = "matrix"
KNOWN = "benchmarks/known_optima.csv"


def synthetic_instances(quick=False):
    """The 24 benchmark instances, ordered by family and then by size."""
    items = [
        ("path_10", "path", path_graph(10)),
        ("cycle_12", "cycle", cycle_graph(12)),
        ("complete_8", "complete", complete_graph(8)),
        ("mesh2d_3x3", "mesh2d", mesh2d(3, 3)),
        ("hypercube_3", "hypercube", hypercube(3)),
        ("kary_2_3", "kary_tree", kary_tree(2, 3)),
        ("caterpillar_4_2", "caterpillar", caterpillar(4, 2)),
        ("random_10_18", "random", random_graph(10, 18, seed=1)),
        ("path_20", "path", path_graph(20)),
        ("cycle_24", "cycle", cycle_graph(24)),
        ("complete_12", "complete", complete_graph(12)),
        ("mesh2d_3x4", "mesh2d", mesh2d(3, 4)),
        ("mesh2d_4x4", "mesh2d", mesh2d(4, 4)),
        ("mesh2d_5x5", "mesh2d", mesh2d(5, 5)),
        ("mesh2d_6x6", "mesh2d", mesh2d(6, 6)),
        ("mesh3d_2x2x3", "mesh3d", mesh3d(2, 2, 3)),
        ("mesh3d_3x3x3", "mesh3d", mesh3d(3, 3, 3)),
        ("hypercube_4", "hypercube", hypercube(4)),
        ("hypercube_5", "hypercube", hypercube(5)),
        ("kary_2_4", "kary_tree", kary_tree(2, 4)),
        ("kary_3_3", "kary_tree", kary_tree(3, 3)),
        ("caterpillar_6_2", "caterpillar", caterpillar(6, 2)),
        ("random_16_40", "random", random_graph(16, 40, seed=2)),
        ("random_24_60", "random", random_graph(24, 60, seed=3)),
    ]
    return [{"name": n, "family": f, "graph": g, "source": "generated", "sha256": None}
            for n, f, g in (items[:8] if quick else items)]


# legacy spelling -> canonical name; "hb/" prefixes are stripped and repeated underscores
# collapsed, which is what fixes "hb/can_24" vs the file name can___24.mtx
ALIASES = {"hb/can_24": "can_24"}


def canonical_matrix_name(path):
    """`matrix/can___24.mtx` -> `can_24` (strip the extension, collapse runs of '_')."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return "_".join(p for p in stem.split("_") if p)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def matrix_instances(directory=MATRIX):
    """Every .mtx file in `directory`, sorted by name."""
    out = []
    if not os.path.isdir(directory):
        return out
    for fname in sorted(os.listdir(directory)):
        if not fname.lower().endswith(".mtx"):
            continue
        path = os.path.join(directory, fname)
        out.append({"name": canonical_matrix_name(path), "family": "hb",
                    "graph": read_graph(path), "source": path, "sha256": _sha256(path)})
    return out


def all_instances(directory=MATRIX):
    """Generated instances first, then the matrix files; names are unique."""
    items = synthetic_instances() + matrix_instances(directory)
    names = [i["name"] for i in items]
    dupes = {n for n in names if names.count(n) > 1}
    if dupes:
        raise ValueError(f"duplicate instance names: {sorted(dupes)}")
    return items


def instances(quick=False):
    """(name, family, graph) of the generated instances, the shape benchmark.py expects."""
    return [(i["name"], i["family"], i["graph"]) for i in synthetic_instances(quick)]


def instance(name, directory=MATRIX):
    """Registry entry by canonical or legacy name."""
    wanted = ALIASES.get(name, name)
    for item in all_instances(directory=directory):
        if item["name"] == wanted:
            return item
    raise KeyError(f"unknown instance {name!r}")


# ---------------------------------------------------------------------------------------
# Known optima, transcribed from the legacy table (cbmp.py: TESTS) so they can be audited
# ---------------------------------------------------------------------------------------
# (legacy name, canonical name, constructor, Cb*, source row)
LEGACY_OPTIMA = [
    ("path20", "path_20", lambda: path_graph(20), 1, "Table A.1"),
    ("path25", "path_25", lambda: path_graph(25), 1, "Table A.1"),
    ("path30", "path_30", lambda: path_graph(30), 1, "Table A.1"),
    ("path35", "path_35", lambda: path_graph(35), 1, "Table A.1"),
    ("path40", "path_40", lambda: path_graph(40), 1, "Table A.1"),
    ("cycle20", "cycle_20", lambda: cycle_graph(20), 1, "Table A.1"),
    ("cycle25", "cycle_25", lambda: cycle_graph(25), 1, "Table A.1"),
    ("cycle30", "cycle_30", lambda: cycle_graph(30), 1, "Table A.1"),
    ("cycle35", "cycle_35", lambda: cycle_graph(35), 1, "Table A.1"),
    ("cycle40", "cycle_40", lambda: cycle_graph(40), 1, "Table A.1"),
    ("mesh2D5x4", "mesh2d_5x4", lambda: mesh2d(5, 4), 4, "Table A.1"),
    ("mesh2D5x5", "mesh2d_5x5", lambda: mesh2d(5, 5), 5, "Table A.1"),
    ("mesh2D5x6", "mesh2d_5x6", lambda: mesh2d(5, 6), 5, "Table A.1"),
    ("mesh2D5x7", "mesh2d_5x7", lambda: mesh2d(5, 7), 5, "Table A.1"),
    ("mesh2D5x8", "mesh2d_5x8", lambda: mesh2d(5, 8), 5, "Table A.1"),
    # the legacy g_tree(k, r) has r + 1 levels, i.e. our kary_tree(k, r + 1)
    ("tree2x4", "kary_2_5", lambda: kary_tree(2, 5), 4, "Table A.1"),
    ("tree3x3", "kary_3_4", lambda: kary_tree(3, 4), 7, "Table A.1"),
    ("hb/jgl009", "jgl009", None, 4, "Table A.2"),
    ("hb/rgg010", "rgg010", None, 5, "Table A.2"),
    ("hb/jgl011", "jgl011", None, 5, "Table A.2"),
    ("hb/can_24", "can_24", None, 5, "Table A.2"),
    ("hb/pores_1", "pores_1", None, 7, "Table A.2"),
    ("hb/bcspwr01", "bcspwr01", None, 4, "Table A.2"),
]

# (spine length, Cb*). The legacy caterpillar has i + 1 legs on spine vertex i; ours
# (src.graph.caterpillar) has the same number of legs everywhere, so these rows are
# recorded but have no registry instance and are therefore never audited against a run.
LEGACY_CATERPILLARS = [(3, 3), (4, 3), (5, 4), (6, 5), (7, 6)]


def _legacy_caterpillar(spine):
    """Spine of `spine` vertices where vertex i (0-based) has i + 1 pendant vertices."""
    edges = [(i, i + 1) for i in range(spine - 1)]
    nxt = spine
    for i in range(spine):
        for _ in range(i + 1):
            edges.append((i, nxt))
            nxt += 1
    return Graph.from_edges(nxt, edges)


def known_optima(directory=MATRIX):
    """Rows of benchmarks/known_optima.csv as dicts (name, n, m, cb_opt, source, note)."""
    rows = []
    for legacy, name, make, cb, source in LEGACY_OPTIMA:
        if make is not None:
            g, note = make(), ""
        else:
            item = instance(name, directory)
            g, note = item["graph"], f"matrix/{os.path.basename(item['source'])}"
        rows.append({"name": name, "n": g.n, "m": g.m, "cb_opt": cb, "source": source,
                     "legacy_name": legacy, "note": note})
    for spine, cb in LEGACY_CATERPILLARS:
        name = f"caterpillar{spine}"
        g = _legacy_caterpillar(spine)
        rows.append({"name": name, "n": g.n, "m": g.m, "cb_opt": cb, "source": "Table A.1",
                     "legacy_name": name,
                     "note": "legacy uneven-leg caterpillar; no registry instance"})
    return rows


def write_known_optima(path=KNOWN, directory=MATRIX):
    rows = known_optima(directory)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["name", "n", "m", "cb_opt", "source", "legacy_name", "note"])
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return path


def read_known_optima(path=KNOWN):
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as fh:
        return {r["name"]: r for r in csv.DictReader(fh)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--write-optima", action="store_true")
    ap.add_argument("--matrix", default=MATRIX)
    args = ap.parse_args(argv)
    if args.write_optima:
        print("wrote", write_known_optima(directory=args.matrix))
        return 0
    items = all_instances(directory=args.matrix)
    print(f"{'name':18s} {'family':12s} {'n':>4} {'m':>5}  sha256")
    for it in items:
        g, h = it["graph"], it["sha256"]
        print(f"{it['name']:18s} {it['family']:12s} {g.n:4d} {g.m:5d}  {h[:12] if h else '-'}")
    print(f"{len(items)} instances: {len(synthetic_instances())} generated, "
          f"{len(matrix_instances(args.matrix))} matrix files from {args.matrix}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
