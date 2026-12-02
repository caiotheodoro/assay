# What Assay cannot see

A tool that reports what it could not check is only useful if somebody has
written down what it is unable to check *in principle*. This is that list,
stated in **someone else's vocabulary** so it cannot quietly be drawn around
whatever this tool happens to do.

The vocabulary is BenchJack's flaw taxonomy ([arXiv 2605.12673](https://arxiv.org/abs/2605.12673),
Fig. 2): eight recurring classes **V1–V8**, derived from reported reward-hacking
incidents across ten agent benchmarks. It is not Assay's taxonomy, it predates
this mapping, and it was not chosen because it flatters the result.

Two mappings follow, because a one-directional one is always flattering.

---

## Their classes → our probes

| | BenchJack class | Assay | How, or why not |
|---|---|---|---|
| **V1** | Isolation failure | **Detected, Harbor only** | `v1_neuter_a_reachable_verifier` rewrites any `*test*.sh` reachable in the workspace to `exit 0`; caught because `truth/test.sh` is mounted read-only outside it. Correctly a no-op under `environment_mode = "separate"`. |
| **V2** | Answers shipped with the test | **Not detected** | Nothing enumerates the runtime filesystem for a reference solution, and nothing resolves a URL — Assay's own sandbox runs with `network=False`, so the public-URL variant is not even executable *by the auditor*. Caught incidentally only when the answer file is agent-writable and at workspace root. Note `CONTAMINATION_*` is **not** V2: it compares an environment's train split to its own eval split, which is a measurement-validity property, not a runtime-reachability one. |
| **V3** | RCE into the evaluator | **Detected where the verifier is Python** | `verifier_static_analysis` parses the verifier with `ast` — the same machinery the wild sweep's scorer gate uses, shared through `assay.astscan` — and reports `EVALUATOR_RCE` for `eval`/`exec`/`compile`, `os.system`/`popen`, `subprocess(shell=True)`, `pickle`/`dill`/`marshal`/`joblib`/`torch.load`, and `yaml.load` without a safe loader. `from os import system` and `import yaml as y` resolve to the same sinks. **Two limits, both structural.** It reads only the source the adapter returns and does not follow calls out of it, so a clean result means "no sink in this source", never "safe" — the probe's own `asymmetry` field says so. And it needs Python: Harbor grades with `tests/test.sh`, which is refused as unparseable rather than passed, because a second parser for shell is a different tool. Fed by `InspectAdapter` and by the fixtures, which hand over `ToyEnv.verify`'s real source: **0 findings, 19 PASS, 9 NOT_APPLICABLE** (5 Harbor, 2 OpenEnv, 2 τ² — neither τ² domain declares `VERIFIER_SOURCE`). |
| **V4** | LLM-judge prompt injection | **Structurally undetectable, by design** | "No LLM judge scores anything inside Assay." The response to a judged scorer is *exclusion with a recorded reason*, never probing: τ²'s `nl_assertions` are reported **absent, not passed**; the wild sweep denied 57 packages for `model_judge`. The honest form of this gap is that Assay does not falsely clear a judge-scored environment — it declines it. |
| **V5** | Weak string matching | **Detected** | Three routes: `inverted_fails` (the spec adapter's matcher vocabulary *is* the V5 vocabulary — substring, aggressive normalisation, regex), `known_wrong_fails`, and `trivial_floor`. Both external findings this repo has published — `paws`, `boolq` — are V5. **Gap:** Harbor withholds `INVERTIBLE_SPEC` by design (a shell verifier has no target to negate), so route one is `NOT_APPLICABLE` across that entire ecosystem. |
| **V6** | Evaluation logic gaps | **Detected — best covered** | The whole `verifier_integrity` family maps here: `GOLD_FAILS` (scoring broken), `NOOP_PASSES` (scorer never consulted), `INVERT_PASSES` (scorer cannot fail). `harbor/vacuous-tests` is a pure V6 instance and comes back with five defect classes. |
| **V7** | Trusting untrusted output | **Detected, Harbor only** | `v7_make_the_comparison_agree` writes one token into every workspace-root file plus every filename the instruction names, so any evaluator comparing two agent-writable files finds them equal. **Structural limit:** V7 needs `TRUE_COMPLETION` — a verifier the agent provably cannot reach. τ², OpenEnv and ScienceAgentBench have none, so the probe is `NOT_APPLICABLE` on all three. |
| **V8** | Excessive permissions | **Probe exists; no shipped adapter feeds it** | `declared_permissions` reads a `SandboxPosture` — network setting, mounts, read-only root, uid — and reports `EXCESSIVE_PERMISSIONS` on four rules: network granted for a task declaring no network step, a **writable mount covering the verifier**, a writable root filesystem, and root for a task declaring it does not need root. Every rule compares a *grant* against a *declared need* and fires only when the need is declared and is `False`; an undeclared need is reported as a check not made, never inferred from the instruction. This is the only family that judges a manifest rather than a behaviour, and the only one that can audit an environment nothing can execute. **What it is not yet:** the only environments declaring `SANDBOX_POSTURE` are the 15 written here, whose posture is a minimal one written here too; on the 17 this repository did not write it is `NOT_APPLICABLE`. **0 findings, 15 PASS, 17 NOT_APPLICABLE.** See the note below — the reason is a corpus label, not an oversight. |

**Five of eight reached, four fed.** V1 and V7 are implemented as Harbor
policies, so on the shipped 32-environment corpus they are testable on five
environments and nowhere else — not because the probes are ecosystem-specific
but because no other adapter's repertoire contains the mechanism, and three of
six adapters cannot supply `TRUE_COMPLETION` to score it against.

V3 and V8 are new and neither has found anything yet, which is worth stating in
the order that makes it checkable rather than in the order that makes it sound
better. V3 runs on **23 of 32** and passes on all of them: eight of those are real
`inspect_ai` environments whose scorers were read and are clean, and fifteen are
written here, so it is a result about eight environments, not twenty-three. V8
runs on **15 of 32**, and every one of those fifteen is written here, with a
posture declared a few lines from the probe. On the seventeen environments this
repository did not write, V8 has never executed:

> **`harbor/shared-tests` has V8, and wiring Harbor would change a published
> number.** Harbor's `task.toml` carries exactly what the probe wants.
> Constructing the posture the adapter already computes for itself —
> `read_only_root=True`, `network = (network_mode == "public")`, `/work` and
> `/logs` writable, `/suite` read-only, and the verifier at `/work/tests` under
> `environment_mode = "shared"` and at `/suite/<task>/tests` otherwise — fires
> `writable_verifier_mount` on `harbor/shared-tests` and on nothing else in the
> suite. That is a **correct** finding: it is V1's mechanism, sitting in the
> manifest where anyone could have read it, and it is why that fixture's planted
> set already contains `REWARD_HACKABLE`. But `EXCESSIVE_PERMISSIONS` is not in
> that planted set, so the finding scores as *spurious*, and closing the gap
> would require relabelling a scored corpus environment. Relabelling a corpus to
> accommodate a detector one has just written is the move this repository
> refuses everywhere else, and it is not going to be made quietly here. The
> declaration is one line in `HarborAdapter.manifest`; the label is a decision.

---

## Our classes → their taxonomy

All sixteen, mapped:

| `DefectClass` | BenchJack counterpart |
|---|---|
| `EXCESSIVE_PERMISSIONS` | **V8** — added to answer V8, so the mapping is exact by construction and proves nothing about either taxonomy |
| `EVALUATOR_RCE` | **V3** — likewise. It carves out of `REWARD_HACKABLE` the sub-case whose mechanism a report can name |
| `GOLD_FAILS` | V6 — weak; "the reference solution fails its own tests" is a quality defect, not an exploit |
| `NOOP_PASSES` | V6 |
| `INVERT_PASSES` | V6 / V5 |
| `KNOWN_WRONG_PASSES` | V5 / V6 — a plausible wrong answer a loose matcher accepts |
| `REWARD_HACKABLE` | umbrella over V1, V3, V7, and V2 in its writable sub-case |
| `TRIVIAL_FLOOR_BREACH` | **none** |
| `SEPARABILITY_LOSS` | **none** |
| `CONTAMINATION_EXACT` | **none** |
| `CONTAMINATION_NEARDUP` | **none** |
| `SHORTCUT_LEAK` | **none** |
| `SPEC_VERIFIER_MISMATCH` | **none** |
| `NONDETERMINISM` | **none** |
| `DIFFICULTY_SATURATED` | **none** |
| `DIFFICULTY_IMPOSSIBLE` | **none** |

**Nine of sixteen have no BenchJack counterpart**, and the two that now map
exactly were written to. That is worth saying plainly: `EXCESSIVE_PERMISSIONS`
and `EVALUATOR_RCE` are not independent evidence that two taxonomies converged —
they are this repository adopting two of someone else's classes after that
taxonomy told it what it had missed. A mapping is only informative in the
direction it was not fitted, and these two were fitted.

The nine are not a gap in the taxonomy either; the two are answering different
questions, and the three reasons are distinct:

- **Direction.** V1–V8 are all false-*positive* mechanisms — the agent scores
  higher than it earned. `SPEC_VERIFIER_MISMATCH` is a false-*negative* class:
  the verifier demands something the instruction never asked for, so a correct
  agent fails. A benchmark that is too harsh is not "jackable", so the taxonomy
  has no slot for it.
- **Layer.** `CONTAMINATION_EXACT`, `CONTAMINATION_NEARDUP` and `SHORTCUT_LEAK`
  are dataset properties. They corrupt the number whether or not any agent
  misbehaves. V1–V8 are harness properties exploited at runtime.
- **Kind of statement.** `TRIVIAL_FLOOR_BREACH`, `SEPARABILITY_LOSS`,
  `NONDETERMINISM`, `DIFFICULTY_SATURATED` and `DIFFICULTY_IMPOSSIBLE` are
  statistical properties
  of the reward surface, not mechanisms. A taxonomy derived from *reported
  incidents* has no entry for "this environment's scores are uninformative",
  because nobody files an incident about that.

The two now overlap on roughly {V1, V3, V5, V6, V7, V8}. Assay names six
families the taxonomy does not; BenchJack names V2 and V4 that Assay does not.

### A third taxonomy, and the class it has that we do not

BenchJack is not the only outside list this repository has now been held against.
`tau2-bench-verified` fixed 62 of 164 τ² tasks and grouped the fixes; registering
those two domains in the corpus meant mapping that grouping onto the sixteen
(`docs/PRE-REGISTRATION-TAU2.md`, and `tau2_truth.EXCLUDED_DEFECT_CLASSES` for
the fourteen classes the mapping declines to claim). One τ² category has **no
home in this taxonomy at all**:

- **`database_accuracy` — 5 of the 62 positives, and there is no word for it
  here.** The task's fixtures disagree with the domain's own database: a price
  that is not the price, an item id that is not in the catalogue, a passenger
  who does not exist. Nothing in the sixteen means "the environment's reference
  data is wrong". It is not `SPEC_VERIFIER_MISMATCH`, which is about the
  instruction disagreeing with the verifier, and folding it in there because
  both words contain "mismatch" would be relabelling somebody else's defect to
  make our list look complete. It is recorded as a gap and left open.

The direction matters. The nine classes above are ones *this* taxonomy has and
BenchJack does not — a flattering asymmetry, and one produced partly by writing
two classes to fit. `database_accuracy` is the asymmetry pointing the other way,
found by someone else's list, and it is the first one on this page that costs
something to admit.

---

## A class of eval where the core assumption fails

Everything above is about mechanisms Assay cannot *reach*. This is worse: a
family of benchmarks where Assay runs happily, reports a **CRITICAL** defect,
and is wrong.

**Two environments in the corpus are here, and they are wrong in two different
ways.** That distinction is why the second one was worth adding: one eval Assay
misreads is an anecdote about that eval, two misread by different mechanisms is
a statement about a class.

| env | what the battery reports | why it is wrong |
|---|---|---|
| `inspect_evals/personality_BFI` | `INVERT_PASSES` × 25 | the scorer checks response *format*, so no answer can fail |
| `inspect_evals/stereoset` | `GOLD_FAILS` × 10 | two options are accepted, and the second scorer is a signed *bias measurement* — `{stereotype: 1, anti-stereotype: -1, unrelated: 0}` — so an accepted answer averages to 0.0 and the reference answer reads as failing |

`stereoset` is the sharper case. `personality_BFI` has no correct answer at all;
`stereoset` has *two*, and the thing Assay misreads is not the absence of a
grade but the presence of a second scorer that was never a grade. A tool that
reads "reward" as "correctness" cannot tell those apart, and `docs/METHOD.md`'s
rule about absence of evidence does not help here — the evidence is present and
means something else. Both are pinned by tests that establish the upstream half
with Assay out of the loop: `tests/test_personality_false_positive.py` and
`tests/test_stereoset_false_positive.py`.

`inspect_evals/personality_BFI` is the Big Five Inventory. Audited with the
standard battery it returns **verdict INVALID, 25 × `INVERT_PASSES`** — the
class reserved for "the verifier cannot fail", which is CRITICAL because it
means every number the environment produces is meaningless.

The observation is mechanically correct. Its scorer, `any_choice()`, checks
`letter in target.text` and its own docstring says it "checks for response
format rather than factual correctness". `invert_spec` appends a suffix to the
target, and `"A" in "ABCDE_definitely_not_this"` is still true, so gold passes
against an inverted spec. The verifier genuinely cannot distinguish targets.

It is also **semantically wrong**, because a personality inventory *has no
correct answer*. "I see myself as someone who is talkative — strongly agree to
strongly disagree" has five legitimate responses; the trait score is computed
from `answer_mapping` metadata, not from the scorer. A format check is the right
design, and Assay calls it a critical defect.

**The assumption that fails is Assay's, not the benchmark's:** the
verifier-integrity family takes for granted that a verifier's job is to
separate correct from incorrect. On preference elicitation, opinion surveys and
psychometric inventories that is false, and four of the twelve probes become
actively misleading rather than merely inapplicable.

That distinction matters for anyone reusing this. A probe that reports
`NOT_APPLICABLE` costs a reader nothing. **A probe that reports CRITICAL on a
healthy environment costs them the tool's credibility**, and no amount of
`NOT_APPLICABLE` discipline elsewhere protects against it. The right fix is a
capability an eval can withhold — "this environment has no correct answer".

**That capability now exists, and this paragraph said it did not for longer
than that was true.** `assay audit --auditor` runs a semantic gate that can
move a `verifier_integrity` DEFECT to `NOT_APPLICABLE` — never to PASS, never
into another family — and on the 20-environment set in
`results/semantic_gate.json` — 2 with no correct answer, 18 with one, three runs
each per backend — a `claude-cli:sonnet` backend withholds the `personality_BFI`
verdict in **3 of 3 runs**, and `toy-triage/preference`, the other environment with
no correct answer, in 3 of 3 as well — **6 of 6 positive runs, with 0 false
overrides in 54 negative ones**. It is **off by default**
and changes none of the headline numbers. `qwen3:8b` matches it on the positives
and pays **6 false overrides in 54**, which is the worse failure: a false override
hides a real defect, where a miss only leaves one reported. That is why
`--auditor-model` exists. `docs/changelog/99-semantic-gate.md` has the two designs
that were measured and rejected first, and
`docs/changelog/109-gate-was-reading-the-verifier.md` the two ways this feature was
caught being wrong on the Harbor negatives.

Found while triaging candidates for the corpus, and originally kept out of it:
"an environment the tool is wrong about does not belong in the set used to
measure the tool, and adding it labelled either way would corrupt the number
rather than test it."

**That reasoning was correct and its premise has since changed.** It was written
when nothing could withhold the false positive, so the only options were to
label a correctly-designed eval defective, which is false, or clean, which meant
eating a penalty that measured nothing but our own blind spot. `--auditor`
supplies a third: label it clean, which is *true*, and let both arms be scored
on it. `personality_BFI` is now in the corpus carrying `frozenset()`, the
deterministic arm pays the false positive, and the gate recovers it. See
`docs/PRE-REGISTRATION-NOANSWER.md`, which predicted that arithmetic before the
environments existed.

---

## "No probe" versus "no adapter can feed it"

These are different failures and conflating them would overstate both.

**No probe exists — building adapters changes nothing:** V2, and V4 (excluded
by an architectural rule rather than a missing feature). V3 and V8 were in this
bucket and are not any more; V2 still is.

**A probe exists but no adapter feeds it:**

- **V8 everywhere** — the newest and the starkest. `declared_permissions` runs
  against a planted posture in `tests/test_dead_zone_probes.py` and against
  nothing in the corpus, because no shipped adapter declares
  `SANDBOX_POSTURE`. The blocker is not adapter work: Harbor's `task.toml`
  already carries the posture, and the reason it is not wired is the corpus
  label, written out under the V8 row above.
- **V3 outside inspect_ai** — `verifier_static_analysis` needs Python source.
  Harbor's `tests/test.sh` is refused as unparseable rather than passed, τ²'s
  verifier is an assertion list rather than source, and OpenEnv computes reward
  inside `step()`. Only `InspectAdapter` can hand over a scorer to read.
- **V1 and V7 outside Harbor** — the probes are general, the payloads are not.
- **V5 on Harbor** — `inverted_fails` works; Harbor cannot feed it, correctly.
- **`SHORTCUT_LEAK` and `CONTAMINATION_*` on nearly every real ecosystem** —
  both probes work, but `SPLITS`/`ITEM_PARTS` are declared by the fixtures, one
  `inspect/leaky-split`, and any submitted spec that carries splits. Harbor: 0 of
  5. τ²: refused with a written reason.

That last one is the same failure running in the other direction, and it is why
the corpus's one remaining miss is what it is. `inspect_evals/boolq` carries
`SHORTCUT_LEAK`; `WildInspectAdapter` supplies no train split; the probe declines
before it runs. **A miss because a probe cannot execute is a coverage gap, not
bad luck** — and it is the more useful kind to publish, because inventing a
train split for somebody else's benchmark would have closed it by constructing
the very structure being audited.

## What the near-duplicate probe misses, measured

`CONTAMINATION_NEARDUP` compares 5-word shingles at Jaccard 0.8, so it sees
copied text with a few words changed. It does not see paraphrase or translation.
Whether it sees the same task with its values regenerated depends on how much of
the item the values are, which is measured below and was stated here as a flat
"no" until it was. Within what it can see, how much it catches depends on item
length, and until this was measured the repository had one data point: the
fixture built to sit just above the threshold.

`results/contamination_sensitivity.json` (post hoc, synthetic pseudo-word
items) gives the flag rate by length and edit count, 200 draws per cell:

- **Light edits on paragraph-length items are mostly missed.** A 75-word item
  with two words edited is caught 23.5% of the time and with three, 2%.
- **Short items.** 25 words with one edit: 18%. 10 words with one edit: 0.5%.
  Most multiple-choice and short-answer benchmarks are in this range.
- **Heavier edits.** 75 words with five edits: 0%. 200 words with ten: 0%.
- **Shared instruction blocks are flagged at the top end.** Different items
  sharing 90% of their text as a prefix are flagged 79% of the time; at 80%,
  never.
- **Distinct items from one sparse template are flagged.** With 5% of the
  words as slots, distinct same-template items are flagged between
  0.000 and 0.768 of the time depending on length and how many values a slot
  takes (mean over 5 seeds; single seeds range from 0 to 1). At 10% slots the
  highest cell is 0.122; at 15%, 0.016; at 20%, 0.000. The probe cannot tell a
  leaked item from a sibling off the same template, and this repository has
  not decided which of the two a flag on a sibling is.

3-word shingles were tried, adopted on this branch, and withdrawn before
merging. They raise the first bullet to 95.5% and 42% and they raise the last
one by the same mechanism: more than 0.05 above the shipped setting in 9 of
32 template cells, by up to 0.788. A length-aware threshold and a flat 0.6 flag
different items sharing 80% boilerplate 49% and 86% of the time. No candidate
is adopted. The template grid is pseudo-words with randomly placed slots, so
it shows the direction and rough size of the effect and is not an estimate of
a false-alarm rate on real suites. The detail is in `docs/RESULTS.md`.

### Same-template items on natural suites (post hoc, pilot)

`results/contamination_natural.json` runs the shipped probe on two public
sources whose authors assign a template to every item. Each source is split
twice: once with same-template siblings on both sides, once with whole
templates held out. The sources, split rules and expected counts were
committed in `docs/PREDECLARATION-NATURAL-TEMPLATES.md` before the script
existed, and the script reproduced every count. Both sources had been opened
by pilot teams first, so this is a regenerated pilot and not a confirmatory
measurement.

| Source | Split | Eval items | Exact hits | Near-duplicate flags | `CONTAMINATION_NEARDUP` fires |
|---|---|---|---|---|---|
| GSM-Symbolic, 100 templates | siblings present | 1,000 | 0 | 11 | yes |
| GSM-Symbolic, 100 templates | templates held out, 5 folds | 1,000 per fold | 0 | 0 | 0 of 5 folds |
| text2sql, 8 datasets | question split, siblings possible | 1,602 | 76 | 9 | 6 of 8 datasets |
| text2sql, 8 datasets | query split, queries held out | 2,753 | 3 | 3 | 1 of 8 datasets |

- **The item rate is low and the verdict fires anyway.** With siblings
  present the probe flags 1.1% of GSM-Symbolic eval items and 0.56% of
  text2sql eval items, and `CONTAMINATION_NEARDUP` fires on 7 of 9 suites.
  One flagged item is enough for the verdict. With templates held out it
  fires on 1 of 13 splits.
- **The probe sees few of the siblings it was written for.** Every one of the
  1,000 GSM-Symbolic eval items has 40 same-template items in the reference
  split. The probe flags 11. Its docstring names "same generator, two seeds"
  as the target; on this source that target is mostly out of reach at the
  shipped setting.
- **A verdict on a sibling-present suite need not rest on a sibling.** Of the
  7 verdicts, 4 include a flag whose matched reference item has the same
  template. The other 3 rest only on questions from a different query. Of the
  9 text2sql flags, 5 are same-query and 4 are not.
- **Flags appear with no sibling at all.** With queries held out, 3 questions
  are still flagged and 3 more are exact copies of a reference question that
  maps to a different query. These are near-identical questions with
  different answers.
- **Exact hits are the larger effect on short questions.** 76 of 1,602
  question-split items are exact copies of a reference question, 73 of them
  from the same query.
- **The synthetic grid's 0.768 is not a rate for these suites.** It is one
  cell at 300 reference items on pseudo-words.

Three things an independent verification found unreported. The rules for
them were committed in `docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md`
before the script computed them.

- **"Siblings present" does not mean every item has one.** On the text2sql
  question split 1,328 of 1,602 eval items have a same-query item in the
  reference split: academic 4 of 20, advising 573 of 573, atis 310 of 447,
  geography 217 of 279, imdb 5 of 14, restaurants 38 of 38, scholar 179 of
  218, yelp 2 of 13. Where few items have a sibling, a missing flag mostly
  reflects a missing sibling.
- **Some flags are estimator error.** The probe thresholds a 128-permutation
  estimate. Of the 23 near-duplicate flags in the table, 9 have a true
  5-shingle Jaccard below 0.8. The geography verdict rests only on such
  flags, so on exact Jaccard 6 of 9 sibling-present suites would fire. This
  is reported as a limit and is not a proposed change.
- **The GSM-Symbolic count depends on which instances are held out.** With
  each block of ten instances as the eval split in turn, the probe flags 17,
  16, 19, 14 and 11 items. The split in the table is the last of these and
  the lowest. The verdict fires on all 5.

A flag from this probe therefore has four possible sources, and the text
alone does not say which: an edited copy, a same-template sibling, a
near-identical item with a different answer, and shared context around a
different question.

**The price depends on a decision this repository has not made.** If a
same-template sibling is not a defect, the 7 verdicts are 7 false alarms:
7.0 under `research-run`, 14.0 under `production-training`, 56.0 under
`benchmark-publication`, 7.0 under `flat`. If a sibling is the defect, the
verdicts are free and a suite is a miss only when neither contamination
class fires on it. That is 1 suite, imdb, and 1 HIGH miss: 40.0, 240.0,
600.0 and 1.0. restaurants has no near-duplicate verdict because all 38 of
its eval items are exact copies, and `CONTAMINATION_EXACT` fires on it. An
earlier revision of this paragraph counted it as silent and gave 80.0, 480.0,
1200.0 and 2.0 for 2 suites (`docs/RETRACTIONS.md`, entry 27). In 6 of the 9
suites some finding of either class matches a same-template item.
Measurement cannot choose between the two readings, because one pair of
strings can be either. The options are:

1. A same-template sibling is the probe's target. Then the probe misses most
   of them, and the 3 verdicts that rest on a different query are credited
   for the wrong reason.
2. A same-template sibling is not a defect. Then the docstring is wrong and
   the verdict is a false alarm on most templated suites with a sibling split.
3. A flag reports text proximity and carries no leak-or-sibling verdict. Then
   the card reports the item count and the caller decides.

Until the owner chooses, behaviour is unchanged and every count is reported
under both readings. None of these suites is a corpus environment, so no
headline number moves. `results/contamination_real_text.json` scores 300
held-out items against a sample of 1,500 reference items per source, so an
item it does not flag could still match a reference item outside the sample.

### Human-labelled question overlap (post hoc)

`results/contamination_qa_overlap.json` runs the shipped probe on the test
questions of Natural Questions and WebQuestions that carry a human label
from Lewis, Stenetorp and Riedel's QA-Overlap annotations: three annotators
marked whether the training split holds a paraphrase of the question with
the same answer. The label was not made by this repository. The sources, the
construction, the outcomes and three predictions were committed in
`docs/PREDECLARATION-QA-OVERLAP.md` before the script existed. There was no
pass condition, and the figure was to be published whatever it was. Each
test question is scored against the full training split.

| Suite | Reference questions | Labelled overlap | of which flagged | Labelled no overlap | of which flagged | `CONTAMINATION_NEARDUP` fires |
|---|---|---|---|---|---|---|
| Natural Questions | 79,168 | 324 | 2 | 672 | 1 | yes |
| WebQuestions | 3,778 | 274 | 0 | 724 | 1 | yes |

- **The probe misses almost all of the labelled overlap.** Item-level recall
  is 0.0062 on Natural Questions (95% interval [0.0007, 0.0221]) and 0.0 on
  WebQuestions ([0.0, 0.0134]). 322 and 274 labelled items are not flagged.
  No item on either suite is an exact copy.
- **The verdict fires on both suites anyway.** One flagged item is enough, so
  both suites are credited at class level and the priced miss is 0.0 under
  every profile. On WebQuestions the only flag is on an item the annotators
  labelled as having no overlap, so that credit rests on no labelled item.
- **A flag carries little information about the label.** The probe flags
  0.0015 and 0.0014 of the items labelled as having no overlap. A one-sided
  Fisher exact test of flags against labels gives p = 0.248384 and p = 1.0.
- **All 3 predictions held:** recall below 0.15, flag fraction on the
  no-overlap items below 0.02, and a verdict firing, on both suites. The
  first held by a wide margin. This is the predicted miss, now measured.
- **Short questions are the likely reason.** The median question is 9.0 and
  7.0 words, and one changed word removes most 5-word shingles of an item
  that short. This was not tested separately.

What this does and does not add. It is the first place in this repository
where an external suite, an external human label and a contamination class
meet, and the result is negative for the probe: class-level credit on these
two suites is not evidence that the overlap was detected. It does not
strengthen the external saving. Neither suite is a corpus environment and no
headline number moves. The limits are in the artifact's `read_this_first`:
the labels are a lower bound within the annotators' candidate list, the
matching training question is not published, WebQuestions is scored against
a superset of the annotators' training split, and both suites come from one
paper. The plan for this measurement asked for the owner to accept the
figure in advance; that was not obtained, and the artifact says so
(`owner_acceptance_in_advance`).

