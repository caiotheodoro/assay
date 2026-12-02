# Same-template items on natural suites, and the external saving taken apart

**Post hoc**, and a pilot. Nothing under `src/` changes; `SHINGLE_SIZE`, `NUM_PERM`, `THRESHOLD`, severities
and prices are as they were; `results/full_run.json` is untouched and no headline number moves.

- **Counts fixed first, then the script.** `docs/PREDECLARATION-NATURAL-TEMPLATES.md` was committed alone,
  with the sources, pins, split rules and expected counts. `scripts/contamination_natural.py` came after it,
  written from the two pilots' predeclared rules without reading their scripts, and met every count on its
  first run. Both sources had been opened by the pilots, so this is a regeneration and not a confirmation.
  Evidence: `uv run python scripts/contamination_natural.py` writes `results/contamination_natural.json`
  and exits 0 only if `check.reproduced` is true.
- **What it shows.** With same-template siblings on both sides the shipped probe flags 11 of 1,000
  GSM-Symbolic eval items and 9 of 1,602 text2sql questions, and `CONTAMINATION_NEARDUP` fires on 7 of 9
  suites. With templates held out it fires on 1 of 13 splits. The probe flags 11 of 1,000 items that each
  have 40 same-template items in the reference split, so the target its docstring names is mostly out of
  reach. 3 of the 7 verdicts rest only on a question from a different query.
- **What it cannot show.** Whether a sibling is contamination. The artifact prices the 7 verdicts both ways
  (7.0 as false alarms under `research-run`; 80.0 for the 2 silent suites if a sibling is the defect; that count was wrong, see
  `docs/RETRACTIONS.md` entry 27 and fragment 135) and
  `docs/COVERAGE.md` lists three options for the owner without choosing one. Behaviour is unchanged.
- **The external saving, taken apart.** `results/corpus_splits.json` gains `external_decomposition`; every
  existing key is byte-equal. Seven environments save 12.0 to 16.0 and `inspect_evals/boolq` loses 25.0; an
  exact sign-flip test gives p = 0.0781; class-level recall on externally derived labels is 5 of 5 while
  task-level τ² recall is 21 of 62, not above random. No environment or label is added, and the external
  evidence is not stronger than it was.
  Evidence: `uv run --extra adapters --extra sweep --extra openenv --extra tau2 python scripts/corpus_splits.py`,
  after the τ² fetch. (This line gave `uv run --extra adapters python scripts/corpus_splits.py` until
  fragment 135. In a fresh tree that command exited 0 and overwrote the artifact with `n_external: 0`.)
- **Not done.** No learned baseline was trained: two pilots found one deterministic feature beat it. No
  public overlap-annotated set was scored. The full run was not repeated on a quiet machine.
- **Tests.** Five added to `tests/test_post_hoc_analyses.py`; the suite is 844.
