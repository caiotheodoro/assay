# Addendum to the natural-template predeclaration: four corrections

Committed in its own commit, before `scripts/contamination_natural.py` is
changed. `docs/PREDECLARATION-NATURAL-TEMPLATES.md` is not edited. After this
commit this file is not edited either; a change is a new changelog fragment
that quotes the prior value.

**Status: post hoc, pilot.** An independent verification of the regenerated
pilot (2026-12-02) found one published figure wrong and three things
unreported. This file fixes the rules for the corrections before the script
computes them. The detector is unchanged and nothing under `src/` changes.
The four predeclared lines in the first file's "Pass condition" stay the pass
condition.

## What the writer has seen

The verifier's report, which gives these figures from its own
re-implementation. The script has not yet computed any of them.

- Eval items with a same-query item in the reference split, text2sql
  question split: academic 4 of 20, advising 573 of 573, atis 310 of 447,
  geography 217 of 279, imdb 5 of 14, restaurants 38 of 38, scholar 179 of
  218, yelp 2 of 13; 1,328 of 1,602 in total.
- `restaurants` has 38 exact copies and `CONTAMINATION_EXACT` fires; `imdb` is
  the only sibling-present suite silent on both classes.
- True 5-shingle Jaccard below 0.8 on flagged pairs: two on `geography`
  (0.778, 0.75), one on `advising` (0.733), two of three on the `atis` query
  split (0.75). With exact Jaccard the question-split verdict count would be
  5 of 8.
- GSM-Symbolic near-duplicate counts of 11 to 18 on other splits. The
  verifier did not state its split rules, so rule 4 below is this file's own.

## Rules

**1. Sibling coverage.** For every arm, `eval_items_with_a_sibling_in_reference`
is the number of eval items whose template id is the template id of at least
one reference item. It is reported per dataset beside the counts.

**2. Price when a sibling is the defect.** A sibling-present suite is a miss
only if neither `CONTAMINATION_NEARDUP` nor `CONTAMINATION_EXACT` fires on
it. The price is the number of such suites times the HIGH miss cost of each
profile. The previous rule counted every suite without a NEARDUP verdict, and
so counted a suite on which the CRITICAL exact-copy verdict fired as silent.
The suites are named in the artifact. The number of sibling-present suites on
which some finding of either class matches a same-template reference item is
reported beside it, because a verdict can fire for a reason that is not a
sibling.

**3. Exact Jaccard on every near-duplicate flag.** For each flag,
`exact_jaccard` is `|A ∩ B| / |A ∪ B|` over `assay.minhash.shingles` at the
shipped shingle size, for the eval item and the reference item the probe
matched. Reported: the number of flags below the shipped threshold, and the
number of NEARDUP verdicts that rest only on such flags. This is a statement
about estimator error. It is not a proposed detector change; exact
verification was tried by a pilot and rejected.

**4. Split sensitivity on GSM-Symbolic.** Five arms `S_block0` to `S_block4`.
Within each template, rows are ranked by `instance`; block *b* takes ranks
`10b` to `10b + 9` as the eval split and the other 40 as the reference split.
Block 4 is arm S and must give the same counts as arm S. The near-duplicate
count of every block and the range are reported. No other split is tried.

## Cross-checks, not pass conditions

If the script's figures for rule 1 or rule 2 differ from the verifier's
above, both are published and the difference is explained. Neither is
dropped.

## What this cannot show

The same as the first file. Two sources, both opened before; no corpus
environment; no headline number moves; whether a sibling is contamination
stays an owner decision.
