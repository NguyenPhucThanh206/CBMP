"""The report pipeline and its number audit (docs/REPORT.md must not silently rot).

The report is built from a copy of results/ into a temp directory, so the test exercises
the real CSVs without touching the repository's own artifacts.
"""
import shutil
from pathlib import Path

import pandas as pd
import pytest

from src import report

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ("results.csv", "summary.csv", "sizes.csv", "compare.csv", "meta.json",
          "compare_meta.json", "known_optima_audit.csv", "ablation/stats.csv",
          "ablation/meta.json", "scale/results.csv", "scale/known_optima_audit.csv")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    work = tmp_path_factory.mktemp("report")
    for rel in INPUTS:
        dst = work / "results" / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "results" / rel, dst)
    doc = work / "REPORT.md"
    rc = report.main(["--results", str(work / "results"), "--doc", str(doc), "--check"])
    return rc, work, doc


def test_check_passes_on_the_real_results(built):
    rc, work, doc = built
    assert rc == 0
    audit = pd.read_csv(work / "results" / "report_audit.csv")
    assert len(audit) > 0 and audit.allowed.all()
    text = doc.read_text()
    assert "## 5. Kết quả" in text and "## 6. Thảo luận" in text


def test_report_writes_five_figures_and_five_tables(built):
    _, work, _ = built
    figures = work / "results" / "figures"
    assert sorted(p.stem for p in figures.glob("*.png")) == [
        "fig_cactus", "fig_circle", "fig_cnf_size", "fig_heatmap", "fig_kstar"]
    assert len(list(figures.glob("*.pdf"))) == 5
    assert len(list((work / "results" / "tables").glob("*.tex"))) == 5


def test_audit_rejects_a_number_without_a_claim(tmp_path):
    C = report.Claims()
    C.add("seven", "7", "results/results.csv")
    text = ("## 5. Kết quả\n\nSố 7 có nguồn; số 12345 và 999 thì không.\n\n"
            "## 7. Hạn chế\n\nSố 42 nằm ngoài phạm vi kiểm tra.\n")
    out = tmp_path / "audit.csv"
    assert report.check(text, C, out) == 1
    rows = pd.read_csv(out, dtype={"token": str}).set_index("token")
    assert rows.loc["7", "status"] == "ok"
    assert list(rows.loc[["12345", "999"], "status"]) == ["no claim", "no claim"]
    assert "42" not in rows.index          # section 7 is not audited
