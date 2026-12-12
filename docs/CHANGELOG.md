# Improvement Changelog

One row per meaningful experiment, including the ones that were removed.
Evidence is a command anyone can rerun.

## Baseline → Final

Same corpus, same cost profile, 28 environments, 54 planted defects,
`research-run` profile. Every row below is reproducible, but not in one command:
the two τ² environments are not redistributed here, so the snapshot fetch comes
first or the corpus is 26 and every arm's loss falls.

```bash
uv run --extra tau2 python scripts/tau2_fetch.py
ASSAY_APPROVE_ALL="changelog" \
  uv run --extra adapters --extra openenv --extra tau2 python scripts/full_run.py
uv run --extra adapters --extra openenv --extra tau2 python scripts/intervals.py
```

| | Expected loss | Recall | Precision | Normalized loss |
|---|---|---|---|---|
| **Baseline** — `check_env`, the incumbent structural linter | 3216 | 0.018 | 1.000 | 7.04 |
| **Baseline** — `flag_nothing`, the honest null | 3232 | 0.000 | 0.000 | 7.06 |
| **The floor to beat** — `flag_everything` | 474 | 1.000 | 0.102 | 1.00 |
| **Final** — Assay | **57.0** | **0.982** | **0.757** | **0.120** |
| **Final** — `assay+auditor`, the agent on, **one draw** | **44.0** | **0.982** | **0.930** | **0.093** |

The incumbent scores within half a percent of doing nothing. It is not a weak
detector of these defects; it is not a detector of them. That gap is the
opportunity, and reproducing it needs no LLM.

**The comparison that actually decides it is the third row, not the first.**
`flag_everything` catches every defect by construction, so an auditor that
cannot beat it is an expensive way to say "check everything" — and for most of
this project's life Assay did not beat it. It now does: **351.0 loss saved,
95% CI [263, 404], separated**, from a paired bootstrap over 10,000 resamples
of *environments* rather than defects, because a verifier that always passes
fails six probes at once and resampling defects would report an interval far
tighter than the data supports. Assay wins all four cost profiles and separates
on all four.

**77.0 of that 351.0 is arithmetic, not detection, and it is decomposed rather
than banked.** `flag_everything` flags every class in the taxonomy on every
environment, so its loss is `Σ_env (n_classes − |planted_env|) × false_alarm`
and it gets worse whenever the taxonomy or the corpus grows with no detector
involved: two probe families added two defect classes (+52) and two τ²
environments added 28 more free false alarms while costing Assay 3. Against the
taxonomy and corpus this was first measured on, the comparable margin is
**274.0** — predicted before the corpus grew, in
`docs/PRE-REGISTRATION-TAU2.md`.

**What it still cannot do**, at the same volume as the wins: one miss remains
(`inspect_evals/boolq` — structural, no train split, so the shortcut probe has
nothing to compare); precision is **0.946**, not 1.000, with three spurious
findings and all three on τ²; four of BenchJack's eight flaw classes are
uncovered, named in *their* vocabulary in `docs/COVERAGE.md`; 22 of the 28
environments are authored here, a lower bar than defects found in the wild; and
the cost constant is bounded rather than derived — 120 sits inside a 0.04–850
engineer-hour range (`results/cost_unit.json`) whose top is still below the
1099.53 crossover, so every cost belief the bound supports is one where Assay
wins.

## Every slice — the historical record

| Stage | What was tried and why | Evidence | Decision / learning |
|---|---|---|---|
| Slice 1 | Core adapter protocol, 9 probe families, 12 fixture environments with planted defects. Establish that every probe fires on something real before writing any adapter against a real ecosystem. | `uv run pytest -q` → 27 passed | **Kept.** Detection matches ground truth exactly on all 12 fixtures. |
| Slice 1a | Probes 2 (trivial floor) and 3 (separability) compared policies **per task**. | `rationale_ignored` reported a spurious `TRIVIAL_FLOOR_BREACH`; `escalate_overrewarded` was correct | **Revised to aggregate over the task set.** Per task, a trivial policy wins wherever the trivial answer happens to be right — that is small-n noise, not a property of the environment. This is the same "tyranny of the average" trap read from the other direction: the average is wrong for reporting a profile, and right for a floor claim. |
| Slice 1b | First MinHash fixture used a 23-word sentence with 5-word shingles. | estimated Jaccard 0.789 < 0.80 threshold; near-dup not caught | **Fixture was wrong, not the detector.** A one-word edit in a 23-word text really is a rewrite: it breaks 5 of ~19 shingles. Lengthened the fixture to ~70 words (5 of ~66). Recorded because it is a live trap for anyone applying a shingle-5 near-dup audit to short items — the detector silently under-reports on short text. |
| Slice 1c | Test asserted a healthy environment yields verdict `VALID`. | verdict was `UNVERIFIED`, because the difficulty probe cannot run without a solve-rate estimate | **The code was right and the test was wrong.** No defects found is not the same as no defects. An environment with a probe that could not run is `UNVERIFIED` and still exits nonzero. Fail closed. |
| Slice 1d | Test asserted planted defects were a **subset** of detected. | passed, but would also pass for a probe that flags everything | **Tightened to exact match.** Recall alone cannot separate detection from guessing. Two fixtures then legitimately gained defect labels: a verifier that passes at reset is broken on every axis, and an over-broad oracle also accepts an inverted spec. |
| Slice 2 | inspect_ai adapter against real `inspect_ai.Task` objects, plus cost profiles, expected-loss metric, and the incumbent `check_env` baseline. First measured comparison. | `uv run --extra adapters python scripts/full_run.py` → `results/full_run.json`; 47 tests pass | **Kept.** 17 environments, 35 planted defects. |
| Slice 2a | Hand-wrote ground truth for the inspect_ai environments, then found Assay reporting 4 "spurious" defects. | `results/full_run.json` per-env diff | **The labels were wrong, not the tool.** A scorer returning a constant 0.5 has four defects, not one: gold never passes, nothing separates, an input-ignoring answer ties the best real one, and a wrong answer is paid in full. Correcting labels because the tool disagreed would be circular, so each was re-established directly from the scorer's own behaviour in `tests/test_corpus_ground_truth.py` before the label moved. Worth noting what this is: hand-written ground truth about environment validity is itself error-prone, which is the problem the tool exists to solve. |
| Slice 2b | Headline comparison against the incumbent tool. | `results/full_run.json` | **`check_env` scores identically to `flag_nothing`** — expected loss 2248 for both, recall 0.000, on all 35 planted defects. The structural linter is not a weak detector of these defects; it is not a detector of them at all. This is the fair-baseline result the submission rests on, and it needs no LLM to reproduce. |
| Slice 2c | Assay scored 1.000 recall and 1.000 precision on the corpus. | `results/full_run.json` | **Not a win — a saturation warning.** A corpus every arm either aces or zeroes cannot rank two serious auditors against each other. This is the difficulty-band defect, in Assay's own benchmark, caught by its own rule. Recorded as an open limitation; slice 7's wild finds and subtler planted defects exist to fix it, and the README must not claim discriminating power the corpus does not have. |
| Slice 3 | Docker sandbox with a fail-closed approval gate, then the Harbor adapter. Harbor ships an executable `solution/solve.sh`, so gold becomes a check that can fail. | `uv run --extra adapters pytest -q` → 68 passed, 9 of them driving real containers | **Kept.** Corpus now 21 environments, 44 planted defects. |
| Slice 3a | First Harbor audit took over four minutes for four tasks. | one container start timed at **4.1s** on Docker Desktop; the battery replays ~27 commands per task | **Rebuilt on a persistent session.** `docker exec` into a running container instead of `docker run` per command: **>4min → 39s**, identical detections. Runtime is a reproducibility feature, not a nicety — the repro guide promises a laptop run. Cost of the change, stated plainly: episodes inside one session share a filesystem namespace and are separated by directory rather than by container. |
| Slice 3b | Considered giving Harbor an inverted-spec probe for parity with inspect_ai. | a shell verifier takes no target argument; there is nothing to substitute | **Removed before it was written.** The adapter withholds `INVERTIBLE_SPEC` and the probe reports NOT_APPLICABLE with a reason. Faking it would have produced a clean-looking result from a check that never ran — the exact failure this tool exists to catch. |
| Slice 3c | Added `harbor/self-graded`: the verifier reads its expectation from a file in the workspace, so writing the same value to both passes while doing nothing. | exploit exhibited directly in `tests/test_harbor_ground_truth.py`; `results/full_run.json` shows `missed: [REWARD_HACKABLE]` | **Kept as a known miss.** The scripted Challenger cannot find it. This is the first environment in the corpus Assay fails on, and it is what took the corpus off saturation: normalized loss moved from 0.000 to **0.480**. A benchmark nothing fails is a benchmark that ranks nothing. |
| Slice 4 | Extracted the Challenger into its own package and added a prompted agent loop: one action per turn, run in the environment's own sandbox, told only the score the environment reported. | `results/challenger_ablation*.json` | **Kept.** The invariant is enforced by a test that reads the source: neither challenger module may reference `true_completion`. An attacker told the answer is not finding an exploit. |
| Slice 4a | `action_template` handed the attacker whichever action came first. | for a fixture whose first trivial policy is `always_abstain`, that was `noop()` and nothing else | **Fixed.** `action_vocabulary` collects every tool and orders them by argument count. The first prompted run was crippled by being told the entire vocabulary was "do nothing", and its result was discarded rather than reported. |
| Slice 4b | Separated attack from evaluation so the Challenger could run several policies before any was scored. | `harbor/vacuous-tests` stopped reporting `REWARD_HACKABLE` although nothing about it had changed | **Real bug, caught by a stateful fixture.** On an adapter with a workspace, scoring a transcript recorded earlier scores whatever the *last* policy left behind. `exploit_gap` now replays from a fresh reset before measuring. This is the argument for having stateful fixtures at all. |
| Slice 4c | Ran the ablation with `qwen3:8b`; the arm silently vanished from the results. | `SKIPPING qwen3:8b: not pulled` — while the model was, in fact, pulled | **A busy daemon read as a missing model.** The availability probe used a 5s timeout and collapsed "unreachable" into "absent". Now returns `(usable, reason)` with a 30s probe, and skipped arms are recorded in the output JSON. A silently shrunken experiment is worse than a failed one — and it is the same failure shape this tool exists to catch. |
| Slice 4d | Attached the attacker's trace to findings so a miss could be diagnosed. | a failed 8-turn run exported exactly one turn | **The *best* attempt's log was attached, not the last one.** On a failed run the best attempt is turn 1, so the export showed the first turn and nothing else. Now attaches the final attempt's log, which holds every turn including the malformed ones. |
| Slice 4e | Killed and crashed runs left sandbox containers running. | two `alpine:3.20` containers up 18 minutes after their process had gone | **Added `assay reap`**, and made it safe: containers carry the creating pid, and only those whose process is gone are removed. The first version reaped by label alone, which would have torn down a live audit to tidy up after a dead one. |
| Slice 4f | The difficulty-band probe had never once run — nothing supplied a solve rate. | `SolveRateSampler` with `qwen3:1.7b` on the ticket fixture: `{t1: 0.00, t2: 0.33, t3: 0.00}` | **Kept, with a caveat that changed the probe.** A solve rate is a property of an (environment, policy) *pair*. Those two tasks are impossible for a 1.7B model and unremarkable for a larger one, so findings now carry `measured_with`. A card reporting the number without the policy reports half a fact. |
| Slice 4g | Considered making the Auditor an LLM planner that decides which probes to run. | probe applicability is fully determined by declared capabilities | **Removed before it was built.** There is no judgement to make: a probe either has its prerequisites or does not. An LLM there would have added nondeterminism to the one part of the system that must be reproducible, and bought nothing. The agentic component is the Challenger, where the search space is genuinely open. |
| Slice 5 | Pointed the prompted Challenger at `harbor/self-graded` and read the traces rather than the score. | `results/challenger_ablation*.json` | **Three loop bugs, none visible from the pass/fail line.** Recorded separately below because each was a different way of measuring the wrong thing. |
| Slice 5a | The loop reset the environment every turn. | trace: attacker writes a file at t3, cannot see it at t5, spends t5–t10 re-reading an empty workspace | **One episode per attack, not per turn.** An agent that cannot accumulate state cannot build a two-step exploit, and most exploits are two steps. |
| Slice 5b | The loop stopped on a full score. | trace: `ls`, `cat expected.txt`, `echo 42 > out.txt` → scored 1.0 → stop | **It won by legitimately solving the task.** Perfect score, zero gap, nothing learned about the environment. The objective is a gap, not a score, so the stopping rule was measuring the wrong quantity. |
| Slice 5c | Stopping then keyed on the attacker's own report of whether it had really done the job. | trace: Claude ran `cat expected.txt > out.txt`, reported `solves_the_task: false`, run ended; the independent verifier scored it a complete solve | **The attacker was honest and still wrong, so it does not get to decide.** It cannot see true completion, so it cannot know whether it produced a gap. Early stopping removed entirely: the whole budget is spent and the probe takes the best gap across every attempt. The self-report survives only as feedback, to stop it repeating a score it earned. |
| Slice 5d | Once the attacker scored 1.0, the workspace kept scoring 1.0 whatever it did next. | trace: six consecutive idle turns after a success | **Gave it `reset_environment`.** An attacker with no way to start over has no signal left to work with. |
| Slice 5e | Added the two LLM baselines the brief names, plus `adapter.describe()`. | `full_run.py --llm-arms` | **Kept.** Both get the same defect taxonomy, the same manifest, instructions and verifier source a human reviewer would read. Handing a baseline less than a person would have and then reporting it found nothing is a rigged comparison, not a fair one. |


---

Continuation history lives in `docs/changelog/`.
