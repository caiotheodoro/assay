## Documentation evidence hygiene and the surviving card overclaim (2026-12-09)

| Stage | What was tried and why | Evidence | Decision / learning |
|---|---|---|---|
| c5/c8 documentation | Removed stale hard-coded line counts, rounded the SWE-bench public prose to three significant digits while keeping exact artifact arithmetic in tests, corrected the Environment Card overclaim in lineage, generated a decision index, and added live-document retraction gates | `tests/test_doc_facts.py`, `tests/test_decisions_index.py`, `tests/test_retractions.py`, `scripts/decisions_index.py`, `docs/DECISIONS.md`, `docs/retracted_phrases.json` | **Decision.** Retraction records stay verbatim; live documents may not reuse their retracted phrases outside explicit allowed contexts. V2-led README restructuring, v2 red-team outcomes, and comparator prior-art results remain blocked until `results/v2/score.json` and `results/v2/auditor_h2h.json` exist; no such outcomes are claimed here. |
