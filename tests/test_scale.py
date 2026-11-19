"""Tests for the instance registry, the component preprocessing and the scale runner."""
import csv
import os

import pandas as pd
import pytest

from src import benchmark
from src.benchmark import FIELDS, csv_header, load_rows
from src.cyclic import cyclic_bandwidth, is_labeling
from src.graph import Graph, complete_graph
from src.instances import (all_instances, canonical_matrix_name, instance, known_optima,
                           matrix_instances, read_known_optima, synthetic_instances)
from src.preprocess import assemble, component_vertices, components, solve_components
from src.scale import solve_instance
from src.summarize import known_optima_report


def test_registry_covers_both_families():
    synth = synthetic_instances()
    mats = matrix_instances()
    assert len(synth) == 24 and [s["name"] for s in synth] == [n for n, _, _ in benchmark.instances()]
    assert len(mats) == 13
    everything = all_instances()
    assert len(everything) == 37
    names = [i["name"] for i in everything]
    assert len(set(names)) == len(names)
    for item in mats:
        assert item["family"] == "hb" and os.path.exists(item["source"])
        assert len(item["sha256"]) == 64 and int(item["sha256"], 16) >= 0
        assert item["graph"].n > 0 and item["graph"].m > 0


def test_matrix_names_are_normalised_and_legacy_alias_resolves():
    # the paper's file is can___24.mtx but the legacy table said hb/can_24
    assert canonical_matrix_name("matrix/can___24.mtx") == "can_24"
    assert canonical_matrix_name("matrix/pores_1.mtx") == "pores_1"
    a, b = instance("can_24"), instance("hb/can_24")
    assert a["name"] == b["name"] == "can_24"
    assert a["graph"].n == 24 and a["graph"].m == 68
    with pytest.raises(KeyError):
        instance("no_such_graph")


def test_known_optima_table_matches_the_registry():
    rows = read_known_optima()
    assert len(rows) >= 20
    assert rows["pores_1"]["cb_opt"] == "7"
    assert rows["pores_1"]["n"] == "30"
    assert rows["jgl009"]["cb_opt"] == "4"
    # every registry matrix instance that has a table row agrees on n and m
    for item in matrix_instances():
        ref = rows.get(item["name"])
        if ref is None:
            continue
        assert int(ref["n"]) == item["graph"].n, item["name"]
        assert int(ref["m"]) == item["graph"].m, item["name"]


def test_known_optima_report_flags_a_disagreeing_run():
    opt = pd.DataFrame([
        {"graph": "pores_1", "n": 30, "m": 103, "k_opt": 6},      # table says 7
        {"graph": "jgl009", "n": 9, "m": 32, "k_opt": 4},         # agrees
    ])
    checked, rows, problems = known_optima_report(opt)
    assert checked == 2
    assert any("pores_1" in p and "7" in p for p in problems)
    assert len(rows) == len(read_known_optima())


def test_components_split_and_glue_is_a_verified_upper_bound():
    # two squares (each with cyclic bandwidth 1) plus an isolated vertex
    g = Graph.from_edges(9, [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4)])
    parts = component_vertices(g)
    assert sorted(map(len, parts)) == [1, 4, 4]
    comps = components(g)
    assert [c[1].n for c in comps] == [4, 4, 1]

    seen = {}

    def solve(sub):
        k, lab = (1, {0: 1, 1: 2, 2: 3, 3: 4}) if sub.n == 4 else (0, {0: 1})
        seen[sub.n] = seen.get(sub.n, 0) + 1
        return k, lab

    out = solve_components(g, solve)
    lab = assemble(out["labeling"], g)
    assert sorted(lab.values()) == list(range(1, 10))
    assert out["k_components"] == 1
    # gluing is only an upper bound: labels 1..4 in one block sit at cyclic distance 3 on
    # C_9 although they were at distance 1 on C_4, so the measured value must be reported
    cb = cyclic_bandwidth(g, lab)
    assert cb >= out["k_components"]
    assert cb == 3
    assert seen == {4: 2, 1: 1}


def test_assemble_rejects_an_incomplete_labeling():
    g = complete_graph(4)
    with pytest.raises(AssertionError):
        assemble({0: 1, 1: 2, 2: 3}, g)


def test_new_columns_are_appended_and_old_csvs_still_read(tmp_path):
    assert FIELDS[-3:] == ["peak_mb", "conflicts", "decisions"]
    old = tmp_path / "results.csv"
    with open(old, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow([f for f in FIELDS if f not in ("peak_mb", "conflicts", "decisions")])
        w.writerow(["path_10", "path", 10, 9, 2, "order", "cadical195", 1, "SAT", 1, 2, 0, 0, 0])
    assert csv_header(str(old)) == [f for f in FIELDS if f not in
                                    ("peak_mb", "conflicts", "decisions")]
    rows = load_rows(str(old))
    assert len(rows) == 1 and "peak_mb" not in rows[0]
    assert rows[0]["graph"] == "path_10"


def test_scale_doc_keeps_one_row_per_instance():
    from src.scale_doc import latest

    rows = [{"name": "a", "status": "TIMEOUT", "limit": "60", "gap": "3"},
            {"name": "a", "status": "OPTIMAL", "limit": "300", "gap": "0"},
            {"name": "b", "status": "TIMEOUT", "limit": "60", "gap": "2"},
            {"name": "b", "status": "TIMEOUT", "limit": "300", "gap": "1"}]
    kept = {r["name"]: r for r in latest(rows)}
    assert len(kept) == 2
    assert kept["a"]["status"] == "OPTIMAL"
    assert kept["b"]["limit"] == "300" and kept["b"]["gap"] == "1"


def test_scale_runner_proves_a_known_instance():
    item = instance("jgl009")
    row, lab = solve_instance(item["graph"], limit=10.0)
    assert row["status"] == "OPTIMAL"
    assert int(row["k_ub"]) == int(row["k_lb"]) == 4        # Cb* = 4 in Table A.2
    assert row["gap"] == 0
    assert is_labeling(item["graph"], lab)
    assert cyclic_bandwidth(item["graph"], lab) == 4
    assert float(row["t_total"]) < 10.0
