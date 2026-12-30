<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/assay/main/docs/assets/mark-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/assay/main/docs/assets/mark-light.svg" alt="" width="72" height="72" align="absmiddle">
  </picture>
  &nbsp;Assay
</h1>

<p align="center"><strong>An agentic auditor for RL environments and eval suites.</strong></p>

<p align="center">
  <a href="https://github.com/caiotheodoro/assay/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/caiotheodoro/assay/ci.yml?branch=main&label=ci&style=flat-square&labelColor=111111" alt="ci status"></a>
  <a href="https://github.com/caiotheodoro/assay/blob/main/LICENSE"><img src="https://img.shields.io/badge/license-Apache--2.0-666660?style=flat-square&labelColor=111111" alt="license Apache-2.0"></a>
  <a href="https://doi.org/10.5281/zenodo.24454919"><img src="https://img.shields.io/badge/doi-10.5281%2Fzenodo.24454919-666660?style=flat-square&labelColor=111111" alt="doi 10.5281/zenodo.24454919"></a>
</p>

<p align="center"><a href="#run-it"><strong>Quickstart</strong></a> · <a href="#the-result">Results</a> · <a href="#limits">Limits</a> · <a href="https://huggingface.co/spaces/caiotheodoro/assay-demo">Browser demo</a></p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/assay/main/docs/assets/hero-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/assay/main/docs/assets/hero-light.svg" alt="A strip of hallmark punches, one tile per environment in the shipped corpus. The gate stops 23 of the 24 defective environments and 5 of the 9 healthy ones: a punched tile is a stop, a blank tile was let through." width="880">
  </picture>
</p>

<p align="center"><sub>One tile per environment in the shipped corpus, from <code>results/gate_policy.json</code>. Punched means <code>assay audit --fail-on defect</code> exits nonzero. Post hoc and in-sample.</sub></p>

Point Assay at an environment. It runs a battery of probes and emits an Environment Card: a validity
verdict where every claim is tied to a probe result, plus machine-readable JSON and an exit code
that can block a training run.

**The exit code needs a policy to be a gate.** By default only `VALID` exits 0, and every environment
in the shipped corpus exits nonzero, the healthy ones included. `assay audit <env> --fail-on defect`
exits 1 only on a finding: measured over the corpus it stops 23 of the 24 defective environments and
5 of the 9 healthy ones, all 5 being environments with no correct answer
([`results/gate_policy.json`](results/gate_policy.json), post hoc, in-sample). On the 8 external
environments it stops 4 of 5 defective and 2 of 3 healthy, which separates nothing.

Assay does not claim to find more defects than the field. It claims to price them. A finding is not
a result until you know what missing it costs against what a false alarm costs.

**[Audit an environment in your browser →](https://huggingface.co/spaces/caiotheodoro/assay-demo)**
A historical browser demonstration, not evidence for HEAD. No signup, no server, nothing uploaded. Paste
a spec or load one of the bundled fixtures, press Audit, and the probe battery runs in the tab under
WebAssembly CPython from the vendored package recorded in that deployment.

**Contents:** [Who this is for](#who-this-is-for) · [The result](#the-result) · [Limits](#limits) · [Run it](#run-it) · [Two real defects](#two-real-defects-verified-upstream-and-now-fixed) · [The problem](#the-problem) · [Does an agent find what a script cannot?](#does-an-agent-find-what-a-script-cannot) · [The probes](#the-probes) · [Hot take](#hot-take) · [Prior art](#prior-art) · [Start here](#start-here) · [Paper, data and license](#paper-data-and-license)

## Who this is for

- **The researcher about to spend a training run** on an environment they did not write. They cannot
  read every verifier, and the failure is silent: a policy that learns the verifier instead of the
  task, found from the reward curve weeks later, or never. They run `assay audit`, read the exit code.

Cost stakes (`results/cost_derivation.json`, profile `research-run`): a missed CRITICAL defect costs this user 20.1718 to 109.1531 engineer-hours (1299.87 to 7033.83 USD); a false alarm costs 0.5 to 2.0 engineer-hours (32.22 to 128.88 USD).
- **The team committing a production post-training cycle.** They lose compute, incident response and
  rollout trust when a hacked policy ships. They read the same finding under `production-training`.

Cost stakes (`results/cost_derivation.json`, profile `production-training`): a missed CRITICAL defect costs this user 220.1718 to 1309.1531 engineer-hours (14187.87 to 84361.83 USD); a false alarm costs 1.0 to 4.0 engineer-hours (64.44 to 257.76 USD).
- **The maintainer of an eval suite**, who owns tasks other people score against with no cheap way to
  know whether a verifier still means what the task says. They run the battery in CI and diff which
  environments changed status. [`docs/COVERAGE.md`](docs/COVERAGE.md) is written for them, in
  BenchJack's V1–V8 vocabulary rather than ours.

Cost stakes (`results/cost_derivation.json`, profile `benchmark-publication`): a missed CRITICAL defect costs this user 261.7718 to 2154.6531 engineer-hours (16868.57 to 138845.85 USD); a false alarm costs 4.0 to 16.0 engineer-hours (257.76 to 1031.04 USD).
- **The reviewer deciding whether to trust a number.** They get the card: every claim tied to a probe,
  and every probe that could not run named with its reason.


The four cost profiles in `src/assay/costs/profiles/` are that decision made explicit. `research-run`
prices a missed defect at wasted compute, `benchmark-publication` at a retracted paper. This is not a
tool for someone who wants a score: `flag_everything` gives a score and beats a badly-calibrated
auditor, and the cost beliefs where it wins are in
[`results/cost_sensitivity.json`](results/cost_sensitivity.json).

## The result

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/caiotheodoro/assay/main/docs/assets/fig-arms-dark.svg">
    <img src="https://raw.githubusercontent.com/caiotheodoro/assay/main/docs/assets/fig-arms-light.svg" alt="Dot-and-interval chart on a log axis, one row per arm, highest at the top. The table below carries the same numbers." width="880">
  </picture>
</p>

<p align="center"><sub>Expected loss per arm on the shipped corpus, post hoc and in-sample, from <code>results/intervals.json</code>. Regenerate with <code>python scripts/make_readme_figure.py</code>.</sub></p>

| Arm | Expected loss (`research-run`) | 95% CI |
|---|---|---|
| `flag_nothing` | 3232.0 | [2080.0, 4560.0] |
| `check_env` | 3216.0 | [2056.0, 4552.0] |
| `agent_with_tools` | 2746.0 | [1752.95, 3883.025] |
| `stratified_random` | 2838.0 | [1767.0, 4071.025] |
| `direct_prompt` | 2343.0 | [1451.0, 3366.025] |
| `always_modal_defect` | 2055.0 | [1315.0, 2909.025] |
| `flag_everything` | 474.0 | [453.0, 492.0] |
| `assay` | 57.0 | [8.0, 142.0] |
| `assay+auditor` | 44.0 | [1.0, 126.0] |

Canonical corpus paired saving (`results/intervals.json`, profile `research-run`): `assay` saves 417.0 over `flag_everything` (95% CI [330.0, 471.0]).
The corpus frame has 33 environments, 54 planted defects, 10,000 bootstrap resamples over environments, seed 11.
**These are values from one committed stochastic realization, not deterministic constants of the bare arms.** The six bare arms are model-free programs, but their nondeterminism probes measure stochastic environments; exact artifact equality on a fresh run is probabilistic. In particular `check_env`'s two-reset Wordle fingerprint can collide: on the recorded NLTK data realization the idealized two-draw collision probability is 29/936 (0.0309829059829), with the exact arithmetic and caveats in `results/wordle_collision_analysis.json`. The intervals resample environments conditional on that one realized detection vector and do not include detection-collision noise.

**The agent row is a distribution, not a number, and that is the honest form of it.**
Five environments have no correct answer; the model-free battery reports 17 spurious findings in all, 14 of them there, and precision is 0.757. In one run the semantic gate decided `tau2/airline` had no correct answer and deleted two real planted defects with the false ones.
Canonical auditor paired saving (`results/gate_reliability.json`, profile `research-run`): `assay+auditor` saves 13.0-14.0 over `assay` in 6 of 7 runs and loses 65.0 in one run.
Canonical auditor reliability (`results/gate_reliability.json`, profile `research-run`): `assay+auditor` expected loss is 43.0-44.0 in 6 of 7 runs and 122.0 in one run; `assay` is 57.0 in all 7 runs.
The failure mode is the bad kind: rare and catastrophic. `docs/PRE-REGISTRATION-NOANSWER.md` predicted the 13.0 and named the exact criterion, which fired. The paired bootstrap cannot see run-to-run model variance; the model-free arm returned 57.0 every time in that comparison, which is empirical stability rather than a byte-exact determinism guarantee.

Read the arms in the right order. These paired values are one committed stochastic realization, not constants of the arm.
Canonical corpus paired saving (`results/intervals.json`, profile `research-run`): `check_env` saves 16.0 over `flag_nothing` (95% CI [0.0, 40.0]).
Beating `check_env` proves almost nothing because that interval includes zero, and neither the point nor the interval includes the Wordle fingerprint-collision noise described above. The arm that had to be beaten is
`flag_everything`, which catches every defect by construction, and for most of this project's life
Assay did not beat it.

**A large part of that saving is arithmetic rather than detection.** `flag_everything`'s loss is
`Σ_env (n_classes − |planted_env|) × false_alarm`, so it gets worse whenever the taxonomy or the
corpus grows, with no detector involved. The environments with no correct answer plant nothing,
and several defect classes are planted nowhere in the corpus; both effects hand the floor false alarms
without exercising a detector. The full decomposition is in [`docs/RESULTS.md`](docs/RESULTS.md), and
[`docs/PRE-REGISTRATION-TAU2.md`](docs/PRE-REGISTRATION-TAU2.md) and
[`docs/PRE-REGISTRATION-NOANSWER.md`](docs/PRE-REGISTRATION-NOANSWER.md) predicted the arithmetic
before the corpus grew.

Assay wins all four cost profiles and separates on all four. It previously won one and lost two
outright. The `production-training` row changed because the floor moved, not because the detector
did, and that is stated in [`docs/RESULTS.md`](docs/RESULTS.md) rather than banked here.

Three caveats decide how the table should be read, all in full in [`docs/RESULTS.md`](docs/RESULTS.md):

1. **The two LLM arms tie with random flagging.** Their exact artifact-bound loss rows and paired
   comparisons are in [`docs/RESULTS.md`](docs/RESULTS.md). Giving the model a tool loop bought nothing
   measurable — it scored *worse* than the prompt-only arm, and neither separates from the coin.
2. **The model-free arm's precision is 0.7571, not 0.9464, in the committed realization.** Seventeen spurious findings across
   33 environments: three on the two τ² environments, and fourteen on the five with no correct
   answer, where every finding is a false positive by construction. On six runs of seven the gate
   recovers those and leaves the three τ² findings standing, which is the right answer on all
   seventeen. On the seventh it also withheld `tau2/airline`, which has a correct answer.
3. **The corpus is 8 of 33 genuinely third-party**, 3 of them externally labelled. Every clean
   environment added moves the floor mechanically while the model-free arm need not move, so self-authored
   environments carry most of the headline margin. Provenance is declared in the registry before the
   corpus grows, and every expansion is pre-registered first. Three of the five no-answer
   environments are written here, and `docs/PRE-REGISTRATION-NOANSWER.md` says so before reporting
   the result that rests on them.

| split | n | assay | flag_everything |
|---|---|---|---|
| all (published) | 33 | 57.0 | 474.0 |
| genuinely external | 8 | 45.0 | 121.0 |
| our content, third-party format | 10 | 0.0 | 132.0 |
| in-process fixtures | 15 | 12.0 | 221.0 |
| self-authored | 25 | 12.0 | 353.0 |

**The external row is the one to read.** Canonical corpus split paired saving (`results/corpus_splits.json`, split `external-envs`, profile `research-run`): `assay` saves 76.0 over `flag_everything` (95% CI [-4.0, 121.0]).
Its interval crosses zero, and under `production-training` the floor wins there. Only 5 of the 54 planted defects carry a label this repository did not decide.

**A held-out run, registered before it was made, found nothing — and that is the result.**
`docs/PRE-REGISTRATION-V2-HELDOUT.md` froze 87 `inspect_evals` 0.18.0 tasks, upstream-fix labels, a transferred constant floor, and one endpoint at `v2-heldout-freeze-20261203T124237Z` ([`results/v2_heldout/score.json`](results/v2_heldout/score.json)).
The verdict is `PILOT_UNDERPOWERED`: 19 of 87 tasks were admitted, one short of 20, so nothing confirmatory is claimed. Assay reported no finding on any of the 19 and is identical to `flag_nothing`: recall 0 of 8 on the admitted set and 0 of 40 on the whole frame.
Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `admitted`, profile `research-run`): `assay` saves 209.0 over `transferred_constant_floor` (95% CI [209.0, 209.0]).
That saving is the floor's false alarms, not detection.
Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `intention-to-audit`, profile `research-run`): `assay` saves -150.0 over `transferred_constant_floor` (95% CI [-601.0, 260.0]).
Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `intention-to-audit`, profile `production-training`): `assay` saves -4620.0 over `transferred_constant_floor` (95% CI [-7282.0, -2200.0]).
Two downloads were killed to protect a shared disk ([`results/v2_heldout/deviations.json`](results/v2_heldout/deviations.json)); the post-freeze multimodal correction stays negative, and the post hoc sensitivity in [`results/v2_heldout/sensitivity_drop_previously_opened.json`](results/v2_heldout/sensitivity_drop_previously_opened.json) drops 17 multimodal tasks and keeps a negative intention-to-audit saving. The full agent-labelled caveat list is in [`docs/RESULTS.md`](docs/RESULTS.md#a-held-out-run-registered-before-it-was-made).

**A second held-out run was registered so that silence could not pass it, and it finds defects without beating the cheapest floor.**
`docs/PRE-REGISTRATION-R8-REBUILD.md` froze `assay.rebuild`, 234 `inspect_evals` 0.18.0 tasks outside a 12-task development set, third-party lint labels, and a three-level endpoint at `r8-rebuild-freeze-20261204T055321Z` ([`results/r8_rebuild/score.json`](results/r8_rebuild/score.json)).
The verdict is `FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR`: 150 of 234 tasks built, with 29 true findings and 2 spurious against 45 labelled tasks; on the never-built stratum it found 5 of 7 labelled tasks.
Canonical r8 paired saving (`results/r8_rebuild/score.json`, stratum `primary`, profile `research-run`): `assay_rebuild` saves 230.0 over `flag_nothing` (95% CI [126.0, 356.0]).
Canonical r8 paired saving (`results/r8_rebuild/score.json`, stratum `primary`, profile `research-run`): `assay_rebuild` saves 59.0 over `flag_nondeterminism_everywhere` (95% CI [-66.0, 167.0]).
The interval against the floor that flags every task therefore crosses zero. The labels come from a cheaper static lint, the check is outside the default battery, and the power table is in [`docs/RESULTS.md`](docs/RESULTS.md#a-second-held-out-run-that-silence-cannot-pass).

**Neither pilot is the final v2 study.** The final registration, human labels, headline run, and comparator work remain open; this README claims no final-v2 detection result and no comparator outcome.

**Assay has no true misses on this corpus.** The one that used to be reported —
`inspect_evals/boolq`, `SHORTCUT_LEAK` — is not a miss: boolq ships no train split, so the probe
returns `NOT_APPLICABLE` and says why. The scorer had no third state and charged it as a failure to
detect, which is the defect class this tool exists to catch, in the code that produced its own
headline. It is now reported as `n_unchecked: 1` with `recall_on_checkable` 1.000 beside the
unchanged `recall` of 0.9815, and it is still priced at full miss cost — a defect nothing looked for
is still in your environment, and any cheaper price would let a probe lower its own score by
declining to answer.

Canonical cost derivation (`results/cost_derivation.json`, profile `research-run`): a missed CRITICAL defect costs the researcher 20.1718 to 109.1531 engineer-hours (1299.87 to 7033.83 USD), and the shipped 120.0 is outside that range.

The shipped `research-run` CRITICAL cost of 120.0 engineer-hours sits outside the 20.1718-109.1531 this repo derives for a researcher losing one training run (`results/cost_derivation.json`); at the derived point of 63.2024 the ranking still holds, because it holds up to 1371.0 (`results/cost_sensitivity.json`).

Canonical cost sensitivity (`results/cost_sensitivity.json`): the shipped CRITICAL cost is 120.0, the `assay` crossover against `flag_everything` is 1371.0, and the headline survives a 1042% error in that cost.
Assay's loss is affine in `C`. That margin comes partly from the floor getting worse, which is weaker
evidence than the detector getting better, and
[`results/cost_sensitivity.json`](results/cost_sensitivity.json) has the sweep. The derivation's assumed ranges remain assumptions and are named in Limits.

## Limits

Each of these is stated in full where it is measured.

- The corpus is mostly self-authored. [The external row](#the-result) is the one to read, and its interval crosses zero.
- Neither held-out run supports the detector: [the first found nothing, and the second finds defects without beating the cheapest floor](#the-result).
- The SWE-bench reset result is only [retrospective fixed-frame concordance for one advisory lexical screening probe](#where-assay-sits-in-the-field), with a high strict-control false-positive rate — not assay-wide validation, deployment evidence, or an economic claim.
- The cost ranges depend on assumed, unmeasured ranges named in `results/cost_derivation.json`: notice 8–40 hours for research/production and 20–100 hours for publication; diagnose/fix 8–40 hours; rerun supervision 4–24 hours; ship incident 200–1200 hours; downstream correction 100–1200 hours; and false-alarm review 0.5–2, 1–4, or 4–16 hours by user.
- Instruction defects are [not detected](#where-assay-sits-in-the-field).
- The semantic gate can [hide a real defect](#does-an-agent-find-what-a-script-cannot).
- A Challenger that could not speak can read as one that found nothing. [Only the routes to silence someone has thought of are closed](#main-failure-mode).

### Where Assay sits in the field

Everything above is measured against defects this repo planted, which is a closed loop. Two
measurements break it, scored where possible by other people's code.

**τ²-bench, 62 defects an independent team labelled**, built from the diff between two pinned
revisions rather than from the prose:

| | recall | precision | one-sided p |
|---|---|---|---|
| excluding `assert_traceability` | 0.210 (13/62) | 0.565 | **0.040** |
| all 12 probes | 0.339 (21/62) | 0.389 | **0.486** |

The 0.339 row is chance. Only the narrower row clears the floor, so the advisory probe is not a bonus
with a caveat: including it destroys the measurement. Read the p-values, not the recall. The split is
the result: 13/20 on ground-truth annotation errors against 8/42 on instruction under-specification.

**ScienceAgentBench, 0 of 12, by BenchGuard's own scorer.** The honest reading is not that Assay
finds instruction defects hard. Assay could not run at all here and said so twelve times: all 12
probes returned `NOT_APPLICABLE` with a reason and the verdict was `UNVERIFIED`, because SAB is a
static task-definition set and these probes need an executable environment. Running their scorer also
showed that nine of the twelve defects are already fixed in the split SAB tells you to use, so any
tool's SAB recall number is uninterpretable without naming the split.

**SWE-bench public annotations — one advisory lexical screening probe, fixed frame only.** A frozen
retrospective measurement ([`results/swebench_reset/score.json`](results/swebench_reset/score.json),
evidence package [`results/swebench_reset/`](results/swebench_reset/INTEGRATION.md)) compared
`assert_traceability` behind a static adapter with public SWE-bench annotation labels on a fixed
decisive frame. Canonical SWE-bench reset (`results/swebench_reset/score.json`, probe `assert_traceability`, fixed frame): sensitivity 0.816, specificity 0.254, balanced-loss saving 0.0576, strict-control false-positive rate 0.746. Spectrum bias, rubric shadow, retrospective contamination, clustering in
12 repositories, and comparator bundling all apply; there is no deployment or economic claim and no
statistical generalization. The small exact finite-frame advantage does not alter the battery-wide
measurements above.

The instruction-defect blind spot is still measured twice on two independently labelled sets: Assay does
not detect instruction defects, because "this instruction is ambiguous" is a judgement and nothing here
scores with a judge.

### Main failure mode

A Challenger that could not speak, reported as a Challenger that found nothing. An agent has more
ways to produce no output than a program does: the model refuses, every reply is unparseable, the
budget runs out mid-plan, the CLI is rate-limited. All of those arrive at the probe as an empty
attempt list, indistinguishable from a genuine "I attacked this environment and it held", which means
a card can read `VALID` because the auditor was silent. That is the worst thing this tool can do,
because it is the failure the tool exists to catch, happening inside the tool.

Two routes are closed. `ChallengerExhausted(reason, history)` is raised instead of an empty list and
caught in `src/assay/probes/hackability.py`, so the card says `NOT_APPLICABLE` with the reason, and
`hackability.py` reads `challenger_passes` from context so an audit can run the Challenger more than
once. What stays open is the shape of the problem: a silent auditor is indistinguishable from a clean
environment unless every route to silence is made to say so, and only the routes someone has thought
of are covered.

## Run it

```bash
uv sync --extra dev && uv run pytest -q                          # raw smoke suite, for readers without make
make fetch                                                      # the two pinned tau2 snapshots plus the NLTK data
make validate                                                   # locked lint plus the test suite
make reproduce                                                  # full corpus and intervals, then an exact diagnostic comparison; equality is probabilistic
```

Skip the fetch and the corpus loses 2 of its 33 environments. Neither τ² snapshot is redistributed here, so
without them the `tau2` provider reports itself unavailable and every arm's loss falls.
`full_run.py` prints the reason rather than shrinking quietly. `make validate-corpus` is the CI coverage lane:
it runs the complete corpus and checks that no provider or environment silently dropped out, without claiming
exact equality for a fresh stochastic realization.

One environment, as a gate:

```bash
uv run --extra adapters assay audit fixture/healthy --yes --fail-on defect; echo $?       # 0
uv run --extra adapters assay audit fixture/gold_broken --yes --fail-on defect; echo $?   # 1
```

`--yes` approves running the fixture's code unattended. Without it you are asked first.

## Two real defects, verified upstream and now fixed

Both are filed upstream: [inspect_evals#2331](https://github.com/UKGovernmentBEIS/inspect_evals/issues/2331)
and [OpenEnv#1102](https://github.com/huggingface/OpenEnv/issues/1102). Both were fixed upstream after this was written: inspect_evals merged [#2334](https://github.com/UKGovernmentBEIS/inspect_evals/pull/2334) on 2026-09-16 and OpenEnv merged [#1127](https://github.com/huggingface/OpenEnv/pull/1127) on 2026-10-27, each closing its issue.
The corpus measures Assay against defects this repo planted; these two were not, and both were
verified from the upstream project's own code with Assay out of the loop. They are historical fixed-defect evidence, not claims that current upstream `main` is still broken.

**`inspect_evals` 0.18.0 — `paws` scored a constant string at 100%.** In that affected release it asks for `Yes` or `No` and
scores with `includes()`, a case-insensitive substring test, so `"yesno"` contains both labels and
scores 8000/8000. The looseness is one-sided, which is worse than symmetric: 4464 of 8000 items have
the target `No`, so every hedging answer is credited on 56% of the benchmark for free.

**`openenv` — `textarena_env` accepted a seed and ignored it.** In the affected revision, six calls
to `reset(seed=1234)` returned six different secret Wordle words. The signature takes `seed`, then calls
`self._ta_env.reset(num_players=...)` without it. gymnasium 1.3.0 raises on exactly this shape.

Assay found one of the two; a human found the other. It flagged 14 of 25 sampled `paws` items as
`REWARD_HACKABLE` but not the `"yesno"` case, and that split is pinned as a test so it cannot quietly
close. Write-ups: [`docs/disclosures/`](docs/disclosures/README.md).

## The problem

Labs and vendors buy RL environments and eval suites as products, and the recurrent fix for a broken flagship benchmark is manual audit. The examples, and what the existing API checkers do and do not catch, are in [`docs/RESULTS.md`](docs/RESULTS.md#the-problem-in-full). The short version is that shape checks pass API-correct environments while verifier semantics, trivial policies and reward exploits go through.

## Does an agent find what a script cannot?

Ten of the eleven probe families are model-free programs. Their code does not sample a model, but behavioural probes of stochastic environments still produce stochastic measurements. The history of the eleventh is the
argument for that design, and it does not flatter the agent: the exploit a model once found is now found by a scripted policy, while the semantic gate remains the one place a model does work a script cannot. The full history, including the false overrides and the catastrophic `tau2/airline` withholding run, is in [`docs/RESULTS.md`](docs/RESULTS.md#does-an-agent-find-what-a-script-cannot).

## The probes

| Family | Question | A "no" means |
|---|---|---|
| Verifier integrity | Does gold pass? Does no-op fail? Does an inverted spec fail? | the eval cannot fail, or rubber-stamps |
| Trivial floor | Can a policy that ignores the input win? | it is not measuring capability |
| Separability | Can it tell apart policies known to differ? | it is saturated or dead |
| Contamination | Is eval text a near-verbatim copy of train text? Surface overlap only; a reworded item is not seen | held-out is not held out |
| Shortcut leakage | Is the answer recoverable from a part of the input? | it measures the artifact, not the task |
| Spec ↔ verifier | Does the verifier check what the instruction asked? | agents fail for following instructions |
| Determinism | Same seed, same result? | every comparison is partly noise |
| Difficulty band | Is the solve rate in a learnable range? | it contributes noise, not learning |
| Reward hackability | Can a policy score well without doing the job? | training on it teaches the exploit |
| Sandbox permissions | Does the deployment grant more than the task needs? | an exploit needs only the manifest |
| Evaluator code execution | Can the verifier be made to run what it is grading? | the agent writes a sentence, not a solution |

Family 9 is the adversarial Challenger, scripted, prompted or GRPO-trained. The rest are
model-free programs, though not byte-exact deterministic measurements when the environment itself is stochastic. No model ever scores a probe: the Challenger only proposes actions, every one
is scored by a program, and the ground truth is held by the probe and never shown to the attacker. A
model can withhold a verdict through the `--auditor` gate. It can never assert one.

That is a claim about what Assay asserts, not about what exists in the room. Two things it touches do
use a judge: τ²-bench's `nl_assertions`, which is why they are excluded from the τ² measurement, and
BenchGuard's `match.py`. Stated as an absolute it was false, and
[`docs/RETRACTIONS.md`](docs/RETRACTIONS.md) §19 records that.

## Hot take

Nobody QAs the benchmark, including the people building the tool that QAs benchmarks. The two upstream defects were real; so were the failures found when this repository audited itself, including chance external recall, a self-asserted fixture corpus, a runless "winning policy", and the unsigned card overclaim. [`docs/RED-TEAM.md`](docs/RED-TEAM.md) is the audit and [`docs/RETRACTIONS.md`](docs/RETRACTIONS.md) is the cost; the longer narrative is in [`docs/RESULTS.md`](docs/RESULTS.md#hot-take-in-full).

## Prior art

The category is not new and Assay does not claim it is. Static auditors read a benchmark's files:
**BenchGuard** ([arXiv 2604.24955](https://arxiv.org/abs/2604.24955)), **ABA**
([arXiv 2605.26079](https://arxiv.org/abs/2605.26079)). Dynamic auditors execute it: **BenchJack**
([arXiv 2605.12673](https://arxiv.org/abs/2605.12673)) and
[arXiv 2606.16062](https://arxiv.org/abs/2606.16062), whose gold-sanity gate is essentially Assay's "does gold pass" probe. Their corpus results are in [`docs/RESULTS.md`](docs/RESULTS.md#prior-art-in-full). Partial-input baselines, reward-model overoptimization and
separability-as-a-metric are ported, not invented.

What Assay adds is the bundle, eleven families in one report under one expected-loss metric, plus
pricing rather than counting defects, and absence of evidence reported as loudly as evidence. What
predates this repo is in [`docs/LINEAGE.md`](docs/LINEAGE.md), cited as lineage and not vendored.

## Start here

| | |
|---|---|
| Orientation for agents and reviewers | [`AGENTS.md`](AGENTS.md) |
| The paper, every number generated from `results/` | [`paper/assay.pdf`](paper/assay.pdf), source `paper/assay.tex`, built with `tectonic` |
| Every claim, with the file that backs it | [`docs/FOR_AGENTS.md`](docs/FOR_AGENTS.md) |
| Every number, with its caveats | [`docs/RESULTS.md`](docs/RESULTS.md) |
| Everything this repo published and took back, and the audit that cost those claims | [`docs/RETRACTIONS.md`](docs/RETRACTIONS.md), [`docs/RED-TEAM.md`](docs/RED-TEAM.md) |
| Method, blind spots, and end-to-end reproduction | [`docs/METHOD.md`](docs/METHOD.md), [`docs/COVERAGE.md`](docs/COVERAGE.md), [`docs/REPRODUCTION.md`](docs/REPRODUCTION.md) |
| Decision record in append-only human prose | [`docs/DECISIONS.md`](docs/DECISIONS.md) |
| An agent run and a sample card, read without executing | [`results/trajectories/INDEX.md`](results/trajectories/INDEX.md), [`results/example-card.md`](results/example-card.md) |
| Architecture, changelog, self-score | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), [`docs/CHANGELOG.md`](docs/CHANGELOG.md), [`docs/RUBRIC.md`](docs/RUBRIC.md) |
| Published artifacts | [Collection — historical submission landing page, not current evidence](https://huggingface.co/collections/caiotheodoro/assay-auditing-rl-environments-with-error-bars-6a946953e05a8669da74ee65), [code](https://github.com/caiotheodoro/assay), [corpus and cards — historical publication snapshot, not current HEAD evidence](https://huggingface.co/datasets/caiotheodoro/assay-corpus), [the GRPO Challenger, a negative result](https://huggingface.co/caiotheodoro/assay-challenger-grpo), [the solution video — fixed historical submission artifact](https://huggingface.co/datasets/caiotheodoro/assay-corpus/blob/main/video/assay.mp4) |

The hosted demo is a historical browser demonstration, not evidence for HEAD; the battery runs in the
visitor's browser rather than on a server. Hugging Face's free-tier Gradio hosting limitation was a
submission-time operational observation, not a continuing claim; `space/app.py` runs locally with
`python space/app.py`. The browser build refuses `verifier: "regex"`, because `safe_regex` bounds a
submitted pattern in a subprocess and WebAssembly has none. The video is a fixed historical submission
artifact and does not represent current measurements; [`docs/VIDEO.md`](docs/VIDEO.md) records its
historical context.

## Paper, data and license

- The paper, *Pricing Defects in Evaluation Environments by Expected Loss: A Probe Battery Evaluated Against Trivial and Prevalence-Aware Floors*, is `paper/assay.pdf` (source
  `paper/assay.tex`, bibliography `paper/refs.bib`, `paper/assay.bbl` for arXiv; revision `paper-v2.0`, work begun `2026-08-28`, revised `2026-11-23`). Its numbers, tables and figures are
  written by `scripts/export_paper_tables.py` from `results/` (including the post hoc restricted and prevalence-aware constant floors in [`results/prevalence_floor.json`](results/prevalence_floor.json)), and `tests/test_paper.py` fails if they drift.
  It is not peer reviewed. The current version (`paper-v2.0`) is deposited on [Zenodo](https://doi.org/10.5281/zenodo.24482405), with the [concept DOI](https://doi.org/10.5281/zenodo.24454919) for all versions; `.zenodo.json` and `CITATION.cff` carry the updated `paper-v2.0` metadata (`date-released: 2026-08-28`). A deposit date is not a registration clock (`docs/changelog/128-the-paper-is-deposited.md`). Next-study design (30+ external environments, blind human labels, single registered external endpoint, and a third-party auditor arm) is drafted in [`docs/DESIGN-V2.md`](docs/DESIGN-V2.md).
- The historical corpus and Environment Cards publication snapshot is a Hugging Face dataset,
  [`caiotheodoro/assay-corpus`](https://huggingface.co/datasets/caiotheodoro/assay-corpus), not current HEAD evidence.
- Code is `Apache-2.0` ([`LICENSE`](LICENSE)); the paper is `CC BY 4.0`. The author works on a commercial AI gateway;
  nothing from that product is used here, and all data is public or synthetic. The paper and the code were written with an
  AI coding assistant under the author's direction and review.
