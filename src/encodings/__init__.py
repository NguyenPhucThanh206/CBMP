from .order import encode_order, edge_pair_clauses as order_edge_pair_clauses
from .pairwise import encode_pairwise, edge_pair_clauses as pairwise_edge_pair_clauses

ENCODERS = {"pairwise": encode_pairwise, "order": encode_order}

# Clauses for one cyclic distance, used by solve.minimize_incremental to tighten a
# single solver as k decreases. Both builders produce the same edge clauses that the
# static encoders use for F_k when called with range(k + 1, n // 2 + 1).
EDGE_CLAUSES = {"pairwise": pairwise_edge_pair_clauses, "order": order_edge_pair_clauses}
