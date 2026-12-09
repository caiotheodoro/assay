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
	@if [ ! -f results/v2/score.json ]; then \
		echo "reproduce-v2 skipped: results/v2/score.json does not exist on this branch."; \
		echo "The future v2 study has no outcome artifact to rescore, so there is nothing to reproduce."; \
		exit 0; \
	elif [ ! -f scripts/v2_study.py ]; then \
		echo "reproduce-v2 fails closed: results/v2/score.json exists but scripts/v2_study.py is absent."; \
		echo "Not fabricating a substitute scorer or overwriting evidence."; \
		exit 1; \
	else \
		tmp="$$(mktemp -d)"; \
		uv run $(RUNX) python scripts/v2_study.py score --out "$$tmp/v2-score.json" && \
		uv run python -c 'import json,sys; sys.exit(0 if json.load(open(sys.argv[1])) == json.load(open(sys.argv[2])) else 1)' "$$tmp/v2-score.json" results/v2/score.json; \
	fi
