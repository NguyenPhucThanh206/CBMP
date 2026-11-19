"""Undirected simple graphs, file readers and the benchmark families."""
import itertools
import random
from dataclasses import dataclass


@dataclass(frozen=True)
class Graph:
    n: int
    edges: tuple  # sorted tuple of (u, v) with 0 <= u < v < n, no duplicates

    @staticmethod
    def from_edges(n, edges):
        clean = set()
        for u, v in edges:
            if not (0 <= u < n and 0 <= v < n):
                raise ValueError(f"edge ({u}, {v}) out of range for n={n}")
            if u != v:
                clean.add((min(u, v), max(u, v)))
        return Graph(n, tuple(sorted(clean)))

    @property
    def m(self):
        return len(self.edges)

    def adjacency(self):
        """Neighbour lists, one per vertex."""
        adj = [[] for _ in range(self.n)]
        for u, v in self.edges:
            adj[u].append(v)
            adj[v].append(u)
        return adj

    def degrees(self):
        deg = [0] * self.n
        for u, v in self.edges:
            deg[u] += 1
            deg[v] += 1
        return deg

    def max_degree(self):
        return max(self.degrees(), default=0)


def read_graph(path):
    """Read an edge list ('n m' then m lines 'u v', 0-indexed) or a Matrix Market
    coordinate file (.mtx, 1-indexed, symmetric pattern used as adjacency)."""
    with open(path) as f:
        lines = [ln.strip() for ln in f if ln.strip()]
    if lines and lines[0].startswith("%%MatrixMarket"):
        body = [ln for ln in lines if not ln.startswith("%")]
        rows, cols, _ = (int(x) for x in body[0].split()[:3])
        n = max(rows, cols)
        edges = [(int(a) - 1, int(b) - 1) for a, b, *_ in (ln.split() for ln in body[1:])]
        return Graph.from_edges(n, edges)
    lines = [ln for ln in lines if not ln.startswith("#")]
    n, m = (int(x) for x in lines[0].split()[:2])
    edges = [tuple(int(x) for x in ln.split()[:2]) for ln in lines[1:]]
    if len(edges) != m:
        raise ValueError(f"{path}: header says {m} edges, found {len(edges)}")
    return Graph.from_edges(n, edges)


def write_graph(graph, path):
    with open(path, "w") as f:
        f.write(f"{graph.n} {graph.m}\n")
        for u, v in graph.edges:
            f.write(f"{u} {v}\n")


def path_graph(n):
    return Graph.from_edges(n, [(i, i + 1) for i in range(n - 1)])


def cycle_graph(n):
    return Graph.from_edges(n, [(i, (i + 1) % n) for i in range(n)])


def complete_graph(n):
    return Graph.from_edges(n, itertools.combinations(range(n), 2))


def mesh2d(a, b):
    idx = lambda i, j: i * b + j
    edges = []
    for i in range(a):
        for j in range(b):
            if i + 1 < a:
                edges.append((idx(i, j), idx(i + 1, j)))
            if j + 1 < b:
                edges.append((idx(i, j), idx(i, j + 1)))
    return Graph.from_edges(a * b, edges)


def mesh3d(a, b, c):
    idx = lambda i, j, k: (i * b + j) * c + k
    edges = []
    for i in range(a):
        for j in range(b):
            for k in range(c):
                if i + 1 < a:
                    edges.append((idx(i, j, k), idx(i + 1, j, k)))
                if j + 1 < b:
                    edges.append((idx(i, j, k), idx(i, j + 1, k)))
                if k + 1 < c:
                    edges.append((idx(i, j, k), idx(i, j, k + 1)))
    return Graph.from_edges(a * b * c, edges)


def hypercube(d):
    n = 1 << d
    return Graph.from_edges(n, [(v, v ^ (1 << i)) for v in range(n) for i in range(d)])


def kary_tree(k, levels):
    """Complete k-ary tree with the given number of levels (levels >= 1)."""
    n = (k ** levels - 1) // (k - 1)
    return Graph.from_edges(n, [((v - 1) // k, v) for v in range(1, n)])


def caterpillar(spine, legs):
    """Path of `spine` vertices, each with `legs` pendant vertices."""
    edges = [(i, i + 1) for i in range(spine - 1)]
    nxt = spine
    for i in range(spine):
        for _ in range(legs):
            edges.append((i, nxt))
            nxt += 1
    return Graph.from_edges(nxt, edges)


def random_graph(n, m, seed):
    rng = random.Random(seed)
    pairs = list(itertools.combinations(range(n), 2))
    return Graph.from_edges(n, rng.sample(pairs, min(m, len(pairs))))


FAMILIES = {
    "path": lambda n: path_graph(n),
    "cycle": lambda n: cycle_graph(n),
    "complete": lambda n: complete_graph(n),
    "mesh2d": lambda a, b: mesh2d(a, b),
    "mesh3d": lambda a, b, c: mesh3d(a, b, c),
    "hypercube": lambda d: hypercube(d),
    "kary_tree": lambda k, levels: kary_tree(k, levels),
    "caterpillar": lambda s, l: caterpillar(s, l),
}
