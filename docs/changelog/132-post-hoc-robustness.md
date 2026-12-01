# Post hoc robustness pass after an outside artifact evaluation

Everything here is **post hoc**: none of it was in a pre-registration, no pre-registration file was edited, and no
number the paper states changed. Each new artifact carries `"post_hoc": true`.

- **The no-circularity split.** `results/corpus_splits.json` said a test asserts `detected == planted` on all 15
  in-process environments. It asserts 12 (`assay.fixtures.CATALOG`). New splits `test-asserted-fixtures` (n=12,
  Assay 0.0 by construction) and `not-test-asserted` (n=21, Assay 57.0 against 301.0, saving 244.0 [158, 295]; against
  the constant floor fitted to those 21, 127.0 [36, 187]). Every split now also reports the fitted constant floor and
  its leave-one-environment-out twin. Evidence: `uv run --extra adapters --extra tau2 python scripts/corpus_splits.py`.
- **Cluster and multiplicity intervals.** `scripts/cluster_intervals.py` writes `results/intervals_cluster.json`:
  the saving over `flag_everything` is 417.0 with an environment interval of [330, 471], an ecosystem-cluster
  interval of [199, 721] (8 clusters), a leave-one-ecosystem-out range of 244.0 to 405.0, and a Bonferroni interval
  of [252, 483] for 32 comparisons. `results/intervals.json` is untouched.
- **A dead end, kept.** On the 8 external environments (3 ecosystems) the cluster bootstrap returned [60, 93] where
  the environment bootstrap gives [-4, 121]. That is an artefact of having three things to resample. The script
  withholds a cluster interval below 6 clusters and a test holds the `null`.
- **Near-duplicate sensitivity, and a changed default.** `scripts/contamination_sensitivity.py` writes
  `results/contamination_sensitivity.json`. Under a rule written before the first run, 3-word shingles at 0.8
  replaced 5-word shingles at 0.8 in `src/assay/probes/contamination.py`: flag rate on 75-word items with two edits
  0.235 to 0.955, with three 0.020 to 0.420, no corpus verdict changed, boilerplate control not worse. A
  length-aware threshold and a flat 0.6 were rejected for flagging different items that share 80% of their text
  (0.490 and 0.860). `scripts/contamination_real_text.py` checks the change on PAWS and BoolQ text.
  `scripts/full_run.py --out /tmp/check.json` reproduces the six deterministic arms and every per-environment record of `results/full_run.json` after the change (the three model arms were not rerun).
- **The fresh-tree path.** `.python-version` pins 3.12 and `requires-python` is `>=3.12,<3.15`; `uv` on a machine
  whose newest interpreter is 3.15 no longer picks it and fails building `cachebox`. The NLTK `words` fetch is a
  documented step and a CI step. `uv.lock` was re-resolved for the narrower range: the 3.11-only entries
  (`backports-tarfile`, `importlib-metadata`, `numpy` 2.4.6) are gone and no other package version changed.
- **Retractions.** `docs/RETRACTIONS.md` entries 23 to 25, under "After `paper-v2.0`": the deposited paper states
  22 and its count macro is left at 22.
- **`docs/CHANGELOG.md` is not re-merged.** It has been left as committed since fragment 99 because a gate holds
  figures that later fragments quote; this fragment is read from `docs/changelog/`.
- **Reversal.** If 3-word shingles produce false near-duplicate findings on a real suite, set `SHINGLE_SIZE` back
  to 5; `tests/test_post_hoc_analyses.py` will then fail until the sensitivity artifact is regenerated with a rule
  that says so, which is the intended friction.

**Superseded in part by `133-shingle-size-set-back.md`.** The "changed default" and "Reversal" items above describe a
`SHINGLE_SIZE` of 3 that was withdrawn before this branch merged; the probe ships 5. The text above is left as written.
