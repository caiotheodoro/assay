# Pre-registration: does a fresh-process rebuild find unseeded task construction?

Frozen by the annotated tag named in `results/r8_rebuild/score.json` (`freeze.tag`). Written
2026-12-04, before any frame task was built by `assay.rebuild`. After the tag this file is not
edited; a change is a dated entry in `results/r8_rebuild/deviations.json`.

## Why this study exists

The held-out run of 2026-12-03 (`docs/PRE-REGISTRATION-V2-HELDOUT.md`) had three defects that its
own verdict, `PILOT_UNDERPOWERED`, does not excuse:

1. **Its endpoint could be met by saying nothing.** The comparator was a constant floor that pays
   false alarms. A detector with zero findings "saved" 209.0 with interval [209, 209].
2. **Seventeen of its 87 tasks had been opened before.**
3. **The one labelled class the detector could have reported, it could not see.** Eight `lab_bench`
   tasks shuffle samples and answer choices with no seed; upstream later fixed that; `seed_determinism`
   passed all eight, because it replays an environment that is already built.

`src/assay/rebuild.py` was written in response to the third: build the task in three fresh
processes and compare the samples. This study asks whether that check finds the same defect in tasks
it was not written against, with an endpoint that zero findings cannot meet.

## What was seen before the freeze (development set)

`assay.rebuild` was run on five tasks while it was written: `lab_bench_litqa`, `lab_bench_dbqa`
(both `DIFFERS`), `gsm8k`, `arc_easy`, `piqa` (all `IDENTICAL`). The four packages those belong to
(`lab_bench`, `gsm8k`, `arc`, `piqa`; 12 tasks) are excluded from the frame. No other task was built
by `assay.rebuild` before the tag. The test suite uses synthetic fixtures only.

Two things were known that are not blind and are disclosed rather than removed:

- `src/assay/sweep.py::deterministic_task_args` already records that "roughly 35" factories take an
  unseeded `shuffle` and that two sweeps of `paws` differed. That observation is why stratum O2 is
  reported separately. It was made by reading signatures, not by this detector.
- The label counts per stratum were computed before the freeze (they are inputs to the power
  calculation). No outcome was.

## Frame

All 246 tasks registered by `inspect_evals` 0.18.0 (commit `ba8d7ed2`), minus the 12 development
tasks: **234 tasks, 126 packages** (`results/r8_rebuild/frozen/frame.json`). There is no other
exclusion: no static filter, no deny list. Each task carries a stratum fixed by the sweep's own
static filter, not by this study:

| Stratum | Tasks | What this repository had done with them |
|---|---|---|
| U | 101 | Never built. Excluded from the wild sweep as `denied_package` or `container_artifact`, and not in the 2026-12-03 frame. |
| O1 | 79 | In the 2026-12-03 frame: built once by the sweep there, or attempted. |
| O2 | 54 | Passed the static filter: built by the wild sweep, with `shuffle=False` where accepted. |

No task in any stratum was previously built twice and compared. "Unopened" in the strict sense is U
only.

## Labels: not written here

A package is labelled `NONDETERMINISM` iff either holds (`frozen/labels.json`, `frozen/lint_shuffle_rules.json`):

- `inspect-evals-lint` 0.12.0 (Generality-Labs, MIT, PyPI; the version upstream `inspect_evals`
  pins) reports rule IEBP010 `shuffle_choices_seeded` or IEBP011 `shuffle_seeded` as `fail` or
  `warn` on the package's 0.18.0 source. The lint is static: it parses, it does not import or run.
- An upstream commit after 0.18.0 seeds a shuffle in the package (five commits, four packages:
  `gpqa`, `sad`, `truthfulqa`, `mind2web`; SHAs in `labels.json`).

The label applies to every frame task of the package. **32 packages, 45 tasks** are labelled; 189
tasks are not. By stratum: U 7 tasks in 3 packages, O1 20 in 15, O2 18 in 14. This repository
assigned no label and adjudicated none.

What the label is not. It is a property of the source, and the detector observes default-argument
builds. A package whose shuffle is off by default, or sits behind an optional argument, is labelled
and cannot be detected; that is priced as a miss. In the other direction, a build can differ for a
reason the two lint rules do not look for; that is priced as a false alarm. Neither is adjusted
after the fact.

**The label source is itself a detector, and a cheaper one.** A lint that reads source costs
milliseconds and by construction scores zero loss against its own labels. The most this study can
show is that a behavioural check which needs no source access reaches the defects a static rule
reaches. It cannot show the behavioural check is better than the lint.

## Detector and run

`assay.rebuild.rebuild_check(task, builds=3, timeout=600)`: the registered factory called with no
arguments in three fresh interpreters; per sample a SHA-256 of `(input, choices, target)`; the first
5,000 samples in dataset order. `DIFFERS` is a finding; `IDENTICAL` is not; `NOT_BUILT` (a build
raised, timed out, was stopped, or gave no samples) is no finding and is not a pass.

`scripts/r8_rebuild_heldout.py run --tag <freeze tag>`: each task once; a task with a run record is
never run again. Per task a throwaway dataset cache shared by its three builds, deleted afterwards.
The child environment has every `*_API_KEY`, `*_API_TOKEN`, `HF_TOKEN`, `GITHUB_TOKEN` and model
variable removed and `DOCKER_HOST` pointed at a socket that does not exist. Only the task factory
runs: no solver, scorer, sandbox or model. A build is stopped if the task's cache passes 6 GB or the
disk falls under 2 GB free; that is `NOT_BUILT`. Only hashes and counts are kept; no sample text is
written to the repository.

**Admission is an outcome, not a filter.** Gated datasets, missing optional dependencies and
factories that need Docker will fail to build. Nothing is retried, installed or patched to raise the
count. There is no minimum admitted n: a task that is not built contributes no finding, and if it is
labelled it is priced as a miss.

## Arms

| Arm | Flags |
|---|---|
| `assay_rebuild` | `NONDETERMINISM` on a task iff `DIFFERS` |
| `flag_nothing` | nothing |
| `flag_nondeterminism_everywhere` | `NONDETERMINISM` on every task |

Both constants are kept because each is the right floor for one failure. Silence ties
`flag_nothing` exactly. Flagging everything ties `flag_nondeterminism_everywhere` exactly. The
transferred constant floor of the 2026-12-03 run flags eleven classes, none of them
`NONDETERMINISM`; on this single-class truth it is `flag_nothing` plus eleven false alarms a task
and is dominated, so it is not a comparator here.

Costs are the shipped `research-run` profile, unchanged: a missed `NONDETERMINISM` (MEDIUM) costs
8, a false alarm 1. Known before any run: `flag_nothing` loses 360.0 and
`flag_nondeterminism_everywhere` loses 189.0. The second is the binding floor.

## Primary endpoint

On **all 234 tasks** (intention to audit), `research-run`:

> **SUPPORTED** iff every frame task has a run record, and the 95% lower bound of the expected-loss
> saving of `assay_rebuild` over `flag_nothing` is above zero, **and** the 95% lower bound of its
> saving over `flag_nondeterminism_everywhere` is above zero. If only the first bound is above
> zero: **FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR**. Otherwise **NOT_SUPPORTED** (`INCOMPLETE` if a run
> record is missing).

Intervals resample the 126 **packages** with replacement (10,000 resamples, seed 11, percentile):
tasks of one package share a loader and are not independent. Both conditions must hold, so no
multiplicity correction is applied to the pair; nothing else is confirmatory.

Why silence cannot pass: with no finding the saving over `flag_nothing` is 0 in every resample.
With no true finding it is negative or zero. `tests/test_r8_rebuild_heldout.py` asserts both, and
that flagging everything fails the second condition.

## Power, stated before the run

`frozen/power.json` simulates the rule on the frozen frame and labels (300 simulations a cell, 2,000
resamples each; packages admitted, detected and falsely flagged independently). `sens` is P(the
builds differ | labelled and built).

| admitted | sens | P(`SUPPORTED`) | P(lower bound over `flag_nothing` > 0) | median saving over the binding floor |
|---|---|---|---|---|
| 0.5 | 0.3 | 0.0 | 0.59 | -127.0 |
| 0.5 | 0.5 | 0.0 | 0.92 | -93.0 |
| 0.5 | 0.7 | 0.0 | 0.977 | -46.0 |
| 0.5 | 0.9 | 0.007 | 1.0 | -14.0 |
| 0.5 | 1.0 | 0.023 | 1.0 | 5.0 |
| 0.7 | 0.3 | 0.0 | 0.803 | -104.0 |
| 0.7 | 0.5 | 0.0 | 0.99 | -54.0 |
| 0.7 | 0.7 | 0.007 | 1.0 | -2.0 |
| 0.7 | 0.9 | 0.15 | 1.0 | 51.0 |
| 0.7 | 1.0 | 0.347 | 1.0 | 78.0 |
| 0.9 | 0.3 | 0.0 | 0.903 | -81.0 |
| 0.9 | 0.5 | 0.003 | 0.993 | -19.0 |
| 0.9 | 0.7 | 0.14 | 1.0 | 52.0 |
| 0.9 | 0.9 | 0.623 | 1.0 | 115.0 |
| 0.9 | 1.0 | 0.893 | 1.0 | 149.0 |
| 1.0 | 0.3 | 0.0 | 0.917 | -77.0 |
| 1.0 | 0.5 | 0.003 | 0.997 | 1.0 |
| 1.0 | 0.7 | 0.323 | 1.0 | 75.0 |
| 1.0 | 0.9 | 0.887 | 1.0 | 149.0 |
| 1.0 | 1.0 | 1.0 | 1.0 | 181.0 |

False-fire rate 0.05 on unlabelled packages; the 0.0 rows are in the file and differ little.

**This design is not powered for `SUPPORTED` unless nearly everything builds and nearly every label
is detectable.** Power passes 0.8 only at about admitted x sens >= 0.9. The reason is the floor, not
the sample: at 19% prevalence and an 8:1 cost ratio, flagging everything is cheap, and the detector
has to catch roughly three labelled tasks in four of all 45, built or not, to beat it. The frame is
every task the pinned release registers, so there is no larger sample to take. The condition that
requires true findings, the bound over `flag_nothing`, has power above 0.9 once sens >= 0.5 at any
admission examined. That is why the verdict has three levels, fixed here:

- `SUPPORTED`: both bounds above zero.
- `FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR`: only the bound over `flag_nothing` is. This is not support
  for the pricing claim and will not be described as support. It says the detector finds labelled
  defects, more often than a package bootstrap can explain away, and still costs more than flagging
  every task.
- `NOT_SUPPORTED`: neither.

Nothing is known about how many of the 101 never-built tasks will build without Docker or
credentials. A verdict short of `SUPPORTED` in a low-power cell is weak evidence against the
detector and will be reported as that, with the cell named.

## Secondary, descriptive, no verdict

- Each stratum separately, same statistics. **U alone cannot separate**: it has 3 labelled
  packages, and a package bootstrap draws none of them with probability about 0.05, above the 0.025
  the lower bound needs. U is reported because it is the only strictly unopened part, not because it
  can decide anything.
- Strict labels: IEBP010 or an upstream fix only (4 packages).
- Admitted tasks only; the four cost profiles; the confusion table; every `NOT_BUILT` reason.
- Every finding on an unlabelled task is listed. Whether such a finding is a real defect the lint
  missed is not decided by this study; any later reading of them is post hoc.

## What would count against the detector

`NOT_SUPPORTED` with most labelled tasks built and `IDENTICAL`; or many findings on unlabelled
tasks. Either is published in `README.md` with the same prominence a `SUPPORTED` would get.

## Effort

Recorded per task by the harness: wall seconds, child CPU seconds, peak dataset cache bytes. Model
calls 0, GPU 0, labels written here 0, USD 0.

## Amendments

None.
