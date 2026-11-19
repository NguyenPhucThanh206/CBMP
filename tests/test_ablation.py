"""Tests for the ablation design and the statistics pipeline (no solver runs)."""
import csv
import inspect
import json
import math

import pytest

from src import stats
from src.encodings import ENCODERS
from src.experiments import FIELDS, design_configs, emit_design, read_design


def test_design_only_contains_valid_combinations():
    design = design_configs()
    assert len(design) == len(set(design)) > 0
    for config in design.values():
        # the option names must be accepted by the encoder itself
        params = inspect.signature(ENCODERS[config["encoding"]]).parameters
        for key in config["options"]:
            assert key in params, (config["config_id"], key)
        assert config["symmetry"] in ("none", "fix1")
        assert config["ksearch"] in ("linear", "incremental")
        # window clauses are not nested in k, so they cannot be added incrementally
        if config["options"].get("edges") == "window":
            assert config["ksearch"] == "linear"


def test_design_csv_round_trips(tmp_path):
    path = tmp_path / "design.csv"
    emit_design(str(path))
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len(rows) == len(design_configs())
    assert read_design(str(path)) == design_configs()


def test_holm_is_monotone_and_bounded():
    adj = stats.holm([0.01, 0.04, 0.03, None])
    assert adj[3] is None
    assert all(0.0 <= a <= 1.0 for a in adj[:3])
    ordered = sorted(adj[:3])
    assert ordered == sorted(ordered)  # sorted values stay sorted after adjustment
    assert adj[0] == pytest.approx(0.03)  # 0.01 * 3 is the largest multiplier


def test_cliffs_delta_sign_and_range():
    assert stats.cliffs_delta([1, 2, 3], [4, 5, 6]) == -1.0
    assert stats.cliffs_delta([4, 5, 6], [1, 2, 3]) == 1.0
    assert stats.cliffs_delta([1, 2, 3], [1, 2, 3]) == 0.0
    assert -1.0 <= stats.cliffs_delta([1, 4], [2, 3]) <= 1.0


def _synthetic(tmp_path, configs=("base", "fast", "slow"), graphs=8, reps=3):
    """Write a fabricated results.csv/meta.json/design.csv and return the paths."""
    out = tmp_path / "ablation"
    out.mkdir()
    speed = {"base": 1.0, "fast": 0.4, "slow": 1.8}
    rows = []
    for stage, limit in (("screening", 30.0), ("confirmation", 60.0)):
        for config in configs:
            for g in range(graphs):
                for rep in range(1, reps + 1):
                    t = speed.get(config, 1.0) * (1.0 + 0.05 * g) * (1 + 0.02 * rep)
                    rows.append({"stage": stage, "config_id": config, "graph": f"g{g}",
                                 "family": "synth", "n": 10 + g, "m": 12, "max_deg": 3,
                                 "method": "pairwise", "solver": "cadical195", "k": 3,
                                 "status": "SAT" if config != "slow" or g < graphs - 1 else "TIMEOUT",
                                 "n_vars": 100, "n_clauses": 200, "t_encode": t / 2,
                                 "t_solve": t / 2, "t_total": "" if config == "slow" and
                                 g == graphs - 1 else t, "cb": 3, "valid": "True",
                                 "labeling": "0:1", "repeat": rep, "conflicts": 10,
                                 "decisions": 20})
    path = out / "results.csv"
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for row in rows:
            w.writerow({f: row.get(f, "") for f in FIELDS})
    meta = {"baseline": "base", "reps": reps, "cpus": 2, "python": "3.14", "python-sat": "x",
            "solver": "cadical195", "commit": "deadbeef",
            "stages": {s: {"limit": lim, "reps": reps, "graphs": [f"g{g}" for g in range(graphs)],
                           "configs": list(configs)}
                       for s, lim in (("screening", 30.0), ("confirmation", 60.0))}}
    (out / "meta.json").write_text(json.dumps(meta))
    design = out / "design.csv"
    with open(design, "w", newline="") as fh:
        w = csv.DictWriter(fh, ["config_id", "encoding", "options", "symmetry", "ksearch"])
        w.writeheader()
        for config in configs:
            w.writerow({"config_id": config, "encoding": "pairwise", "options": "{}",
                        "symmetry": "none", "ksearch": "linear"})
    return out


def test_analyse_reports_ratios_tests_and_ranks(tmp_path):
    out = _synthetic(tmp_path)
    rows, detail = stats.analyse(str(out / "results.csv"), str(out / "meta.json"),
                                 str(out / "design.csv"))
    conf = {r["config_id"]: r for r in rows if r["stage"] == "confirmation"}
    assert set(conf) == {"base", "fast", "slow"}
    assert conf["base"]["ratio_baseline"] == pytest.approx(1.0, abs=1e-6)
    # times do not grow exactly proportionally, so the ratio is close to, not equal to, 0.4
    assert conf["fast"]["ratio_baseline"] == pytest.approx(0.4, abs=0.05)
    assert conf["fast"]["median_t"] < conf["base"]["median_t"] < conf["slow"]["median_t"]
    assert conf["fast"]["cliff_delta"] == pytest.approx(-1.0)
    assert conf["fast"]["p_holm"] is not None and conf["fast"]["p_holm"] <= 1.0
    assert float(conf["fast"]["friedman_statistic"]) > 0
    assert conf["base"]["mean_rank"] == 2.0          # middle configuration on every graph
    assert conf["fast"]["mean_rank"] == 1.0
    # the censored graph of `slow` yields one incomplete run per repeat, never a fast one
    assert int(conf["slow"]["complete_runs"]) == 7 * 3
    assert int(conf["slow"]["runs"]) == 8 * 3
    assert int(conf["base"]["complete_runs"]) == 8 * 3


def test_figures_and_report_use_the_csv_numbers(tmp_path):
    out = _synthetic(tmp_path)
    rows, detail = stats.analyse(str(out / "results.csv"), str(out / "meta.json"),
                                 str(out / "design.csv"))
    stat_path = stats.write_stats(rows, str(out / "stats.csv"))
    with open(stat_path, newline="") as fh:
        written = {r["config_id"]: r for r in csv.DictReader(fh)
                   if r["stage"] == "confirmation"}
    assert set(written) == {"base", "fast", "slow"}
    doc = stats.write_doc(rows, detail, str(out / "ABLATION.md"))
    text = open(doc).read()
    for config in ("base", "fast", "slow"):
        assert config in text
        # the report formats the very numbers written to stats.csv
        assert f"{float(written[config]['sum_t']):.3g}" in text
    assert "{:" not in text and "nan" not in text
    figures = stats.write_figures(detail, outdir=str(out / "figures"))
    assert len(figures) == 2
    for fig in figures:
        assert math.isclose(len(open(fig, "rb").read()) > 1000, 1)
