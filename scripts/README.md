# scripts/

The authoritative inventory is the tree itself: `git ls-files scripts`. This page is
not a numbered inventory — the directory changes as measurements are added — and any
count copied here would go stale. It orients a reader to the main entry points and the
kind of script that writes each published artifact.

Measurement scripts generally write into `results/`; exceptions such as snapshot caches,
publication staging and logs are named by the script itself. Nothing here is imported by
`src/assay/` — the package does not depend on this directory.

## Core headline reproduction

Run these to rebuild the central README measurement (`tau2_fetch.py` first, for the two pinned snapshots). They are not the whole operational
surface: the held-out verification scripts are documented with their protocols in
`docs/REPRODUCTION.md`.

| | Script | Writes | What it is |
|---|---|---|---|
| 1 | `full_run.py` | `results/full_run.json` | Every arm over the audited corpus. Minutes, not seconds; no GPU and no API key. Missing runtimes are recorded explicitly rather than silently shrinking the corpus. |
| 2 | `intervals.py` | `results/intervals*.json` | Bootstrap CIs and paired differences — the "what holds, and what does not" table. |
| 3 | `baselines.py` | `results/baselines.json` | The trivial-policy comparison. The committed artifact carries its own corpus counts and provenance; read those rather than inferring currency from this map. |
| 4 | `real_check_env.py` | `results/real_check_env.json` | Runs the *actual* gymnasium and stable-baselines3 checkers. The incumbent number rests on this, not on a reimplementation of them. |
| 5 | `export_trajectories.py` | `results/trajectories/` | One readable run per agent, misses included. |

```bash
ASSAY_APPROVE_ALL="reproduction run" uv run --extra adapters --extra openenv --extra tau2 --extra sweep python scripts/full_run.py
uv run --extra adapters python scripts/intervals.py --resamples 10000 --seed 11
uv run --extra adapters python scripts/baselines.py
uv run --extra gym python scripts/real_check_env.py
uv run --extra adapters python scripts/export_trajectories.py
```

## Selected supporting scripts

Grouped by the question they answer. This is deliberately a map, not a frozen list;
use the script docstring and the artifact's `harness` field for the producing command.

**Does an agent beat the script?**

- `challenger_ablation.py` — scripted vs prompted vs `claude-cli` on `harbor/self-graded`.
- `challenger_reliability.py` — the same arm repeated, because one run is not a capability.
- `challenger_calibration.py` — whether the Challenger's own `solves_the_task` self-report can be trusted.
- `policy_synthesis.py` — whether a Challenger that proposes answer strings finds the
  `inspect_evals/paws` constant-string exploit the scripted repertoire cannot name.
- `auditor_arm.py` — the battery with the Auditor reading results before verdict recording.
- `escalation_policy.py` — where a second, expensive attacker is worth paying for.
- `na_resolution.py` — whether the Auditor can rescue a probe that declined for want of a train split.
- `semantic_gate.py`, `gate_reliability.py`, `false_override_rate.py` — semantic-gate measurements and their failure modes.
- `replay_model_arms.py` — replays stored model-arm logs without calling a model.

**Against defects this repo did not plant**

- `tau2_fetch.py` — downloads the two pinned τ²-bench snapshots. Run before `tau2_recall.py`.
- `tau2_recall.py` — recall against the 62 defects an independent team confirmed.
- `sab_benchguard_recall.py` — scores Assay through BenchGuard's own matcher and metrics.
- `sab_metadata_probe.py` — a rejected experiment, kept because the rejection is the finding.
- `wild_sweep.py` — sweeps the published `inspect_evals` registry; where `paws` was found.

**Held-out and rebuild measurements**

- `v2_heldout.py` and `v2_heldout_sensitivity.py` — the first registered held-out run and its post hoc sensitivity.
- `r8_rebuild_heldout.py` — the rebuild held-out run.
- `r9_rebuild_register.py` — the rebuild positive-control register.

**Analysis, figures and label quality**

- `corpus_splits.py`, `cluster_intervals.py`, `cost_sensitivity.py`, `prevalence_floor.py` — robustness and floor analyses.
- `second_labelling.py` and `label_agreement.py` — blinded re-labelling and agreement.
- `make_readme_figure.py`, `export_paper_tables.py`, `export_trajectories.py` — generated reader-facing surfaces.
- `contamination_natural.py`, `contamination_qa_overlap.py`, `contamination_real_text.py`, `contamination_sensitivity.py` — post hoc contamination measurements.
- `train_holdout_dedup.py` — near-duplicate audit of the GRPO holdout against its training set.

**Repo plumbing and publication**

- `decision_custody.py` — strictly validates the decision byte/date consistency cache and appends one entry for a previously uncached new fragment; it never parses Markdown or updates an existing entry.
- `repro_exec.py` — execution-evidence harness: raw stdout/stderr, exit codes, artifact hashes, host-wide network-counter provenance, controlled-cache summaries, a content-addressed scratch bundle and platform facts; it makes no pass claim itself.
- `repeat_check.py` — a two-pass divergence check; agreement is one stochastic realization, not proof of byte-exact reproduction.
- `publish_hf.py` — stages and gates the Hugging Face artifacts. Uploads nothing without an explicit flag.
- `publish_collection.py` — groups the published artifacts into one Hugging Face collection. Dry run by default.
