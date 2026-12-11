SHELL := bash
EXTRAS := --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space
RUNX   := --extra adapters --extra openenv --extra tau2 --extra sweep
TMP    := $(shell mktemp -d)
LINT   := uv run --project tools/lint --group dev --locked

.PHONY: fetch test lint validate validate-corpus reproduce reproduce-v2
fetch:
	uv run --extra tau2 python scripts/tau2_fetch.py --fallback-mirror
	uv run --extra openenv python -c "import nltk, sys; sys.exit(0 if nltk.download('words', quiet=True) and nltk.download('averaged_perceptron_tagger_eng', quiet=True) else 1)"

test:
	uv run $(EXTRAS) pytest -q

lint:
	$(LINT) ruff check .
	$(LINT) ruff format --check .
	$(LINT) mypy

validate: lint test

validate-corpus: fetch
	ASSAY_APPROVE_ALL="make validate-corpus" uv run $(RUNX) python scripts/full_run.py --out $(TMP)/full_run.json
	uv run python scripts/check_full_corpus.py --fresh-run $(TMP)/full_run.json --expected-run results/full_run.json

reproduce: fetch
	ASSAY_APPROVE_ALL="make reproduce" uv run $(RUNX) python scripts/full_run.py --out $(TMP)/full_run.json
	uv run $(RUNX) python scripts/intervals.py --results $(TMP)/full_run.json --resamples 10000 --seed 11 --out $(TMP)/intervals.json
	uv run python scripts/repro_diff.py --fresh-run $(TMP)/full_run.json --fresh-intervals $(TMP)/intervals.json

reproduce-v2:
	@if [ -L results/v2 ]; then \
		echo "reproduce-v2 refused: results/v2 is a symlink, which is anomalous partial evidence, not absence." >&2; \
		exit 1; \
	elif [ ! -e results/v2 ]; then \
		echo "reproduce-v2 skipped: results/v2 does not exist on this branch."; \
		echo "The future v2 study has no evidence or outcome artifact to rescore, so there is nothing to reproduce."; \
		exit 0; \
	elif [ ! -d results/v2 ]; then \
		echo "reproduce-v2 refused: results/v2 exists but is not an evidence directory." >&2; \
		exit 1; \
	elif [ -L results/v2/score.json ]; then \
		echo "reproduce-v2 refused: results/v2/score.json is a symlink, which is anomalous partial evidence, not absence." >&2; \
		exit 1; \
	elif [ ! -f results/v2/score.json ]; then \
		echo "reproduce-v2 refused: results/v2 exists without the score artifact it must reproduce." >&2; \
		exit 1; \
	else \
		tmp=$$(mktemp -d); \
		trap 'rm -rf "$$tmp"' EXIT; \
		uv run python scripts/v2_score.py check \
			--evidence-root results/v2 \
			--expected results/v2/score.json \
			--scratch-dir "$$tmp"; \
	fi
