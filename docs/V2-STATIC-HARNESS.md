# v2 static prefreeze harness

Status: **prefreeze machinery only**. This document describes validation and
synthetic-fixture interfaces added before the registered v2 study exists. It is
not a registration, not a run record, not human-label evidence, not comparator
output, and not a score. Open issues #16, #17, #18, and #19 remain open; nothing
here closes or satisfies their owner, human, signed-tag, deposit, execution, or
paid-budget requirements.

## What exists

- `scripts/v2_score.py` is a strict scratch-output recomputation interface. It
  validates a draft evidence layout, binds run records to input hashes, treats
  absent or unfinished admitted records as `INCOMPLETE`, refuses duplicate
  logical records, and computes floor arithmetic only when explicitly invoked
  with `--allow-synthetic`. It never writes inside `results/v2`.
- `scripts/v2_study.py` exposes static registration-input surfaces: synthetic
  frame dry-runs, exclusion/pool hashing, openedness and owner-decision blank
  validation, admission dry-run validation, manifest verification, and comparator
  mapping/output schema validation. Commands named `frame`, `admit`, `run`,
  `comparator-pilot`, and `auditor` still refuse before registration artifacts.
- `scripts/v2_labels.py` contains human-label machinery tested with synthetic
  raters only: Krippendorff alpha and Cohen kappa arithmetic, deterministic
  packet archives, leakage-token negative controls, and a seeded packet-selection
  driver. `docs/v2/codebook-draft.md` remains a draft: unsigned, unfrozen, and
  unregistered.
- `results/v2_preparation/auditor_mapping_draft.json` remains an incomplete draft
  mapping with license cautions. It does not enumerate pinned external comparator
  taxonomies, does not license or vendor comparator material, and does not imply
  any comparator was executed.
- `scripts/v2_power.py` recomputes draft power inputs from committed artifacts.
  Its output remains `results/v2_preparation/power_inputs_draft.json`, not
  `results/v2/frozen/power.json`.

## Hard boundaries

No command in this harness fabricates owner decisions, human labels, annotator
agreement, admissions, frames, comparator executions, model calls, costs, or
study outcomes. Synthetic output must stay outside the canonical evidence roots
`results/v2/` and `results/v2_labels/`. Real-mode scoring currently refuses even
real-looking input because this branch contains no owner-approved, signed, and
externally deposited registration proof model.

## Still blocked

The residual blockers are owner decisions and predictions in the owner's words,
a signed detector freeze, a signed/deposited v2 registration, recruitment of two
independent non-author annotators and any adjudicator, execution of the frame,
funding/approval for comparator or frontier-model use, and publication of the
result as the headline if the registered run is ever performed.
