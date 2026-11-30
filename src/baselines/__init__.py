from .base import BaselineResult
from .cpsat import solve_cpsat
from .local_search import solve_local_search
from .mip import MAX_N as MIP_MAX_N, solve_mip

PARADIGMS = ("sat", "cpsat", "mip", "local_search")
HEURISTIC = ("local_search",)

__all__ = ["BaselineResult", "MIP_MAX_N", "PARADIGMS", "HEURISTIC",
           "solve_cpsat", "solve_local_search", "solve_mip"]
