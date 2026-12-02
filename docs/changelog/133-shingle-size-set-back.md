# The shingle-size change is withdrawn before merging

Corrects fragment 132, which is left as written. **Post hoc**, like everything in 132.

- **`SHINGLE_SIZE` is 5 again.** Fragment 132 changed it to 3 under a three-part rule. An independent
  verification of the branch generated distinct items from templates with regenerated slot values and found
  3-word shingles flagging 0, 18 and 77 of 100 of them where 5-word shingles flagged 0, 0 and 7; a second
  reviewer's templates gave 0, 0 and 3 against 0, 0 and 0. The rule's boilerplate control shares a prefix only
  and could not see this, and its corpus condition was satisfied vacuously (2 distinct train sets, maximum
  Jaccard 0.0 on every unplanted environment at both settings). The default never reached `main`.
- **A template control, added after the fact.** `scripts/contamination_sensitivity.py` now generates 300 train
  and 100 eval distinct items from one frame with interleaved slots, over 4 lengths (30 to 200 words), 4 slot
  densities (5% to 20%), 2 slot-value pool sizes (30, 1000) and 5 seeds, and scores them as the probe does.
  3-word shingles exceed the shipped setting by more than 0.05 (mean over seeds) in 9 of 32 cells, by up to
  0.788; all nine are at 5% slot density or on 30-word items. The shipped setting is not clean: it reaches 0.768
  at 60 words, 3 slots, 30 values per slot. With the control as a fourth condition the rule adopts nothing.
  Evidence: `uv run --extra adapters --extra sweep --extra openenv --extra tau2 python scripts/contamination_sensitivity.py`
  writes `results/contamination_sensitivity.json`.
- **What the control is not.** Pseudo-word frames, uniformly random slot positions, one-word slot values. It is
  a grid over slot density with wide seed-to-seed spread, not a false-alarm rate for real suites. The fourth
  condition is fitted to a known failure and only acts toward keeping the shipped setting.
- **"Written before the first run" is withdrawn.** Script and artifact landed in one commit; the docstring now
  gives the rule's actual history.
- **Undecided, on purpose.** Whether a same-template sibling with regenerated values is contamination.
  `docs/LINEAGE.md` reads it as the probe's target; `docs/COVERAGE.md` had said the probe does not see it.
  Changing the shingle size moves that line, so it waits for the decision.
- **Also corrected.** `docs/RESULTS.md` said of the cluster table "every row still excludes zero"; true of the
  `research-run` rows shown and not of the other three profiles in `results/intervals_cluster.json`, which the
  paragraph now lists. `tests/test_post_hoc_analyses.py` fails on a missing artifact instead of skipping.
- **Retraction.** `docs/RETRACTIONS.md` entry 26.
- **Reversal.** To move the shingle size, first decide the scope question above, then replace the pseudo-word
  grid with templates drawn from real suites; `tests/test_post_hoc_analyses.py` holds the probe to the
  artifact's baseline until the artifact is regenerated under a rule that says otherwise.
