"""Lower bounds on the cyclic bandwidth, and an exact embedding search.

Every bound below is a necessary condition for "G has a labeling with CB <= k":
if such a labeling exists, G embeds into the cycle power C_n^k (vertices of G go to
distinct positions of Z_n, edges to positions at cyclic distance <= k), and so does
every subgraph of G.
"""
from collections import deque

from .cyclic import cyc_dist


def _adjacency(graph):
    adj = [[] for _ in range(graph.n)]
    for u, v in graph.edges:
        adj[u].append(v)
        adj[v].append(u)
    return adj


def degree_bound(graph):
    """k >= ceil(Delta / 2): the Delta neighbours of a vertex take Delta distinct
    positions among the 2k positions within distance k of it."""
    return -(-graph.max_degree() // 2)


def density_bound(graph):
    """k >= ceil(e(S) / |S|) for every vertex set S: a position of C_n^k has at most 2k
    neighbours, so G[S] has at most |S| * k edges. The densest subgraph is approximated
    by greedy peeling; any subgraph found gives a valid bound."""
    adj = _adjacency(graph)
    deg = [len(a) for a in adj]
    alive = set(range(graph.n))
    edges = graph.m
    best = 0
    while alive:
        best = max(best, -(-edges // len(alive)))
        v = min(alive, key=lambda x: deg[x])
        alive.remove(v)
        edges -= deg[v]
        for w in adj[v]:
            if w in alive:
                deg[w] -= 1
    return best


def ball_bound(graph):
    """k >= ceil((|B(v,r)| - 1) / (2r)) for every vertex v and radius r, where B(v,r) is
    the set of vertices at graph distance <= r from v. Such vertices lie within cyclic
    distance k*r of v, and at most 2kr + 1 positions are that close. r = 1 is the
    degree bound."""
    adj = _adjacency(graph)
    best = 0
    for s in range(graph.n):
        dist = {s: 0}
        queue = deque([s])
        counts = []  # counts[r-1] = number of vertices at distance exactly r
        while queue:
            u = queue.popleft()
            for w in adj[u]:
                if w not in dist:
                    dist[w] = dist[u] + 1
                    if dist[w] > len(counts):
                        counts.append(0)
                    counts[dist[w] - 1] += 1
                    queue.append(w)
        size = 1
        for r, c in enumerate(counts, start=1):
            size += c
            best = max(best, -(-(size - 1) // (2 * r)))
    return best


class _Budget:
    def __init__(self, limit):
        self.left = limit


def _search(vertices, nbrs, n, k, budget):
    """Backtracking embedding of a small graph into C_n^k. Returns a dict vertex ->
    position in 0..n-1, None if none exists, or False if the node budget ran out."""
    pos = {}
    used = [False] * n
    near = [[p for p in range(n) if cyc_dist(p, q, n) <= k] for q in range(n)]
    far_ok = lambda a, b: cyc_dist(a, b, n) <= k

    def candidates(i, v):
        assigned = [pos[w] for w in nbrs[v] if w in pos]
        if i == 0:
            return [0]                       # rotation symmetry: first vertex at position 0
        if assigned:
            cand = [p for p in near[assigned[0]] if not used[p] and all(far_ok(p, q) for q in assigned[1:])]
        else:
            cand = [p for p in range(n) if not used[p]]
        if i == 1:                           # reflection symmetry: p -> n - p
            cand = [p for p in cand if 1 <= p <= n // 2]
        return cand

    def rec(i):
        if i == len(vertices):
            return True
        v = vertices[i]
        for p in candidates(i, v):
            if budget is not None:
                budget.left -= 1
                if budget.left < 0:
                    return False
            pos[v] = p
            used[p] = True
            r = rec(i + 1)
            if r is not None and r is not False and r:
                return True
            used[p] = False
            del pos[v]
            if r is False:
                return False
        return None

    r = rec(0)
    if r is False:
        return False
    return dict(pos) if r else None


def _search_order(adj_sub, vertices):
    """BFS order from the highest-degree vertex of every component (neighbours early)."""
    seen, order = set(), []
    for s in sorted(vertices, key=lambda v: -len(adj_sub[v])):
        if s in seen:
            continue
        seen.add(s)
        queue = deque([s])
        while queue:
            u = queue.popleft()
            order.append(u)
            for w in sorted(adj_sub[u], key=lambda x: -len(adj_sub[x])):
                if w not in seen:
                    seen.add(w)
                    queue.append(w)
    return order


def find_embedding(graph, n, k, node_limit=None):
    """Injective map of the vertices of `graph` into positions 0..n-1 of Z_n with
    cyclic distance <= k on every edge. Returns the map, None if none exists, or
    False if node_limit search nodes were not enough to decide."""
    if graph.n > n:
        return None
    adj = _adjacency(graph)
    order = _search_order(adj, list(range(graph.n)))
    budget = _Budget(node_limit) if node_limit is not None else None
    return _search(order, adj, n, k, budget)


def embeds_into_cycle_power(graph, n, k):
    """True iff the vertices of `graph` can be placed on distinct positions of the
    n-cycle with every edge at cyclic distance <= k (exact, may be slow for large graphs)."""
    return bool(find_embedding(graph, n, k))


def _induced(graph, vertices):
    from .graph import Graph
    index = {v: i for i, v in enumerate(vertices)}
    edges = [(index[u], index[v]) for u, v in graph.edges if u in index and v in index]
    return Graph.from_edges(len(vertices), edges)


def _candidate_sets(graph, adj, max_vertices, tries):
    """Small connected vertex sets: radius-2 balls around high-degree vertices."""
    sets = []
    for v in sorted(range(graph.n), key=lambda x: -len(adj[x]))[:tries]:
        chosen = [v] + sorted(adj[v], key=lambda x: -len(adj[x]))[: max_vertices - 1]
        inside = set(chosen)
        while len(chosen) < max_vertices:
            frontier = {w for u in chosen for w in adj[u] if w not in inside}
            if not frontier:
                break
            w = max(frontier, key=lambda x: (sum(1 for y in adj[x] if y in inside), len(adj[x])))
            chosen.append(w)
            inside.add(w)
        sets.append(chosen)
    return sets


def subgraph_bound(graph, max_vertices=12, tries=6, node_limit=200_000):
    """Smallest k for which every tested small subgraph embeds into C_n^k. The subgraphs
    are radius-2 balls around the `tries` vertices of largest degree, cut to at most
    max_vertices vertices. If the search for a subgraph runs out of node_limit nodes it
    is treated as embeddable, which keeps the bound valid."""
    if graph.m == 0:
        return 0
    adj = _adjacency(graph)
    best = 0
    for chosen in _candidate_sets(graph, adj, max_vertices, tries):
        sub = _induced(graph, chosen)
        for k in range(max(best, 1), graph.n // 2 + 1):
            if find_embedding(sub, graph.n, k, node_limit) is None:
                best = k + 1
            else:
                break
    return best


def bound_report(graph):
    parts = {"degree": degree_bound(graph), "density": density_bound(graph),
             "ball": ball_bound(graph), "subgraph": subgraph_bound(graph)}
    parts["combined"] = max(parts.values()) if graph.m else 0
    return parts


def lower_bound(graph):
    """Best of all bounds (never above the optimum, never above n // 2)."""
    return bound_report(graph)["combined"]


def brute_force_min_canonical(graph):
    """Exact minimum cyclic bandwidth by exhaustive search that factors out the rotation
    and reflection symmetries (first vertex at position 0, second on the first half
    of the cycle) and prunes on edges. An independent oracle for n up to about 12."""
    if graph.m == 0:
        return 0
    for k in range(1, graph.n // 2 + 1):
        if find_embedding(graph, graph.n, k) is not None:
            return k
    raise RuntimeError("no embedding found up to k = n // 2")
