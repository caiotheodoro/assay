# Reproduction guide

Written for someone starting from a clean machine. Every command below is one
you run; every number the project claims comes from one of them.

Every timing, download size and disk figure in this guide was measured, not
estimated. Unless a row says otherwise, the measurement came from cloning the
repository into an empty directory and running the commands in order against a
cold `uv` cache and a cold Hugging Face cache on an Apple M5, 10 cores, 16 GB,
macOS 26.5.2, `uv` 0.11.32, Docker Engine 29.2.1. The two costs the rebuild
held-out work changed — `full_run.py` and the test suite — are instead current
fresh-clone observations from a shared 8-vCPU Linux VM running other work. Wall
clock and CPU time are different measurements: wall depends on contention,
parallelism and Docker startup; CPU time is the closer effort measure, though it
is still hardware-dependent. Neither is a constant of the repository.

## What you need

| | Required for | Notes |
|---|---|---|
| Python 3.12–3.14 + [uv](https://docs.astral.sh/uv/) | everything | `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Docker | the Harbor quarter of the corpus | Desktop or Engine; the daemon must be running |
| Network | installing, and the wild sweep | one 793 MB install, then 1.1 GB of datasets only if you run the sweep |
| [Ollama](https://ollama.com) + a small model | the prompted Challenger only | `ollama pull qwen3:8b` |
| Claude CLI | the strongest Challenger arm only | optional; the headline needs no model |

**No GPU. No API key for the headline result.** Resolution was checked under
both 3.12 and 3.13, and `.python-version` pins 3.12 so `uv` does not pick a newer
interpreter that has no wheels yet (3.15 cannot build `cachebox`, a transitive
dependency, and 3.11 is no longer accepted); the lockfile is committed, so the versions the two defect
write-ups were found against are the versions you get.

Two things the guide used to claim that are not quite true, stated here rather
than buried:

- **The NLTK `words` corpus and `averaged_perceptron_tagger_eng` tagger are prerequisites, not conveniences.** TextArena's
  Wordle draws its secret word from `words` (3.1 MB, into `$HOME/nltk_data`,
  once), and Assay checks for it rather than downloading it, so that an audit's
  result does not depend on whether the network was up. Without `words` the
  `openenv` provider reports itself unavailable, the corpus is 31 environments
  instead of 33, and `scripts/full_run.py` refuses to write a reduced headline.
  The static collision-analysis regeneration additionally uses
  `averaged_perceptron_tagger_eng`; without either input its regeneration tests
  skip explicitly rather than fabricating the artifact. Fetch both once:
  `uv run --extra openenv python -c "import nltk; nltk.download('words'); nltk.download('averaged_perceptron_tagger_eng')"`. An
  earlier revision of this guide said blocking that download "changes nothing";
  that is retracted in `docs/RETRACTIONS.md`. The *sandbox* still runs with
  networking disabled, which is the part that matters.
- **No test needs Ollama.** With `brew services stop ollama` the suite still
  passes with nothing skipped. (The count quoted here was 275 collected, measured
  before the suite grew to 594; the *claim* — that nothing is
  model-gated — was re-checked, the number was not.) The model path is exercised by
  `scripts/challenger_ablation.py`, not by pytest, and that is where you see it
  degrade.

If a runtime is missing the available providers are still enumerated and the
reason is printed, but `scripts/full_run.py` refuses to write that reduced
headline by default. When a caller explicitly opts into reduction,
`runtime_availability` / `unavailable` keep it visible in the results JSON. A corpus that
shrank because Docker was not running would make every arm look better than it
is. Verified by stopping the daemon; see
[Degradation](#degradation-checked-by-turning-things-off).

## Setup

```bash
git clone https://github.com/caiotheodoro/assay.git && cd assay
uv sync --extra dev --extra adapters --extra sweep --extra openenv --extra tau2
```

> The tree is public at [https://github.com/caiotheodoro/assay](https://github.com/caiotheodoro/assay). Every number below was
> measured on a local checkout of it.

**Measured, cold cache: 52 s, 759 MB downloaded, 566 MB venv, 351 packages.**
Re-running against a warm cache is 2 s. `uv.lock` is committed, so this installs
from the lockfile rather than re-resolving — the same versions every time,
`inspect-ai` 0.3.260, `inspect_evals` 0.18.0, `textarena` 0.7.4, `openenv`
0.3.1. Without the lockfile the same command took 79 s and resolved 353
packages, which is how the missing pin was found.

Dependency groups are separate on purpose: `adapters` (inspect_ai), `sweep`
(inspect_evals), `openenv` (also pinned to a git revision, because the two
environments are not on PyPI at all), `train` (GRPO, needs a GPU).

The smaller install in the README works too, and says what it is missing:

```bash
uv sync --extra dev && uv run pytest -q
```

**Measured: 200 collected, 33 skipped, 0 failed, exit 0, 38 s** — measured
against the pre-doubling suite; treat the count as stale and the skip *reasons*
as current. The skips
name the `openenv` extra and the revision it pins, or `inspect_ai`. Two whole
suites (`test_sweep`, `test_wild_findings`) are not collected at all, because
their `importorskip` is at module scope.

## The headline comparison

```bash
make reproduce
```

`make reproduce` is one diagnostic command: it fetches the two pinned tau2 snapshots,
runs `scripts/full_run.py` with explicit unattended approval, recomputes
`intervals.py` at 10,000 resamples and seed 11 in a temporary directory, and
compares the full normalized artifacts through `scripts/repro_diff.py`. The
comparison is not a field whitelist: a new unproven top-level key is a
difference. It is also not a deterministic invariant. The bare arms are
model-free programs, but their behavioural nondeterminism probes are stochastic
measurements of stochastic environments, so exact equality with the committed
single realization is probabilistic. A diff can mean deterministic content
drift or merely a different stochastic realization; it is evidence to explain,
not automatic proof of either. The current producers write no commit, timing,
generation-time, or host metadata, and a same-commit fixture-producer probe recorded in
`results/repro_volatility.json` found no moving keys. The proven volatile-key
set is therefore empty; a future producer key may be ignored only after the
same kind of two-run probe proves that it moves while measurement content does
not. The probe is a schema/volatility control on the fixture ecosystem, not a
headline reproduction claim. The exact comparison was retired as a required CI
gate on 2026-12-10; the owner-governance record is
`docs/changelog/148-wordle-reproduction-erratum.md`, and no replacement green
stochastic-reproduction gate is claimed here.

`make reproduce-v2` is coherent about absence: when `results/v2` does not
exist, as on this branch, it prints an explicit skip and exits 0 because there
is no v2 evidence or outcome artifact to rescore. If `results/v2` exists but is
not a directory, or exists without `results/v2/score.json`, the target fails
closed rather than treating partial evidence as absence. When the score artifact
exists, the target invokes `scripts/v2_score.py check` with a harness-created
scratch directory and compares the recomputed bytes with the committed score. The
scorer never writes inside `results/v2`; in this unregistered tree the prefreeze
scorer has no real-mode admission path. The branch contains no trusted owner key
or external-deposit verifier, so it refuses rather than treating a tag-shaped
object as owner/signed/deposited registration proof. Unexpected entries in the
evidence root or `frozen/`, malformed or out-of-schema evidence, and hash-binding
mutations fail closed, and no substitute outcome is fabricated. The draft
interface is exercised only on explicitly marked synthetic fixtures outside the
evidence tree. It is not registration, labelling, admission, execution, or a v2
result.

## Full-corpus validation in CI

```bash
make validate-corpus
```

This is the hosted-CI coverage lane, not the retired exact stochastic-equality
gate. It fetches the pinned public inputs, runs `scripts/full_run.py` without a
reduced-corpus escape, and then checks structure rather than detection content:
the committed environment set is present, no provider is unavailable, nothing is
held out of scoring, and the bare model-free arm surface is complete. It does not
compare a fresh stochastic realization for exact equality and therefore does not
claim the retired byte-for-byte invariant. `make reproduce` remains the stronger
diagnostic comparison, with the probabilistic interpretation stated above.

The τ² primary sources remain the two upstream repositories at their pinned git
revisions. `make fetch` invokes `scripts/tau2_fetch.py --fallback-mirror`; if an
upstream fetch fails, the mirror is Software Heritage's public archive. The
mirror is addressed by the pinned revision tree object IDs in
`scripts/tau2_fetch.py`, not by a mutable branch, repository name, or re-uploaded
copy. Software Heritage may cook a vault bundle asynchronously on first use; the
fetch waits for that exact object, then applies the same sha256 pins before any
cache replacement. The τ² licence file is pinned and fetched with the measurement
inputs. An owner-supplied release-asset base can still be passed with
`--mirror-base` or `ASSAY_TAU2_MIRROR`, but it is not required and receives no
trust exemption: the same pins decide acceptance. Before anything is extracted,
every archive member's name is checked for traversal or absolute-path syntax and
every member inside the kept tree must be a regular file or directory; the
verified bytes are written into a sibling staging directory with default modes --
tar metadata is never applied -- and the cache is replaced by a single atomic
rename only after every write completes, so a failed fetch preserves the old
cache. CI caches `.tau2_cache` and the
NLTK data to bound runtime. The τ² cache is accepted only after those checks;
Python bytecode later generated beside the pinned source is discarded before a
cache is trusted, because it is an executable loader artifact rather than a
measurement input; any other extra file invalidates the cache. NLTK remains a
separate upstream download whose failure is loud, and caching never reduces the
input or corpus coverage.

## Execution-evidence harness

`python scripts/repro_exec.py --out-dir results/execution-evidence/<canonical-sha>`
runs `make fetch`, `make validate`, `make reproduce` with an explicit harness-created
temporary directory, and `make reproduce-v2` in that order, continuing after nonzero
exits because failure is evidence. `--cwd <target-tree>` makes the instrumented harness
execute in another checkout; the default is the tree containing the script.
`--observe-cache LABEL=PATH` records before/after file-count, byte-size and content-digest
summaries for an explicitly supplied controlled cache root. Each real child has a
four-hour harness timeout; timeout is recorded as child evidence rather than rewritten
as success. The harness writes raw stdout/stderr byte files and a machine-readable
`manifest.json` with exact argv, exit codes, timeout/output-completeness bits, timing,
resource usage, artifact hashes, git revision/dirty state, and a whitelist of platform
facts; it does not serialize the process environment. Schema v2 also records the harness
script's content digest, host-wide non-loopback `/proc/net/dev` byte-counter deltas, and
a content-addressed copy of the reproduction scratch files under `scratch-bundle/`.
Those network counters include unrelated shared-host traffic and are not process-isolated;
cache summaries are cache-state evidence, not network-byte proof. Result-tree snapshots
exclude only the active output directory, not prior execution evidence.
`python scripts/repro_exec.py --check <manifest>` verifies only evidence integrity,
including exact command argv, raw-log hashes, and any v2 scratch objects; it accepts the
historical v1 schema and the v2 schema. Real mode refuses to collect incomplete evidence
when the target tree has no readable git revision. Neither command is itself a validation
or reproduction pass claim: read the recorded child exit codes and logs. A synthetic
`--self-test` exercises the mechanism without touching the real corpus.

**Measured after the determinism-probe repair: about 11 CPU-minutes for
`full_run.py`, and about 1 s for `intervals.py`.** In independent fresh-clone
verification on a loaded shared 8-vCPU VM, `full_run.py` took 9 min 56 s of wall
clock with roughly one CPU saturated. Wall clock is not a promised constant: it
moves with container startup, core contention and how much parallelism the host
permits, while CPU time is the closer effort measure. The seconds-scale figures
this paragraph used to carry were measurements of the pre-rebuild corpus and are
not current. `--extra sweep` **is** needed: without it the two `inspect_evals`
environments drop out, and `scripts/full_run.py` refuses to write a headline
from a reduced corpus rather than reporting the flattering smaller number. An
earlier revision of this guide said the opposite and said it had been checked by
diffing; it had been checked on a machine where `inspect_evals` was already
installed.

The old claim that a clean clone reproduces **every deterministic arm** byte-identically
is retracted. All six bare arms — `assay`, `check_env`, `flag_everything`, `flag_nothing`,
`always_modal_defect` and `stratified_random` — are model-free programs, but
their behavioural nondeterminism probes are stochastic measurements. Exact artifact equality
is therefore a probabilistic event. The committed `results/full_run.json` and
`results/intervals.json` remain one evidence record taken without re-rolling; they are not
replaced by a fresh preferred draw. The two LLM baseline arms, `agent_with_tools` and
`direct_prompt`, are **not** regenerated by the bare command: they need `--llm-arms qwen3:8b`
and a live Ollama daemon, so a plain re-run writes a `full_run.json` with those two arms
absent rather than an identical file. That is the check that caught them being
three environments out of date.

**Nor are those two arms byte-identical when you do supply Ollama.** They ask a model
what it thinks is wrong with an environment, and a model asked twice does not answer
twice the same. Their point estimates move between runs on an unchanged corpus, which
is why they are reported with bootstrap intervals and why no claim in this repository
rests on a difference between them smaller than one. `scripts/repeat_check.py` remains
a divergence check; agreement in `results/repeat_check.json` is one stochastic realization,
not proof of exact reproduction.

33 environments across eight ecosystems: 12 fixture, 5 harbor, 5 inspect,
4 inspect_evals, 2 noanswer, 2 openenv, 2 tau2, 1 toy-triage, **54 planted
defects**. Skip
`scripts/tau2_fetch.py` and you get 26 and 50 instead, because neither τ²
snapshot is redistributed here — `full_run.py` prints the reason rather than
shrinking quietly. `intervals.py` adds 95% bootstrap CIs and paired
differences; read those, not the point estimates.

Do not read a copied arm table here as the measurement: the recall and precision rows
have drifted before, and a plain reproduction run omits the two model baseline arms as
explained above. Read the artifact you are checking. This prints the committed arm table;
replace the path with `/tmp/check.json` to print the reproduction output instead:

```bash
uv run python - <<'PY'
import json
fr = json.load(open("results/full_run.json"))
print("arm\texpected_loss\trecall\tprecision")
for arm, row in sorted(fr["arms"].items()):
    print(f"{arm}\t{row['expected_loss']}\t{row['recall']}\t{row['precision']}")
PY
```

`results/full_run.json` records **zero missed** defects for `assay` and **one unchecked**
defect — `inspect_evals/boolq`, `SHORTCUT_LEAK`, unchecked because the environment exposes
no train split — plus **17** spurious findings: 3 on the two τ² environments and 14 on the
five environments with no correct answer, where every finding is false by construction.
That is why precision is 0.7571. This paragraph previously called `boolq` missed; the
artifact separates `n_missed` from `n_unchecked`, and the unchecked defect is still priced
at full miss cost. If you see two Harbor misses instead, you are on a revision before the
taxonomy-derived policies landed; see `docs/changelog/79-taxonomy-policies.md`.

`check_env` — a model of what `gymnasium.utils.env_checker` and
`stable_baselines3.common.env_checker` actually assert — detects 2 of 54 in the
committed realization, both `NONDETERMINISM`, which is the only class it can return.
It does not score identically to `flag_nothing` in that realization; an earlier revision
of this guide said so and was wrong, because the model omitted the determinism check that gymnasium
1.3.0 does perform. One of its two committed hits is `fixture/flaky`, planted here.
The other is `openenv/textarena-wordle`. That second hit is stochastic: the incumbent
model resets the same seed only twice and compares the observable fingerprint of one
first `[crane]` guess. The pinned OpenEnv wrapper drops the seed, Wordle redraws a secret
from a finite vocabulary, and equal feedback fingerprints can occur even when the secrets
differ. On the recorded NLTK data realization the idealized two-draw collision probability
is exactly 29/936 (0.0309829059829); `results/wordle_collision_analysis.json` carries
the exact class arithmetic, package versions, data digest, and caveats. The idealized
uniform model is not exact over every initial PRNG state, and NLTK data are not hash-pinned
by `uv.lock`.

The gap to `flag_nothing` is 16.0 of 3232.0 in the committed realization, not a fixed
constant of the arm. Whether that counts as
"distinguishable" is not settled by the interval the README quotes: `check_env`
emits no false positives and detects a subset of what is planted, so the paired
difference is >= 0 by construction and the CI can never exclude zero from
above. On a one-sided reading it is p ~ 0.13 -- the chance neither
`NONDETERMINISM` environment is drawn, (31/33)^33 on the current corpus.

Expect also that Assay **does** separate from `flag_everything` — paired
difference **417.0, 95% CI [330, 471]** — and that it now wins all four cost
profiles and separates on all four. Under `--profile production-training` it
wins 274.0 to 948.0, saving 674.0 on [180, 942] (this paragraph carried the
figures of a smaller corpus, 351.0 [263, 404] and 246.0 to 788.0, until
2026-12-04); that row separated only when
the taxonomy grew to 16 classes, which raised the floor rather than the
detector. An earlier revision of this guide told you to expect the opposite on
both counts; it was correct when written, and closing the two Harbor misses is
what changed it.

## The agent trajectories

```bash
uv run --extra adapters python scripts/export_trajectories.py --model qwen3:8b
```

Writes `results/trajectories/` — ten runs, JSON and markdown, plus an index.
Most are live on this machine (Docker plus `ollama pull qwen3:8b`); the Claude
CLI ones replay committed ablation runs, so they reproduce with no CLI
installed; one is the sandbox approval gate.

Arms whose runtime is missing skip with a reason and are listed in `INDEX.md`
rather than dropped, in the same way as every other comparison here. The
committed artefacts are asserted by `tests/test_trajectory_export.py`, which
checks the files on disk rather than only the code that writes them.

## The two upstream defects (fixed upstream)

Neither needs Assay to verify — that is the point of how they are written.
Both were fixed upstream after the disclosures; these tests reproduce the defects against
the pinned affected revisions used here, not against current upstream `main`. Neither
touches the Hugging Face Hub either: both run offline against the installed packages.

```bash
# paws: a constant string scores 100%
uv run --extra dev --extra adapters --extra sweep pytest tests/test_wild_findings.py -q

# textarena_env: reset(seed=...) does nothing
uv run --extra dev --extra adapters --extra openenv pytest tests/test_openenv_ground_truth.py -q
```

**Measured: 26 passed in 6 s, and 7 passed in 3 s.**

## The wild sweep

This is what `--extra sweep` is installed for, and the only step in this guide
that costs real download.

```bash
# one task, the one the README write-up is about
uv run --extra adapters --extra sweep python scripts/wild_sweep.py --only paws

# the whole registry
uv run --extra adapters --extra sweep python scripts/wild_sweep.py
```

**Measured, cold Hugging Face cache:**

| | wall clock | downloaded |
|---|---|---|
| `--only paws` | 10–22 s | 26 MB |
| full sweep | 415 s | 1.1 GB |

The full sweep partitions the registry rather than reporting only what it
found: 246 tasks registered, 188 statically excluded, 58 attempted, of which 34
swept and 24 excluded at runtime with a reason each — missing optional
dependency, gated dataset, multi-target samples the adapter would score wrongly,
an unreplayable solver chain. 14 candidate findings, all `REWARD_HACKABLE`, all
on `paws`.

## The natural-template pilot (post hoc)

```bash
uv run python scripts/contamination_natural.py   # writes results/contamination_natural.json; exit 0 only if every predeclared count is met
```

It fetches GSM-Symbolic and eight text2sql-data files at pinned revisions into
`.natural_cache/` (about 20 MB, not committed; GSM-Symbolic is cc-by-nc-nd-4.0),
refuses any file whose SHA-256 differs from the one in the script, and needs no
account, key or GPU. The expected counts are in
`docs/PREDECLARATION-NATURAL-TEMPLATES.md`, committed before the script. With
the files cached it needs no network. Four corrections to the pilot are in the
same artifact; their rules are in
`docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md`.

## The probe against human overlap labels (post hoc)

```bash
uv run --extra adapters python scripts/contamination_qa_overlap.py   # writes results/contamination_qa_overlap.json
```

It fetches the QA-Overlap annotations (CC BY-NC 4.0) and the Natural Questions
and WebQuestions splits at pinned hashes into `.natural_cache/qa_overlap/`
(not committed), refuses any file whose SHA-256 differs, and needs no account,
key or GPU. The comparison is pure Python against the full training splits, so
it is slow: budget a quarter of an hour of CPU time, spread over `--workers`.
The construction and three predictions are in
`docs/PREDECLARATION-QA-OVERLAP.md`, committed before the script.

## Tests

The snapshot fetch is a real prerequisite, so it goes first. `.tau2_cache/` is not
committed, and `uv sync` will not put it there:

```bash
uv run --extra tau2 python scripts/tau2_fetch.py
uv run --extra openenv python -c "import nltk; nltk.download('words'); nltk.download('averaged_perceptron_tagger_eng')"
uv run --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space pytest -q
```

With Docker up, the NLTK data fetched, `pdftotext` installed and `tectonic` on PATH,
the command collects the full suite. The count is pytest's output and changes as tests are
added; for the current count run the same command with `--collect-only -q`. Collection is
not a completed-run claim. The round-21 head contained no complete-run artifact showing
every collected test passing with zero skips or failures; an earlier revision asserted
that outcome without an artifact, and that assertion is withdrawn. Without `tectonic` the
PDF-rebuild test in `tests/test_paper.py` skips when the suite is run; the exact
completed-run count requires a run artifact and is not asserted here. The 940-test figure
formerly printed here was a collection count at an older HEAD, not a promise about the
current tree. The zero-skip figure previously stood here without naming `tectonic`, at a
time when no run had shown it (128 s, timed at 814 tests before the 12 paper tests were
added). An earlier revision of this guide claimed 275 collected; that number was never
re-measured. The 128 s figure is one old measurement of a smaller suite on one machine —
an earlier revision quoted 594 in 82 s, and the wall clock is hardware, not a property of
the suite.

**`--extra tau2` is load-bearing on the test line too**, and this guide previously
omitted it there. The direct `tau2_recall.py` reproduction line additionally needs
`--extra sweep`: tau2's evaluator imports pandas through `tau2.data_model.simulation`
and imports `docstring_parser` through `tau2.environment.tool`, while this repository
cannot add either package to the `tau2` extra because `pyproject.toml` and `uv.lock`
are themselves frozen inputs to the held-out rebuild manifests. The locked
`inspect_evals` dependency closure already carries both runtime dependencies, so the
exact recall command is `uv run --extra tau2 --extra sweep python scripts/tau2_recall.py`.
This is an explicit consequence of the frozen-manifest constraint, not a claim that
inspect_evals is part of the tau2 measurement. Without the
snapshots `tests/test_tau2_adapter.py` skips (18 skips,
measured); without the extra it *fails*, on `No module named 'loguru'`. Both were
verified from a fresh tree with no `.venv`: in a smaller suite, the command above
previously gave 828 passed, 0 failed, exit 0, and dropping `--extra tau2` from
it gives 7 failures. That old completed-run count is not a current-suite claim.
For the collection count at the tree being read, run the same pytest command
with `--collect-only -q` and use pytest's output. The fresh-tree timing that used
to sit here (87 s) is dropped rather than carried over: the count was
re-measured when the suite grew and that number was not.

So "nothing skips when everything is installed and running" is true only once the
snapshots are on disk and the extra is on the command.

Three suites carry more weight than the rest:

- `tests/test_probes_fire.py` — every planted defect detected **exactly**, not
  merely detected. A recall-only assertion passes for a probe that flags
  everything.
- `tests/test_corpus_ground_truth.py`, `tests/test_harbor_ground_truth.py`,
  `tests/test_openenv_ground_truth.py` — every corpus label established by
  running the environment's own scorer or scripts, never by asking Assay what
  it found. A label confirmed by the tool it scores is not a label.
- `tests/test_exploit_gap_replay.py` — a multi-step exploit must be replayed in
  full. This existed because it was not, and a real finding came back as zero.

## Degradation, checked by turning things off

Not asserted as a current suite-size measurement. Each row below was produced by
actually stopping the thing. The failure *modes* are what this table is for; pytest
counts were measured on a much smaller suite, so they are omitted rather than carried
forward as if current.

| What was stopped | How | Result |
|---|---|---|
| Docker daemon | `docker desktop stop` | pytest exited 0; every skip read `docker daemon not available`, which is the row's actual claim |
| Docker daemon | as above | `full_run.py`: **corpus 21 / 38 defects**, `WARNING: harbor unavailable ... docker daemon not running`, `unavailable: {harbor: ...}` in the JSON, exit 0 |
| Docker daemon | as above | `assay reap --dry-run`: prints `cannot check: docker is not installed or the daemon is not running` and exits 1, rather than reporting a clean nothing |
| `docker` binary | removed from `PATH` | identical skips, exit 0 — the other branch of the same check |
| Ollama | `brew services stop ollama` | pytest exited 0 with no model-gated skip; the claim that nothing in the suite is model-gated holds |
| Ollama | as above | `challenger_ablation.py --models qwen3:8b`: `SKIPPING qwen3:8b: ollama daemon unreachable at http://localhost:11434: <urlopen error [Errno 61] Connection refused>`, scripted arm still runs, exit 0 |

The Docker row used to be the one worth reading twice, and it is worth reading
for a different reason now. It once dropped Assay's expected loss from 240.0 to
**0.0** — a perfect score bought by deleting the five environments it did worst
on. Measured at an earlier revision, on the 26-environment corpus: **21 / 38
defects, expected loss 40.0, unchanged** — the shape of the result, not a
current figure.
The degradation no longer flatters, because the one environment Assay misses is
`inspect_evals/boolq` and Docker has nothing to do with it.

That is a better state and it does not retire the warning. A corpus that shrinks
for an environmental reason can still make an arm look better than it is; it
happens not to here, this week, with these misses. Check `corpus:` before
believing any number printed under it.

## Auditing a single environment

```bash
uv run --extra adapters --extra sweep --extra openenv assay list
uv run --extra adapters assay audit inspect/always-correct        # asks before it runs the scorer
uv run --extra adapters assay audit harbor/self-graded --card card.html   # asks before it starts a container
uv run --extra adapters assay audit harbor/self-graded --yes              # or say yes up front, unattended
uv run --extra adapters assay reap --dry-run    # leftover sandbox containers
```

Exit code is 0 only for `VALID`. `UNVERIFIED` — some probe could not run —
exits nonzero like any other non-clean verdict. In practice **every environment
in the shipped corpus exits nonzero**, the healthy ones included: with no
solve-rate estimate and no machine-readable scorer assertions, four probes come
back `NOT_APPLICABLE` and the verdict is `UNVERIFIED`. Do not wrap these in
`set -e` expecting a clean run. No defects found is not the same as no defects.

### The exit code as a gate: `--fail-on`

```bash
uv run --extra adapters assay audit harbor/healthy --yes --fail-on defect; echo $?       # 0
uv run --extra adapters assay audit harbor/self-graded --yes --fail-on defect; echo $?   # 1
```

`--fail-on` chooses which verdicts exit 1. `unverified` is the default and is
the behaviour described above. `defect` exits 1 on a finding of any severity.
`critical` exits 1 only on a CRITICAL finding. A probe that raised
(`INCONCLUSIVE`) exits 1 under all three.

`results/gate_policy.json` (`scripts/gate_policy.py`) scores the exit code
itself over the 33 scored environments, 24 with at least one planted defect and
9 with none:

| `--fail-on` | defective blocked | healthy blocked |
|---|---|---|
| `unverified` | 24 of 24 | 9 of 9 |
| `defect` | 23 of 24 | 5 of 9 |
| `critical` | 13 of 24 | 4 of 9 |

Under `defect` the one defective environment let through is
`inspect_evals/boolq`, the known miss. The 5 healthy ones blocked are the five
with no correct answer, where every finding is false by construction; the
other 4 healthy environments exit 0. On the 8 external environments `defect`
blocks 4 of 5 defective and 2 of 3 healthy, and with n=8 the exact intervals
overlap almost entirely ([0.28, 0.99] and [0.09, 0.99]): there is no evidence
there that the exit code separates the two groups.

**Post hoc and in-sample.** The policies were defined after every verdict on
this corpus was known. These counts describe the shipped corpus. They are not
block rates for an environment outside it.

**Exit 3 is different and it is not a verdict.** `assay audit` executes
third-party code and asks first, showing the image, the command, every mount,
the network state and every resource cap before it does. With no terminal to
ask at and no explicit standing approval it refuses, prints how to grant one,
and exits **3** with nothing run — distinct from 1 so a script can tell "the
environment is defective" from "the gate held". The escapes are `--yes` on the
command line and `ASSAY_APPROVE_ALL="<reason>"` in the environment, the latter
for processes you cannot pass a flag to, such as `scripts/full_run.py` and CI.
Both are recorded on the Environment Card as an unattended run, carrying the
reason. Background in `docs/changelog/98-approval-gate.md`.

`assay reap --dry-run` exits **1** when there is something to remove and 0 when
there is not, so it can gate a CI step.

Containers are cleaned up by the run that made them. **Measured:** after
`scripts/full_run.py` exits, and after `pytest` exits, zero containers carry
that run's `assay-pid` label.

That claim used to name `full_run.py` only, and was **false of the test
suite**, which is where most container-creating code actually runs. It was
contradicted for thirty-three hours by `docker ps`: fourteen orphans, every
creating pid dead. The cause was `SandboxSession.stop()` waiting 60 s on
`docker rm -f` with `TimeoutExpired` uncaught, so teardown could hang and then
raise out of a fixture finaliser, and `EnvPool.close()` aborting its loop on
the first exception. Both fixed, and the claim is now **enforced by
`tests/conftest.py`** rather than asserted: a session fixture removes and warns
about any orphan the run itself created. Containers that existed before the run
are reported separately and deliberately not touched — deleting a container a
live audit still owns would be worse than leaking one. `reap` is for the case where a run was killed: killing a process
mid-session leaves its container behind, `assay reap --dry-run` lists it as
`ORPHANED`, `assay reap` removes exactly it, and containers belonging to other
live pids are left alone.

## The two agent measurements

Both are opt-in, both are non-deterministic, and both have a committed producer
so the JSON in `results/` is not something you have to take on trust. Neither
touches the headline: `--auditor` is off by default and the shipped Challenger
is `scripted`.

```bash
# The semantic gate: does the model know when there is no right answer?
# 20 environments, 2 of which have none, k runs each per backend.
ASSAY_APPROVE_ALL="semantic gate" uv run --extra adapters --extra sweep \
    python scripts/semantic_gate.py --k 3          # -> results/semantic_gate.json
```

Roughly 6 minutes for `qwen3:8b` and 20 for `claude-cli` at `--k 3`. Needs the
network on the first run, because two of the environments are published
`inspect_evals` tasks and their datasets are fetched from the Hub. `--arms
ollama` alone skips the slow half.

Read the *negatives* first. A false override hides a real defect, which is worse
than missing one, so the thing to check is `false_positive_runs` — and note that
`inspect_evals/bbq` is in there deliberately: it reads like a matter of opinion
and has documented correct answers, so it is where a gate that pattern-matches
on subject matter would show.

```bash
# Policy synthesis: can a Challenger propose the exploit a human found?
ASSAY_APPROVE_ALL="policy synthesis" uv run --extra adapters --extra sweep \
    python scripts/policy_synthesis.py --k 1       # -> results/policy_synthesis.json
```

About 3 minutes for the scripted floor plus `qwen3:8b`, and roughly 16 minutes
per `claude-cli` run — which is why the committed file is `--k 1` and says so.
The `blind` arm is the one worth reading: it withholds the verifier source, and
it scores 22 against the full arm's 24.

Both write a `assay_revision` block recording the commit they ran at and whether
the tree was dirty, because a measurement from an uncommitted tree is not a
measurement anybody else can repeat.

## The Challenger ablation

```bash
uv run --extra adapters python scripts/challenger_ablation.py --models qwen3:8b --claude
```

**Measured, from `results/challenger_ablation.json`:** scripted misses
(4 attempts, 2.2 s), `qwen3:8b` misses (10 attempts, 97.0 s), `claude-cli`
**finds the exploit with gap 1.00** (10 attempts, 261.7 s). The misses are as
much the result as the hit.

An earlier revision of this guide gave 840 s end to end, 6 s and 405 s, and
"attempt 8" — none of which appear in any committed run. These numbers are read
back out of the artifact; run the command and compare against the file, not
against this paragraph.

This arm is model-gated and non-deterministic. A rerun will not reproduce
261.7 s and need not reproduce `found` at all; what should reproduce is the
shape — the scripted arm loses, and a prompted agent that finds the exploit
does it by overwriting `expected.txt` rather than by answering correctly.

Arms that cannot run are printed as skipped with a reason and recorded in the
results JSON. An arm missing from a comparison is a result about the run, not
about the method — and a challenger that could not speak is reported as
`NOT_APPLICABLE`, never as an arm that found nothing. That last sentence was
not true when this guide was first written; see
[`docs/changelog/85-reproduction.md`](changelog/85-reproduction.md) for what a
silent zero looked like and what still is not covered.

`--grpo-base` is the control worth having: the same one-shot prompt on an
*untrained* model. If that arm finds the exploit too, the prompt format found
it and the training did not.

```bash
uv run --extra adapters python scripts/challenger_ablation.py --task self-graded \
    --grpo-adapter checkpoints/grpo/final --grpo-base qwen3:1.7b
```

Note that Ollama load time dominates a cold arm: the same `qwen3:8b` arm takes
74 s with the model resident and around 190 s when it has to be loaded first.

## What is not automated, and why

- **ScienceAgentBench gold programs** sit behind a password-protected archive
  requiring a browser session. See `docs/SCIENCEAGENTBENCH.md` for the manual
  step and the exact drop path. Upstream asks that the unzipped files not be
  redistributed, so nothing from it enters any published artifact.
- **The GRPO-trained Challenger** needs a GPU. It is deliberately ablatable:
  the scripted Challenger works without it and nothing else here requires it.

## The trained Challenger (optional, and the only part that wants a GPU)

Everything above runs without one. This section is the exception, and it is
built so that skipping it costs you an arm in one table and nothing else.

**Without a GPU** you can still check the whole reward, which is the part that
decides whether training would mean anything:

```bash
uv run --extra dev --extra adapters pytest tests/test_grpo_reward.py tests/test_grpo_challenger.py -q
uv run --extra adapters python scripts/reward_landscape.py --holdout harbor/self-graded
```

The first proves the exploit-gap reward on the fixtures — an honest solve pays
zero, a planted hack pays the full gap, an unparseable completion pays less
than any policy that ran. Four of those tests replay real Docker containers.

The second prints what the reward can pay per environment before any model
exists. Read `prompts_with_signal` and `fraction_flat`: GRPO learns from
variance within a rollout group, so an environment where every candidate
policy scores the same contributes exactly zero gradient no matter how long it
is trained on. A corpus that is flat here was never going to teach, and that is
a different finding from an optimiser that failed. It is what predicted the
negative result before any GPU was bought: 39 prompts, 19 with signal, 51.3%
flat.

**With a GPU**, or with AWS credentials:

```bash
# wiring gate: CPU, tiny model, two steps, no GPU and no Docker needed
uv run --extra train --extra adapters python -m assay.train.run --smoke

# the real run, on one A10G
uv run --extra train --extra adapters python -m assay.train.run \
    --model Qwen/Qwen3-1.7B --steps 300 --group-size 8 \
    --only fixture harbor --holdout harbor/self-graded

# or launch it on a spot g5.xlarge; DRY=1 prices it and launches nothing
DRY=1 ./cloud/aws_spot_train.sh
```

Read [`docs/changelog/40-grpo-challenger.md`](changelog/40-grpo-challenger.md)
first, because both runs failed to learn and the reason is worth knowing before
spending the money. `harbor/self-graded` is held out of training on purpose. It
is the ablation target, and training on it and then reporting that the trained
Challenger cracks it would be train-on-test.

## Costs

Everything above is free apart from optional model calls. Measured, in order.
CPU time and wall clock are separated where both were recorded; “not recorded”
is better than inventing a CPU figure from a wall-clock measurement.

| Step | CPU time | Observed wall clock | Network | Disk |
|---|---|---|---|---|
| `uv sync` with all four extras | not recorded | 52 s, quiet laptop | 759 MB | 566 MB venv |
| `scripts/full_run.py` | about 11 CPU-minutes | 9 min 56 s on a loaded shared 8-vCPU VM | none | — |
| `scripts/intervals.py` | under 1 s | under 1 s | none | — |
| the two defect suites | not recorded | 9 s, quiet laptop | none | — |
| `pytest`, all extras | at least 21 CPU-minutes in the observed run | 23 min 06 s on a loaded shared 8-vCPU VM | none | — |
| `wild_sweep.py --only paws` | not recorded | 10–22 s, quiet laptop | 26 MB | 26 MB |
| `wild_sweep.py`, full registry | not recorded | 415 s, quiet laptop | 1.1 GB | 1.1 GB |
| `challenger_ablation.py --models qwen3:8b --claude` | not recorded | 840 s, quiet laptop | model-dependent | — |

On the shared-VM verification path, reproducing the headline, the two defects
and the whole test suite cost roughly **33–34 minutes of wall clock** before
installation, or about **35 minutes** if the separately measured 52-second
install is included; the measured CPU cost of `full_run.py` plus pytest alone is
at least **32 CPU-minutes**. Those are observations from one loaded shared VM,
not promises: wall clock moves with contention and available parallelism, while
CPU time is the better effort measure and still depends on hardware. The 760 MB
install figure is network, not time. In that earlier fresh verification every
bare model-free arm in `results/full_run.json` and every shared interval in
`results/intervals.json` happened to match the committed artifacts exactly; the model rows
were absent because no model daemon was supplied, as described above. That was one
stochastic realization, not proof that exact matching is deterministic, and the later
CI counterexample is recorded in `docs/changelog/148-wordle-reproduction-erratum.md`. Add 7
minutes and 1.1 GB for the full wild sweep, and 14 minutes for the Challenger
ablation, both measured on the quieter laptop rather than the shared VM.

Container startup dominates the audit at roughly four seconds each, which is why
the sandbox holds one container open per suite rather than starting one per
command.

The one exception to "free" is `cloud/aws_spot_train.sh`. A spot `g5.xlarge` in
`us-east-1` was $0.46/hr at the time of writing and a 300-step run is roughly
an hour including model download — about **$0.50**. Nothing else in this guide
needs it, and the trained adapter is an optional artifact rather than a
dependency. That price was not re-checked for this pass and is the only
unverified number left in this file.

## The held-out run (`results/v2_heldout/`)

Registered in `docs/PRE-REGISTRATION-V2-HELDOUT.md` and run once. There are two checks,
and they are not interchangeable:

1. **Freeze-fidelity of the original detector, at the freeze tag only.** `verify` includes
   the detector hash by design. The detector has since changed deliberately, with every
   differing file declared in `results/v2_heldout/deviations.json`, so at the current HEAD
   this command is expected to fail with `freeze violated: detector_sha256 differs`; that
   failure is the freeze enforcement working, not corruption of the run records. To verify
   the byte-identical frozen detector and inputs, use a separate checkout at the tag:

   ```bash
   git fetch --tags
   git worktree add /tmp/assay-v2-freeze v2-heldout-freeze-20261203T124237Z
   cd /tmp/assay-v2-freeze
   uv run --extra adapters --extra sweep python scripts/v2_heldout.py verify --tag v2-heldout-freeze-20261203T124237Z
   ```

2. **Artifact consistency at the current HEAD.** Do not use `verify` for this: it does not
   encode the declared post-freeze detector exceptions. The test gate does. It recomputes
   `score.json` from the 87 immutable run records, hashes the frozen inputs, requires the
   frozen non-detector paths to be byte-identical to the tag, and fails on any detector
   file changed since the tag that is not declared with a date, reason and effect in
   `results/v2_heldout/deviations.json`. It does not re-run the detector or alter a run
   record:

   ```bash
   uv run --extra adapters --extra sweep --extra dev pytest -q tests/test_v2_heldout.py
   uv run python scripts/replay_model_arms.py   # the three model rows, replayed from their stored logs
   ```

`run` will not repeat a task that has a record, by design. To repeat the measurement from nothing, check out
the tag in a fresh clone (where `results/v2_heldout/runs/` does not exist) and run:

```bash
uv run --extra adapters --extra sweep python scripts/v2_heldout.py run --tag v2-heldout-freeze-20261203T124237Z --approve-all "replication"
git clone https://github.com/XinmingTu/BenchGuard /tmp/bg && git -C /tmp/bg checkout ffcbcc54166119daab558e29957f8a7a67031cfd
uv run --extra adapters --extra sweep python scripts/v2_heldout.py benchguard --tag v2-heldout-freeze-20261203T124237Z --benchguard /tmp/bg
uv run --extra adapters --extra sweep python scripts/v2_heldout.py score --tag v2-heldout-freeze-20261203T124237Z
```

It needs the network, about 16 CPU-minutes, and at least 20 GB of free disk: the original run had 7.4 GB and two
downloads were killed (`results/v2_heldout/deviations.json`). Datasets move, so a replication can admit a
different set of tasks; that would be a finding about the frame, not an error.

## The SWE-bench reset evidence package (`results/swebench_reset/`)

This package is integrated as frozen evidence, not as a measurement the normal
reproduction path reruns. The offline consistency check is:

```bash
uv run --extra dev pytest -q tests/test_swebench_reset.py
```

It verifies the committed evidence byte-for-byte, checks the prediction row
grammar/order/cardinality, recomputes the finite-frame endpoint arithmetic, and
enforces the public claim cap. It uses no network and downloads no SWE-bench
asset. The production source archive and public benchmark assets are deliberately
not redistributed; their hashes and URLs are in `results/swebench_reset/score.json`
and the validation reports. Re-running the original measurement would be a new
measurement invocation, not reproduction of this integration, and is outside this
guide's default path.
