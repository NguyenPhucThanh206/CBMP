from dataclasses import dataclass, field
from typing import Optional


@dataclass
class BaselineResult:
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
        return {"paradigm": self.paradigm, "graph": getattr(graph, "name", ""),
                "n": graph.n, "m": graph.m, "k": "" if self.k is None else self.k,
                "status": self.status, "t_total": round(self.t_total, 6),
                "repeat": repeat, "valid": "" if self.valid is None else self.valid,
                "seed": seed}
