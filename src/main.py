"""Command line: solve F_k for a graph, or minimize the cyclic bandwidth.

  python src/main.py graph.txt --k 2 --encoding order
  python src/main.py graph.txt --minimize --encoding pairwise
  python src/main.py --family cycle 8 --minimize
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.cyclic import cyclic_bandwidth  # noqa: E402
from src.graph import FAMILIES, read_graph  # noqa: E402
from src.solve import minimize, solve_decision  # noqa: E402


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("graph", nargs="?", help="edge list or .mtx file")
    p.add_argument("--family", nargs="+", metavar=("NAME", "PARAM"),
                   help="built-in graph: " + ", ".join(FAMILIES) + " followed by integer parameters")
    p.add_argument("--k", type=int, help="solve the decision problem for this threshold")
    p.add_argument("--minimize", action="store_true", help="increase k until satisfiable")
    p.add_argument("--encoding", choices=["pairwise", "order"], default="order")
    p.add_argument("--solver", default="cadical195")
    args = p.parse_args(argv)

    if args.family:
        g = FAMILIES[args.family[0]](*(int(x) for x in args.family[1:]))
    elif args.graph:
        g = read_graph(args.graph)
    else:
        p.error("give a graph file or --family")
    if args.k is None and not args.minimize:
        p.error("give --k or --minimize")

    print(f"n={g.n} m={g.m}")
    if args.minimize:
        k, lab, hist = minimize(g, args.encoding, args.solver)
        for r in hist:
            print(f"k={r.k} {r.status} vars={r.n_vars} clauses={r.n_clauses} "
                  f"encode={r.t_encode:.3f}s solve={r.t_solve:.3f}s")
        print(f"optimal cyclic bandwidth = {k}")
    else:
        r = solve_decision(g, args.k, args.encoding, args.solver)
        print(f"k={r.k} {r.status} vars={r.n_vars} clauses={r.n_clauses} "
              f"encode={r.t_encode:.3f}s solve={r.t_solve:.3f}s")
        lab = r.labeling
    if lab:
        print("labeling:", " ".join(f"{v}:{lab[v]}" for v in sorted(lab)))
        print("cyclic bandwidth of labeling =", cyclic_bandwidth(g, lab))
    return 0


if __name__ == "__main__":
    sys.exit(main())
