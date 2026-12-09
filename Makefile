SHELL := bash
EXTRAS := --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space
RUNX   := --extra adapters --extra openenv --extra tau2 --extra sweep
TMP    := $(shell mktemp -d)
LINT   := uv run --project tools/lint --group dev --locked

.PHONY: fetch test lint validate reproduce reproduce-v2
fetch:
	uv run --extra tau2 python scripts/tau2_fetch.py --fallback-mirror
	uv run --extra openenv python -c "import nltk, sys; sys.exit(0 if nltk.download('words', quiet=True) else 1)"

test:
	uv run $(EXTRAS) pytest -q

lint:
	$(LINT) ruff check .
	$(LINT) ruff format --check .
	$(LINT) mypy

validate: lint test

reproduce: fetch
	ASSAY_APPROVE_ALL="make reproduce" uv run $(RUNX) python scripts/full_run.py --out $(TMP)/full_run.json
	uv run $(RUNX) python scripts/intervals.py --results $(TMP)/full_run.json --resamples 10000 --seed 11 --out $(TMP)/intervals.json
	uv run python scripts/repro_diff.py --fresh-run $(TMP)/full_run.json --fresh-intervals $(TMP)/intervals.json

reproduce-v2:
	@echo "reproduce-v2 fails closed: this branch has no standalone safe v2 scoring entry point."
	@echo "scripts/v2_heldout.py is frozen evidence harness code and its score command writes the canonical artifact in place."
	@echo "Not running it here; no reduced or substitute v2 result is fabricated."
	@exit 1
