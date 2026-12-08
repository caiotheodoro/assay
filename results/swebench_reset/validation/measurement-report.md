# assay SWE-bench reset v73 measurement report

## 1. Execution facts

**Verified pre-invocation facts.** Immediately before invocation, `/tmp/assay-swebench-reset-workspace-v73` contained exactly the seven regular input files required by the frozen amended design: `assay_reset.py`, `assay-src.tar`, `requirements-lock.txt`, `design.md`, `freeze.json`, `freeze-witness.json`, and `freeze-anchor.json`. It contained no directories, output artifacts, `__pycache__`, or other entries. `/tmp/assay-reset-resource-observer.txt` did not exist.

The sole measurement command was invoked once from that workspace:

```bash
/usr/bin/time -v -o ../assay-reset-resource-observer.txt /usr/bin/env PYTHONDONTWRITEBYTECODE=1 python3 -B assay_reset.py
```

The command exited 0. No implementation, detector, comparator, adapter, extraction, scoring, asset, threshold, freeze, witness, anchor, or verdict-rule edit was made after invocation.

## 2. Terminal artifacts and status

`score.json` exists and has schema version `assay-swebench-reset/1`. Exactly one terminal status is reported by the artifact:

- **terminal status:** `COMPLETE`
- **verdict:** `FIXED_FRAME_ADVANTAGE`

Artifact-level facts:

| artifact | bytes | SHA-256 |
|---|---:|---|
| `predictions.jsonl` | 749,235 | `65fcab6cb9e94b391cbb7efd95906170062ceee375a89e4f83d4a6b484b2a25c` |
| `score.json` | 3,276 | `1fce981695a6393015d1d56ac96440ab84f639be3ecefcefa438031a1a781bc6` |

The predictions artifact contains exactly 3,398 parseable prediction rows: 1,699 for `assay_assert_traceability` and 1,699 for `static_coarse_testname_overlap`. No row-level labels, annotation notes, benchmark text, or row-level benchmark content are reproduced here.

Implementation hashes recorded in `score.json`:

| object | SHA-256 |
|---|---|
| design | `ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299` |
| measurement source | `6f7fb427387a68b3bdd9d820f7406b54043af2a9090de71ad90a2f198dc9ff11` |
| freeze | `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0` |
| witness | `9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6` |
| anchor object file | `1ae700ac051fc8a3203e9b1ffb46c0d7343261cdc8e8aa98af02bb02f8acb217` |

The hosted pre-outcome anchor recorded in the measurement input is repository `caiotheodoro/assay`, branch `assay-swebench-reset-freeze`, commit `f7ec9c88494500d9a32cbaa08feac515522de75d`, anchored at `2026-12-08T17:13:01Z`.

## 3. Fixed frame and primary arithmetic

Frame validation completed with these aggregate cardinalities:

- parquet rows: 2,294
- annotation rows: 1,699
- census intersection instances: 1,699
- positives: 1,039
- strict-negative controls: 197
- primary-excluded instances: 463
- decisive instances: 1,236
- repository clusters: 12

Exact aggregate confusion counts and artifact-rendered rates are:

| arm | TP | FP | TN | FN | sensitivity | specificity | precision | balanced loss | Youden J |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `assay_assert_traceability` | 848 | 147 | 50 | 191 | 0.8161693936477382 | 0.25380710659898476 | 0.8522613065326633 | 0.930023499753277 | 0.06997650024672299 |
| `static_coarse_testname_overlap` | 593 | 110 | 87 | 446 | 0.5707410972088547 | 0.4416243654822335 | 0.8435277382645804 | 0.9876345373089118 | 0.01236546269108817 |

The single primary endpoint, comparator balanced loss minus assay balanced loss, is **0.05761103755563481**. Assay's balanced loss is below the exact input-blind constant-rule loss of 1. These are exact finite-frame counts and artifact-rendered finite decimal values; there is no sampling inference, bootstrap, or confidence interval.

The only negative control is the same 197 strict all-zero human-labelled controls. False-positive rates are:

- assay: **0.7461928934010152**
- comparator: **0.5583756345177665**

## 4. Narrow interpretation and maximum claim cap

The maximum defensible interpretation remains deliberately narrow. On this fixed, public, already annotated SWE-bench frame, one pinned advisory lexical screening probe plus the frozen static adapter separated severe human-labelled false-negative-test cases from unusually strict all-zero controls only to the exact imperfect sensitivity and specificity shown above, while doing exactly 0.05761103755563481 better in balanced loss than one prespecified deliberately coarse input-restricted lexical comparator and beating trivial constant-rule loss. This is retrospective fixed-frame concordance evidence for that advisory screening surface only.

Even this narrow reading is bounded by all of the following:

1. **Spectrum bias.** Controls are unusually clean strict all-zero instances. Severity-1 false-negative instances and instances with underspecification or other issues are excluded rather than treated as ordinary negatives. Reported specificity is best-case fixed-frame specificity for this contrast, not realistic deployment specificity.
2. **Rubric shadow.** The annotation rubric directed annotators to notice tests relying on names, variables, or error messages absent from the issue description. Positive concordance may partly recover the lexical shadow of that human rubric rather than independently validate semantic understanding.
3. **Retrospective contamination.** SWE-bench and the annotations are public and heavily discussed. This is retrospective concordance, not prospective or contamination-free validation. No fitted parameters were learned from these labels, but indirect human design contamination cannot be ruled out.
4. **Unit dependence.** Rows cluster in only 12 repositories and annotation rows are ensemble products, not independent transportable sampling units. No population-transport or independent-sample claim is made.
5. **Comparator bundling.** The production adapter evaluates individual parsed test identities and behavioral added test-patch lines; the comparator evaluates only a coarse union of test-name content words. The contrast bundles per-claim granularity and behavioral-line input enrichment and cannot isolate either component.
6. **Label/oracle trust limits.** The external annotation labels are pre-existing provenance-independent evidence within the frame, but this measurement cannot correct or certify them. Strict negatives are merely the cleanest instances under the frozen all-zero rule, not certified perfect tasks.
7. **Freeze/witness/host trust limits.** The freeze witness consists of attestations and static pre-outcome checks, not proof against collusion. The hosted anchor is an externally visible content-addressed record, but it is not mathematical proof against host tampering, later force-push or deletion, key compromise, collusion, or SHA-1 collision attack. Use of the existing hosted repository may also give a different write-permission set than a dedicated repository would have.
8. **Final-close accounting limitation.** Internal wall, CPU, and RSS accounting run through scoring and prediction serialization before `score.json`; final close is bounded by reserve and externally observed. This is not complete self-measurement of the final close.
9. **Scope limits.** No cost-model savings, deployment economics, natural-prevalence transport, executable-repository validity, dynamic-test validity, RL-environment validity, agent-trajectory validity, assay-wide validation, semantic validation, adapter ablation, rescue analysis, comparison with modern learned systems, or statistical generalization is established.

The small positive saving is exact for this finite frame and should not be inflated. In particular, the assay arm's strict-control false-positive rate is high in absolute terms.

## 5. Resource compliance

The external GNU time observer file `/tmp/assay-reset-resource-observer.txt` exists. Each required line occurred once, parsed successfully, and reported:

| observer quantity | parsed value | cap comparison |
|---|---:|---:|
| user time | 1.71 s | user + system = 2.01 s <= 1,800 s |
| system time | 0.30 s | user + system = 2.01 s <= 1,800 s |
| elapsed wall clock (`0:03.23`) | 3.23 s | <= 1,800 s |
| maximum resident set size | 225,644 KiB = 231,059,456 bytes | <= 1,073,741,824 bytes |
| exit status | 0 | required |

**Resource-compliance determination: resource-compliant.** No observer cap was exceeded, observer evidence was present and parsable, and the exit status was zero.

For comparison, internal `score.json` accounting at its stated pre-final-close boundary reports wall 3.15010518708732 s, CPU 1.9321247019999999 s, peak RSS 231,059,456 bytes, downloaded payload 14,494,301 bytes, and retained written output bytes 15,243,536 bytes. Its accounting-boundary string is `through scoring and prediction serialization before score.json; final close bounded by reserve and externally observed`. The retained-output figure is logical output-byte accounting, not cumulative write syscalls or filesystem block amplification; the download figure is payload accounting, not network overhead accounting.

## 6. Bottom line

The sole invocation completed and produced the terminal artifact. The registered verdict is `FIXED_FRAME_ADVANTAGE`, but the defensible claim is only the narrow retrospective fixed-frame concordance statement above, subject to spectrum enrichment, rubric alignment, contamination, clustered-unit dependence, comparator bundling, label trust limits, hosted-anchor trust limits, and the explicit final-close accounting limitation.
