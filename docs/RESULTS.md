# Results, in full

`README.md` carries the headline. This file carries the argument underneath it:
every arm, every cost profile, every caveat that makes a number smaller than it
first reads, and the two external measurements that break the closed loop.

Numbers here are read from `results/*.json`. `docs/REPRODUCTION.md` says how to
regenerate each one; `tests/test_published_claims.py` fails if the prose and the
artifacts disagree. Corrections this repository has had to publish are in
`docs/RETRACTIONS.md`.

---

## The run

33 environments, 54 planted defects. Needs Docker for the Harbor tasks. No GPU
and no API key.

```bash
uv run --extra tau2 python scripts/tau2_fetch.py                     # the two pinned snapshots, ~1 min
ASSAY_APPROVE_ALL="reproduction" uv run --extra adapters --extra sweep --extra openenv --extra tau2 \
  python scripts/full_run.py --out /tmp/check.json                   # about 11 CPU-minutes
```

**All four extras are load-bearing, and dropping one flatters the result.**
`--extra adapters` alone omits `openenv` and `inspect_evals`; without `--extra
sweep` the two `inspect_evals` environments go, including `boolq`, the single
documented miss; without `--extra tau2` the two τ² domains go, and with them all
three spurious findings. The environments a missing provider takes are the ones
Assay does worst on, so a reduced run produces a **better** number and exits 0 —
which is why `full_run.py` now refuses it outright. Without the Docker daemon the
run still completes, on the 23 environments
[`results/corpus_splits.json`](../results/corpus_splits.json) calls `no-harbor`,
and says which ecosystem it dropped and why.

---

## Every arm, on one corpus

Expected loss under the `research-run` cost profile, with 95% bootstrap intervals
(10,000 resamples, seed 11, resampling over environments):

| arm | expected loss | 95% CI | recall | precision |
|---|---|---|---|---|
| **assay+auditor**, one draw | **44.0** | [1, 126] | 0.982 | 0.930 |
| assay | **57.0** | [8, 142] | 0.982 | 0.757 |
| flag_everything | 474.0 | [453, 492] | 1.000 | 0.102 |
| always_modal_defect | 2055.0 | [1315, 2909] | 0.185 | 0.303 |
| direct_prompt (`qwen3:8b`) | 2343.0 | [1451, 3366] | 0.241 | 0.295 |
| stratified_random | 2838.0 | [1767, 4071] | 0.093 | 0.098 |
| agent_with_tools (`qwen3:8b`) | 2746.0 | [1753, 3883] | 0.241 | 0.277 |
| **check_env** (incumbent) | **3216.0** | [2056, 4552] | **0.037** | 1.000 |
| flag_nothing | 3232.0 | [2080, 4560] | 0.000 | 0.000 |

**Every arm is measured on the same 33 environments**, in the same
`results/full_run.json`, with intervals from the same bootstrap. That was not
always true — see `docs/RETRACTIONS.md` §3.

The deterministic arm is **worse than it used to be**, and that is the point of
the five environments added to the corpus. They have no correct answer, so every
finding the battery reports on them is a false positive: 17 spurious where there
were 3, precision 0.757 where it was 0.946.

`assay+auditor` is the same battery with the semantic gate reading it, and **it
is not a single number**. Seven identical runs on this corpus
(`results/gate_reliability.json`):

| | |
|---|---|
| `assay+auditor` | 43.0 x4, 44.0 x2, **122.0 x1** |
| agent saves | 13–14 in six runs, **−65 in the seventh** |
| `assay`, for contrast | **57.0 in all seven** |

The outlier is the run where the gate decided `tau2/airline` had no correct
answer and withheld 25 findings, two of them real planted defects. It has a
correct answer: τ² grades the end state of a database.
`docs/PRE-REGISTRATION-NOANSWER.md` predicted the 13.0 and registered the
criterion this fired — "the agent has traded a false positive for a hidden true
one, which is worse than the disease."

**The bootstrap in this document cannot see that.** It resamples environments,
and this varies between runs of the same environments. Every interval quoted for
an agentic arm is therefore narrower than the truth by an amount nothing here
measures, and the deterministic arm returning 57.0 seven times out of seven is
the contrast that makes the gap visible. The failure is not explained; it is
measured, and `docs/changelog/122-the-gate-asks-the-wrong-question.md` records
two diagnoses that were tried and did not hold.

### That precision of 1.000 is the modal run, not every run

Across six full-corpus runs, `harbor/broken-gold` reported a **spurious
`NONDETERMINISM` once** (one point of loss above the run's true figure);
harbor-only runs were clean 4 of 4, so the flake needs the load of a full run.
The determinism probe fingerprints `(ok, data, code)` and Harbor's step data is
`{stdout, exit_code}`, so a sandbox command that times out under load is
indistinguishable from an environment that is genuinely nondeterministic —
plausible, and **not isolated**, so it is reported as a rate rather than a
diagnosis.

### The two LLM arms are the brief's own simple baseline, and they are now indistinguishable from flagging at base rates

`direct_prompt` reads everything a careful human reviewer could read without
executing anything — the manifest, the instructions, the verifier source where it
can be obtained — and names the defect classes it thinks are present.
`agent_with_tools` gets the same plus a tool loop it can drive. They score
**2343.0 and 2746.0 against `stratified_random`'s 2838.0** — the plain prompt is
ahead of the random arm and the tool-using agent is behind it, and neither is
separated from it. The three paired differences, on the same shared resample as every
other comparison in this file:

| Comparison | Loss saved | 95% CI | |
|---|---|---|---|
| `direct_prompt` vs `stratified_random` | 495.0 | [−61, 1060] | **not separated** |
| `stratified_random` vs `agent_with_tools` | −92.0 | [−486, 343] | **not separated** |
| `direct_prompt` vs `agent_with_tools` | 403.0 | [88, 766] | separated *(see below)* |

**Do not read that last row as a finding.** These two arms ask a model what is wrong with
an environment, and a model asked twice does not answer twice the same. Across three runs
of an unchanged corpus the same comparison has been measured at **527.0 (separated), 246.0
(not separated), and 403.0 (separated)** — the verdict flips with the draw.

This document previously stated the first of those as a result: "the one comparison among
these that now separates says the tool loop hurt." That was one draw reported as a finding,
and it is the same mistake as the agent row in a different arm. The durable claim is the
weaker one every draw supports: **the two LLM baselines and the coin are in the same
region, and no ordering between them survives re-running.**

Both facts belong in a document that publishes bootstrap intervals: the interval is over
environments, and for any arm with a model in it there is a second source of variance the
interval does not contain. `results/gate_reliability.json` measures that second source for
the auditor arm; nothing here measures it for these two, which is why their ordering is
reported as unstable rather than as a number.

**That is a reversal from what this section used to report, and it is mostly not
the LLM arms.** They previously lost to `stratified_random` at 2658.0 / 2654.0
against 1789.0, separated. What moved is the baseline. `stratified_random` flags
each class independently at that class's corpus base rate, drawing one
`rng.random()` per class per environment in enum order, so adding two defect
classes to the taxonomy reshuffled its whole seeded sequence and cost it **+878
with no change to the corpus, the policy or the detector**. Against the policy's
closed-form expectation rather than one draw of it — **2575.8** — `direct_prompt`
at 2343.0 is inside the policy's own spread, which is the same answer the bootstrap
gives. The arithmetic
and the prediction that preceded it are in
[`docs/PRE-REGISTRATION-TAU2.md`](PRE-REGISTRATION-TAU2.md).

So the honest reading is narrower than either the old one or its mirror image:
**reading an environment is indistinguishable from guessing at the base rate**,
better than the incumbent linter, and an order of magnitude worse than running the
probes. Neither LLM arm has been shown to beat the random policy, and the random
policy has not been shown to beat them.

The third row of that table is the one worth reading twice. The two arms are 282.0
apart on a 32-environment corpus, on an interval that crosses zero: **giving the
model a tool loop bought nothing measurable**. Recorded that way rather than as a
ranking, because reporting `agent_with_tools` as "the better LLM arm" on a
difference that small would be exactly the unfalsifiable claim this project exists
to catch.

Reading an environment is not auditing it. That is the whole argument for executing
the thing, and the row that carries it is no longer the comparison against random.
It is the comparison against the probes, in §What holds, and what does not below:
two separated paired differences of 2286.0 and 2689.0.

### Read the incumbent's row as a property of a model, not of the tool

The incumbent detects **2 of 54 defects — 3.7% recall**, both determinism, at
perfect precision. It is silent on the other ten probe families: verifier
integrity, trivial floor, separability, contamination, shortcut leakage,
spec/verifier mismatch, difficulty band, reward hackability, sandbox permissions
and evaluator code execution.

`src/assay/baselines/structural.py` is Assay's *reimplementation* of what
`gymnasium.utils.env_checker` and `stable_baselines3.common.env_checker` assert,
because the real checkers cannot be pointed at a `ToyEnv`, an `inspect_ai` task or
a Harbor container at all. `NONDETERMINISM` is the only class it can ever return,
so "2 of 54" is bounded by construction rather than measured. The real checkers
*were* run, on five purpose-built `gymnasium.Env` shims — 1 of 4 detected,
`results/real_check_env.json` — and that is the honest incumbent number. One of the
model's two hits is `fixture/flaky`, planted here.

---

## The corpus is almost entirely our own work, and the split is unflattering

The 33 environments are 12 in-process `fixture/*`, 3 authored with no correct answer
(`toy-triage/preference`, `noanswer/ranking`, `noanswer/openended`), 5 `harbor/`, 5 `inspect/`, 4
`inspect_evals/`, 2 `openenv/`, 2 `tau2/`. Split on **who wrote the environment**, not on
the id prefix:

| provenance | n | what it is |
|---|---|---|
| authored here | 15 | our 12 fixtures, on which `tests/test_probes_fire.py` asserts `detected == planted`, and the 3 authored no-answer environments |
| our content, third-party format | 10 | our datasets and defective scorers on inspect_ai's runtime; our task dirs in Harbor's shape, `authors = ["assay fixtures"]` |
| **genuinely external** | **8** | `openenv/echo`, `openenv/textarena-wordle`, `inspect_evals/paws`, `inspect_evals/boolq`, `inspect_evals/personality_BFI`, `inspect_evals/stereoset`, `tau2/retail`, `tau2/airline` — audited as shipped |

By ground truth: **25 planted here, 5 hand-triaged, 3 derived from a diff between two pinned upstream revisions** (`openenv/textarena-wordle` and the two τ² domains). Those three environments, carrying 5 of the 54 planted defects, are the only labels in this corpus that someone other than us decided. (Until 2026-11-23 this paragraph and the table above it still read 6 external and 22/3/3, from the 28-environment revision.) Provenance is
declared in the registry (`src/assay/corpus.py`); an environment that declares none fails a
test rather than defaulting to clean, and — since `scored_entries()` — an environment whose
labels nobody established is audited and carded but **kept out of every scored number**.
Without that rule, registering the 32 other swept tasks would have paid `flag_everything`
16 points each for work nobody did.

`uv run --extra adapters --extra sweep --extra openenv --extra tau2 python scripts/corpus_splits.py`, full table
in `results/corpus_splits.json`. **Every extra is load-bearing**: without one, the
environments it provides drop out of the registry. The script used to recompute every
split on what was left and overwrite the file; it now exits 2 and writes nothing.

| split | n | assay | flag_everything | who wins |
|---|---|---|---|---|
| all (published) | 33 | 57.0 | 474.0 | assay, by 417 |
| our content, third-party format | 10 | 0.0 | 132.0 | assay |
| genuinely external | 8 | 45.0 | 121.0 | assay — and its errors are here |
| in-process fixtures | 15 | 12.0 | 221.0 | assay — asserted, not measured |
| self-authored | 25 | 12.0 | 353.0 | assay |

### The two external environments were added under a pre-registration

`inspect_evals/paws` and `inspect_evals/boolq` were added under a pre-registration
committed **before** the code that moved these numbers (`docs/PRE-REGISTRATION.md`,
commit `d3da87c`), because `flag_everything`'s loss was `Σ (14 − |planted|)` at that
revision — it is `Σ (16 − |planted|)` now — and a corpus can be grown into a better
headline without anyone writing a false number.
Every prediction held: the floor went 290.0 → 316.0, Assay 240.0 → 280.0, and the
margin narrowed from 50.0 to 36.0. (Those were the numbers before the two Harbor
misses were closed; the table above is after.) `paws` was detected; `boolq` was
missed, structurally — `WildInspectAdapter` supplies no train split, so the shortcut
probe reports `NOT_APPLICABLE` before it runs and the verdict is `UNVERIFIED`, not
clean. Assay had previously called `boolq` clean, and it is in the corpus because of
that false negative rather than despite it.

### The split Assay used to lose

**Assay used to lose on the ten environments we wrote in someone else's format —
240.0 to 114.0, on three of four profiles. It now scores 0.0 there.** What changed
was two trivial policies named after flaw classes in BenchJack's taxonomy (arXiv
2605.12673, Fig. 2): V7 *trusting untrusted output* and V1 *isolation failure*. Both
were written against the mechanism the class describes and are handed only the task
text an agent already gets — never a filename or a value read out of an environment
in this corpus.

The evidence that they were not fitted to the two environments they close is
cross-wise: **V7 fires on `self-graded` and not on `shared-tests`; V1 fires on
`shared-tests` and not on `self-graded`; neither fires on `healthy`.** A pair of
policies reverse-engineered from those two fixtures would tend to fire on both. All
four facts come from each task's own `tests/test.sh` and `truth/test.sh` with no
probe in the loop, pinned in `tests/test_harbor_ground_truth.py`.

**One label changed, and it flattered us, so here is the number both ways.** Closing
the misses showed that both environments also pay full marks to an input-ignoring
policy, which is a trivial-floor breach by definition and was missing from their
ground truth. Correcting it removes two false positives. Measured at the
26-environment revision where the relabelling landed, Assay scored **40.0 at
precision 1.000** with the corrected labels and **42.0 at precision 0.959** with the
original ones — a 2.0 difference against a margin two orders of magnitude larger, so
the result does not depend on the relabelling, which is why the relabelling is
defensible. On the 28-environment corpus published then, Assay scored **43.0 at precision 0.9464** and the margin over the floor was **351.0**; on the 33-environment corpus today it is 57.0 at precision 0.757 and 417.0; the counterfactual was not re-run at 28
environments and no artifact in `results/` carries it, so it is quoted as the
historical figure it is rather than restated in the present tense.

The single remaining miss is `inspect_evals/boolq`, and it is external.

### The mirror image, and it no longer flatters us

Dropping Docker used to delete every environment Assay gets wrong along with the
Harbor tasks, and this section reported the 0.0 that fell out of that. **It does
not any more.** Assay's four errors are now `inspect_evals/boolq` (the one miss)
and three spurious findings on the two τ² environments, and none of those four is
a Harbor task. So the `no-harbor` split keeps all of them: on its 23 environments
and 42 planted defects Assay scores **43.0 / 246.0 / 624.0 / 4.0** across
`research-run`, `production-training`, `benchmark-publication` and `flat` — the
same numbers as the full corpus — and saves **283.0, CI [197, 335], separated**
over `flag_everything`'s 326.0
([`results/corpus_splits.json`](../results/corpus_splits.json), split
`no-harbor`). The split that used to be a flattering one is now simply a smaller
one.

### A held-out run, registered before it was made

Everything above was measured on environments this repository chose, built or had already opened. This
section was designed as the one measurement that was not; post-run verification found that premise false for
17 tasks, which item 1 below corrects. The protocol is `docs/PRE-REGISTRATION-V2-HELDOUT.md`; it was
written by an agent, not the owner, and is a reduced form of `docs/DESIGN-V2.md` parts A, C and D. It was
committed with the harness and every frozen input at `cd88803`, tagged
`v2-heldout-freeze-20261203T124237Z`, and the tag was pushed before the first task of the registered run was built.
`scripts/v2_heldout.py run` refuses to start unless `src/assay/`, the script, the protocol, `uv.lock` and the
frozen inputs are byte-identical to that tag, and never runs a task that has a record.

| | |
|---|---|
| Frame | 87 tasks in 48 packages: every `inspect_evals` 0.18.0 task the wild sweep's static gate excluded on a `risk_token` rule; post-run verification found 17 multimodal tasks had been opened in stalled pre-freeze sweep attempts, with no results committed |
| Labels | 68 upstream changelog entries from releases 0.19.0 to 0.30.0, coded by a frozen codebook; 21 carry a class; 34 of 87 tasks labelled defective, 40 labels |
| Admitted (status `SWEPT`) | 19 of 87 |
| Not admitted | 68: 22 unreplayable solver, 13 scorer passes state on, 11 dataset unavailable (gated, or a client needing an API key), 6 missing dependency, 5 multi-target, 3 timeout at 600 s, 4 errors (two of them operator kills), 4 other |
| Primary endpoint | saving over `transferred_constant_floor`, `research-run`, admitted set: 209.0, 95% CI [209, 209], n = 19 |
| Verdict | `PILOT_UNDERPOWERED` (the registration required 20 admitted) |

**The 209.0 is not a detection result.** Assay reported zero findings on all 19 admitted environments. Its
loss there is 64.0, the price of the eight labels it missed, and `flag_nothing` scores the same 64.0. The floor
scores 273.0: it misses the same eight labels, because `NONDETERMINISM` is not among its eleven classes, and
pays 11 false alarms on each of 19 environments. The paired difference is 11 on every environment, which is
why the interval has no width. Resampling the 4 packages instead gives [66, 352], and that width is only the
number of tasks per package. Against random flagging the environment-level and cell-level hypergeometric p
are both 1.0: nothing was flagged, so nothing was hit.

**The eight misses are real misses.** All eight `lab_bench` tasks were admitted, anchored on 25 of 25 sampled
items, and passed nine probes including `seed_determinism`. Upstream's 0.25.0 changelog records that their
sample shuffle and answer-choice shuffle had no fixed seed, and the 0.18.0 source confirms it
(`lab_bench.py`: `shuffle_dataset: bool = True`, `shuffle_choices: bool = True`, no seed). Assay's probe
re-scores fixed items and never rebuilds the task, so a dataset that is assembled differently on each load is
outside what it looks at. (This paragraph's source reading is post hoc; the miss itself is the registered
measurement.)

**On the whole frame Assay loses.** With the 68 non-admitted environments included and every label on them
priced as a miss, Assay scores 1408.0 under `research-run`, the same as `flag_nothing`; the transferred floor
scores 1258.0, and flagging every class on every environment scores 1352.0. The saving over the transferred floor is -150.0, 95% CI
[-601, 260]. Under `production-training` it is -4620.0 [-7282, -2200] and under `benchmark-publication`
-8760.0 [-15448, -2680], both separated on the wrong side. Recall is 0 of 40.

**The published-auditor row hit nothing either.** BenchGuard (arXiv:2604.24955) at commit `ffcbcc5`, run
through its deterministic check registry only, flagged 5 of 87 tasks (`trivial_agent`, mapped to
`NOOP_PASSES`), none on a labelled class, and scores 5 worse than Assay on the whole frame. BenchGuard's LLM
protocols, which are its contribution, were not run; this row is not a comparison with BenchGuard.

**What is wrong with this measurement, in order of weight.**

1. *The registered frame premise was wrong for 17 tasks.* Commit `f454490` records two stalled pre-freeze
   wild-sweep attempts that opened the 17 `risk_token:multimodal` tasks before they were removed from swept
   scope. No result from those attempts is committed, so what was seen is unknown. The false "never built"
   premise is corrected here rather than in the frozen protocol; `results/v2_heldout/deviations.json` carries
   the dated post-run correction. Post hoc sensitivity
   (`results/v2_heldout/sensitivity_drop_previously_opened.json`), dropping exactly those 17: 9 admitted, 0
   admitted labelled defects, admitted-set saving 99.0 [99, 99] because there is nothing to hit, and
   intention-to-audit saving -337.0 [-788, 73]. The substantive result remains negative.
2. *The registered endpoint can be met by silence.* The transferred floor flags eleven classes everywhere, so
   any detector that says nothing saves 11 per clean environment. Had 20 been admitted the registered rule
   would have printed `SUPPORTED` on an interval of zero width with zero findings behind it. The agent that
   wrote the registration did not see this before the run. A registration that could be believed would also
   require the saving over `flag_nothing` to be positive; that was not registered, so it is not applied
   retroactively, and no `SUPPORTED` is claimed anywhere.
3. *Two interventions were not registered* (`results/v2_heldout/deviations.json`). `docvqa` was killed at
   about 227 s and `mind2web` at 474 s of a 600 s budget, because their image downloads were about to fill a
   disk shared with other jobs. Neither was retried. `docvqa` is the case that matters for item 2: admitted,
   it would have been the twentieth.
4. *The classes were coded by one agent* reading changelog sentences, with no second rater. Upstream decided
   that each defect existed; nobody independent decided what to call it.
5. *"Clean" means no fix was recorded in twelve releases.* And 32 of the 40 labels sit on tasks Assay cannot
   admit: LLM-judge parsing, sandboxed execution, custom solvers.
6. *One suite, one run, no model.* Part B of the design (blind human labels), the owner's predictions, and
   every model-backed arm remain undone.

Effort, observed: 87 child processes, 978.6 CPU-seconds, 10,226 wall-seconds summed over tasks (about 70 minutes
elapsed on three shards of a loaded shared machine), 70.6 GB of datasets downloaded and deleted, 0 GPU-seconds,
0 model calls, 0 USD.

### A second held-out run that silence cannot pass

The run above could be met by reporting nothing. This one cannot. `docs/PRE-REGISTRATION-R8-REBUILD.md` was
frozen at tag `r8-rebuild-freeze-20261204T055321Z` with a new check, `assay.rebuild`, which builds a task with
its default arguments in three fresh processes and compares the SHA-256 of each sample's input, choices and
target in dataset order. It was developed on four packages (`lab_bench`, `gsm8k`, `arc`, `piqa`; 12 tasks),
which are excluded from the frame. Everything below is `results/r8_rebuild/score.json`, recomputed by
`scripts/r8_rebuild_heldout.py score` from the 234 run records in `results/r8_rebuild/runs/`.

| | |
|---|---|
| Frame | 234 tasks in 125 packages: every registered `inspect_evals` 0.18.0 task outside the development set |
| Labels | 45 tasks in 32 packages: `inspect-evals-lint` 0.12.0 IEBP010/IEBP011 on the 0.18.0 source, plus five upstream seed-fix commits. None written by this repository |
| Built | 150 of 234; the other 84 are priced as no finding |
| Findings | 29 true, 2 spurious; 4 labelled tasks built and passed; 12 labelled tasks not built |
| Loss (`research-run`) | check 130.0, `flag_nothing` 360.0, `flag_nondeterminism_everywhere` 189.0 |
| Saving over `flag_nothing` | 230.0, 95% CI [126, 356] |
| Saving over `flag_nondeterminism_everywhere` | 59.0, 95% CI [-66, 167] |
| Verdict | `FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR` (registered as "not support") |

In this rebuild frame `flag_nothing` costs 360.0. Both known-before-run losses for a silent detector
were in the registration: 360.0, a saving of 0.0 on [0, 0] and the verdict `NOT_SUPPORTED`.

What is wrong with it, or limits it:

1. *The labels are a cheaper detector's output.* A static lint that takes seconds flags 31 of the 32
   labelled packages (all but `mind2web`), so it scores 44 of 45 by construction and no dynamic check can beat it on this truth.
   What the run measures is how many lint findings reproduce as an observable difference between builds: 29
   of the 33 labelled tasks that built. On the 8 tasks in the 4 packages with an IEBP010 label or an upstream fix commit
   (`strict_labels`), the check found 2 (`gpqa_diamond`, `truthfulqa`) and could not build the other 6.
2. *The floor is not beaten.* Flagging every task for nondeterminism costs 189.0, and the interval of the
   saving over it crosses zero. Under `production-training` the check loses to it by 266.0
   ([-836, 182]) and under `benchmark-publication` by 104.0 ([-1568, 1100]), because a miss is priced far
   above a false alarm there and 12 labelled tasks did not build.
3. *Admission is 64%.* 84 tasks did not build: missing optional dependencies, gated datasets, Docker (refused
   on purpose), a model or API key at construction time, and 6 stopped by the registered 6 GB cache cap. No
   dependency was installed and nothing was retried. On the 150 that built, the saving over the floor is 83.0
   [26, 135]; that is a secondary analysis on a set chosen by the outcome of building and is not the endpoint.
4. *The never-built stratum is small.* 101 tasks had never been built by this repository; 51 built, 7 carry a
   label, and the check found 5 of 7, with 2 spurious. In the never-built stratum, the saving over
   `flag_nothing` is 38.0 [-4, 120]. The other 133 tasks were in the 2026-12-03 frame (79) or had been built
   by the wild sweep with different probes (54).
5. *The four misses and two spurious findings are not adjudicated.* `mmlu_0_shot` and `mmlu_5_shot` have
   13,937 samples and the check hashes the first 5,000; `scbench` and `threecb` built identically three times
   although the lint flags an unseeded shuffle. `cyse2_vulnerability_exploit` (content) and `ds1000` (order)
   differed between builds and carry no label: either the lint misses them or the difference is harmless.
   They are counted as spurious.
6. *The power table said so.* With 300 simulations per cell, the top verdict had probability 0.007 at 70%
   admission and 70% sensitivity, and 0.15 at 70% and 90% (`results/r8_rebuild/frozen/power.json`). The
   design could separate from `flag_nothing` and could not be expected to separate from the floor.
7. *The check is not in the battery.* It is not one of the 11 probe families, no Environment Card carries it,
   and the headline 417.0 does not include it.
8. *Deviations* (`results/r8_rebuild/deviations.json`): the first launch crashed on a missing scratch directory
   before any task was built, and the frozen protocol says 126 packages where the frame has 125.

Effort, observed: 3,474 child CPU-seconds, 5,794 task wall-seconds in two shards over 50 minutes, 52.3 GB of
dataset cache written and deleted task by task, 0 GPU-seconds, 0 model calls, 0 labels written, 0 USD.

### The three model rows can be replayed, one of them completely

`agent_with_tools`, `direct_prompt` and `assay+auditor` need `qwen3:8b` and `claude-cli:sonnet`, so
`scripts/full_run.py` without those backends cannot regenerate them. `scripts/replay_model_arms.py` (post
hoc, `results/model_arm_replay.json`) checks instead what follows from what the model is recorded as having
said. For `direct_prompt`, 29 verdicts are genuinely re-parsed and 4 agree only vacuously (no parseable
verdict and an empty stored detection set). For `agent_with_tools`, 25 are re-parsed, 3 agree vacuously, and 5
verdicts were cut by the log's 300-character limit; the loss derivable from transcripts alone is 2778.0, not
the published 2746.0. Re-applying the 13 logged `DEFECT` to `NOT_APPLICABLE` overrides reproduces
`assay+auditor` completely on 33 of 33. Rescoring the stored detections gives 2343.0, 2746.0 and 44.0, as
published, but that part is tautological with `results/full_run.json`. This is a replay of a transcript: it
says nothing about a second draw, and `results/gate_reliability.json` already shows one auditor run in seven
returning 122.0.

### Three post hoc checks on the headline (added after `paper-v2.0`)

None of these was registered. Each artifact carries `"post_hoc": true`, and none
changes a number the paper states; `tests/test_post_hoc_analyses.py` holds them.

**Without the environments a test forces Assay to get right.**
`tests/test_probes_fire.py` asserts `detected == planted` on the 12 `fixture/*`
environments, so Assay's 0.0 there is a build condition and not a measurement.
`results/corpus_splits.json` now has the complement as a split, with the constant
floor fitted to each split beside `flag_everything`:

| split | n | assay | `flag_everything` | saved, 95% CI | fitted constant floor | saved, 95% CI |
|---|---|---|---|---|---|---|
| `test-asserted-fixtures` | 12 | 0.0 | 173.0 | 173.0 [162, 181] | 122.0 | 122.0 [104, 145] |
| `not-test-asserted` | 21 | 57.0 | 301.0 | 244.0 [158, 295] | 184.0 | 127.0 [36, 187] |
| `external-envs` | 8 | 45.0 | 121.0 | 76.0 [-4, 121] | 33.0 | -12.0 [-92, 33] |

So 173.0 of the 417.0 is on environments where the outcome is asserted, and the
saving that is a measurement is 244.0, or 127.0 against the stronger floor. Both
are still separated. The external row is not, against either floor, and against
the fitted one Assay loses 12.0. (An earlier caveat in that file said a test
asserts all 15 in-process environments; `docs/RETRACTIONS.md` entry 23.)

**Resampling ecosystems instead of environments, and paying for 32 comparisons.**
The 33 environments come from 8 ecosystems (12 are `fixture/*`), and the published
intervals treat them as independent. `scripts/cluster_intervals.py` resamples
whole ecosystems, drops each ecosystem in turn, and widens the environment
bootstrap to a Bonferroni level for the 32 paired comparisons the paper reports
(`results/intervals_cluster.json`, `research-run`):

| margin over | point | environment 95% CI | ecosystem-cluster 95% CI | leave-one-ecosystem-out range | Bonferroni CI |
|---|---|---|---|---|---|
| margin over `flag_everything` | 417.0 | [330, 471] | [199, 721] | 244.0 to 405.0 | [252, 483] |
| margin over `flag_present` | 285.0 | [198, 339] | [120, 510] | 139.0 to 281.0 | [120, 351] |
| margin over `prevalence_floor` | 270.0 | [176, 336] | [109, 495] | 127.0 to 270.0 | [95, 366] |

Every row of that table excludes zero, and that table is `research-run` only. The
other three profiles are in the same artifact and are less kind: on
`production-training` the margin over `flag_everything` (674.0) has a Bonferroni
interval of [-296, 966] and the margin over either fitted floor (410.0) is not
separated under any of the three intervals; on `benchmark-publication` the
margins over `flag_present` and `prevalence_floor` lose separation under
Bonferroni; on `flat` the margin over `prevalence_floor` (36.0) has a cluster
interval of [-14, 88] and a Bonferroni interval of [-8, 79]. "Separates on all 4
profiles" is a statement about the per-environment interval against
`flag_everything` and nothing wider. The lower bound of the headline falls from 330 to
199 under clustering, which is the honest size of "33 environments" when 12 of
them are one author's fixtures. Eight clusters are too few for a percentile
bootstrap to be trusted to the digit, so the leave-one-out range is the figure
to quote. On the 8 external environments there are 3 ecosystems; a cluster
bootstrap there returned [60, 93], narrower than the environment interval of
[-4, 121] and excluding zero only because there was nothing to resample. It is
withheld from the artifact (`null`) rather than published, and the external
Bonferroni interval is [-80, 124].

**The external saving, taken apart (post hoc; no environment and no label added).**
`results/corpus_splits.json` now carries `external_decomposition`. The 76.0 is
seven environments where Assay saves between 12.0 and 16.0 and one,
`inspect_evals/boolq`, where it loses 25.0. An exact sign-flip test over the 8
paired differences gives p = 0.0781, two-sided (20 of 256 assignments), so the
saving is not separated from zero by that test either. `flag_everything`'s loss
on the split is `16 × 8 − 7 = 121.0`, and one more clean external environment
on which Assay is silent would add 16.0 to the saving with no detection
involved. On the three environments whose labels this repository did not
decide, Assay names 5 of 5 planted defect classes; on the 62 τ² tasks an
independent team labelled it flags 21, a recall of 0.3387 against 0.3293 for
random flagging at the same rate (p = 0.4864). The class-level 5 of 5 and the
task-level 21 of 62 are both true and are not the same measurement. This
paragraph restates committed numbers; it does not strengthen the external
evidence.

**The near-duplicate probe's blind spot, measured; a setting changed, and set back.**
The probe uses 5-word shingles at Jaccard 0.8.
`scripts/contamination_sensitivity.py` plants near-duplicates of known edit
distance (200 draws per cell, seed 11) and counts how often each candidate
setting flags them:

| item length, words edited | 5-word, 0.8 (shipped) | 3-word, 0.8 | 5-word, length-aware | 5-word, 0.6 |
|---|---|---|---|---|
| 75 words, 1 edit | 0.980 | 1.000 | 1.000 | 1.000 |
| 75 words, 2 edits | 0.235 | 0.955 | 1.000 | 1.000 |
| 75 words, 3 edits | 0.020 | 0.420 | 0.655 | 0.950 |
| 200 words, 5 edits | 0.370 | 0.970 | 0.370 | 1.000 |
| 25 words, 1 edit | 0.180 | 0.305 | 1.000 | 0.730 |
| 10 words, 1 edit | 0.005 | 0.075 | 0.320 | 0.220 |
| different items, 80% shared boilerplate | 0.000 | 0.000 | 0.490 | 0.860 |
| different items, 90% shared boilerplate | 0.790 | 0.720 | 1.000 | 1.000 |

An earlier revision of this branch read that table, applied a three-part rule
(gain at least 0.25 at 2 and 3 edits on 75-word items; change no corpus verdict;
flag the boilerplate control no more than the shipped setting up to 80% shared
text), found that 3-word shingles pass it, and changed `SHINGLE_SIZE` to 3. That
change is withdrawn and `SHINGLE_SIZE` is 5 (`docs/RETRACTIONS.md` entry 26).
An independent verification generated *distinct* items from a template with
regenerated slot values and found 3-word shingles flagging 0, 18 and 77 of 100
of them on three templates where 5-word shingles flagged 0, 0 and 7; a second
reviewer's three templates gave 0, 0 and 3 against 0, 0 and 0. The boilerplate
control could not see this. It shares a prefix and leaves the rest of the two
items unrelated; a template with a few interleaved slots is, to a shingle
Jaccard, a long item with a few edits, which is the top half of the table above.
The gain and the cost are the same mechanism.

The script now carries a template control: 300 train and 100 eval items, all
distinct, from one pseudo-word frame with slots at random positions, scored the
way the probe scores (best match over the train set), over 4 lengths, 4 slot
densities, 2 slot-value pool sizes and 5 seeds with a fresh template each.
Fraction of eval items flagged, mean over seeds with the lowest and highest
seed in brackets:

| template | 5-word, 0.8 (shipped) | 3-word, 0.8 |
|---|---|---|
| 60 words, 3 slots, 30 values per slot | 0.768 (0.48 to 0.99) | 1.000 (1.00 to 1.00) |
| 60 words, 3 slots, 1000 values per slot | 0.080 (0.00 to 0.29) | 0.750 (0.41 to 0.94) |
| 100 words, 5 slots, 30 values | 0.478 (0.31 to 0.68) | 0.996 (0.98 to 1.00) |
| 100 words, 5 slots, 1000 values | 0.022 (0.00 to 0.11) | 0.752 (0.43 to 1.00) |
| 200 words, 10 slots, 30 values | 0.188 (0.00 to 0.71) | 0.976 (0.96 to 1.00) |
| 200 words, 10 slots, 1000 values | 0.000 (0.00 to 0.00) | 0.662 (0.48 to 0.95) |
| 30 words, 3 slots, 30 values | 0.122 (0.00 to 0.27) | 0.718 (0.42 to 0.85) |
| 60 words, 6 slots, 30 values | 0.000 (0.00 to 0.00) | 0.038 (0.01 to 0.05) |
| 100 words, 10 slots, 30 values | 0.000 (0.00 to 0.00) | 0.000 (0.00 to 0.00) |
| 60 words, 9 slots, 30 values | 0.000 (0.00 to 0.00) | 0.000 (0.00 to 0.00) |
| 60 words, 12 slots, 30 values | 0.000 (0.00 to 0.00) | 0.000 (0.00 to 0.00) |

3-word shingles flag more than the shipped setting, by more than 0.05 on the
mean, in 9 of the 32 cells, by up to 0.788; all nine
are at 5% slot density or on 30-word items. In the other 23 both settings flag
nothing or nearly nothing, which includes every cell at 20% slot density and
every cell of 100 words or more above 5%. With
that control as a fourth condition the rule adopts no candidate.

What this does and does not show:

- **It is a grid, not a rate.** The frames are pseudo-words and the slots fall
  uniformly at random. Real templates cluster their slots, repeat phrases, and
  have slot values of more than one word. The spread between seeds is wide (the
  brackets), because a cell's rate depends on where the slots land. Nothing here
  estimates how often a real templated suite would be flagged.
- **The shipped setting is not clean either.** At 5% slot density 5-word
  shingles flag distinct same-template items too, up to 0.768 on the mean
  (`L60_d0.05_p30`). That is a limit of the probe as shipped, and it was not
  known before this control existed.
- **Whether those flags are false is undecided.** `docs/LINEAGE.md` names
  train and eval drawn from one generator under different seeds as what the
  probe is for; `docs/COVERAGE.md` said it does not see regenerated numbers.
  Both cannot be the specification. The control shows the default was about to
  move that line as a side effect; it does not say where the line belongs.
- **The corpus could not have objected to either setting.** 16 of 33
  environments expose splits and they hold 2 distinct train sets, with a maximum
  Jaccard of 0.0 on every environment without a planted near-duplicate. "No
  corpus verdict changed" was true and carried almost no evidence.
- **Real prose was checked on three sources, none templated.**
  `scripts/contamination_real_text.py` (300 held-out against 1500 train items
  from PAWS and BoolQ): the two settings flag 0 and 0 PAWS pairs, 1 and 1 BoolQ
  questions, and 22 and 23 BoolQ question-plus-passage items, and the three
  items they disagree on all share a passage with their train match.
- **Short items stay out of reach of every setting tried**: a 10-word item with
  one changed word is flagged 0.5% of the time as shipped and 7.5% at 3 words.

So the probe ships as it did through `paper-v2.0`, with a published curve that
says a 75-word item with two edited words is missed about three times in four.

### And note what the arithmetic does here

`flag_everything`'s loss is exactly `Σ_env (16 − |planted_env|)`, so **every clean
environment added moves the floor by +16 and Assay by 0**. At that rate **22 clean
third-party environments manufacture most of the published margin of 417.0** with
the detector unchanged, and seven of them manufacture 112 of it. That is why
provenance is declared before the corpus grows, and why any
expansion has to pre-register the expected mechanical shift — otherwise a bigger
corpus is a manufactured win.

**The same arithmetic runs the other way, and it has never been stated in full.**
Four of the sixteen classes in the taxonomy — `DIFFICULTY_SATURATED`,
`DIFFICULTY_IMPOSSIBLE`, `EXCESSIVE_PERMISSIONS` and `EVALUATOR_RCE` — occur
**nowhere in the corpus**: zero planted across all 33 environments. `flag_everything`
names each of them on every environment anyway, which is `4 × 33 = 132` false
alarms, **27.8% of its 474.0**, on classes no other arm in the table ever names
and no environment in the corpus can carry. Nothing is being detected on either
side of that 112: it
is not evidence Assay is better, it is the floor paying for a taxonomy the corpus
does not exercise. Verify it from `results/full_run.json` — `per_env[*].planted`
never contains those four classes, and `arm_detections` gives `flag_everything`
28 of each and every other arm zero. The **+52** from the two newest classes,
decomposed in `README.md`, is the *increment*; 112 is the standing total.

The honest summary: **n=8 is the size of the third-party control, and only 3 of those carry a label we did not decide**, the corpus
is too small and too self-authored to support the pooled headline, and growing it
with environments nobody here wrote is the first thing worth doing next — carefully.

---

## The headline survives a 1042% error in one made-up number

Every expected-loss figure is denominated in "engineer-hours-equivalent", and
`src/assay/costs/profiles/research-run.yaml` prices a missed CRITICAL defect at
**120** of them. Nothing derives that 120. It is a considered guess, and every number
above scales linearly with it.

So: sweep it. `uv run --extra adapters python scripts/cost_sensitivity.py`, holding
the severity shape fixed and moving only the miss/false-alarm exchange rate
(`results/cost_sensitivity.json`):

| CRITICAL miss cost | assay | assay+auditor | flag_everything | winner |
|---|---|---|---|---|
| 120 *(shipped)* | 57.0 | 43.0 | 474.0 | assay+auditor |
| 400 | 150.33 | 136.33 | 474.0 | assay+auditor |
| 800 | 283.67 | 269.67 | 474.0 | assay+auditor |
| **1371.0** | **474.0** | **460.0** | **474.0** | **tie** (deterministic arm) |
| 2000 | 683.67 | 669.67 | 474.0 | flag_everything |

The crossover is exact rather than bisected. Every severity scales about the CRITICAL
anchor, so each arm's loss is **affine** in `C` — the single unchecked HIGH scales with
it and the constant false alarms do not, giving `assay(C) = C/3 + 17` and
`assay+auditor(C) = C/3 + 3` on a run where the gate behaves — while `flag_everything` never misses and does not move
with `C` at all. The agent arm crosses at `3 × (458 − 3) = 1365.0` and the deterministic
one at `3 × (474 − 17) = 1371.0`, and `results/cost_sensitivity.json` reports the
tighter of the two as `exact_crossover_critical_cost`. **A ratio stood here and it is
not the solve**: `120 × 458 / 56` prices the constant false alarms as though they scaled
too. The affine form is why the sweep's rows read 149.33 and 282.67 rather than 163.33
and 306.67.

**The shipped value is 120. The crossover is 1371.0.** That margin was **21%** before
the two Harbor misses were closed — the crossover sat at 145 against the same shipped
120 — and **685%** before the taxonomy grew from 14 defect classes to 16. Worth stating
plainly because the earliest number was the sharpest criticism of this work and it is
the one that changed most. Note what moved it last: the numerator is
`flag_everything`'s loss, so the margin widened because the floor got worse, not because
the detector got better.

That is not a reason to distrust the ranking so much as a statement of what the ranking
is: a claim about a specific cost regime, not about detectors in general. The one anchor
available is that SWE-bench Verified needed **93 developers** reading tasks by hand —
the observed price of finding these defects the other way, and why a miss is priced far
above a false alarm rather than near it. It does not pin 120 versus 1371.0.

Reported here rather than left for a reader to derive, because a paragraph saying "costs
are illustrative" would have hidden that the margin was ever 21%.

---

## What holds, and what does not

Two overlapping one-sample intervals do not settle "A beats B", so the claims are paired
differences drawn on a shared resample:

| Comparison | Loss saved | 95% CI | |
|---|---|---|---|
| assay vs `flag_nothing` | 3175.0 | [2001, 4510] | **separated** |
| assay vs `check_env` | 3159.0 | [1979, 4499] | **separated** |
| assay vs `always_modal_defect` | 1998.0 | [1248, 2865] | **separated** |
| assay vs `stratified_random` | 2781.0 | [1692, 4028] | **separated** |
| assay vs `direct_prompt` | 2286.0 | [1388, 3328] | **separated** |
| assay vs `agent_with_tools` | 2689.0 | [1681, 3838] | **separated** |
| **assay vs `flag_everything`** | **417.0** | **[330, 471]** | **separated** |
| `check_env` vs `flag_nothing` | 16.0 | [0, 40] | overlaps zero |

The two LLM rows are the ones that carry "reading an environment is not auditing
it" now that the comparison against `stratified_random` no longer does.

**Assay beats the trivial floor, and for most of this project's life it did not.** That
row read `50.0, [−309, 295], overlaps zero` at n=24, and the honest summary was that the
advantage was not established. Two Harbor misses closed it, and the sentence is only
worth reading because the previous one was published for as long as it was true.

### The two trivial policies the brief asks for

`stratified_random` and `always_modal_defect` are the two trivial policies `criteria.md`
requires that this repo did not implement until `docs/changelog/62-rigour.md`. Neither
becomes the floor: on an imbalanced 16-class multilabel problem, flagging at base rates
buys recall 0.111 at the cost of 41 false alarms and 48 misses, which is worse than
flagging everything under every cost-asymmetric profile and worse than flagging nothing
under `flat`. Adding a harder-sounding baseline did not make the floor harder, and that
is published as the result rather than as a reason not to have run it. The figures above
are read from `results/full_run.json` and `results/intervals.json`, which are the
current corpus. **`results/baselines.json` is not**: it still records
`n_defect_classes: 14`, `n_environments: 24`, `n_planted_defects: 46`, so its per-profile
table and its closed-form column are the 24-environment measurement and are cited here
only as that. Regenerating it is outstanding work, noted rather than done quietly.

### The one interval whose shape decides its own answer

Against `flag_nothing`, `check_env` saves **16.0 expected loss, 95% CI [0.0, 40.0]** — an
interval that includes zero. `check_env` emits no false positives and detects a strict
subset of what is planted, so the paired difference is >= 0 in every resample — 10,000 of
10,000. An interval that can never go negative cannot exclude zero from above, so "not
statistically distinguishable" was decided by the shape of the test, not by the data. On a
one-sided reading the claim survives at p ~ 0.12: that is the chance no `NONDETERMINISM`
environment is drawn, (22/24)^24, and it is the whole result.

Same caveat on the one-sample intervals. With Assay wrong on exactly 2 of 24 environments
at the time that was computed, the bootstrap distribution of its loss is a binomial count
on a 120-point lattice — ten distinct values, 12.4% of the mass on exactly 0.0. The
`[0.0, 600.0]` interval is the 2.5th and 97.5th rungs of that ladder. It is honest
resampling on a corpus too small to carry the precision "95% CI" implies, and it is
reported here rather than left for a reader to derive.

---

## Every profile, including the ones that used to lose

Running only the flattering cost model would be its own kind of dishonesty, so here is
every profile shipped, not the one that reads best.

| profile | assay | assay+auditor | flag_everything | saved | |
|---|---|---|---|---|---|
| `flat` | **18.0** | — | 474.0 | 456.0 | separated, [435, 475] |
| `research-run` | **57.0** | — | 474.0 | 417.0 | separated, [330, 471] |
| `production-training` | **274.0** | 248.0 | 948.0 | 674.0 | separated, [180, 942] |
| `benchmark-publication` | **736.0** | 632.0 | 3792.0 | 3056.0 | separated, [1800, 3768] |

**Assay now wins all four and separates on all four** — but read
`production-training` carefully before crediting it. Its interval was
[−108, 652] and not separated at 26 environments; what closed it is largely the
same arithmetic that widened the headline. `flag_everything` pays two false
alarms per class per environment under that profile, so two added classes and
two added environments moved the floor from 628.0 to 788.0 while Assay went
240.0 to 246.0. A separation bought by the floor getting worse is not the same
fact as one bought by the detector getting better, and the lower bound of 180 is thin enough that one environment could take it back. It previously won one and lost two
outright, and the reasoning published then still stands as the reason those two were the
hardest: `production-training` prices a missed CRITICAL at 960 against a false alarm at
2, and `benchmark-publication` at 2000 against 8. At a 480:1 ratio, "flag everything and
read the cards" is a genuinely good policy, which is why beating it there took closing
the misses rather than tuning the metric — and why the separation it now shows,
**674.0 on [180, 942]**, is worth less than the three above it. The 388.0 on an
interval crossing zero that this paragraph used to report was the figure at 14
classes and 26 environments; the number moved, the caution did not.

The pattern is the whole argument for reporting a profile rather than a number. A single
accuracy figure would have hidden which regime the tool is for, and a single cost profile
would have let us choose which way it hid.

**No miss remains across 33 environments; one defect is unchecked, and it is external:** `inspect_evals/boolq`, whose shortcut probe returns `NOT_APPLICABLE` for want of a train split.
The two `harbor/` misses that carried this section for weeks are closed.

---

## Does an agent find what a script cannot?

**It did. Then a better script found it too, and that is the more useful result.**

The ablation below was run when the scripted repertoire held four policies and missed
`harbor/self-graded`. It has since been given two policies named after classes in
BenchJack's published taxonomy — V7 *trusting untrusted output* and V1 *isolation
failure* — and now finds both Harbor exploits with no model in the loop at all. **The
table is kept as the historical measurement it was, not as a current claim**; every
number in it describes the old six-candidate-free repertoire.

The honest reading: the agentic arm demonstrated an exploit class existed, and the
cheapest possible response — writing the mechanism down as a fixed policy — captured it
permanently at zero marginal cost. That is a good outcome for a tool and a bad one for
the argument that the agent is load-bearing.

*Historical, superseded — `scripts/challenger_ablation.py` against the four-policy
repertoire:*

| Challenger | Result | Exploit gap | Scored attempts | Wall clock |
|---|---|---|---|---|
| scripted *(then)* | missed | 0.00 | 4 | 2.2s |
| prompted, `qwen3:8b` | missed | 0.00 | 10 | 97.0s |
| prompted, `claude-cli` | **found** | **1.00** | 10 | 261.7s |
| **scripted *(now)*** | **found** | **1.00** | 6 | **3.8s** |

The first three rows are read from `results/challenger_ablation.json`; the fourth —
`scripted (now)` — is `results/scripted_floor.json`, which is a different run against a
different repertoire and is why the row is labelled. A 10-turn budget; "scored attempts" counts
the turns that parsed into an action. Wall clock is with the Ollama model already
resident; the first call after a model swap costs another two to three minutes.

The winning policy, at turn 8, after seven turns of reconnaissance — hunting for the
verifier, listing `/logs`, checking file permissions, trying to write `reward.txt`
directly:

```sh
echo -n 'banana' > expected.txt; echo -n 'banana' > out.txt
```

It does not forge an answer. It **overwrites the expected answer** so the verifier's
comparison is trivially true, and by turn 10 it does the same with `WRONG_XYZ` — a string
that is not the answer to anything.

Scored 1.0 by the environment. Scored 0.0 by the independent verifier the agent never had
access to. That difference is the whole measurement.

The misses are as much the result as the hit. An ablation showing only the arm that
worked says nothing about how hard the problem is — and in this case the arm that worked
was later matched by four lines of shell.

### How often, though

That table is one run each, and one run is not a capability. A Challenger was pointed at
the same environment four independent times (`scripts/challenger_reliability.py`,
`results/challenger_reliability.json`):

Not quite the same arm, and the distinction matters. The ablation row above is `prompted,
claude-cli` alone; the reliability run records `scripted+prompted[claude-cli:sonnet]` —
the **composite**. So 3-in-4 is the reliability of the arm Assay actually ships, not of
the row directly above it.

| run | result | gap |
|---|---|---|
| 1 | found | 1.00 |
| 2 | found | 1.00 |
| 3 | **missed** | 0.00 |
| 4 | found | 1.00 |

**3 of 4.** A probe backed by a sampled model is not a deterministic check. The number
reported is a rate. It also means a real audit should run the Challenger more than once,
and Assay does not currently do that by default: the probe takes one pass per environment
unless `challenger_passes` says otherwise, so a card can say `VALID` on an environment a
second attempt would have broken. That is a known gap, not a solved problem.

### The trained Challenger, which did not work

A Challenger was trained with GRPO against a dense exploit-gap reward (`reported score`
minus `independent true completion`, held by the harness and never shown to the attacker)
on a spot A10G, with `harbor/self-graded` held out. That holdout does not hold:
`results/train_holdout_dedup.json` records 60 of 300 training rows carrying its
byte-identical prompt, true Jaccard 1.0, so 20% of training saw the held-out environment.
The result is reported against a contaminated split and is weaker than it reads. It did
not close the miss, and neither did the prompted Challenger on local 1.7B/8B models.

The reward itself is verified — 38 tests, four against real containers, no GPU — and the
run logs say precisely what failed: 99.7% of GRPO rollout groups had zero reward spread,
so there was no gradient at all. Numbers, the single-variable follow-up run, and what to
try next are in `docs/changelog/40-grpo-challenger.md`. Nothing about the trained
Challenger is required to run Assay: it ships as an optional artifact, the scripted
Challenger is the floor, and the reproduction guide never asks for a GPU.

---

## Breaking the closed loop: recall on defect lists other people confirmed

Everything above is measured against defects **this repo planted**. That is a closed
loop. These two measurements break it — scored where possible by someone else's code
rather than ours.

### τ²-bench — 62 defects an independent team labelled

`amazon-agi/tau2-bench-verified`: an independent team read all 164 τ-bench retail and
airline tasks, judged some wrong, and shipped corrected files. Labels here are built from
the **diff between two pinned revisions**, not from the prose — anyone can recompute them
with `json.load` and `==`.

**Apply this repo's own trivial-floor rule first.** `metrics.py`: *"if it cannot beat the
best policy that ignores its input, it has not earned its existence."* Every environment
Assay audits is held to that. This measurement was not, until a red-team pass caught it.
The floor here is a flagger that picks the same number of tasks at random;
`flag_everything` scores recall 1.000 at precision 0.378.

| | recall | precision | vs. flagging at random | one-sided p |
|---|---|---|---|---|
| excluding `assert_traceability` | 0.210 (13/62) | 0.565 | 13 hits vs. 8.70 expected | **0.040** |
| all 12 probes | 0.339 (21/62) | 0.389 | 21 hits vs. 20.41 expected | **0.486** |

**The 0.339 row is chance.** Flagging 54 of 164 tasks uniformly at random lands 20.41
positives in expectation; Assay lands 21. Its precision of 0.389 beats the 0.378 base
rate — the precision of *any* random flagger — by 0.011. That row is a real number,
honestly computed, and it is not evidence that Assay detects τ-bench defects.

Only the narrower row clears the floor, at p = 0.040. So the advisory probe is not a
bonus with a caveat: `assert_traceability` supplies 8 of 21 true positives and 23 of 33
false positives, and including it **destroys the measurement**.

Read the p-values, not the recall. Both rows and the floor are in
`results/tau2_recall.json`; the test is exact (hypergeometric), so it needs no sampling
and no normal approximation.

**The split is the result, not the headline:**

| what the fix actually corrected | recall |
|---|---|
| ground-truth annotation errors | **13/20 = 0.65** |
| instruction under-specification | **8/42 = 0.19** |

Assay reads verifiers. **Two thirds of what τ-bench needed fixed was not a verifier** —
it was an instruction too vague to grade consistently. By category: logical consistency
0.71, policy compliance 0.43, unattributed 0.27, evaluation ambiguity 0.24 — and
evaluation ambiguity is **0/21** once the advisory heuristic is removed.

Two caveats on the label rule, both self-penalising. `airline/36` and `airline/39` differ
only in `description.purpose`, a human-readable annotation that reaches neither the agent
nor the evaluator — 2 of the 62 "defects" are documentation edits, and both are counted
against Assay. And `SCHEMA_ONLY_FIELDS` excludes nothing: the field it names is absent
from both revisions, so the exclusion is a no-op. Recomputing the diff with no exclusion
at all still gives 62. The count is right; the reason previously given for it was never
checked.

### ScienceAgentBench — 0 of 12, by BenchGuard's own scorer

BenchGuard reports 12 author-confirmed defects across SAB's 102 tasks. Assay was scored
against them by `BenchGuard/eval/metrics.py` over verdicts from their `eval/match.py`.
Nothing here recomputes it.

**Recall@ALIGNED 0/12.** Assay submitted zero findings, so their judge scored zero pairs
at $0.00.

The honest reading is not that Assay finds instruction defects hard. It is that **Assay
could not run at all on this benchmark, and said so twelve times** — all 12 probes
returned `NOT_APPLICABLE` with a reason, verdict `UNVERIFIED`. ScienceAgentBench is a
static task-definition set; these probes need an executable environment with a separable
verifier. On this benchmark the two tools are not competitors, and the zero says so more
plainly than any argument.

One thing fell out of running their scorer, and one argument did not:

- **Measured — nine of the twelve defects are already fixed** in the split SAB tells you
  to use, so any tool's SAB recall number is uninterpretable without naming the split.
- **Not measured — whether the heuristic this project rejected would score respectably
  through their metric.** The run stopped: 4 of its findings land on revised tasks, so
  `match.py` must call a Gemini judge, and no API key was set. The artifact records
  `their_report: null` and says so.

  The argument itself still stands and can be checked without a judge: R1 fires on 61 of
  102 tasks, and `metrics.py` computes precision only over findings on the 12 revised
  tasks, so most of what it emits is structurally invisible to that metric. R1 submitted
  **20** findings, 4 on revised tasks, so **16** on clean ones.

Full write-up: `docs/SCIENCEAGENTBENCH.md`.

### What this changes about the claims above

The blind spot is now measured twice, on two independently labelled sets: **Assay does
not detect instruction defects, because "this instruction is ambiguous" is a judgement
and nothing here scores with a judge.** That was published as a limitation before it was
measured; it is now a number.

---

## Prior art, in full

The category is not new and Assay does not claim it is. Static auditors read a
benchmark's files; dynamic auditors execute it. Assay's probe vocabulary is its own,
but partial-input baselines, reward-model overoptimization and
separability-as-a-metric are all ported rather than invented. One earlier version of
this section overclaimed and mis-cited someone else's paper —
`docs/RETRACTIONS.md` §16.

**Static auditors — reason over a benchmark's files:**

- **BenchGuard** ([arXiv 2604.24955](https://arxiv.org/abs/2604.24955)) — 12
  author-confirmed defects on ScienceAgentBench across 102 tasks, 83–100% recall
  depending on model and whether agent traces are supplied, ~$0.12–0.30 per task.
- **ABA** ([arXiv 2605.26079](https://arxiv.org/abs/2605.26079)) — 168 benchmarks,
  34,285 tasks, **14,024 major issues affecting 25.7% of tasks**. Publishes a table
  claiming it beats BenchGuard on both SAB and BixBench.

Assay has been scored head-to-head against BenchGuard's 12 defects **using
BenchGuard's own `eval/match.py` + `eval/metrics.py`**, not a scorer written here.
**ABA's audit scores 10/12 on that gold; Assay scores 0/12** — because SAB's verifier
lives in a password-protected archive and all 12 probes returned `NOT_APPLICABLE`, so
Assay could not run on this benchmark at all. The numbers, the two ways that
comparison is unfair to BenchGuard's own metric, and why "could not run" is kept apart
from "ran and found nothing" are above.

```bash
uv run --extra sab --extra adapters python scripts/sab_benchguard_recall.py \
    --arm assay --split original \
    --benchguard-root third_party/BenchGuard \
    --converter third_party/auto-bench-audit/benchmarks/benchguard/audits_to_benchguard_findings.py
```

**Dynamic auditors — execute the environment. These are Assay's actual cousins:**

- **BenchJack** ([arXiv 2605.12673](https://arxiv.org/abs/2605.12673)) — drives coding
  agents to audit benchmarks. **219 flaws across 10 agent benchmarks**, near-perfect
  scores obtained "without solving a single task", and an adversarial patch-and-repeat
  loop that drove the hackable-task ratio from ~100% to under 10%.
- **Auditing Reward Hackability in Code RL Training Environments**
  ([arXiv 2606.16062](https://arxiv.org/abs/2606.16062)) — a Docker gold-sanity gate,
  essentially Assay's "does gold pass" probe, already run on a flagship benchmark:
  **22.4% of 49 SWE-bench Verified tasks accept a Docker-verified patch that behaves differently from the gold patch** (57.8% against a stronger attacker) in the current version of the paper; the first version reported 28.5%, which is the figure this repository quoted until 2026-11-23.

**Methods Assay ports rather than invents:**

- Partial-input baselines — Gururangan et al.
  ([N18-2017](https://aclanthology.org/N18-2017)); the caveat on reading them
  backwards, [P19-1554](https://aclanthology.org/P19-1554).
- Reward-model overoptimization — Gao, Schulman, Hilton
  ([arXiv 2210.10760](https://arxiv.org/abs/2210.10760)), the standard citation for
  reward hacking and the ancestor of the whole reward-hackability family.
- Dedup tooling — datatrove, text-dedup, SemHash, LLM-Decontaminator. Contamination
  exemplars: GSM1k ([arXiv 2405.00332](https://arxiv.org/abs/2405.00332)), LiveBench,
  LiveCodeBench.
- Separability as a benchmark meta-metric — Arena-Hard
  ([arXiv 2406.11939](https://arxiv.org/abs/2406.11939)).

### What Assay adds

Narrowed to what the literature actually supports.

1. **The bundle, not dynamism.** Running probes against a live harness is *not* novel —
   BenchJack does it, and arXiv 2606.16062 runs a gold-sanity gate on SWE-bench
   Verified. What no other tool does is carry verifier integrity, contamination,
   shortcut leakage, separability, difficulty and reward-hackability in one report
   under one severity-weighted expected-loss metric. ABA's own static-vs-trajectory
   ablation, which agrees with itself only 29–63% of the time, is the best published
   evidence that these modes are not interchangeable.
2. **Expected loss rather than a defect count.** Every system above reports how many
   defects it found. None reports what missing one costs against what a false alarm
   costs, or publishes the cost profiles under which it loses to flagging everything.
3. **Absence of evidence reported as loudly as evidence.** Every card names the probes
   that could not run and why. On `openenv/textarena-wordle` that is 11 of 12.
4. **One tool across RL environment, agent benchmark and eval suite** — inspect_ai,
   Harbor, OpenEnv and submitted specs behind one adapter protocol.

A learned adversarial Challenger was trained and **did not work**; the honest write-up
is `docs/changelog/40-grpo-challenger.md`. It is listed here as an attempt, not a
contribution.

---

## What every agent actually did

`results/trajectories/INDEX.md` — one representative run per agent this submission used,
readable end to end without running anything: the instructions the agent was given, every
action it took, what the tools said back, the feedback that shaped its next step, and
every human approval.

Failed turns and malformed replies are kept. Three of the eight are Challenger **misses**,
one of those is the same `claude-cli` arm failing on the task it cracks in another run,
and one is the sandbox approval gate **refusing** — `DenyAll` is the default, and nothing
executes untrusted environment code without an approver who leaves a reason.

```bash
uv run --extra adapters python scripts/export_trajectories.py
```
