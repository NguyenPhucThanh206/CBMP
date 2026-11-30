from .order import encode_order, edge_pair_clauses as order_edge_pair_clauses
from .pairwise import encode_pairwise, edge_pair_clauses as pairwise_edge_pair_clauses

ENCODERS = {"pairwise": encode_pairwise, "order": encode_order}




EDGE_CLAUSES = {"pairwise": pairwise_edge_pair_clauses, "order": order_edge_pair_clauses}
