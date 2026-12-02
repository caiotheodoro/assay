# Four corrections to the natural-template pilot, and the probe against human overlap labels

**Post hoc.** Nothing under `src/` changes; `SHINGLE_SIZE`, `NUM_PERM`, `THRESHOLD`, severities and prices
are as they were; `results/full_run.json` is untouched and no headline number moves.

An independent verification of fragment 134 found one wrong sentence, one command that did not reproduce
and three omissions. The rules for the corrections were committed alone in
`docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md` before the script computed them. The verifier's
figures were known when the rules were written, and the file says so.

- **The price if a sibling is the defect was a miscount.** Prior value: "the 2 silent suites are 2 HIGH
  misses: 80.0, 480.0, 1200.0 and 2.0". restaurants has no near-duplicate verdict because all 38 of its
  eval questions are exact copies, and `CONTAMINATION_EXACT` fires. Now: 1 suite silent on both classes,
  40.0, 240.0, 600.0 and 1.0. `docs/RETRACTIONS.md` entry 27 keeps the wrong sentence.
- **"Siblings present" relabelled "siblings possible".** 1,328 of 1,602 text2sql eval items have a
  same-query item in the reference split; `docs/COVERAGE.md` gives the figure per dataset.
- **Estimator error reported.** 9 of the 23 near-duplicate flags have a true 5-shingle Jaccard below 0.8,
  and the geography verdict rests only on such flags. Reported as a limit. It is not a proposed change.
- **Split sensitivity reported.** Five held-out blocks of GSM-Symbolic give 17, 16, 19, 14 and 11 flags.
  The published 11 is the lowest. The verdict fires on all 5.
- **`scripts/corpus_splits.py` refuses to write on a partial registry.** With one extra missing it used
  to exit 0 and overwrite `results/corpus_splits.json` with `n_external: 0`. It now exits 2 and writes
  nothing, and names the command that works. The artifact is byte-identical.
  Evidence: `uv run --extra adapters --extra sweep --extra openenv --extra tau2 python scripts/corpus_splits.py`.

One planned measurement was added, after its gate check.

- **Gate check (2026-12-02).** `docs/PREDECLARATION-QA-OVERLAP.md`, part 1: the QA-Overlap labels are
  human judgements, the matching training question is not published, the training splits can be fetched
  at pinned hashes, and the licence allows scoring but not redistributing question text. Go for Natural
  Questions; go for WebQuestions with a superset caveat; TriviaQA not scored.
- **The measurement.** `scripts/contamination_qa_overlap.py` writes `results/contamination_qa_overlap.json`.
  The shipped probe flags 2 of 324 Natural Questions test items that annotators labelled as overlapping
  the training split, and 0 of 274 on WebQuestions. `CONTAMINATION_NEARDUP` fires on both suites; on
  WebQuestions its only flag is on an item labelled as not overlapping. The three predictions in the
  predeclaration held. This is negative evidence about the probe on short questions, and it does not
  strengthen the external saving.
  Evidence: `uv run --extra adapters python scripts/contamination_qa_overlap.py`.
- **A condition of the plan was not met.** The plan asked for the owner to accept the figure in advance.
  No owner was reachable in the session. The predeclaration commits to publishing whatever was observed,
  and the artifact records `owner_acceptance_in_advance: false`.

Open decision, recorded here because this repository has no decision log.

- **2026-12-02: is a same-template sibling contamination?** Asked of the owner in fragment 134 and in
  `docs/COVERAGE.md`, with three options. Not answered. The repository's position stays "not settled",
  both prices stay published, and probe behaviour is unchanged. Measurement cannot answer it.

- **Not done.** No learned baseline; no exact-Jaccard verification step; no further natural suites, so
  the pilot is still two sources.
- **Tests.** Five added to `tests/test_post_hoc_analyses.py` and three extended; the suite is 849.
