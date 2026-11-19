"""Split a graph into connected components, solve them one by one and glue the labelings.

Why this is only an upper bound: a component solved on a cycle of length n_i gets a
labeling with CB^G_i, and placing its labels in a block of n_i consecutive positions of the
length-n cycle can only *increase* distances between labels of the block, because the wrap
around the length-n cycle is farther away than around the length-n_i cycle. So the maximum
over the components is a lower bound on the cyclic bandwidth of the glued labeling, and the
real value must be measured: `solve_components()` therefore returns the labeling and the
caller (`cyclic_bandwidth`) verifies it. Nothing here claims optimality.

Isolated vertices take whatever labels the components leave over; they contribute no edge,
so their position never changes the cyclic bandwidth. A component with a single vertex is
handled the same way (block of length 1, k = 0).
"""
from collections import deque

from .graph import Graph


def component_vertices(graph):
    """Lists of vertex indices, one per component, largest first."""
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
    """Subgraph on `vertices`, renumbered 0..len(vertices)-1 (order preserved)."""
    index = {v: i for i, v in enumerate(vertices)}
    edges = [(index[u], index[v]) for u, v in graph.edges if u in index and v in index]
    return Graph.from_edges(len(vertices), edges)


def components(graph):
    """[(vertices, subgraph)] with vertices sorted and components largest first."""
    return [(vs, induced(graph, vs)) for vs in component_vertices(graph)]


def solve_components(graph, solve):
    """Run `solve(subgraph)` on every component and glue the results in consecutive blocks.

    `solve` must return (k, labeling) with labeling mapping component vertices (0..n_i-1)
    to labels 1..n_i. Returns a dict with the per-component results and the glued labeling
    of the whole graph (labels 1..n, checked by `assemble`). The returned k is max(k_i); it
    is *not* the cyclic bandwidth of the glued labeling until the caller measures it.
    """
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
    """The glued labeling as a plain dict, checked to be a permutation of 1..n."""
    assert sorted(labeling) == list(range(graph.n)), "component labeling missed a vertex"
    assert sorted(labeling.values()) == list(range(1, graph.n + 1)), "labels are not 1..n"
    return dict(labeling)
