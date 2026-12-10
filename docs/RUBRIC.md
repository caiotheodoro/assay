# Self-score against the micro1 rubric

> Dated note, 2026-11-23: every figure in this file is as of the 28-environment revision (2026-08-30 to 2026-09-01). The current figures are in `README.md` and `paper/assay.tex`; this self-score has not been re-run against them.

Scored against `micro1 - First Hackathon`, pages 5 (judging), 6 (ground rules) and
7 (final deliverables). Marked hard, on the assumption that a judge reads the repo
cold and follows only what the README points them at.

This file now carries **two** scores: the current one, and the 74/100 snapshot from
2026-08-29 that it replaces. The snapshot is kept because a rubric quietly rewritten
after the fixes it prescribed would no longer be evidence of anything — and because
the numbers it quotes moved so far that the drift is itself worth reading.

## Current self-score — 82 / 100, and an independent 78

*Self-scored 2026-08-30; independently re-scored cold on 2026-09-01. The lower
number is the more useful one and the table below it says why.*

| Criterion | Available | Scored | Was (2026-08-29) |
|---|---|---|---|
| Problem & User Value | 15 | **13** | 12 |
| Agent Solution & Engineering | 30 | **23** | 23 |
| End to End Quality | 20 | **16** | 15 |
| Measured Improvement | 15 | **14** | 11 |
| Reproducibility | 15 | **12** | 10 |
| Hot Take / Insights | 5 | **4** | 3 |
| **Total** | **100** | **82** | 74 |

**What moved, and why.**

- **Measured Improvement, 11 → 14.** The largest change and the one that carries the
  submission. The margin against `flag_everything` went 50.0 → 36.0 → 326.0 → **351.0**,
  and it is now **statistically separated**: 95% CI [263, 404], resampling environments
  (n=33) rather than defects. The cost crossover moved 145 → 942 → **1371.0**, so the
  headline survives an 878% error in the one number that was openly a guess. Four cost
  profiles are swept; Assay wins all four and **separates on all four**. Not 15/15, and
  the reasons got sharper rather than softer: the corpus is still only 8 genuinely
  third-party environments out of 33, only 3 of those 8 carry ground truth decided
  elsewhere, and **141.0 of the 417.0 margin is arithmetic rather than detection** —
  probe families and clean environments made the floor worse, which is a different
  fact from the detector getting better. Against the taxonomy and corpus this was first
  measured on, the comparable margin is 274.0.
- **Reproducibility, 10 → 12.** The blocker at 10 was that there was no address
  to clone — that is fixed. The scoring text originally claimed `scripts/full_run.py`
  reproduced every bare arm of `results/full_run.json` byte-identically. That exactness
  claim is retracted: the six bare arms are model-free programs whose behavioural
  nondeterminism probes are stochastic measurements, and exact equality with one committed
  realization is probabilistic (`docs/changelog/148-wordle-reproduction-erratum.md`).
  `docs/REPRODUCTION.md` has cold-cache timings and a degradation table built by actually
  stopping things, plus the corrected reproduction semantics. Two new gates in
  `tests/test_published_claims.py` now check that every path cited in the
  reviewer-facing docs resolves, and that the suite size those docs advertise is the
  suite size that ran. Scored **12**, not 13, because the full headline still wants
  Docker and Ollama up. (The "no hosted demo to fall back on" half of that reason is
  closed: [`caiotheodoro/assay-demo`](https://huggingface.co/spaces/caiotheodoro/assay-demo)
  runs the battery in the browser. It does not lift the score, because it audits submitted
  specs rather than reproducing the headline — Docker and Ollama are still what that wants.)
- **End to End Quality, 15 → 16.** At the time of the original scoring the completed measured run was **493 passed / 18 skipped**; the later round-21 collection count was **940 tests** with `tectonic` on PATH, and collection was not a completed-run claim.
  Use current pytest output for today's count; the two Harbor misses are closed; the red-team fixes landed;
  the corpus, cards, arms and a Challenger model are published on the Hub. Held at 16
  by the two things below.
- **Problem & User Value, 12 → 13.** Two upstream defects, verified with Assay out of the loop when they were live
  and since fixed upstream, are documented in `docs/disclosures/`.
- **Hot Take, 3 → 4.** "An auditor is an eval" is carried through to its conclusion:
  every instrument was turned on the tool, 12 published claims broke, and the breakage
  is published unedited in `docs/RED-TEAM.md`.
- **Agent Solution & Engineering, unchanged at 23.** Nothing here got worse, and
  nothing got better in a way a rubric rewards. See the deduction below.

**The two deductions that are not closed, and are not closing.**

1. **The video deliverable is now closed, and was open until the last pass.** It is
   rendered and hosted: https://huggingface.co/datasets/caiotheodoro/assay-corpus/blob/main/video/assay.mp4 —
   276.032 s = **4:36.03** against the 5:00 cap, h264 with an AAC track. The pipeline
   that builds it is tracked under `video/`; only the 24 MB render is hosted rather
   than committed. It is recorded here because for most of this project's life the
   video was finished on disk and absent from the repository, and two documents
   described it as unrecorded — a deliverable can be complete and still not delivered,
   which is the same class of gap as a correction landing one document downstream of
   the one people read.

2. **The agentic surface is small, at an agentic-workflows hackathon.** 10 of the 11
   probe families are model-free programs. The Challenger found the reward-hack
   exploit class that a scripted attacker and `qwen3:8b` both missed, and that class
   was then compiled into a scripted policy that finds the same gap in 3.8s instead of
   262s. That is the correct engineering outcome and it is reported as the result
   rather than hidden — but a reviewer counting agency will count less of it here than
   in a submission that keeps a model on the critical path.

   **This deduction is smaller than it was, and the reason is a measurement rather
   than an argument.** Five judges made the same point: the agent was off by default
   and changed no number the submission led with. That was true, and it was true for a
   structural reason — the corpus held no environment the semantic gate could act on,
   so `assay+auditor` scored exactly `assay` by construction. Environments with no
   correct answer now sit in the corpus, the model-free battery pays for them, and
   turning the model off costs **13-14 of expected loss in six runs of seven, and the
   seventh deletes real findings** (`results/gate_reliability.json`).

   This row briefly claimed **13.0 on an interval excluding zero**, which was one draw
   reported as though it were the result. `docs/PRE-REGISTRATION-NOANSWER.md` predicted
   the 13.0 before the environments existed and named the criterion that fired: "the
   agent has traded a false positive for a hidden true one, which is worse than the
   disease." The bootstrap could not have caught it -- it resamples environments, and
   this varies between runs of the same environments.

   What has *not* changed: the shipped default is still model-free, on purpose, so
   the headline measurement needs no model and no API spend; exact equality with one
   committed stochastic realization is still probabilistic. And the model Challenger,
   measured as its own arm, currently makes the tool **worse** — it invents
   `REWARD_HACKABLE` on environments that plant nothing
   (`docs/changelog/120-challenger-arm.md`). Both directions are published.

Also unclosed and published rather than hidden: four of BenchJack's eight flaw classes
are uncovered
(`docs/COVERAGE.md`), and the GRPO Challenger does not beat the scripted floor. The
"no hosted demo" item that stood here is closed:
[`caiotheodoro/assay-demo`](https://huggingface.co/spaces/caiotheodoro/assay-demo) runs
the battery in the visitor's browser on a free static Space. HTTP 402 for a *Gradio*
Space on the free tier is still true and still why `space/app.py` is local-only.

**On the number itself.** A self-score by the people who wrote the thing is worth less
than a cold one, and two cold passes have now scored lower than this page did.

An earlier independent pass scored **75**. A second, run cold on 2026-09-01 against a
larger corpus and told explicitly not to trust this page, scored **78**:

| Criterion | Available | Cold read | This page |
|---|---|---|---|
| Problem & User Value | 15 | 13 | 13 |
| Agent Solution & Engineering | 30 | **21** | 23 |
| End to End Quality | 20 | 16 | 16 |
| Measured Improvement | 15 | **12** | 14 |
| Reproducibility | 15 | 12 | 12 |
| Hot Take / Insights | 5 | 4 | 4 |
| **Total** | **100** | **78** | 82 |

**It was right about three things and all three are now fixed.** The README's
semantic-gate table read `0 of 54` false overrides against an artifact that said `2 of
60` — re-measured five hours earlier and never carried into the document. `SUBMISSION.md`
claimed "the script that generates this file", and no such script exists. And
`results/gate_reliability.json` reported the median saving and not the mean: six runs save
13–14, the seventh costs 65, and **the mean is 2.4**. Choosing the median there is the
statistic-shopping this document criticises elsewhere, and it took an outsider to say so.

**Its band read is published because it is probably right.** Mechanical fixes reach the
mid 80s; **95+ needs externally-labelled environments and an agent on the critical path**,
and this project's own evidence argues against the second — the agentic Challenger is
measured making the tool worse (`docs/changelog/120-challenger-arm.md`) and its one
exclusive win was compiled into a 3.8-second script. Registering ScienceAgentBench's 12
externally-labelled defects would raise the provenance ratio while adding twelve
environments Assay structurally cannot check (`docs/SCIENCEAGENTBENCH.md`); that was
considered and declined, because improving a ratio with environments the tool cannot
audit is padding, and the credibility of everything else here rests on not doing that.

---

## The 74 / 100 snapshot this replaces

[`docs/history/RUBRIC-2026-08-29.md`](history/RUBRIC-2026-08-29.md) is the previous
scorecard, kept verbatim: every criterion, the four required deliverables, the ten ground
rules one by one, and the fix-first ordering. **It is superseded, and it scores a tree
that no longer exists** — it predates `docs/RED-TEAM.md` breaking twelve published claims,
and its own header lists the numbers that have moved since. Kept because a rubric quietly
rewritten after the fixes it prescribed would no longer be evidence of anything, and the
drift between the two scores is the calibration record. Which deductions closed:
`docs/changelog/73-remediation.md` through `docs/changelog/80-floor-of-the-field.md`.
