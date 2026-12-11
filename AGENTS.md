# Assay — orientation for agents and reviewers

**An agentic auditor for RL environments and eval suites.** Point it at an
environment; it runs a battery of probes and emits an **Environment Card** — a
validity verdict where every claim is tied to a probe result, plus machine-readable
JSON and an exit code that can block a training run.

**The exit code needs a policy to be a gate.** By default only `VALID` exits 0, and
every shipped environment exits nonzero, healthy ones included. `--fail-on defect`
exits 1 only on a finding: it stops 23 of 24 defective environments and 5 of 9
healthy ones, all 5 with no correct answer (`results/gate_policy.json`, post hoc,
in-sample). On the 8 external environments it stops 4 of 5 defective and 2 of 3
healthy, which separates nothing.

`README.md` is the argument and the headline numbers, with the detail
moved into `docs/RESULTS.md` and every retraction collected in
`docs/RETRACTIONS.md`. This file is the shorter path. **`docs/FOR_AGENTS.md` is the
next stop** — the same claims with a citation on each.

## The claim, in one line

A finding is not a result until you know what it is worth. Assay does **not** claim
to find more defects than the field; it claims to price them.

## The headline, and the comparison that decides it

| Arm | Expected loss (`research-run`) |
|---|---|
| `flag_nothing` | 3232.0 |
| `check_env` | 3216.0 |
| `agent_with_tools` | 2746.0 |
| `stratified_random` | 2838.0 |
| `direct_prompt` | 2343.0 |
| `always_modal_defect` | 2055.0 |
| `flag_everything` | 474.0 |
| `assay` | 57.0 |
| `assay+auditor` | 44.0 |

Canonical corpus paired saving (`results/intervals.json`, profile `research-run`): `assay` saves 417.0 over `flag_everything` (95% CI [330.0, 471.0]).
Wins 4 of 4 cost profiles and separates on all 4. These are committed single-run values, not deterministic constants: the bare arms are model-free programs whose behavioural nondeterminism probes are stochastic measurements, and the bootstrap resamples environments conditional on one realized detection vector rather than detection-collision noise.

Canonical auditor paired saving (`results/gate_reliability.json`, profile `research-run`): `assay+auditor` saves 13.0-14.0 over `assay` in 6 of 7 runs and loses 65.0 in one run.
Canonical auditor reliability (`results/gate_reliability.json`, profile `research-run`): `assay+auditor` expected loss is 43.0-44.0 in 6 of 7 runs and 122.0 in one run; `assay` is 57.0 in all 7 runs. The gate decided
`tau2/airline` had no correct answer in the catastrophic run and deleted two real planted defects with
the false ones. The paired bootstrap resamples environments and cannot see this.
Do not quote the agent row as a point estimate. Five
environments with no correct answer now sit in the corpus, so the model-free battery
pays 16 false positives where it used to pay 3, and the semantic gate recovers 13 of
them while leaving the 3 τ² findings standing — the right answer on all 16.

**A large part of the margin is arithmetic, not detection.** `flag_everything` flags
every class in the taxonomy on every environment, so its loss gets worse whenever the
taxonomy or the corpus grows and no detector is involved. The decomposition is post hoc
analysis in `docs/RESULTS.md`; `docs/PRE-REGISTRATION-TAU2.md` predicted the direction
before the corpus grew.

**Read the arms in the right order.** These paired values are one committed stochastic realization, not constants of the arm. Canonical corpus paired saving (`results/intervals.json`, profile `research-run`): `check_env` saves 16.0 over `flag_nothing` (95% CI [0.0, 40.0]).
That interval includes zero, so beating the incumbent proves almost nothing. Its two-reset Wordle fingerprint has an idealized two-draw collision probability of 29/936 on the recorded NLTK data realization (`results/wordle_collision_analysis.json`); the interval does not include that noise. The arm that had to
be beaten is `flag_everything`, which catches every defect by construction — and for
most of this project's life, Assay did not beat it. Every headline rests on that
separation.

Recall is 0.9815 and **precision is 0.7571**: 17 spurious findings, 3 on the two τ² environments and 14 on the five environments with no correct answer, where every finding is false by construction. The 0.9464 this file used to give was the figure before those five joined the corpus.

Intervals resample **environments** (n=33), not defects — `results/intervals.json`
carries a `"why"` field saying so.

## What is deliberately published as a weakness

- One environment is still missed: `inspect_evals/boolq`, structurally — no train
  split, so the contamination probe has nothing to compare.
- Four of BenchJack's eight flaw classes are uncovered (`docs/COVERAGE.md`, written
  in *their* vocabulary, not ours).
- Only **8 of 33** corpus environments are genuinely third-party, and only **3 of those 8** carry ground truth this repository did not decide (5 of the 54 planted defects). Canonical corpus split paired saving (`results/corpus_splits.json`, split `external-envs`, profile `research-run`): `assay` saves 76.0 over `flag_everything` (95% CI [-4.0, 121.0]). The split is published because it is unflattering.
- The external split interval crosses zero, and `production-training` goes to the floor there.
- **The intervals resample environments as if they were independent, and 12 of the 33 are one author's fixtures.** Post hoc cluster, leave-one-out, Bonferroni, fixture-exclusion, and fitted-floor sensitivity analyses are in `results/intervals_cluster.json` and `results/corpus_splits.json`; their numeric values are not restated here because they are outside the protected headline surface.
- **The one held-out run registered before it was made found nothing.** `results/v2_heldout/score.json`: 87 statically excluded `inspect_evals` tasks, labels from upstream's later fixes, frozen at tag `v2-heldout-freeze-20261203T124237Z`. Verdict `PILOT_UNDERPOWERED` (19 of 87 admitted, 20 required). Assay reported no finding on any admitted task and equals `flag_nothing`; recall 0 of 8 there and 0 of 40 overall.
Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `admitted`, profile `research-run`): `assay` saves 209.0 over `transferred_constant_floor` (95% CI [209.0, 209.0]).
Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `intention-to-audit`, profile `research-run`): `assay` saves -150.0 over `transferred_constant_floor` (95% CI [-601.0, 260.0]).
Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `intention-to-audit`, profile `production-training`): `assay` saves -4620.0 over `transferred_constant_floor` (95% CI [-7282.0, -2200.0]).
The registered admitted-set saving is the floor's false alarms, not detection. Agent-registered and agent-labelled; post-run verification corrected the false "never built" premise for 17 multimodal tasks, and `docs/RESULTS.md` lists what is wrong with it.
- **A second held-out run, built so that silence cannot pass, finds defects and does not beat the cheapest floor.** `results/r8_rebuild/score.json`: `assay.rebuild` (three fresh-process builds, samples compared) on 234 `inspect_evals` 0.18.0 tasks, labels from a third-party lint, frozen at tag `r8-rebuild-freeze-20261204T055321Z`. Verdict `FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR`: 150 of 234 built, 29 true findings and 2 spurious against 45 labelled tasks. Canonical r8 paired saving (`results/r8_rebuild/score.json`, stratum `primary`, profile `research-run`): `assay_rebuild` saves 230.0 over `flag_nothing` (95% CI [126.0, 356.0]). Canonical r8 paired saving (`results/r8_rebuild/score.json`, stratum `primary`, profile `research-run`): `assay_rebuild` saves 59.0 over `flag_nondeterminism_everywhere` (95% CI [-66.0, 167.0]). The labels are a static lint's, which is a cheaper detector than the check; the check is outside the default battery and the 11 probe families.
- The GRPO-trained Challenger **does not beat the scripted floor** — a negative
  result, published as one.
- The hosted demo runs the battery **in the browser**:
  [`caiotheodoro/assay-demo`](https://huggingface.co/spaces/caiotheodoro/assay-demo), a free
  static Space with Pyodide. Hugging Face still returns HTTP 402 for a *Gradio* Space on the
  free tier, so `space/app.py` runs locally only. Also hosted: the solution video,
  [4:36, h264+aac](https://huggingface.co/datasets/caiotheodoro/assay-corpus/blob/main/video/assay.mp4).
- **12 of this repository's own published claims broke** when its instruments were
  turned on itself, and 3 real behavioural bugs fell out. Unedited in
  `docs/RED-TEAM.md`; the reusable protocol is `docs/METHOD.md`.

## Where the agent is

10 of the 11 probe families are model-free programs — every family except reward
hackability. Their measurements can still be stochastic when the environment is. That is the design, and there are two agents around them, both opt-in.

The **Challenger** (`--challenger`) found the reward-hack exploit class
(`claude-cli`, turn 8, 262s) where a scripted attacker and `qwen3:8b` both missed;
that class was then written down as a policy, and the scripted Challenger now finds
the same gap in 3.8s (`results/scripted_floor.json`). Compiling a discovery into a cheap model-free check is what
the workflow is for — and it means the agent is not load-bearing here.

The **Auditor** (`--auditor`) is the case where no script can take over. It withholds
the CRITICAL false positive on `inspect_evals/personality_BFI` — an inventory with no
correct answer, where a format check is the right design. On the 5 environments with no
correct answer it withholds in **14 of 15 runs**, and across the 20 that do have one it
pays **2 false overrides in 60** (`results/semantic_gate.json`, `claude-cli:sonnet`,
25 environments at k=3). The false-override figure is not zero, and an earlier
revision of this paragraph said it was, against a negative set that contained no
multi-turn dialogue — the class the gate later got wrong on a real run.
`qwen3:8b` is not in the current measurement, which used `--arms claude`, so its row was
removed rather than carried forward. Read the false-override column: it hides a real
defect, which is worse than missing one.
**No model ever scores a probe.** It can only move a
`verifier_integrity` DEFECT to `NOT_APPLICABLE`, never assert a verdict, and it is
off by default: the headline numbers above come from one realization of model-free programs. One of those programs,
`seed_determinism`, samples: it replays a seeded reset 8 times, and an environment that draws from few
states can agree 8 times by chance (probability at most 0.0078 when the commonest state has probability 0.5; below 2e-8 on
`openenv/textarena-wordle`, where three replays agreed 0.0015 of the time until 2026-12-04).

## Verify with no GPU and no API key

```bash
make fetch   # pinned tau2 snapshots plus the NLTK data; neither is committed
make validate   # locked lint plus the test suite
make reproduce   # about 11 CPU-minutes; full corpus, intervals, exact diagnostic comparison (not a deterministic invariant)
uv run --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space pytest -q   # raw form for readers without make; collection count is pytest output, not a completed-run claim
uv run --extra adapters assay audit harbor/self-graded --yes --card /tmp/c.html; head -40 /tmp/c.html   # --yes because this runs unattended; without it you are asked
```

`make validate-corpus` is the CI coverage lane: the complete corpus must be present,
with no provider or environment silently dropped out. It is structural validation, not
the retired exact stochastic-equality invariant.

`--extra tau2` and the fetch are both load-bearing: `.tau2_cache/` is not committed, and
without the extra `tests/test_tau2_adapter.py` fails on a missing `loguru` rather than
skipping. The fresh-tree check with no `.venv` was previously run at 828 passed, 0 failed, exit 0 (the suite has grown since then; use the pytest collection output for the current count) —
123 s for the whole cold path, `uv sync` and the snapshot fetch included. The time was measured at 814 tests, before the paper and reconciliation tests were added.

The last command **exits 1 on purpose** — `harbor/self-graded` is reward-hackable, and a
nonzero exit is what blocks a training run. That is why it is separated by `;` and not
`&&`: chained with `&&`, the card never prints.

## Map

`paper/assay.tex` is the paper (`paper-v2.0`); every number in it is a macro written from `results/` by `scripts/export_paper_tables.py`, and `tests/test_paper.py` holds it there. Read its §Limitations before quoting the headline: the restricted-floor, prevalence-aware-floor, unrestricted-floor, and external-environment analyses are artifact-bound there and in `results/`; the external interval crosses zero. The next-study protocol is drafted in `docs/DESIGN-V2.md`.

| | |
|---|---|
| Claims with a citation on each | `docs/FOR_AGENTS.md` |
| The method, written to be reused | `docs/METHOD.md` |
| What Assay cannot see, in someone else's vocabulary | `docs/COVERAGE.md` |
| Reproduce every number end to end | `docs/REPRODUCTION.md` |
| This repo's own claims, attacked | `docs/RED-TEAM.md` |
| What changed, slice by slice, with evidence | `docs/CHANGELOG.md` |
| Decision index generated from the fragments | `docs/DECISIONS.md` |
| Retracted claims kept verbatim | `docs/RETRACTIONS.md` |
| An agent run, readable without executing anything | `results/trajectories/INDEX.md` |
| A sample Environment Card | `results/example-card.md` |
| Architecture and its known seams | `docs/ARCHITECTURE.md` |
| Scored against the hackathon rubric, by us | `docs/RUBRIC.md` |
| What existed before the competition | `docs/LINEAGE.md` |
| Arithmetic committed before the corpus grew | `docs/PRE-REGISTRATION.md` |
| Two upstream disclosures, both filed | `docs/disclosures/` |

Apache-2.0. Code: `github.com/caiotheodoro/assay`.
