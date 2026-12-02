# Predeclaration: natural templated suites, regenerated

Committed in its own commit, before `scripts/contamination_natural.py` exists and
before any item is scored by the party writing it. After that commit this file is
not edited. A change is a new changelog fragment that quotes the prior value.

**Status: post hoc, pilot.** This is not a pre-registration in the sense of
`docs/PRE-REGISTRATION*.md`. The counts below were first measured by two pilot
teams outside this repository (2026-12-02). Their predeclarations were dated by
file timestamps in a notes folder, not by commits. This file fixes those counts
as an exact-equality condition for an independent regeneration. Passing shows
that the pilot counts are reproducible from the stated rules. It does not make
them confirmatory.

## What the writer has and has not seen

- Read: the two pilot predeclarations (SHA-256 `217c98d4…b93bb6` for
  GSM-Symbolic, `6a7a0a0e…68631f` for text2sql) and a synthesis report that
  quotes the counts in "Pass condition" below.
- Not read: the pilot scripts, their logs, their output files, the two pilot
  reports.
- Opened before this commit: both sources were downloaded and their field
  names, row counts and split-label values were listed. No item was hashed,
  shingled or scored.

## Question

On natural suites whose template identity is assigned by the dataset's
authors, how often does the shipped near-duplicate probe flag an eval item,
and does the environment verdict fire, when same-template siblings are in the
reference split and when they are not?

Whether a flag on a sibling is a true or a false finding is **not** decided
here. Every count is reported under both readings.

## Detector

`assay.probes.contamination.Contamination().check`, unmodified, at the
constants in `src/assay/probes/contamination.py` (5-word shingles, 128
permutations, threshold 0.8). Full reference split, no subsampling. Nothing
under `src/` changes.

## Sources

| Source | Pin | Files |
|---|---|---|
| `apple/GSM-Symbolic` (Hugging Face) | `93b5b3758d9d9841ffe81d6cd2ae2b030685b078` | `main/test.jsonl`, SHA-256 `945055837b232bd9b56827b1e3a5aa019075f29e8ba4669d9a9df8b4439a291f`, 5,000 rows, 100 values of `original_id` |
| `jkkummerfeld/text2sql-data` (GitHub) | `5050bad2309a93636ea4788d3660c9202bf11e0e` | every `data/*.json` |

GSM-Symbolic is `cc-by-nc-nd-4.0`. No item text is written to the artifact:
counts and ids only.

## Construction

**GSM-Symbolic.** Item text is `question`. Template id is `original_id`.

- Arm S, siblings present: within each template, rows are ranked by
  `instance`. The first 80% are the reference split and the last 20% are the
  eval split.
- Arm T, siblings absent: templates are ranked by `original_id`, and
  fold = rank mod 5. Fold *f* is the eval split and the other four are the
  reference split. All five folds are reported.

**text2sql.** One dataset per `data/*.json` file.

- Inclusion, decided by program: every entry has `query-split`, every sentence
  has `question-split`, and both arms give a non-empty reference and a
  non-empty eval split.
- Split labels: if the labels are `train` / `dev` / `test`, reference is
  `train` + `dev` and eval is `test`. If they are integers, eval is the
  smallest and reference is every other. Any other label is dropped and
  counted.
- Item: one sentence. Text is the sentence's `text` with each variable name
  replaced by its value from that sentence's `variables`, longest names first.
  An empty value leaves the name in place. Item id is
  `<entry index>:<sentence index>`. Template id is the entry index.
- Arm Q, siblings possible: split by the sentence's `question-split`.
- Arm S, siblings absent: split by the entry's `query-split`.

## Pass condition

Exact equality on every line. The code and the data are deterministic.

| Source | Arm | Eval items | Exact hits | Near-duplicate flags | `CONTAMINATION_NEARDUP` fires |
|---|---|---|---|---|---|
| GSM-Symbolic | S | 1,000 | 0 | 11 | yes |
| GSM-Symbolic | T, each of folds 0–4 | 1,000 | 0 | 0 | no, 0 of 5 folds |
| text2sql, 8 datasets | Q | 1,602 | 76 | 9 | 6 of 8 datasets |
| text2sql, 8 datasets | S | 2,753 | 3 | 3 | 1 of 8 datasets |

## Stop rule

If any count differs, nothing from the pilots is cited in this repository.
The artifact is still written, with `"reproduced": false` and both sets of
counts, and the cause is found before anything else is done.

## Reported, with no pass condition

- Per dataset and per fold: reference size, eval size, exact hits,
  near-duplicate flags, both verdicts.
- For each near-duplicate flag: whether the matched reference item has the
  same template id.
- The price of the verdicts under the four cost profiles, under both readings
  (every sibling-arm verdict a false alarm; every one a true finding).

## What this cannot show

- It cannot move 57.0, 474.0, 417.0 or the external 76.0 [-4, 121]. None of
  these suites is a corpus environment.
- It is two sources. Datasets within text2sql are not independent draws.
- Both sources are now used. A confirmatory measurement needs sources nobody
  on this project has opened.

## Also in this change, on committed data only

`results/corpus_splits.json` gains additive keys for the external split:
per-environment saving, an exact sign-flip p-value on those savings, recall
on externally derived labels at class level and at task level, spurious
findings per environment, and the identity that fixes `flag_everything`'s
loss from the taxonomy size. Existing keys keep their values. If an existing
key would change, the addition is dropped.
