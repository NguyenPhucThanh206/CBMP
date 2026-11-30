from collections import deque

from .cyclic import cyc_dist


def _adjacency(graph):
    adj = [[] for _ in range(graph.n)]
    for u, v in graph.edges:
        adj[u].append(v)
        adj[v].append(u)
    return adj


def degree_bound(graph):
    return -(-graph.max_degree() // 2)


def density_bound(graph):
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
    adj = _adjacency(graph)
    best = 0
    for s in range(graph.n):
        dist = {s: 0}
        queue = deque([s])
        counts = []  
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
    pos = {}
    used = [False] * n
    near = [[p for p in range(n) if cyc_dist(p, q, n) <= k] for q in range(n)]
    far_ok = lambda a, b: cyc_dist(a, b, n) <= k

    def candidates(i, v):
        assigned = [pos[w] for w in nbrs[v] if w in pos]
        if i == 0:
            return [0]               
        if assigned:
            cand = [p for p in near[assigned[0]] if not used[p] and all(far_ok(p, q) for q in assigned[1:])]
        else:
            cand = [p for p in range(n) if not used[p]]
        if i == 1:                       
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
    if graph.n > n:
        return None
    adj = _adjacency(graph)
    order = _search_order(adj, list(range(graph.n)))
    budget = _Budget(node_limit) if node_limit is not None else None
    return _search(order, adj, n, k, budget)


def embeds_into_cycle_power(graph, n, k):
    return bool(find_embedding(graph, n, k))


def _induced(graph, vertices):
    from .graph import Graph
    index = {v: i for i, v in enumerate(vertices)}
    edges = [(index[u], index[v]) for u, v in graph.edges if u in index and v in index]
    return Graph.from_edges(len(vertices), edges)


def _candidate_sets(graph, adj, max_vertices, tries):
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
    return bound_report(graph)["combined"]


def brute_force_min_canonical(graph):
    if graph.m == 0:
        return 0
    for k in range(1, graph.n // 2 + 1):
        if find_embedding(graph, graph.n, k) is not None:
            return k
    raise RuntimeError("no embedding found up to k = n // 2")
