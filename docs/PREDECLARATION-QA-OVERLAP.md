# Predeclaration: the shipped contamination probe against human-labelled question overlap

Committed in its own commit, before `scripts/contamination_qa_overlap.py`
exists and before any question is hashed, shingled or compared. After that
commit this file is not edited. A change is a new changelog fragment that
quotes the prior value.

**Status: post hoc.** This is not a pre-registration in the sense of
`docs/PRE-REGISTRATION*.md`. It was planned after the paper was deposited.
Nothing here is a corpus environment and no headline number can move.

## Part 1. Gate check: is the label usable? (go or no-go, 2026-12-02)

Sources opened for this check: Lewis, Stenetorp and Riedel, "Question and
Answer Test-Train Overlap in Open-Domain Question Answering Datasets"
(arXiv:2008.02637, PDF read, §2 and §3); `facebookresearch/QA-Overlap` at
`80d65c9ce8745f32ed699229f537f21dea8fdabe` (`README.md`, `download.py`,
`evaluate.py`, `LICENSE`); the annotation and question files listed under
"Sources" below.

**1. What `question_overlap` means.** A human judgement. For a random 1,000
test pairs per dataset, three expert annotators were shown up to 50 training
questions with a similar answer and marked whether any is a paraphrase of
the test question with the same answer. `question_overlap` is "yes",
`no_question_overlap` is "no". A test question with no similar-answer
training question was labelled "no" without being read. The paper reports
93% agreement on 100 doubly annotated examples (Cohen's kappa 0.85), and
that of 100 overlapping pairs 81% differ by one or two words.

**2. Is the matching training question identified?** No. The annotation
file has `id` and `labels` per test row and nothing else. A flag can be
compared with the label of the test item, not with the pair the annotator
saw.

**3. Where the training questions come from.**

- Natural Questions: `dpr/data/retriever/nq-train.qa.csv` on
  `dl.fbaipublicfiles.com`, 79,168 rows, the train size the paper states.
  The copy under `qaoverlap/data/` returns 403.
- WebQuestions: no question-only train file is served by either path (403).
  `stanfordnlp/web_questions` on Hugging Face has the original 3,778-question
  train split. The paper used 3,417 of them as train and 361 as development,
  and excluded development from the analysis. The 3,778 are therefore a
  superset of what the annotators compared against, by 361 questions that
  cannot be told apart here.
- `dl.fbaipublicfiles.com` has no revisions. Files from it are pinned by
  SHA-256 and refused if they differ.

**4. Licence.** The QA-Overlap repository, annotations included, is
CC BY-NC 4.0. `google-research-datasets/nq_open` declares CC BY-SA 3.0;
the `stanfordnlp/web_questions` card declares `unknown`. No question text is
written to any artifact: counts and row ids only.

**Decision: go for Natural Questions. Go for WebQuestions with the superset
caveat attached to every WebQuestions figure. TriviaQA is not scored.** The
label is a human judgement of train-test question overlap, made by a team
with no connection to this repository, and the training questions are
obtainable at a content hash.

**One condition of the plan is not met.** The plan made this measurement
conditional on the owner accepting the figure in advance. No owner was
reachable in the round. This file stands in for that: it commits to
publishing the figure whatever it is. The owner can still drop the artifact
when reviewing the pull request, and that would be a visible revert.

## Part 2. The measurement

### What the writer has and has not seen

- Seen: the paper; the repository files above; the label counts per dataset
  (Natural Questions 324 `question_overlap` and 672 `no_question_overlap`;
  WebQuestions 274 and 724); row counts of every file; the first three rows
  of `nq-train.qa.csv`, to learn its format; the column names of the
  WebQuestions parquet.
- Not done: no question was hashed, shingled, compared or searched for in
  another file.

### Question

On two public QA suites whose test items carry a human label for "a
paraphrase of this question is in the training split", does the shipped
probe flag the labelled items, and how often does it flag the items labelled
as having none?

### Detector

`assay.probes.contamination.Contamination().check`, unmodified, at the
constants in `src/assay/probes/contamination.py` (5-word shingles, 128
permutations, threshold 0.8). Full training split as reference, no
subsampling. The eval split may be cut into chunks to run in parallel; the
probe scores each eval item against the whole reference split, so chunking
cannot change a result, and a test holds that. Nothing under `src/` changes.

### Sources

| File | From | SHA-256 | Rows |
|---|---|---|---|
| `nq-annotations.jsonl` | `dl.fbaipublicfiles.com/qaoverlap/data/` | `8d917f43fc2760b2a622b902892be324e49ca7dfa626a328264ea63ad38de5e2` | 3,610 |
| `nq-test.qa.csv` | `dl.fbaipublicfiles.com/qaoverlap/data/` | `480cfe1d5b81bedd879ffe7c6a9ec294d317811e71c44daabfe242ca9d719d46` | 3,610 |
| `nq-train.qa.csv` | `dl.fbaipublicfiles.com/dpr/data/retriever/` | `e542ca0876138cdba632967cd8dede0bb719438b5b8b7a2c71d7eee069663190` | 79,168 |
| `webquestions-annotations.jsonl` | `dl.fbaipublicfiles.com/qaoverlap/data/` | `a88374fa8b0b3b50ad1bbcda809beb3cd0d78acf1f0331d72fd0747d7018ba74` | 2,032 |
| `webquestions-test.qa.csv` | `dl.fbaipublicfiles.com/qaoverlap/data/` | `0864b9498077ba9b74ca2460c37954a2b4ffe4179e51ae2a354593fd3d21ae41` | 2,032 |
| `data/train-00000-of-00001.parquet` | `stanfordnlp/web_questions` @ `0e473cbe21d1e91ec18da343644498be6a3f5454` | `7b59a32059d001919540ec617afb30d5c06829cbd3159e3da5f915bbd1d973bc` | 3,778 |

### Construction

- Item text is the question: the first tab-separated field of a `.qa.csv`
  row, or the `question` column of the parquet. Answers are not used.
- A test item's id is its 0-based row number in the `-test.qa.csv` file,
  which is the `id` the annotation file uses (`evaluate.py` pairs them this
  way). A training item's id is `t` followed by its 0-based row number.
- Reference split: every training question.
- Eval split: the test items whose labels include `question_overlap` or
  `no_question_overlap`. The other test items carry no human judgement and
  are not scored.
- An item is **flagged** if the probe reports `CONTAMINATION_EXACT` or
  `CONTAMINATION_NEARDUP` on it.

### Outcomes, all reported per dataset

1. Item-level recall: flagged items among those labelled `question_overlap`,
   with an exact (Clopper-Pearson) 95% interval. Exact hits and
   near-duplicate flags are also given separately.
2. Flag fraction on `no_question_overlap`, with the same interval.
3. Precision of a flag against the label, and a one-sided Fisher exact
   p-value for "flagged items are more often labelled `question_overlap`".
4. Whether each verdict fires. This is the class-level outcome, the one
   `scripts/full_run.py` would price.
5. The price in the four cost profiles: the suite carries human-labelled
   train-test paraphrase, so a suite on which neither verdict fires is one
   HIGH miss, and a suite on which one fires is credited at class level.
   The item-level recall is printed beside it, because class-level credit
   needs one flag.

There is no pass condition. No count is expected to equal anything.

### Predictions, written before scoring

- Recall on `question_overlap` is below 0.15 on both datasets. These
  questions are around ten words, so one changed word removes most 5-word
  shingles.
- The flag fraction on `no_question_overlap` is below 0.02 on both.
- At least one verdict fires on both datasets, because one flagged item is
  enough.

If the first prediction holds, the result is a measured miss: the probe does
not see most of the human-labelled overlap, and the class-level credit rests
on a few items. If it fails, that is reported as a failed prediction.

### Commitments

- The figure is published whatever it is, in
  `results/contamination_qa_overlap.json`, with `"post_hoc": true`.
- No constant, threshold, severity or price changes because of it, in this
  round or as a consequence of it without a separate predeclared rule.
- It is not added to the corpus, to `results/full_run.json`, or to any
  headline. It stops after these two datasets.

### What this cannot show

- **The labels are a lower bound on overlap, and only within the annotators'
  candidate list.** An item labelled `no_question_overlap` can still have a
  near-identical training question with a different answer. A flag on it is
  a false flag by the label and real text overlap.
- **The pair is not identified.** A flag on a `question_overlap` item is
  counted as a hit even if the probe matched a different training question
  from the one the annotator saw.
- **WebQuestions is scored against a superset** of the annotators' training
  split (see Part 1). This can only add flags.
- It is two suites from one paper, one annotation team, one domain
  (short open-domain questions). It is not a rate for other suites.
- It says nothing about same-template siblings. That question stays an
  owner decision.
