from .pairwise import encode_pairwise
from .order import encode_order

ENCODERS = {"pairwise": encode_pairwise, "order": encode_order}
