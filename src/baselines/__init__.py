"""Non-SAT baselines for the cyclic bandwidth, one module per paradigm.

  cpsat         OR-Tools CP-SAT, minimizes cb = max d_n directly (free, Apache-2.0)
  mip           PuLP + CBC, minimizes k (open-source solver, size-capped)
  local_search  NILS-style 2-swap local search, heuristic: upper bounds only

Every solver returns a BaselineResult (see base.py) and every returned labeling is checked
independently with is_labeling + cyclic_bandwidth before it is reported as valid.
"""
from .base import BaselineResult
from .cpsat import solve_cpsat
from .local_search import solve_local_search
from .mip import MAX_N as MIP_MAX_N, solve_mip

PARADIGMS = ("sat", "cpsat", "mip", "local_search")
HEURISTIC = ("local_search",)   # never proves optimality, only reports an upper bound

__all__ = ["BaselineResult", "MIP_MAX_N", "PARADIGMS", "HEURISTIC",
           "solve_cpsat", "solve_local_search", "solve_mip"]
