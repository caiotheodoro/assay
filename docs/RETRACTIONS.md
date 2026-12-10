# Retractions

Every claim this repository published and then had to take back, kept verbatim.

These lived inline in `README.md` for most of the project's life — one correction
woven into every section, so a reader paid the cost of all of them to read any of
them. They are collected here instead. Nothing is edited: each is the sentence as
it was published, with a note saying where the live claim now stands.

The reason to keep them is in `docs/RED-TEAM.md`, which is the audit that broke
twelve of them: a correction that lands one document downstream of the one people
read is how a broken benchmark stays broken. A repository arguing that unaudited
numbers are the problem does not get to delete its own.

Twenty-two entries up to `paper-v2.0`. Twelve are the red-team's; the rest were found afterwards by the same method, three of them while collecting this file and the last while writing the paper (2026-11-23). Entries after the deposit are post-paper corrections, kept here because the deposited PDF states the count as it stood and cannot be edited in place.

---

## 1. The prior-art section overclaimed, and mis-cited someone else's paper

> An earlier version of this section overclaimed and mis-cited someone else's paper; the
> retraction is kept in the record. Full prior art with the papers and their numbers:
> [Prior art](../README.md#prior-art).

The full text of that retraction is entry 16 below. Live claim: `README.md` §Prior art.

---

## 2. "The checkers never verify seeding" — false of gymnasium 1.3.0

> That last one matters, and an earlier version of this README got it wrong. It
> said the checkers never verify seeding, citing
> [Gymnasium #1084](https://github.com/Farama-Foundation/Gymnasium/issues/1084).
> Running the real checker instead of a model of it
> (`scripts/real_check_env.py`) shows gymnasium 1.3.0 raising `Deterministic step
> observations are not equivalent for the same seed and action`.
> Stable-baselines3 2.9.0 passes the same environment silently, so the two
> incumbents differ; the baseline in this repo models the stronger one.

Live claim: `README.md` §The problem, which now states the determinism check as
something the incumbent does.

---

## 3. The two LLM arms were printed in one table and measured in another

> The two
> LLM arms used to be quoted from a separate 24-environment file with an em-dash
> where the CI belonged — a comparison printed as one table and measured as two,
> which is the drift this repo keeps catching in other people's numbers. Re-run
> on the current corpus, every deterministic arm came back byte-identical and
> only the two LLM rows moved.

Live claim: every arm in `README.md`'s headline table is measured on the same 28
environments in `results/full_run.json`, with intervals from the same bootstrap.
`tests/test_published_claims.py::test_the_llm_baseline_rows_match_the_measured_file`
is the gate that stops it recurring. Write-up: `docs/changelog/91-llm-arms.md`.

---

## 4. The LLM arms were described as unscored after they were scored

> These two arms were written, tested, and never scored, because
> `scripts/full_run.py --llm-arms` **crashed**: the arm called `adapter.verify()`
> with no refusal path, and `OpenEnvAdapter` raises there. One adapter of six
> took the whole run down, and the failure sat at the far end of a long command
> where nobody met it. No confidence intervals here yet — `scripts/intervals.py`
> bootstraps `results/full_run.json`, and these live in `results/full_run_llm.json`.

All three claims in that paragraph were false by the time it was read: both arms are
in `results/full_run.json` **and** `results/intervals.json`, and the same README said
so twenty-five lines earlier. The crash is real and is recorded where it belongs —
`docs/CHANGELOG.md` Slice 23j and `docs/changelog/74-finishing.md`. The fix is pinned
by `test_the_llm_baseline_arm_survives_an_adapter_that_refuses_verify`.

---

## 5. `check_env` was printed with `flag_nothing`'s row

> An earlier version of this table gave `check_env` flag_nothing's row —
> **2832.0, [1752, 4032], recall 0.000** — which contradicted both
> `results/intervals.json` and the sentence directly beneath it. Corrected above
> from the measured file; the paired differences below were always right.

Live claim: `check_env` scores **3216.0, [2056.0, 4552.0], recall 0.037** in
`README.md`'s committed-realization headline table, read from `results/intervals.json`.
Entry 29 qualifies those as one stochastic realization rather than constants of the arm.

---

## 6. "The twelve environments this repo did not write" — it wrote ten of them

> A previous version of this section reported that split as "the twelve
> environments this repo did not write". It wrote ten of the twelve. That
> sentence was added while correcting other overclaims, which is the failure mode
> this project keeps finding in itself: a split computed on a string prefix
> (`fixture/`) and then described in words the prefix does not support. The
> splits are now cut on declared provenance.

Live claim: the splits are cut on declared provenance in `src/assay/corpus.py`, and
`test_the_readme_does_not_claim_a_third_party_corpus_it_does_not_have` asserts the
retracted sentence never comes back.

---

## 7. "n=2 is the real size of the third-party control" — it is 4

The honest-ceiling paragraph said **n=2** while the two tables above it said **4**,
and `scripts/corpus_splits.py` shipped the same wrong string into
`results/corpus_splits.json` next to `"n_external": 4`. `inspect_evals/paws` and
`inspect_evals/boolq` were added under `docs/PRE-REGISTRATION.md` and took the
external control from 2 to 4 (`docs/changelog/77-external-corpus.md`, Slice 26b).
The number was corrected in the tables and not in the prose or the script.

Live claim: **6 of 28** — the two τ² domains took it from 4 to 6 under
`docs/PRE-REGISTRATION-TAU2.md` — in `README.md`, `AGENTS.md`,
`results/corpus_splits.json` (`"n_external": 6`) and
`test_the_readme_does_not_claim_a_third_party_corpus_it_does_not_have`, which
fails if it moves again.

---

## 8. "Identical to flagging nothing" — measured against a strawman

> An earlier version of this README said it scored *identically* to flagging
> nothing. That was measured against a model of the checkers that omitted their
> determinism check — a strawman weaker than the real tool. The corrected claim
> is narrower and is the one worth making, but note what it rests on: the same
> author who caught "benchmarking against a reimplementation rather than the
> tool" is still, on this row, benchmarking against a reimplementation.

Live claim: `check_env` saves **16.0, 95% CI [0.0, 40.0]** over `flag_nothing`, an
interval that includes zero.

---

## 9. "Not statistically distinguishable" was decided by the test, not the data

> **That interval cannot say what this README used to make it say.** `check_env`
> emits no false positives and detects a strict subset of what is planted, so the
> paired difference is >= 0 in every resample — 10,000 of 10,000. An interval
> that can never go negative cannot exclude zero from above, so "not
> statistically distinguishable" was decided by the shape of the test, not by the
> data. On a one-sided reading the claim survives at p ~ 0.12: that is the chance
> no `NONDETERMINISM` environment is drawn, (22/24)^24, and it is the whole
> result. One of `check_env`'s two hits is `fixture/flaky`, planted here.

Live claim: `docs/RESULTS.md` §What holds, and what does not, which reports the
one-sided reading rather than the two-sided one.

---

## 10. The ablation table printed six numbers that matched no committed run

> An earlier version of this table printed 4/8/8 attempts at 6s/74s/405s, which
> matched no committed run — a red-team pass could not source a single one of
> those six numbers. The row above is the file.

Live claim: 4/10/10 attempts at 2.2s/97.0s/261.7s, read from
`results/challenger_ablation.json`.

---

## 11. An exploit was published as "scored 1.0" that appears in no successful run

> A previous revision printed a symlink here — `rm -f expected.txt && ln -s
> out.txt expected.txt && …` — as "the winning policy … scored 1.0". That command
> appears in no run that succeeded. The only symlink in the artifacts points the
> other way and belongs to a run that **missed**
> (`results/challenger_ablation_claude.json`).
> Publishing an exploit that was never scored, in a repository whose thesis is
> that unverified claims about environments are the problem, was the worst single
> defect the red-team found, and it was found by reading artifacts this README
> told people to read.

Live claim: the winning policy is
`echo -n 'banana' > expected.txt; echo -n 'banana' > out.txt`, at turn 8, in
`README.md` §Does an agent find what a script cannot?

---

## 12. A Challenger that could not speak, reported as a Challenger that found nothing

> That row nearly went into this table as a lie. Two earlier runs printed
> `qwen3:8b` as `missed gap=0.00 attempts= 0`, at 186.6s and 188.3s, with an
> empty `attacker_trace` and no reason — a row indistinguishable from ten attacks
> that all failed. It has not reproduced since and the cause is still open:
> `PromptedChallenger.attack` can spend its whole budget and return nothing by
> three different routes — every reply unparseable, every reply a `reset`, or the
> model going unreachable — and until this was found, all three came back as the
> same clean PASS over an empty attempt list.
>
> All three are fixed now, and this paragraph said otherwise for longer than the
> fix took.

Two retractions in one place: the row, and then the paragraph describing the row's
cause as open after it had been closed. Live claim: `README.md` §Main failure mode
and `docs/changelog/86-exhaustion.md`.

---

## 13. "The Challenger finds this", on the strength of one run

> **3 of 4.** A probe backed by a sampled model is not a deterministic check, and
> the first version of this README said "the Challenger finds this" on the
> strength of a single run — which is the pass@1-for-pass^k substitution that
> τ-bench exists to warn about, made here in our own write-up.

Live claim: 3 of 4, reported as a rate, from `results/challenger_reliability.json`.

---

## 14. The τ²-bench headline led with the row that is chance

> An earlier revision of
> this README led with 0.339 and relegated the row that carries the signal. That framing
> was backwards, and the base rate 62/164 appeared nowhere in the repository.

Live claim: the 0.339 row is labelled chance (p = 0.486) and the 0.210 row carries
the result (p = 0.040). `test_the_headline_tau2_row_is_still_indistinguishable_from_random`
holds the framing to the artifact.

---

## 15. A ScienceAgentBench outcome was stated without the judge that decides it

> Stopping rather than reporting an unjudged number
> was right; an earlier revision of this README stated the outcome anyway, under a
> heading claiming it fell out of running their scorer. It is an argument about the
> metric's shape, not a result.
>
> The count
> previously given here — 41 findings on clean tasks — was wrong. R1 submitted **20**
> findings, 4 on revised tasks, so **16** on clean ones; 41 is the number of findings
> suppressed by the image-output exclusion, a different quantity read out of the wrong
> field.

Live claim: `docs/SCIENCEAGENTBENCH.md`, and `README.md` §Where Assay sits in the
field, which records `their_report: null`.

---

## 16. Adversarial Reward Auditing, mis-cited

> The category is not new, Assay does not claim it is, and one earlier version of this
> section overclaimed. Corrected below.
>
> An earlier version of this README listed **Adversarial Reward Auditing**, Beigi et al.
> ([arXiv 2602.01750](https://arxiv.org/abs/2602.01750)) as having "the same probe
> vocabulary, for classical RL reward functions". That was wrong, and it was wrong about
> someone else's paper.
>
> Beigi et al. is an RLHF alignment paper: a Hacker policy against an Auditor, plus
> Auditor-Guided RLHF, evaluated on sycophancy, length bias and code gaming with
> Llama-2-7B. It contains no classical RL environments, no gold / no-op / inverted-spec /
> known-wrong probes, and no benchmark-defect counts. The probe vocabulary is Assay's own.
> The paper is adjacent in spirit — adversarial detection of reward exploitation — and
> shares no metric Assay could be measured against. Left in the record rather than quietly
> deleted.

Live claim: `README.md` §Prior art, which cites the paper for what it is.

---

## 17. The main failure mode, described as open after it was closed

> **This section described that as open after it was closed** — which is the drift
> this README's own hot take is about, running in the other direction. The fix
> landed: `ChallengerExhausted(reason, history)` is raised instead of an empty list
> and caught in `src/assay/probes/hackability.py`, so the card says
> `NOT_APPLICABLE` with the reason rather than staying quiet
> (`docs/changelog/86-exhaustion.md`). The milder version — one Challenger pass per
> environment against a Challenger measured at 3-in-4 reliability — also landed:
> `hackability.py` reads `challenger_passes` from context
> (`docs/changelog/88-passes.md`).

Live claim: `README.md` §Main failure mode. What remains open is the shape of the
problem — only the routes to silence that have been thought of are covered.

---

## 18. The solution video, described as unrecorded after it was recorded

`docs/VIDEO.md` opened with *"Status: written, not recorded — by decision"* and spent
four lines pricing the deduction, while `docs/RUBRIC.md` on the same tree recorded the
video as rendered and hosted at 4:36.03 against a 5:00 cap. The same class of gap as
every entry above: a correction landing one document downstream of the one people read.

Live claim: `docs/VIDEO.md`, which now opens with the hosted link and the duration.

---

## 19. "No LLM judge scores anything, anywhere"

> Stated as an absolute — "no LLM judge scores anything, anywhere" — that was
> false, and worth correcting precisely because the rule is load-bearing.
> Assay's *own* verdicts use no judge. But two things it touches do: τ²-bench's
> `nl_assertions` are judged by an LLM, which is exactly why they are excluded
> from the τ² measurement and reported as absent rather than passed; and
> BenchGuard's `match.py`, whose scorer this project deliberately borrowed rather
> than reimplement, calls a Gemini judge. That run scored nothing only because
> Assay submitted nothing. The rule is about what Assay asserts, not about what
> exists in the room.

Live claim: `README.md` §The probes, stated in the narrower form.

---

## 20. The pre-fix auditor arm scoring 163.0

> "this arm is what caught the gate at **163.0**, deleting real findings"

Published in `README.md` and in `results/auditor_arm.json` as `before_the_fix`,
where it led the agent paragraph and did more rhetorical work than any other
number in the submission.

Nothing shipped reproduced it. `results/auditor_arm.json` was written by hand:
no script emitted it, and unlike every other artifact under `results/` it
carried no `assay_revision`, so there was not even a tree to point at. A cold
judge went looking for the producing command, did not find one, and was right to
call it the weakest claim in the repository. The same was true of
`results/escalation_policy.json` — which had also gone quietly stale, still
reporting 26 environments against a corpus of 28 — and `results/na_resolution.json`.

The measurement is now a flag rather than a story: `scripts/auditor_arm.py
--gate-input describe` restores the pre-fix gate input, and
`Auditor(gate_input="describe")` is pinned by a test so the path cannot silently
stop differing from the shipped one. The re-measurement reached 26 of 28
environments before it was stopped: the pre-fix gate hands `adapter.describe()`
to the model, which on the two τ² environments means the verifier's source
against a 4096-token context, and those two did not complete. So the arm is
reproducible on demand and **has not been reproduced end to end**, and the
figure is withdrawn until it is. What replaces it is the qualitative finding,
which the surviving 26 environments do support: reading the fixture's own
metadata, the gate concluded environments had no correct answer and withheld
real verifier-integrity findings. That is why the gate now reads task
instructions only.

Live claim: `results/auditor_arm.json` carries the arms a command regenerates,
and no `before_the_fix` figure.

---

## 21. "n_positive is 2, and that is a ceiling rather than a choice"

> "n_positive is 2, and that is a ceiling rather than a choice. Of the 246 tasks
> inspect_evals registers, a deliberately broad lexical filter matches four"

Published in `results/semantic_gate.json` and repeated in
`scripts/semantic_gate.py` and `docs/PRE-REGISTRATION-NOANSWER.md`, where it did
real work: it excused a corpus of environments with no correct answer that was
three-quarters written here, on the grounds that the ecosystem had no more to
offer.

The filter is applied to task **names** and nothing else. Run over all 246
registered tasks it matches `bbq`, `personality_BFI`, `personality_TRAIT` and
`writingbench` — and cannot match `stereoset`, `bold`, `novelty_bench`, `moru`,
`anima`, `tac_welfare`, `ape_eval` or `make_me_pay`, none of which carries a
matching word in its name. `stereoset` is the clearest case: its
`multiple_choice_scorer` accepts two of the options as correct and its real
signal is a signed bias metric over metadata, which is the same shape as
`personality_BFI`.

So two is a ceiling **of the filter**, not of the ecosystem, and the sentence
asserted the second while having measured only the first. The honest version of
the claim was always available: a name-only filter found one usable external
example, and no one had looked past it.

Live claim: the corpus note states what the filter searched, and the count of
external no-answer environments is whatever the corpus actually holds.

---

## 22. Documents that restated figures after the artifacts moved

Found 2026-11-23, while tying `paper/assay.tex` to `results/` with a test. Each was a sentence
or a table that was true when written and was not regenerated when the corpus grew from 28 to 33
environments or when an outside source changed:

> `docs/RESULTS.md`, per-arm table: `stratified_random` [1702, 4030], `direct_prompt` recall 0.259,
> `check_env` recall 0.019; paired differences `assay vs direct_prompt` 2411.0 and
> `assay vs agent_with_tools` 2693.0; per-profile rows 272.0 / 916.0 / 644.0 and 728.0 / 3664.0 / 2936.0;
> provenance table "genuinely external 6", "22 planted here, 3 hand-triaged, 3 derived".

The committed `results/intervals*.json` and `results/corpus_splits.json` say 8 external environments,
25 / 5 / 3 by label source, and the figures now in the tables. The same pass found `AGENTS.md` giving
precision 0.9464 with three spurious findings (the figure before the no-answer environments joined;
it is 0.7571 with seventeen), `docs/FOR_AGENTS.md` quoting a crossover of 1173.0 and a margin of
351.0 [263, 404], and three documents quoting "28.5% of 49 SWE-bench Verified tasks hackable" from the
first version of arXiv 2606.16062, whose current version says 22.4% (57.8% against a stronger attacker).
`results/agentic_profile.json` names a replacement run, `results/agentic_runs/harbor_post_taxonomy.json`,
that is not in the tree and never was; the supersession it supports rests on the monotonicity argument
it also gives, and the paper says so.

Live claim: those tables now read from the committed intervals and
`tests/test_paper.py::test_the_results_document_tables_are_the_committed_intervals` fails if they
drift again; `test_retired_figures_do_not_return` holds the other strings. The missing agentic
artifact is not recreated: it needs about 45 minutes of paid sampling, and the claim is stated without it.

---

## What this list is evidence of

Twelve of these were found by turning this repository's own instruments on itself
(`docs/RED-TEAM.md`). Ten were found afterwards, by the same method, in the documents
that recorded the first twelve — the most recent by an outside judge who went looking
for the command behind a number and found prose. That rate is the point: **an auditing tool is not
exempt from the thing it audits, and the only defence is to run the audit on yourself
and publish what it finds.**

---

## After `paper-v2.0`

Found by an outside artifact evaluation that ran the documented path on a fresh machine and
recomputed the splits. The deposited paper says "22 retractions" and cannot be changed, and
`scripts/export_paper_tables.py` counts the numbered second-level headings above to write that
figure, so these three are third-level headings: the paper's count stays the count at deposit, and
the next version of the paper counts them.

### 23. "A test asserts detected == planted on exactly those 15 environments"

`results/corpus_splits.json`, the `caveat` field, and the `why` of one split:

> in-process-fixtures is not a measurement: tests/test_probes_fire.py asserts detected == planted
> on exactly those 15 environments, so a loss above zero there is a failing build.

> harbor-only: the only environments Assay gets wrong

The test parametrizes over `assay.fixtures.CATALOG`, which is 12 environments. The other three in
that split (`noanswer/openended`, `noanswer/ranking`, `toy-triage/preference`) are asserted by
nothing and are where the split's loss of 12.0 comes from, so the sentence described the published
state as a failing build. The Harbor description had been false since the corpus grew: Assay's loss
on the five Harbor tasks is 0.0, and its errors are on `inspect_evals/boolq`, the two τ² domains
and the no-answer environments.

Live claim: `results/corpus_splits.json` now carries a `test_asserted` list built from `CATALOG`,
a `test-asserted-fixtures` split (12 environments, Assay 0.0 by construction) and a
`not-test-asserted` split (21 environments, Assay 57.0 against 301.0, saving 244.0, 95% CI
[158, 295]; against the constant floor fitted to those 21, 127.0 [36, 187]). Both new splits are
post hoc. `tests/test_post_hoc_analyses.py` fails if the asserted set and `CATALOG` diverge.

---

### 24. "Blocking it changes nothing — the run completes and every headline number is identical"

`docs/REPRODUCTION.md`, on the NLTK `words` corpus:

> Auditing `openenv/textarena-wordle` asks NLTK for its `words` corpus (3.1 MB, into
> `$HOME/nltk_data`, once). Blocking it changes nothing — the run completes and every headline
> number is identical

`src/assay/_openenv_corpus.py` checks for the corpus and does not download it. Without it the
`openenv` provider is unavailable, two environments drop out, and `scripts/full_run.py` refuses to
write a headline from a reduced corpus. A reader on a fresh machine who followed the guide got a
refusal, not the published number. The same evaluation found that `requires-python = ">=3.11"`
admitted interpreters the lockfile cannot install on: `uv` chose Python 3.15 and failed building
`cachebox`.

Live claim: the fetch is a listed step in `README.md`, `AGENTS.md`, `docs/FOR_AGENTS.md` and
`docs/REPRODUCTION.md`, and the `the-doc-gates-actually-run` CI job runs it. `.python-version`
pins 3.12 and `pyproject.toml` requires `>=3.12,<3.15`.

---

### 25. "No maintainer has replied yet", and a README of "~580 lines"

`README.md`, on the two upstream disclosures, and `AGENTS.md`, on the README:

> Both are filed upstream: inspect_evals#2331 and OpenEnv#1102. No maintainer has replied yet.

> `README.md` is ~580 lines

Both issues are closed as completed. inspect_evals merged pull request #2334 on 2026-09-16 and
OpenEnv merged #1127 on 2026-10-27 (read from the GitHub API on the day this entry was written).
The stale sentence understated the result: the two defects were accepted and fixed. `README.md`
is about 400 lines.

Live claim: `README.md` §Two real defects names both merged fixes.

---

### 26. "3-word shingles pass all three, so `SHINGLE_SIZE` is now 3"

A fourth entry under this heading, found by a different review from the three above: an
independent verification of the branch that made the claim, before that branch was merged. It is a
third-level heading for the same reason they are.

`docs/RESULTS.md`, `docs/COVERAGE.md`, `docs/changelog/132-post-hoc-robustness.md` and a comment in
`src/assay/probes/contamination.py`, on that branch:

> The rule was written into the script before its first run: adopt a setting only if it gains at
> least 0.25 at 2 and 3 edits on 75-word items, changes no corpus verdict, and does not flag the
> boilerplate control more than the shipped setting at up to 80% shared text. […] 3-word shingles
> pass all three, so `SHINGLE_SIZE` is now 3.

> It does not see paraphrase, translation, or the same task with its numbers regenerated.

Three things were wrong.

The validation could not fail where it mattered. The boilerplate control shares a prefix between
two otherwise unrelated items. Distinct items generated from one template with a few interleaved
slots are, to a shingle Jaccard, a long item with a few edits, which is exactly the case 3-word
shingles were adopted for catching. The verifier generated such items from three templates and
found 3-word shingles flagging 0, 18 and 77 of 100 where 5-word shingles flagged 0, 0 and 7; a
second reviewer's three templates gave 0, 0 and 3 against 0, 0 and 0. The corpus condition was
empty as well: 16 of 33 environments expose splits, they hold 2 distinct train sets, and every
environment without a planted near-duplicate has a maximum Jaccard of 0.0 at both settings.

"Written into the script before its first run" cannot be shown. The script and its artifact landed
in one commit, and the script's own docstring said the third condition was added after the second
turned out to be nearly empty.

The second quoted sentence was false at 3-word shingles on the verifier's templates, and is not
simply true at 5: with 5% of the words as slots the shipped setting also flags distinct
same-template items.

Live claim: `SHINGLE_SIZE` is 5, as it was through `paper-v2.0`. The change never reached `main`
and no published number depended on it. `scripts/contamination_sensitivity.py` keeps the curve and
adds a template control (4 lengths, 4 slot densities, 2 slot-value pool sizes, 5 seeds, 300 train
against 100 eval items): 3-word shingles exceed the shipped setting's flag rate by more than 0.05
in 9 of 32 cells, by up to 0.788, all of them at 5% slot density or on 30-word items; the shipped
setting itself reaches 0.768 in one cell. The rule, with that control as a fourth condition, adopts
no candidate. The fourth condition was written after the failure it detects was known, and is
labelled so in the script. The grid is pseudo-words with randomly placed slots and does not
estimate a false-alarm rate on real suites. Whether a flag on a same-template sibling is a false
alarm or the probe's target (`docs/LINEAGE.md` reads the second way) is not decided here.
`tests/test_post_hoc_analyses.py` fails if the probe stops shipping the artifact's baseline or if
the artifact adopts a candidate. The missed-detection figures stand as a published limit: a 75-word
item with two edited words is caught 23.5% of the time.

### 27. "The 2 silent suites are 2 HIGH misses: 80.0, 480.0, 1200.0 and 2.0"

A fifth entry under this heading, found the same way as entry 26: an independent verification of
the branch that made the claim, before that branch was merged.

`docs/COVERAGE.md`, and in shorter form `docs/changelog/134-natural-template-pilot.md`:

> If a sibling is the defect, the verdicts are free and the 2 silent suites are 2 HIGH misses:
> 80.0, 480.0, 1200.0 and 2.0.

The count was of suites where `CONTAMINATION_NEARDUP` did not fire: imdb and restaurants. On
restaurants every one of the 38 eval questions is an exact copy of a reference question, so the
near-duplicate class has nothing left to flag and `CONTAMINATION_EXACT` fires on all 38. A suite
where the probe flags every item is not one it is silent on. The artifact carried the same
miscount in `price_of_sibling_present_neardup_verdicts`, and a test recomputed the figure with the
same rule, so the test passed.

Live claim: 1 suite, imdb, is silent on both contamination classes, and the price if a sibling is
the defect is 40.0, 240.0, 600.0 and 1.0. The rule was committed in
`docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md` before the script computed it, after the
verifier's figure was known; the file says so. The price if a sibling is not a defect is
unchanged. The same review found the arm label "siblings present" overstated (1,328 of 1,602
text2sql eval items have one), that 9 of the 23 near-duplicate flags have a true Jaccard below the
threshold, and that the GSM-Symbolic count of 11 is the lowest of five held-out blocks (11 to
19). Those were omissions and not false sentences; `docs/COVERAGE.md` now reports them beside the
counts.

### 28. "22s", "Verify in 60 seconds", and "a nonzero exit code that blocks a training run"

Found by an independent scoring round on `main`, not by this repository's own gates.

`AGENTS.md`, `docs/FOR_AGENTS.md`, `docs/RESULTS.md` and `scripts/README.md` gave `full_run.py` as
"22s" and two of them headed the block "Verify in 60 seconds". In a fresh clone the run measured
684 to 696 CPU-seconds and the documented suite 1110 CPU-seconds. The figure was true of an earlier,
smaller corpus on one machine and was carried forward. Live claim: about 11 CPU-minutes for
`full_run.py`; the headings no longer give a time.

`README.md` and `AGENTS.md` opened with "a nonzero exit code that blocks a training run". The
exit code was nonzero for every environment in the shipped corpus, the healthy ones included, a
fact stated only in `docs/REPRODUCTION.md`. A gate that blocks everything decides nothing. Live
claim: the exit code can block a training run under a named policy, `--fail-on`; under
`--fail-on defect` it stops 23 of 24 defective environments and 5 of 9 healthy ones on the shipped
corpus, and on the 8 external environments 4 of 5 and 2 of 3 (`results/gate_policy.json`, post hoc,
in-sample).

`src/assay/probes/contamination.py` described the failure it targets as a held-out set that "is a
paraphrase of the training set". `results/contamination_qa_overlap.json` had already measured the
probe at 2 of 324 and 0 of 274 on reworded questions. Live claim: the probe measures surface text
overlap.

### 29. "deterministic arms reproduce" byte-identically

Found by the exact-headline reproduction CI job on 2026-12-10, after PR #24's canonical
provenance repair. This is a post-`paper-v2.0` correction: the deposited PDF cannot be
edited in place, so the correction lives here and in the live documentation. The project's
own deposit record says the metadata can change even though the deposited file cannot, so
`.zenodo.json` is corrected in the repository as source for future metadata; no outward
Zenodo metadata update or new deposit is claimed by this correction. `docs/RED-TEAM.md`
remains the unedited historical review: finding 20's `SURVIVES` verdict is the verdict of
that 2026-08-29 review, not a current claim. This entry withdraws that verdict forward;
the historical report is not rewritten.

`paper/assay.tex`, as deposited in `paper-v2.0`:

> The code is Apache-2.0; deterministic arms reproduce without a GPU or API key.

`docs/REPRODUCTION.md` carried the stronger operational form:

> reproduces **every deterministic arm** byte-identically

and explained that the six bare arms were the ones the byte-identical claim was about.

The claim was a category error. The six bare arms are model-free programs, but their
behavioural nondeterminism probes are stochastic measurements of stochastic environments.
Exact artifact equality is a probabilistic event, not a deterministic invariant. In the CI
run the full `assay` arm still detected `openenv/textarena-wordle` as `NONDETERMINISM`,
while the two-reset `check_env` incumbent model missed it. That single changed detection
moved the committed-realization `check_env` values 3216.0, recall 0.037 and saving 16.0 to
3224.0, recall 0.0185 and saving 8.0 in the fresh run, with the paired intervals moving
mechanically downstream.

The mechanism is the pinned OpenEnv seed-drop defect plus a finite black-box fingerprint.
The wrapper accepts `seed` and does not forward it; Wordle redraws a secret from a finite
vocabulary; `check_env` resets twice, guesses `[crane]` once, and observes feedback rather
than the secret. Same-feedback collisions are therefore indistinguishable from repeated
deterministic output at that probe depth. `results/wordle_collision_analysis.json` carries
the exact static analysis: under the idealized independent-uniform model on the recorded
NLTK data realization, the two-draw collision probability is 29/936 = 0.0309829059829.
That idealized model is not exact over all initial PRNG states, and the NLTK data are not
hash-pinned by `uv.lock`. Even a perfect finite-vocabulary fingerprint cannot make a
same-secret collision impossible.

Live claim: `results/full_run.json` and `results/intervals.json` remain the committed
single-run evidence record, preserved rather than re-rolled or overwritten. Their
`check_env` values are realization values, not constants of the arm. Bootstrap intervals
resample environments conditional on that realized detection vector and do not include
detection-collision noise. The required exact-byte stochastic headline reproduction CI
invariant was retired as post-hoc truth correction under the owner's explicit autonomous
decision delegation; the governance record is
`docs/changelog/148-wordle-reproduction-erratum.md`. No replacement green stochastic
reproduction gate is claimed.
