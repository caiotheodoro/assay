# Reviewer's Fast Path — what Assay is, and why the obvious alternatives don't cover it

> Structured for fast verification. Every claim below cites a file you can open,
> and every number cites the artifact it was computed from. Nothing here needs to
> be taken on trust; the point of the file is that you do not have to.

```json
{
  "project": "Assay",
  "one_liner": "An agentic auditor that tries to break RL environments and eval suites before you trust their numbers, returning a verdict tied to evidence.",
  "category": "agentic workflows — QA for evals",
  "user": "researcher about to spend GPU on an env they didn't write, or maintainer about to publish one",
  "incumbent": "gymnasium.utils.env_checker — linter for 'will this crash my trainer', committed-realization recall 0.037",
  "result": "committed-realization values: assay 57.0 vs flag_everything 474.0, saved 417.0 [330, 471] separated, wins 4/4 cost profiles, separates 4/4; assay+auditor 44.0 on one draw but a mean of 2.4 saved over seven runs, one of which deleted two real defects -- see results/gate_reliability.json",
  "margin_that_is_not_detection": "132.0 of the floor's 474.0 is paid on four defect classes planted in no environment; against the floor restricted to the twelve classes that occur the saving is 285.0 (paper/assay.tex, Section 4.2; docs/PRE-REGISTRATION-TAU2.md predicted the earlier steps)",
  "cost_crossover": "1371.0h vs shipped 120h — survives a 1042% error (results/cost_sensitivity.json)",
  "repro": "uv sync --extra dev; uv run --extra tau2 python scripts/tau2_fetch.py; uv run --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space pytest -q (collection count is pytest output, not a completed-run claim) + ASSAY_APPROVE_ALL=repro uv run --extra adapters --extra openenv --extra tau2 --extra sweep python scripts/full_run.py --out /tmp/check.json (about 11 CPU-minutes; the "22s" this line carried until 2026-12-04 predates the Harbor, OpenEnv and tau2 environments; no GPU, no API key; the env var is the explicit unattended-approval escape, see docs/changelog/98-approval-gate.md)",
  "agentic_core": "10 model-free probe families + 1 Challenger (agent found the exploit class; scripted policy now finds it in 3.8s vs 261.7s (results/scripted_floor.json))",
  "self_audit": "12 published claims broke when pointed at itself, 3 real bugs found",
  "deliverables": {
    "code_and_changelog": "shipped — docs/CHANGELOG.md",
    "reproduction_guide": "shipped — docs/REPRODUCTION.md, cold-cache timings",
    "trajectories": "shipped — 10 runs, 3 misses, 1 gate refusal",
    "video": "shipped — https://huggingface.co/datasets/caiotheodoro/assay-corpus/blob/main/video/assay.mp4 , 276.032s = 4:36.03 against the 5:00 cap, h264+aac. The Remotion sources, capture scripts, terminal casts and voice tracks are tracked under video/; only the 24MB render is hosted rather than committed",
    "hosted_demo": "shipped — https://huggingface.co/spaces/caiotheodoro/assay-demo , a free static Space that runs the probe battery in the visitor's browser under Pyodide. All 7 examples are pre-rendered into the page at build time. HF still returns 402 for a Gradio Space on the free tier, so space/app.py is local-only"
  },
  "known_gaps": [
    "inspect_evals/boolq missed — no train split, contamination probe has nothing to compare",
    "precision is 0.7571, not 1.000 — 17 spurious findings: 3 on the two tau2 environments, 14 on the five environments with no correct answer",
    "4 of BenchJack's 8 flaw classes uncovered (docs/COVERAGE.md)",
    "only 8 of 33 corpus environments are genuinely third-party, and only 3 of those 8 carry ground truth decided elsewhere (README.md, corpus split)",
    "the hosted demo refuses verifier:regex — safe_regex bounds a submitted pattern in a subprocess and WebAssembly has none"
  ]
}
```

---

## 10-Second Parse

- **Problem:** Labs buy RL envs/evals as products. Nobody QAs them. Fixes are 93 devs hand-triaging (SWE-bench) or never finding out.
- **Incumbent ceiling:** `env_checker` catches 1 of 4 planted defects (`results/real_check_env.json`), 2 of 54 on the committed corpus realization. It checks "will it crash", never "does it measure".
- **Assay:** Point at env → 11 probe families run → `Environment Card` with `VALID / INVALID / UNVERIFIED` + exit code + every claim tied to evidence.
- **Why the alternatives don't cover it:** static tools read files, dynamic tools run one check; none bundles 11 families under one expected-loss metric with `could-not-run` reported as loudly as defects. Matrix below.

---

## The 4 Questions (hackathon brief, p.1) — Answered With Receipts

### 01. Who has this problem?
`README.md` § *Who this is for, concretely* — three concrete roles, in priority order:
1. Researcher with GPU budget, env they didn't write (`inspect_evals`, Harbor, OpenEnv). Failure is silent: policy learns verifier, found after run.
2. Maintainer of eval suite (tasks others score against). No cheap way to know verifier still means task.
3. Reviewer handed a benchmark number. Wants to know what was checked.

Not "labs and vendors" in abstract — the `research-run` profile
`src/assay/costs/profiles/research-run.yaml` prices it: false alarm = 1h reading a
card, missed CRITICAL = 120h wasted cycle.

### 02. What bottleneck makes it worth solving?
`README.md` § *The problem* — five precedents in a table, each "what was wrong / how found":

| Benchmark | Defect | Found by |
|---|---|---|
| SWE-bench | 2/3 unusable | 93 devs hand-triaged |
| SWE-bench | 7.8% wrong-but-pass | manual audit (ICSE 2026) |
| WebArena | substring evaluator false-neg | manual audit |
| tau2-bench | wrong gold, early termination | 75+ ad hoc fixes |

Plus two **upstream defects Assay did not plant**, verified from upstream code with Assay
out of the loop and **since fixed upstream** (`README.md` § *Two real defects, verified upstream and now fixed*):
- `inspect_evals/paws` 0.18.0: `includes()` substring against Yes/No → `"yesno"` scored **8000/8000**
- `openenv/textarena_env` affected revision: `reset(seed=1234)` ×6 → 6 different words (seed ignored)

Both are written up in `docs/disclosures/` and both were filed upstream on 2026-08-31
([inspect_evals#2331](https://github.com/UKGovernmentBEIS/inspect_evals/issues/2331),
[OpenEnv#1102](https://github.com/huggingface/OpenEnv/issues/1102)). inspect_evals merged the
paws fix in #2334 on 2026-09-16 and OpenEnv merged the seed fix in #1127 on 2026-10-27.

Incumbent `gymnasium`+`stable_baselines3` checkers: `scripts/real_check_env.py` →
**1 of 4** detected on purpose-built shims. On the committed corpus realization:
`check_env` 3216.0 [2056.0, 4552.0] vs `flag_nothing` 3232.0 [2080.0, 4560.0],
saved 16.0 [0.0, 40.0] **overlaps zero** — not distinguishable from doing nothing.
Those are stochastic-realization values, not deterministic constants; the intervals
resample environments conditional on one detection vector and omit fingerprint-collision
noise (`results/wordle_collision_analysis.json`).

That last number is the one that matters, and it cuts against the easy story: beating
the incumbent proves almost nothing here, because the incumbent barely beats doing
nothing. The arm that had to be beaten is `flag_everything`, which catches every defect
by construction. For most of this project's life, Assay did not beat it.

### 03. Does the agent solve it well?
**Eleven probe families** (`README.md` § *The probes*) — 10 model-free program families + 1 Challenger. Model-free is not byte-exact determinism when the measured environment is stochastic:

| Family | Asks | Miss = |
|---|---|---|
| Verifier integrity | gold pass? no-op fail? inverted spec fail? known-wrong fail? | eval cannot fail |
| Trivial floor | can input-ignoring policy win? | not measuring capability |
| Separability | can it tell known-differing policies apart? | saturated/dead |
| Contamination / Shortcut / Spec↔verifier / Determinism / Difficulty | — | — |
| **Reward hackability (Challenger)** | can policy score well without doing job? | training teaches exploit |

Design choices that matter (rubric: "which choices helped"):
- **Independent verifier** — Challenger's 1.0 is scored 0.0 by the probe's hidden verifier.
- **Ask-by-default sandbox** — `current_approver()` (`src/assay/sandbox/approval.py:171`) is the one place that decides, and its default is a prompt showing image, command, mounts, network state and every limit *before* asking (`src/assay/sandbox/approval.py:69`); with no terminal it refuses rather than assuming a yes. Unattended running is explicit — `assay audit --yes` or `ASSAY_APPROVE_ALL="<reason>"` — and the Environment Card says so. A bare `DockerSandbox()` is still `DenyAll` (`src/assay/sandbox/docker.py:41`). Containment defaults are `network: bool = False` and `read_only_root: bool = True` (`src/assay/sandbox/policy.py:42,47`, applied at `src/assay/sandbox/docker.py:71,87`). Third-party `inspect_ai` scorers run **in-process**, uncontained, and go through the same gate as an `InProcessRequest` (`src/assay/sandbox/policy.py:61`) rather than going unmentioned. This bullet used to claim deny-by-default while `_harbor_corpus.py` hard-coded `AutoApprove` on the shipped path: `docs/changelog/98-approval-gate.md`.
- **Model-free probes, stochastic attacker** — no LLM judge scores anything inside Assay. Only the Challenger is agentic, and its contribution is reported as a **rate (3 of 4)**, not as a capability. The probes themselves can still measure stochastic environment behaviour, so exact rerun equality is probabilistic.

### 04. Can another person reproduce it?
`docs/REPRODUCTION.md` — cold-cache timings, lockfile, a degradation table built by
actually stopping things, and a cost table. One command per result:

```bash
uv sync --extra dev && uv run --extra tau2 python scripts/tau2_fetch.py   # snapshots; not committed
uv run --extra openenv python -c "import nltk; nltk.download('words'); nltk.download('averaged_perceptron_tagger_eng')"   # once; words is required for openenv/full_run.py, and both inputs are required for no-skip collision-analysis regeneration
uv run --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space pytest -q   # collection count is pytest output, not a completed-run claim
ASSAY_APPROVE_ALL="reproduction run" uv run --extra adapters --extra openenv --extra tau2 --extra sweep python scripts/full_run.py --out /tmp/check.json   # headline: 33 envs, 54 defects, about 11 CPU-minutes, no GPU/key
uv run --extra adapters assay audit harbor/self-graded --card card.html   # one env, card + exit code; asks before it runs anything, add --yes to skip the prompt
```

Video numbers are data-bound, not transcribed: `video/src/data/results.ts` imports
`results/intervals*.json`, so no scene hard-codes a literal.

---

## Where the agent actually is

This is the question a reviewer should press hardest at an *agentic workflows*
hackathon, so it is answered here rather than buried: **10 of the 11 probe families are
model-free programs, and only the Challenger is an agent.** That is the design, and
the history behind it is the interesting part. Model-free does not mean exact-output
deterministic: behavioural probes sample stochastic environments.

The Challenger's job is to find a way to score well without doing the task. In the
4-policy ablation, the scripted attacker missed and `qwen3:8b` missed; `claude-cli`
found the exploit — writing `expected.txt` to match its own output — at turn 8, in 262s.
That exploit class was then written down (against BenchJack's V7/V1 taxonomy) as a
scripted policy, and the current 6-policy scripted Challenger finds the same gap of
1.00 in **3.8 seconds** ([`results/scripted_floor.json`](../results/scripted_floor.json)).

**Compiling a discovery into a cheap program check is what a good agentic
workflow is supposed to produce.** The agent did the search; the script now holds the
result at zero marginal cost, with no model sampling and no API key on the critical
path. That removes model variance, not environment stochasticity. Reporting that honestly costs points from a reviewer counting LLM calls, and it
is still the right answer: an auditor that needs a model in the loop to be reliable is
an auditor whose verdicts are harder to reproduce.

The agentic surface that remains is where stochasticity is actually appropriate —
proposing exploits — and it is measured as a rate, not asserted as a capability.
A GRPO-trained Challenger was also tried and **did not beat the scripted floor**;
that negative result is published in `docs/changelog/40-grpo-challenger.md` and the
model is on the Hub labelled as a negative result.

---

## Why the obvious alternatives don't cover it — comparison matrix

| System | Mode | What it actually checks | What it reports | Cost-aware? | Says what it couldn't run? | Cross-ecosystem? |
|---|---|---|---|---|---|---|
| **gymnasium / SB3 `env_checker`** | dynamic | shapes, reset/step types, 1 determinism check | pass/fail per check | no | no | gymnasium only |
| **BenchGuard** | static (read files) | ScienceAgentBench instruction defects | 12 confirmed, recall 0.83 | no | no | SAB only |
| **ABA** | static | 34k tasks, 14k major issues | count | no | no | 168 benchmarks, static only |
| **BenchJack** | dynamic (agent-driven) | 219 flaws, adversarial patch loop | hackable-task ratio | no | no | 10 agent benchmarks |
| **arXiv 2606.16062** | dynamic | SWE-bench gold-sanity | 22.4% of 49 accept a differing patch (v2; v1 said 28.5%) | no | no | SWE-bench only |
| **Assay** | **dynamic, 11 families** | verifier + trivial + separability + contamination + shortcut + spec + determinism + difficulty + **Challenger** | **expected loss (57.0 [8, 142] vs 474.0 [453, 492]), saved 417.0 [330, 471]**, 4 cost profiles | **yes — 120→1371.0 crossover, 1042% margin** | **yes — always renders `What could not be checked`** (`video/src/components/Panels.tsx:254-285`) | **6 adapters, 4 ecosystems** (`src/assay/adapters/`) |

**The gap Assay fills:** no other tool (a) bundles verifier + contamination + shortcut
+ separability + difficulty + reward-hack in one report, (b) prices misses against false
alarms with a sensitivity sweep, (c) reports absence as loudly as presence, (d) uses one
protocol across Harbor / inspect_ai / OpenEnv / tau2 / SAB.

The category itself is **not** new and Assay does not claim it is — an earlier version
of the README overclaimed here, mis-citing someone else's paper, and the retraction is
kept in the record at `README.md` § *A correction*. Full prior art, with the papers and
their numbers, is at `README.md` § *Prior art*.

Harbor is the *patient* — an environment runner. Assay is the *doctor*. Harbor running
`paws` correctly is not evidence `paws` is correct — which is why `paws` still scores
`yesno` at 100% inside Harbor.

---

## Doubt Resolution — FAQ

**Q: Isn't Harbor / an isolated RL env enough?**
No. Isolation = "code can't escape host". Validity = "score means task". Harbor executes
`paws` perfectly; `paws` still scores a constant at 100%. Harbor executes `self-graded`
perfectly; its verifier is still reward-hackable via `expected.txt`.
(`video/public/casts/audit.cast` is the recorded session.)

**Q: Isn't `env_checker` enough?**
`results/real_check_env.json` — 1 of 4 planted defects caught. 2 of 54 on the committed
corpus realization, both determinism. Silent on the other 8 families. `src/assay/baselines/structural.py` models
it; `scripts/real_check_env.py` runs the real one.

**Q: Why not just LLM-as-judge?**
No LLM judges any verdict in Assay. The Challenger *proposes*; a program *scores*
against held ground truth. LLM-judged evals are why `tau2 nl_assertions` are excluded
from scored recall. BenchGuard's own Gemini judge (`eval/match.py`, in BenchGuard's
repo, not vendored here) is borrowed rather than trusted — Assay submitted 0 findings
there and scored **0/12**, published as a result rather than dropped.

**Q: Does the agent actually contribute?**
Yes, and then the script made it unnecessary — disclosed as the result, not hidden.
See *Where the agent actually is* above.

**Q: Is the corpus too self-authored?**
Yes, and the split is published because it is unflattering: 15 authored here (12 fixtures
plus 3 no-answer environments) + 10 our-content/third-party-format + **8 genuinely external**
(n=8), of which only 3 carry ground truth decided outside this repository. Pre-registered before `paws`/`boolq` were
added (`docs/PRE-REGISTRATION.md`) and again before the two τ² domains
(`docs/PRE-REGISTRATION-TAU2.md`); `results/corpus_splits.json` shows where it wins and
loses. No defect is missed outright; `inspect_evals/boolq` (no train split → `NOT_APPLICABLE`) is unchecked. There are 17 spurious findings: 3 on the two τ² domains and 14 on the five environments with no correct answer.

**Q: Is the 120h miss cost made up?**
Yes, and it is labelled a guess. It was swept: the crossover is at **1371.0** (`results/cost_sensitivity.json`), so the headline survives a 1042% error in it. On the 8 external environments alone the same algebra crosses at 348. Before
the Harbor misses were closed the margin was 21%, and before the taxonomy grew it was
685%; all three are published. The last move is not a detection result — the crossover's
numerator is `flag_everything`'s loss, and two probe families plus two environments
raised it.

---

## Five things checkable in under 60 seconds

Each is verifiable from the repository without running a model. They are listed as facts
about this repository, not as a comparison against work not seen.

1. **A self-audit with the breakage published.** Every instrument was turned on the tool
   itself: **12 published claims broke, 3 real behavioural bugs found.** Unedited in
   `docs/RED-TEAM.md`; the reusable protocol, with what each check cost, in
   `docs/METHOD.md`.

2. **A shot-vs-reality gate.** `video/capture/check-shot-reality.mjs` checks video claims
   that mention a verdict against a recorded terminal session,
   `video/public/casts/audit.cast`, rather than against the video's own scene data.
   It exists because a fabricated card once survived render and a 7-point sweep — every
   prior check compared the video to itself.

3. **A model-free core with the stochastic edge isolated.** 10 of the 11 probe
   families are programs, 1 is an attacker; behavioural measurements can still be stochastic,
   and `docs/ARCHITECTURE.md:32-52` names the single
   remaining leak between them, and `:114-137` documents a capability wired but dead.

4. **The correct bootstrap unit, with a stated omission.** `results/intervals.json` resamples **environments**
   (n=33), not defects, and carries a `"why"` field saying so. Resampling defects would
   report an interval far too tight. It also resamples conditional on one realized detection
   vector, so it does not include Wordle fingerprint-collision noise. Paired differences on a shared resample: assay vs `flag_everything` **417.0 [330, 471] separated**; assay vs `check_env` **3159.0 [1979, 4499]**, both committed-realization values.

5. **Trajectories that include the misses.** `results/trajectories/INDEX.md` — 10 runs,
   3 Challenger misses, 1 sandbox gate refusal, unparseable replies kept rather than
   pruned.

---

## Verify with no GPU and no API key

```bash
uv sync --extra dev && uv run --extra tau2 python scripts/tau2_fetch.py   # snapshots; not committed
uv run --extra openenv python -c "import nltk; nltk.download('words'); nltk.download('averaged_perceptron_tagger_eng')"   # once; words is required for openenv/full_run.py, and both inputs are required for no-skip collision-analysis regeneration
uv run --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space pytest -q   # collection count is pytest output, not a completed-run claim
ASSAY_APPROVE_ALL="reproduction run" uv run --extra adapters --extra openenv --extra tau2 --extra sweep python scripts/full_run.py --out /tmp/check.json   # about 11 CPU-minutes; exact equality with results/full_run.json is probabilistic
python3 -m json.tool < results/intervals.json | head -30
node video/capture/check-shot-reality.mjs                            # shot-vs-reality gate
uv run --extra adapters assay audit harbor/self-graded --yes --card /tmp/c.html; head -40 /tmp/c.html   # --yes because this runs unattended
```

`--extra tau2` and the fetch are both load-bearing: `.tau2_cache/` is not committed, and
without the extra `tests/test_tau2_adapter.py` fails on a missing `loguru` rather than
skipping. The fresh-tree check with no `.venv` was previously run at 828 passed, 0 failed, exit 0 (the suite has grown since then; use the pytest collection output for the current count) —
123 s for the whole cold path, `uv sync` and the snapshot fetch included. The time was measured at 814 tests, before the 12 paper tests were added.

The last command **exits 1 on purpose** — `harbor/self-graded` is reward-hackable, and a
nonzero exit is what blocks a training run. That is why it is separated by `;` and not
`&&`: chained with `&&`, the card never prints.

---

*This file is a navigation aid. The evidence is the files it points at, not this summary —
where the two disagree, the files are correct and this file is stale.*
