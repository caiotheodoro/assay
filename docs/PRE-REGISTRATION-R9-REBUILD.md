# Pre-registration: can the unchanged rebuild check reproduce externally evidenced unseeded construction shuffles in repositories it has never executed?

Frozen by the annotated tag named in `results/r9_rebuild_register/score.json` (`freeze.tag`), when
that file exists. Written 2026-12-08, before any frame repository was cloned for execution by this
study. After the freeze commit this file is not edited; a change is a dated entry in
`results/r9_rebuild_register/deviations.json`.

This protocol is the narrowing of the round-21 design (`R9-REBUILD-REGISTER`) required by its
adversarial critique. The critique's verdict was that the comparative endpoint as designed could
pass with no control evidence, that its fixed-frame significance calculation was invalid under
outcome-dependent build failure, and that static absence of a shuffle cannot establish negative
truth. Those flaws are structural, not parametric, so the comparative machinery is deleted, not
repaired:

1. the 39-control frame and the hash-selection ceremony — **deleted**;
2. both constant floors and the inherited cost model — **deleted**;
3. the hypergeometric test — **deleted**;
4. the power table — **deleted** (there is no statistical endpoint to power);
5. Cohen's kappa between the lint and the local audit — **deleted** as validity evidence;
6. the verdict name `SUPPORTED` — **deleted**; no verdict here is support for the Assay battery;
7. any claim about specificity, precision, false-fire rate, or battery validation — **deleted**;
8. the word "unopened" — replaced everywhere by the exact statement of what was verified.

**This is a positive-control demonstration of one mechanism, `assay.rebuild`, unchanged. It is not
a held-out validation of Assay, not a validation of the 11-probe battery, and not evidence that the
behavioural check competes with the static lint that supplied the labels.** `assay.rebuild` is not
part of the default battery or of any Environment Card.

## What was seen before the freeze (disclosed, not blind)

- The two positive repositories were selected *because* a public static lint reports an unseeded
  shuffle in them and because reading their source confirmed it. The selection is therefore not
  independent of the outcome the mechanism is expected to produce. That is exactly what a positive
  control is; it is stated here so no reader mistakes it for a sample.
- The source of both positive repositories was read before the freeze (the excerpts in
  `frozen/labels.json` name the exact lines). The harness below was written after that reading.
  The freeze is therefore blind to **execution outcomes only**, never to source structure.
- `assay.rebuild` was previously executed on `inspect_evals` 0.18.0 tasks (`results/r8_rebuild/`),
  including the `lab_bench` development tasks used in the validation gate below. None of those is
  a frame repository.
- No frame repository has been cloned, installed, or executed by this study before the freeze.
  Whether anyone ever executed one outside version control cannot be proven; see
  `frozen/openedness.json` for what was mechanically verified and exactly what it does not show.

## Exact observable

For each frame repository, the observable is: *three fresh default constructions of the registered
task, each in its own interpreter process against the same warm dependency environment, produced
identical or different hashes of the first N `(input, choices, target)` tuples in dataset order,
under this machine, this dependency resolution, and this time window.* `IDENTICAL` is three draws
agreeing; it is not evidence of determinism. `DIFFERS` is a single hash difference anywhere in the
prefix; there is no materiality threshold. The detector is `src/assay/rebuild.py`, unchanged, whose
own docstring records what it cannot see.

## Frame

Two register entries, one task each, one per upstream repository:

| id | task | upstream repository | upstream commit |
|---|---|---|---|
| `openbookqa` | `openbookqa` | `github.com/Sammy-Dabbas/openbookqa-eval` | `52222db933d8ec8a3bbfbcd06cd065899c829680` |
| `hangman-bench` | `hangman` | `github.com/MattFisher/hangman-bench` | `9f1f396e68191eb5ec99dbffbc6fea63609bd0b6` |

Provenance inputs, frozen byte-for-byte in `results/r9_rebuild_register/frozen/`:

1. The upstream register tree of `UKGovernmentBEIS/inspect_evals` at commit
   `b4353165b10f40f71aa9b1dbb029cecb0e01389f` (the register commit the lint runner itself records
   in `summary.json`): the complete `eval.yaml` of every linted register id, not only the two
   positives, so the exclusion of every other candidate is auditable.
2. The public register-lint results of `ArcadiaImpact/inspect-evals-actions`, branch
   `register-lint`, commit `2e3ef6bdf1b73a60c867b4f16581274c83127a7e` (2026-12-07T05:22:34Z).
   The round-21 design named commit `218fbcf1...`, which does not exist on that branch: the branch
   is rewritten by automation, and the design's pin is unrecoverable. The freeze uses the
   recovered commit and records the substitution in `frozen/labels.json`. The deviation is in the
   design, not in evidence: the rule-level findings the design cited are verified against the
   recovered artifact before the freeze.
3. Full source archives (`.tar.gz`, sha256 recorded) of both positive repositories at the exact
   commits above, so execution does not depend on upstream availability after the freeze.
   Reproduction of the *installation* is still contingent on public package indexes; this is
   stated, not hidden.

## Labels

Primary truth is exactly what the evidence supports: `STATICALLY_EVIDENCED_UNSEEDED_SHUFFLE`.

- **Positive evidence A:** the public register-lint artifact reports IEBP010 or IEBP011 as fail or
  warn at the pinned upstream commit.
- **Positive evidence B:** a frozen source excerpt, with file hash, showing that default task
  construction reaches an unseeded sample-order or choice-order shuffle.
- An entry is a positive only when A and B agree. On the recovered artifact exactly four of 72
  linted entries carry IEBP010/IEBP011 hits: `openbookqa` (IEBP011 warn), `hangman-bench`
  (IEBP011 warn), `manta` (IEBP010 fail, IEBP011 fail), `narcbench` (IEBP011 warn). The design's
  source reading found the manta records are parse failures caused by a byte-order mark in
  `manta_scorer.py`, and the narcbench hit is `StratifiedKFold(..., random_state=seed)` in an
  evaluation helper, not task construction. Both are indeterminate — A and B disagree — and are
  excluded before the freeze, never replaced after it.
- There are **no negative labels and no negative frame entries.** Static absence of a finding is
  not evidence of absence, and this study prices nothing against a negative. The only deterministic
  references are the already-opened development tasks of the validation gate, which are smoke
  tests and carry no inferential weight.

## Validation gate (regression evidence, before the freeze)

Before the tag is created, `scripts/r9_rebuild_register.py validate` must pass, and its output is
frozen as `frozen/validation.json`:

1. Synthetic fixtures (`tests/test_rebuild.py` semantics, re-run by the harness): a seeded task is
   `IDENTICAL`; unseeded sample-order and choice-order fixtures are `DIFFERS`; empty and raising
   fixtures are `NOT_BUILT`.
2. All eight `lab_bench` tasks at `inspect_evals` 0.18.0 — the failure this mechanism was written
   against (`results/v2_heldout/score.json`) — are `DIFFERS` under default construction.
3. `gsm8k`, `arc_easy`, and `piqa` are `IDENTICAL` under the same procedure.

These tasks were opened during r8 development and are not frame entries; the gate is a regression
gate, not validation of external installation. If any item fails, the study stops before the
freeze and is reported as `VALIDATION_BLOCKED`. The replay-level `seed_determinism` probe remains
a separate measurement with its own stated `REPEATS = 8` bound; nothing here re-represents it as
a construction check.

## Execution rules

For each frame entry, exactly one run record:

1. Unpack the frozen source archive into a temporary directory outside this repository. No clone
   is needed after the freeze; if the archive is absent, clone at the exact frozen commit — and if
   upstream is unavailable, the record is `NOT_BUILT` with that reason. No substitution.
2. Install the repository into a task-specific virtual environment outside this repository, using
   only public package indexes and the repository's own dependency declaration.
   `pyproject.toml` and `uv.lock` of this repository are never edited; the freeze manifest carries
   their hashes as evidence.
3. Convert the registered `task_path` (`src/openbookqa_eval/openbookqa.py` → module
   `openbookqa_eval.openbookqa`, factory named by the register YAML task name) mechanically. No
   special-casing per repository.
4. Call the factory with default arguments only, three times, each in a fresh process
   (`assay.rebuild.rebuild_check` with the task venv's interpreter), 600-second per-build timeout,
   a 6 GB cache cap, a 2 GB minimum-free-disk stop rule. No solver, scorer, sandbox, container,
   model, or network service other than the public package/dataset downloads construction itself
   performs. No retries, patches, dependency edits, or reruns for a better outcome — a failed
   record stands.
5. Scrub `*_API_KEY`, `*_API_TOKEN`, `HF_TOKEN`, `GITHUB_TOKEN`, model variables in every child
   process; point `DOCKER_HOST` at a nonexistent socket. The factories are third-party code run
   uncontained except for this scrubbing; that exposure is stated, not mitigated away.
6. `IDENTICAL` and `DIFFERS` are admitted outcomes. `NOT_BUILT` is neither a pass nor a finding.

## Endpoint

One conjunctive endpoint over the two frame entries:

- `REBUILD_POSITIVE_CONTROL_PASS` iff both frame entries are admitted **and** both are `DIFFERS`.
- `REACH_FAILURE` iff any frame entry is `NOT_BUILT` (regardless of the other outcome).
- `MECHANISM_FAILURE` iff both are admitted and at least one is `IDENTICAL`.
- `INCOMPLETE` iff any frame entry lacks a run record.
- `VALIDATION_BLOCKED` iff the validation gate fails before the freeze.

Requiring both positives is deliberate. A positive control that fires on one of two defects it was
pointed at is not a control that passed; partial outcomes are published exactly as observed, and no
verdict rescues them. There is one endpoint, so no multiplicity correction applies. The two
repositories are independent upstream projects; shared environmental dependence (this machine,
package-index state) is reported in the effort record, not modelled. There is no power calculation
because there is no statistical estimator: the endpoint is a binary mechanistic demonstration, and
the per-build residual chance of a reordering task reading `IDENTICAL` is the detector's own
`1/n!` bound, reported with `n` beside every result.

## Stopping rules

1. Stop before tagging if the validation gate fails (`VALIDATION_BLOCKED`).
2. Stop before tagging if positive concordance leaves fewer than two positives.
3. Never retry a timed-out or failed build in the scored run.
4. Never inspect a held-out outcome and then change the detector, harness, admission rule, label,
   frame, or endpoint. Any forced change is a dated entry in `deviations.json` and every affected
   output is marked post hoc.
5. The study is exactly one run per frame entry. If a record is missing the verdict is
   `INCOMPLETE`; missing records are never backfilled after first scoring.

## Meaning of outcomes — read this before quoting any verdict

- `REBUILD_POSITIVE_CONTROL_PASS` means only: the unchanged rebuild mechanism reproduced two
  externally visible unseeded construction shuffles in repositories it had never executed. It does
  not validate the full battery, any other defect class, deployment prevalence, or superiority to
  the static lint that identified the candidates — the lint found these defects statically, faster
  and cheaper than building them.
- `MECHANISM_FAILURE` is direct evidence against the rebuild mechanism for exactly this defect
  class on these two repositories.
- `REACH_FAILURE` is a reach/resolution failure of the harness or the ecosystem — the same
  admission failure mode that dominated v2 (19 of 87 admitted) and r8 (150 of 234) — and is the
  main result if it occurs, not a footnote.

## Artifact binding

`frozen/manifest.json` hashes: this protocol; `frozen/frame.json`, `frozen/labels.json`,
`frozen/openedness.json`, `frozen/validation.json`; the copied register YAML and lint JSON for all
72 candidates; the positive source archives; the harness `scripts/r9_rebuild_register.py`;
`src/assay/rebuild.py`; and `pyproject.toml`/`uv.lock` as evidence they did not change. Each run
record carries the freeze tag commit, HEAD commit, UTC start time, upstream commit, install
environment digest (`pip freeze`), child CPU/wall seconds, cache bytes, and final status. Only
hashes and counts of samples are retained, never benchmark text. `score.json` is a pure function
of the frozen inputs plus the run records, and `tests/test_r9_rebuild_register.py` recomputes it.

## Effort accounting

Reported per stage (validation, installation, builds, scoring): wall seconds, child CPU seconds,
cache bytes, install attempts, build processes, model calls, GPU seconds, USD, human labels. The
expected value of the last four is zero. Network bytes are not measured — they are omitted, not
estimated. Effort is never reported as elapsed researcher time.

## Forbidden here

Paid APIs, GPU, secrets, human-label solicitation, edits to `pyproject.toml`/`uv.lock`, the
Markdown-gate branch, post-outcome relabelling, task substitution, reruns for a preferred result,
and any use of this result as evidence about the 11-probe battery.
