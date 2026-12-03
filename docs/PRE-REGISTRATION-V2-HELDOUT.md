# Pre-registration: DESIGN-V2 held-out measurement (agent-registered)

**Status: frozen by the annotated tag named in `results/v2_heldout/score.json`
(`freeze.tag`). Written and committed before any frame task was built, scored or
probed. Not edited after the tag; a change is a dated entry under
"Amendments" at the bottom, and every table it touches becomes post hoc.**

This is **not** `docs/PRE-REGISTRATION-V2.md`. `docs/DESIGN-V2.md` reserves that
name for a registration carrying the owner's numerical predictions, a deposit,
and independent human labels (its part B). None of those exist here. This file
registers the part of DESIGN-V2 that one agent on one CPU machine with no API
key can execute, says which parts it does not execute, and fixes the analysis
before the data exists. It was written by the round-5 implementation agent of
the research-unit campaign, not by the repository owner.

## What is held fixed

- **Detector.** Every file under `src/assay/` as of the freeze tag. No probe,
  threshold, adapter or scripted policy is changed for this measurement.
  `frozen/manifest.json` carries one sha256 over that tree, and
  `scripts/v2_heldout.py run` refuses to start if the tree, the script, this
  file, `uv.lock` or any frozen input differs from the tag.
- **Source.** `inspect_evals` 0.18.0 (released 2026-08-20), the release already
  pinned by `uv.lock`. Third-party: none of it was written here.
- **Per-task procedure.** `assay.sweep.sweep_task_isolated(ref, n_samples=25,
  seed=0, timeout=600)` — the existing wild-sweep path: materialise, dynamic
  filter, 25-sample subsample, gold anchor, full probe battery on the anchored
  items. One child process per task, model credentials removed from its
  environment, a throwaway dataset cache deleted afterwards.

## A. The frame: 87 tasks nobody here has opened

`results/v2_heldout/frozen/frame.json`. Of the 246 tasks registered at 0.18.0,
the wild sweep's static gate kept 58 (all of which the sweep then materialised;
they are listed under `already_opened` and are excluded) and excluded 188 from
reading file names and source tokens only. The frame is every task excluded by
a `risk_token:*` rule: **87 tasks in 48 packages**. They were never built,
scored or probed by this repository at any revision; the only thing known
about them when this was written is the token that excluded their package.
The 101 `denied_package` and `container_artifact` exclusions stay out: those
are agentic or container-bound suites the adapter cannot drive.

The static gate is package-granular, so it removed lexical tasks whose sibling
file mentions a model. For this measurement the static gate is not applied to
the frame; the dynamic filter and the gold anchor, unchanged, decide per task.
An environment is **admitted** iff its run record has status `SWEPT`. Every
other status (`EXCLUDED`, `INCONCLUSIVE`, `ERROR`, timeout) is not admitted and
is published with its reason. Nothing is retried, and a task with a run record
is never run again.

How many will be admitted is not known and was not estimated by running
anything. If fewer than 20 are, this is a pilot (see C).

## B. Labels: upstream's own later fixes

`results/v2_heldout/frozen/labels.json`, built from `frozen/codes.json` and the
upstream `CHANGELOG.md` at tag `v0.30.0` (commit `cb6b934`, sha256 in
`codes.json`). The label source is every bullet under `### Existing Evals` in
releases 0.19.0 to 0.30.0 — the twelve releases after the audited one — whose
leading eval name is a frame package: **68 entries**. Each was coded against the
codebook in `codes.json` (rules R0 to R8) into zero or more Assay defect
classes: **21 entries carry a label, and 34 of the 87 frame tasks are labelled
defective**. A coded entry applies to the tasks it names, or to every frame
task of its package when it names none.

What decides that a defect exists is upstream's maintainers shipping a fix for
it after 0.18.0. What decides its **class** is this file's author reading the
changelog sentence. That second step is one coder, an agent, with no second
rater and no agreement statistic; it is weaker than DESIGN-V2 part B and is not
a substitute for it. Three more limits, fixed now so they cannot be discovered
later as excuses:

1. **A task with no entry is labelled clean.** That is absence of a recorded
   fix in three months, not evidence of health.
2. **A fix after 0.18.0 does not prove the defect existed at 0.18.0.** A bug
   introduced in 0.20 and fixed in 0.25 would be a false label. Not checked.
3. **Most labelled defects sit where Assay cannot look**: LLM-judge parsing,
   sandboxed code execution, and `GOLD_FAILS`-type false rejections, which the
   gold anchor makes unreportable in the wild by design. These are counted as
   misses at full price, in both analysis sets below.

Labels were written for all 87 tasks before any was run, so they do not depend
on which tasks are admitted.

## C. One primary endpoint

**Expected-loss saving of `assay` over `transferred_constant_floor`, cost
profile `research-run`, on the admitted environments, with a paired
environment-level bootstrap (10,000 resamples, seed 11).**

- `transferred_constant_floor` (`frozen/floor.json`) flags, on every held-out
  environment, the eleven classes that the prevalence rule selects on the
  existing 33-environment corpus under `research-run`
  (`results/prevalence_floor.json`, split `all`). It is fitted on that corpus
  only and never refitted.
- **SUPPORTED** iff every frame task has a run record, at least 20 are
  admitted, and the 95% lower bound of the saving is above zero.
- **NOT_SUPPORTED** iff the first two hold and the bound is at or below zero.
- **PILOT_UNDERPOWERED** iff fewer than 20 are admitted. The numbers are then
  published as a pilot and no confirmatory claim is made in either direction.
- **INCOMPLETE** iff any frame task has no run record.

Always published beside it, none of them able to rescue or replace it:

- the same saving on the **intention-to-audit** set (all 87; a non-admitted
  environment has no Assay finding and every label on it is priced as a miss);
- all four cost profiles; savings against `flag_everything` and `flag_nothing`;
- the saving with whole eval packages resampled instead of tasks;
- an environment-level 2x2 (labelled defective or not, any finding or not)
  with a one-sided hypergeometric p against random flagging and a two-sided
  Fisher exact p; and the same hypergeometric test over (environment, class)
  cells.

No prediction interval is registered: the author has no basis for one. The
expectation, stated so it is on record, is that Assay does **not** separate
from the floor, because of limit 3 above and because a floor that flags eleven
classes costs only 11 per clean environment under `research-run`.

## D. One published auditor arm, and what it is not

`benchguard_deterministic`: BenchGuard (arXiv:2604.24955, Apache-2.0,
`github.com/XinmingTu/BenchGuard` at commit `ffcbcc5`) run through its
deterministic check registry — the code path behind its
`--deterministic-only` flag — over all `.py` files of each frame task's
package, with BenchGuard's default 0.3 confidence floor. The mapping from its
checks to Assay classes is `frozen/benchguard_mapping.json`, fixed here.

BenchGuard's contribution is its LLM verification protocols. **Those are not
run**: they need a model API this machine does not have. This arm is therefore
BenchGuard's cheapest released mode and is expected to find close to nothing;
it must not be read as "Assay versus BenchGuard". It is reported on both
analysis sets as one more row.

## Not executed, and what each needs

| DESIGN-V2 item | Status | Needs |
|---|---|---|
| A: 30+ third-party environments across suites | one suite, 87-task frame, admission unknown | adapters for a second suite with dated upstream fixes |
| B: independent human labels | not done | two human raters blind to Assay output, ~15 environments |
| C: owner's numerical predictions, deposit | not done | the owner |
| D: published auditor with its LLM protocols | deterministic mode only | a model API key and budget |
| D: frontier LLM reader, k >= 20 gate stability | not done | a model API key and budget |
| signed tag | annotated, unsigned tag | a signing key |

## Order

1. Commit this file, the harness and `frozen/`. Tag. Push the tag.
2. `scripts/v2_heldout.py run --tag <tag>`: once per frame task.
3. `scripts/v2_heldout.py benchguard --tag <tag> --benchguard <checkout>`.
4. `scripts/v2_heldout.py score --tag <tag>`: once.
5. Commit `results/v2_heldout/` as produced. Whatever the verdict, it is
   reported in `README.md` and `docs/RESULTS.md` in the same commit series.

## Amendments

None.
