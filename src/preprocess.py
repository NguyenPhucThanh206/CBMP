from collections import deque

from .graph import Graph


def component_vertices(graph):
    adj = graph.adjacency()
    seen, out = set(), []
    for s in range(graph.n):
        if s in seen:
            continue
        seen.add(s)
        queue, members = deque([s]), []
        while queue:
            u = queue.popleft()
            members.append(u)
            for w in adj[u]:
                if w not in seen:
                    seen.add(w)
                    queue.append(w)
        out.append(sorted(members))
    out.sort(key=len, reverse=True)
    return out


def induced(graph, vertices):
    index = {v: i for i, v in enumerate(vertices)}
    edges = [(index[u], index[v]) for u, v in graph.edges if u in index and v in index]
    return Graph.from_edges(len(vertices), edges)


def components(graph):
    return [(vs, induced(graph, vs)) for vs in component_vertices(graph)]


def solve_components(graph, solve):
    labeling = {}
    per = []
    offset = 0
    for vs, sub in components(graph):
        k, lab = solve(sub)
        for local, v in enumerate(vs):
            labeling[v] = offset + lab[local]
        per.append({"n": sub.n, "m": sub.m, "k": k})
        offset += sub.n
    return {"k_components": max((p["k"] for p in per), default=0),
            "labeling": assemble(labeling, graph), "components": per}


def assemble(labeling, graph):
    assert sorted(labeling) == list(range(graph.n)), "component labeling missed a vertex"
    assert sorted(labeling.values()) == list(range(1, graph.n + 1)), "labels are not 1..n"
    return dict(labeling)
