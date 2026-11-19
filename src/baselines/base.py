"""Shared result record of the non-SAT baselines."""
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BaselineResult:
    """Outcome of one baseline run on one graph.

    status: OPTIMAL    proven minimum (exact paradigms: CP-SAT, MIP, and SAT after the
                       UNSAT chain at k-1)
            FEASIBLE   a labeling was found but optimality was not proven before the limit
            TIMEOUT    the limit hit and no labeling was found
            SKIPPED    the paradigm was not run (e.g. MIP beyond its size limit)
            ERROR      the run failed
    k: best objective found (nothing when status is TIMEOUT/SKIPPED/ERROR).
    t_best: seconds from start until the reported k was reached (None without a solution),
            so a heuristic that stalls is visible next to its total time.
    """
    paradigm: str
    k: Optional[int] = None
    status: str = "ERROR"
    t_total: float = 0.0
    t_best: Optional[float] = None
    labeling: Optional[dict] = None
    valid: Optional[bool] = None
    extra: dict = field(default_factory=dict)

    @property
    def solved(self):
        return self.status in ("OPTIMAL", "FEASIBLE") and self.labeling is not None

    def as_row(self, graph, seed, repeat):
        """One results/compare.csv row."""
        return {"paradigm": self.paradigm, "graph": getattr(graph, "name", ""),
                "n": graph.n, "m": graph.m, "k": "" if self.k is None else self.k,
                "status": self.status, "t_total": round(self.t_total, 6),
                "repeat": repeat, "valid": "" if self.valid is None else self.valid,
                "seed": seed}
