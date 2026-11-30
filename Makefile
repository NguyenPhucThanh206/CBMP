PY ?= ./.venv/bin/python
OUT ?= results/ablation
REPS ?= 3
SCREEN_LIMIT ?= 30
CONFIRM_LIMIT ?= 60
COMPARE_LIMIT ?= 20
COMPARE_REPS ?= 3
COMPARE_GRAPHS ?= all
SCALE_LIMIT ?= 60

.PHONY: test cardinality ablation ablation-design ablation-screen ablation-select ablation-confirm \
	compare compare-doc scale scale-doc report pdf

# Full ablation from an empty results directory: design -> screening -> selection ->
# confirmation -> statistics, figures and docs/ABLATION.md. Every stage resumes from the
# CSV, so re-running after an interruption continues where it stopped.
ablation: ablation-confirm
	$(PY) src/stats.py --results $(OUT)/results.csv --meta $(OUT)/meta.json \
		--out $(OUT)/stats.csv --write-doc docs/ABLATION.md

ablation-design:
	$(PY) src/experiments.py --emit-design

ablation-screen: ablation-design
	$(PY) src/experiments.py --stage screening --limit $(SCREEN_LIMIT) --reps $(REPS) --out $(OUT)

ablation-select: ablation-screen
	$(PY) src/experiments.py --stage screening --select --limit $(SCREEN_LIMIT) --out $(OUT)

ablation-confirm: ablation-select
	$(PY) src/experiments.py --stage confirmation --limit $(CONFIRM_LIMIT) --reps $(REPS) --out $(OUT)

# SAT vs CP-SAT vs MIP vs local search on the same graphs and time limit; writes
# results/compare.csv and, with --write-doc, docs/COMPARE.md. Resumes from the CSV.
compare:
	$(PY) src/compare.py --limit $(COMPARE_LIMIT) --reps $(COMPARE_REPS) \
		--graphs $(COMPARE_GRAPHS) --write-doc docs/COMPARE.md

# Rebuild summary, figures and the report from an existing results/compare.csv.
compare-doc:
	$(PY) src/compare.py --limit $(COMPARE_LIMIT) --graphs $(COMPARE_GRAPHS) \
		--write-doc docs/COMPARE.md --summary-only

# Harwell-Boeing run: every matrix/ instance at SCALE_LIMIT seconds, then the report.
# Re-running resumes: optimal rows and rows already timing out at this limit are skipped.
scale:
	$(PY) src/scale.py --limit $(SCALE_LIMIT) --write-doc docs/SCALE.md

scale-doc:
	$(PY) src/scale.py --summary-only --write-doc docs/SCALE.md

# Figures, LaTeX tables and docs/REPORT.md from the existing CSVs, then the number audit
# that every value in Results/Discussion has a CSV source. No solving.
report:
	$(PY) src/summarize.py --results results
	$(PY) src/report.py --check

# The typeset report (docs/report.tex, Elsevier preprint). Refreshes only results/tables/,
# results/report_claims.csv and docs/report_numbers.tex from the CSVs, then compiles twice for
# cross-references. It deliberately does not run `report`: that target rewrites docs/REPORT.md
# and results/figures/, which are often being edited by hand. Run `make report` when the
# figures or the markdown report need regenerating. Needs xelatex (texlive-xetex),
# elsarticle, and Liberation fonts with Vietnamese glyphs.
pdf:
	$(PY) src/report.py --tables-only
	cd docs && xelatex -interaction=nonstopmode -halt-on-error report.tex \
		&& xelatex -interaction=nonstopmode -halt-on-error report.tex

test:
	$(PY) -m pytest -q

# AMO/ALO alternatives requested in the course brief; results are isolated and resumable.
cardinality:
	$(PY) src/cardinality_experiments.py
