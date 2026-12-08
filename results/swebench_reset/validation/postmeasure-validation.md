# Independent post-measurement validation — assay SWE-bench reset v73

**Verdict: ACCEPT for publication only under the narrow fixed-frame claim cap already stated in `measurement-report.md`.**

This is post-outcome validation, not a second confirmatory measurement. It does not alter, rescue, or replace the frozen terminal measurement. No production checkout, freeze/witness/anchor file, `predictions.jsonl`, `score.json`, observer evidence, or measurement workspace file was modified.

## 1. Validation boundary

Verified directly by this validator:

- exact bytes, canonical serializations, schemas, hashes, counts, ordering, and numeric arithmetic of terminal artifacts;
- independent re-download and byte/hash verification of the two public input assets;
- independent parsing of the annotation ZIP member and parquet frame;
- independent execution of the pinned production probe/comparator logic loaded from the byte-verified production archive, without importing or executing `assay_reset.py`;
- byte-for-byte reproduction of `predictions.jsonl` and exact reproduction of the endpoint/verdict;
- presence, uniqueness, parseability, and cap compliance of the GNU time observer evidence;
- consistency of the measurement report's numerical and interpretive claims with the artifacts and design cap;
- current hosted-anchor ref/tree/file content at the validation time.

Not independently provable post hoc:

- that the measurement command was invoked exactly once and never retried outside the visible workspace;
- that no concealed pre-outcome row exposure, collusion, host manipulation, or out-of-band process occurred;
- the operator's assertions that no implementation or governance file was edited after invocation.

The prefreeze witness and independent hosted-anchor reports attest the pre-invocation boundary, and current file state/mtimes are consistent with it, but post hoc file state cannot prove those process facts. This is an inherent governance-trust limitation, not a newly found artifact discrepancy.

## 2. Exact validation commands

The validation workspace was separate:

```bash
rm -rf /tmp/assay-reset-v73-validation
mkdir -p /tmp/assay-reset-v73-validation/downloads
cd /tmp/assay-reset-v73-validation/downloads
curl -fsSLo swe-bench-annotation-results.zip https://cdn.openai.com/introducing-swe-bench-verified/swe-bench-annotation-results.zip
curl -fsSLo test-00000-of-00001.parquet https://huggingface.co/datasets/princeton-nlp/SWE-bench/resolve/main/data/test-00000-of-00001.parquet
sha256sum swe-bench-annotation-results.zip test-00000-of-00001.parquet
wc -c swe-bench-annotation-results.zip test-00000-of-00001.parquet
```

Observed exactly:

```text
b9297c31f6c2ef712218b5bb2830bd47a7f600dedf6b927191d0170177266ab9  swe-bench-annotation-results.zip
db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb  test-00000-of-00001.parquet
 2397074 swe-bench-annotation-results.zip
12097227 test-00000-of-00001.parquet
14494301 total
```

The independent validation program was written as `/tmp/assay-reset-v73-validation/independent_validate.py` and run exactly as:

```bash
cd /tmp/assay-reset-v73-validation
PYTHONDONTWRITEBYTECODE=1 python3 -B independent_validate.py
```

Final validation-side file identities:

| validation file | bytes | SHA-256 |
|---|---:|---|
| `independent_validate.py` | 26,678 | `070cab55f1bbbad4761df1713b3354504188628d2ccb883aca3a9e9a00febc8b` |
| `validation-result.json` | 15,103 | `f367526b4e59f4b74ef84c6be43d4a95b0580ab84a4a8805f08a9487cda19cf9` |
| `final-run.stdout` | 1,205 | `401be9992c5e25bd563e26d09cd2b917bda9a19fd96f49e827b0602069d98a5f` |

The final stdout began with:

```text
{"all_checks_passed": true, "discrepancy_count": 0}
```

The governing design and workspace design copies were compared exactly:

```bash
sha256sum /home/ubuntu/repos/research-unit-campaign/quality940/round73/assay-anchor-amendment/design-anchor-amended.md /tmp/assay-swebench-reset-workspace-v73/design.md
cmp -s /home/ubuntu/repos/research-unit-campaign/quality940/round73/assay-anchor-amendment/design-anchor-amended.md /tmp/assay-swebench-reset-workspace-v73/design.md
```

Both SHA-256 values were `ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299`; `cmp` exited 0.

Hosted anchor re-verification commands were:

```bash
cd /tmp/assay-reset-v73-validation
git ls-remote https://github.com/caiotheodoro/assay.git refs/heads/assay-swebench-reset-freeze
git clone --filter=blob:none --no-checkout --single-branch --branch assay-swebench-reset-freeze https://github.com/caiotheodoro/assay.git anchorclone
cd anchorclone
git rev-parse HEAD
git show --pretty=format:%H%n%P%n%T --no-patch HEAD
git ls-tree -r HEAD
git show HEAD:freeze.json | sha256sum
git show HEAD:freeze-witness.json | sha256sum
```

Observed relevant output:

```text
f7ec9c88494500d9a32cbaa08feac515522de75d	refs/heads/assay-swebench-reset-freeze
f7ec9c88494500d9a32cbaa08feac515522de75d
100644 blob e12226f5dd6cf531ed392f61c67c1dea5c7fd19c	freeze-witness.json
100644 blob b395cdbba095b54fb554a56ab51e9d6aa9235c3d	freeze.json
f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0  -
9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6  -
```

The parent line in the formatted commit inspection was empty; the commit is parentless. The root tree had exactly the two regular file entries above. This validates hosted content at validation time only; it is not proof against later force-push/deletion, host compromise, collusion, key compromise, or SHA-1 attack.

## 3. Artifact schema and canonical serialization validation

All 44 programmed checks in `validation-result.json` passed. Specifically:

### 3.1 `score.json`

- bytes: 3,276
- SHA-256: `1fce981695a6393015d1d56ac96440ab84f639be3ecefcefa438031a1a781bc6`
- parses as JSON;
- exact bytes equal canonical serialization under the design's `sort_keys=True`, compact separators, UTF-8, `ensure_ascii=False`, `allow_nan=False` rule;
- no trailing newline;
- exact top-level key set and no others: `schema_version`, `terminal_status`, `verdict`, `implementation`, `assay`, `assets`, `frame`, `primary_endpoint`, `negative_control`, `resource_usage`, `environment`;
- nested key sets for `implementation`, `assay`, `executed_files`, `assets`, `frame`, `primary_endpoint`, both arms, `negative_control`, `resource_usage`, and `environment` match the design exactly;
- all floats are finite; no negative zero was found;
- exactly one scalar terminal status is present: `COMPLETE`;
- verdict is `FIXED_FRAME_ADVANTAGE`.

### 3.2 `predictions.jsonl`

- bytes: 749,235
- SHA-256: `65fcab6cb9e94b391cbb7efd95906170062ceee375a89e4f83d4a6b484b2a25c`
- exactly 3,398 newline-terminated rows, including a final newline;
- every row parses and every line is exactly canonical JSON plus `\n`;
- exactly 1,699 rows for `assay_assert_traceability` and 1,699 for `static_coarse_testname_overlap`;
- exact row key set: `arm`, `finding_count`, `input_sha256`, `instance_id`, `prediction`, `probe_status`;
- assay rows have `probe_status` only `PASS` or `DEFECT` and nonnegative integer finding counts;
- comparator rows all have `probe_status` exactly `COMPUTED` and `finding_count` exactly `0`;
- every `input_sha256` is lowercase 64-hex;
- row order exactly matches ascending UTF-8 `instance_id` bytes and fixed arm order;
- schema admits no row-level labels, annotation notes, benchmark text, label comparison, timestamps, or implementation hashes. None were present.

### 3.3 Freeze, witness, and anchor objects

All three JSON files parse, have exactly the design-required key sets, and are byte-exact canonical JSON without trailing newlines.

| file | bytes | SHA-256 |
|---|---:|---|
| `freeze.json` | 468 | `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0` |
| `freeze-witness.json` | 799 | `9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6` |
| `freeze-anchor.json` | 484 | `1ae700ac051fc8a3203e9b1ffb46c0d7343261cdc8e8aa98af02bb02f8acb217` |

Cross-hash consistency passed exactly:

- freeze design hash = current workspace `design.md` hash = governing design hash;
- freeze source hash = current `assay_reset.py` hash `6f7fb427387a68b3bdd9d820f7406b54043af2a9090de71ad90a2f198dc9ff11`;
- freeze/witness archive hash = current `assay-src.tar` hash `5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c`;
- freeze/witness requirements hash = current `requirements-lock.txt` hash `c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f`;
- `requirements-lock.txt` is exactly `b"pyarrow==25.0.1\n"`;
- witness freeze hash equals actual freeze hash;
- anchor freeze and witness hashes equal actual file hashes;
- anchor repository/host/branch/path literals and 40 lowercase hex commit grammar match the design;
- witness verdict is `accepted` and its required booleans are true.

`score.json` implementation hashes exactly equal the current file hashes for design, source, freeze, witness, and anchor.

### 3.4 Production archive and executed members

`assay-src.tar` is exactly 15,411,200 bytes and has SHA-256 `5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c`. The four pinned members were read from the archive without extraction and matched exactly:

| member | SHA-256 |
|---|---|
| `src/assay/types.py` | `bb04f2ed263e67381755ab752a62992d231eb390c02aac2771f276e353ece314` |
| `src/assay/adapter.py` | `6217675ef728ddb6daab43f35a489d59a8c13dcc288a668698199f20fc3c7d8a` |
| `src/assay/probes/base.py` | `68de46f02ec5af3a7208a02004128f9e377c368bee9cd646faa2c6c3d191beac` |
| `src/assay/probes/specmatch.py` | `8ee454bbe51af733d2f15ba262339325eafb5683c80c895210de654f25087610` |

`score.json` records the same archive byte count/hash, commit `2278175a96b8f59cb7e35a23c3fd59d1302e4111`, and the same four executed-file rows in the required order.

## 4. Independent frame validation

From the independently re-downloaded, hash-verified assets:

- parquet row count exactly 2,294;
- exactly 12 columns, in the frozen order, all Arrow type `string`;
- ZIP member `ensembled_annotations_public.csv` uncompressed size exactly 1,755,900 and CRC32 decimal exactly 4,230,411,539;
- annotation header exactly matched the frozen header;
- exactly 1,699 annotation rows;
- no duplicate annotation IDs; no duplicate parquet IDs;
- census intersection exactly 1,699 instances;
- every intersecting row had nonempty `problem_statement` and `test_patch`;
- every intersecting `FAIL_TO_PASS` value parsed as a nonempty list of nonempty strings;
- exact distributions matched the design:
  - `false_negative`: 0=382, 1=278, 2=558, 3=481;
  - `underspecified`: 0=396, 1=653, 2=542, 3=108;
  - `other_major_issues`: 0=1,564, 1=135, 2=0, 3=0;
  - `filter_out`: string `True` 1,160 rows, string `False` 539 rows;
- exact cohort cardinalities: positives 1,039; strict negatives 197; excluded 463; decisive 1,236; repository clusters 12.

These exactly match `score.json` and the measurement report.

## 5. Independent prediction and endpoint recomputation

The validator independently implemented the frozen normalization, `FAIL_TO_PASS` parsing, behavioral-line extraction, detector-input canonical hashing, static adapter, and comparator semantics from the design. It loaded and executed the pinned production modules directly from the byte-verified tar archive. It did **not** import or execute `/tmp/assay-swebench-reset-workspace-v73/assay_reset.py`.

Results:

- no independent probe/comparator execution exception occurred;
- all 3,398 independently computed prediction rows exactly equaled the terminal artifact rows, including every `input_sha256`, status, finding count, prediction, and row order;
- independently canonicalized JSONL bytes were byte-for-byte identical to `predictions.jsonl` and therefore had the same SHA-256;
- exact aggregate confusion counts were:

| arm | TP | FP | TN | FN |
|---|---:|---:|---:|---:|
| `assay_assert_traceability` | 848 | 147 | 50 | 191 |
| `static_coarse_testname_overlap` | 593 | 110 | 87 | 446 |

- independently recomputed artifact-rendered rates/losses exactly matched `score.json`:

| arm | sensitivity | specificity | precision | balanced loss | Youden J |
|---|---:|---:|---:|---:|---:|
| `assay_assert_traceability` | 0.8161693936477382 | 0.25380710659898476 | 0.8522613065326633 | 0.930023499753277 | 0.06997650024672299 |
| `static_coarse_testname_overlap` | 0.5707410972088547 | 0.4416243654822335 | 0.8435277382645804 | 0.9876345373089118 | 0.01236546269108817 |

- exact rational saving: `11792/204683`;
- artifact-rendered saving: `0.05761103755563481`;
- assay exact rational balanced loss: `190360/204683`, which is strictly below constant-rule loss 1;
- comparator exact rational balanced loss: `202152/204683`;
- independently computed verdict: `FIXED_FRAME_ADVANTAGE`;
- negative-control false-positive rates exactly match: assay `0.7461928934010152`, comparator `0.5583756345177665`, count 197.

Thus the endpoint is not merely aggregate-consistent; the validator reproduced the complete prediction artifact byte-for-byte from canonical public inputs and pinned production logic.

## 6. Terminal uniqueness and workspace state

Verified post hoc:

- exactly one `score.json` exists in the measurement workspace;
- it has exactly one terminal status field, scalar `COMPLETE`;
- exactly one verdict field exists and is scalar `FIXED_FRAME_ADVANTAGE`;
- exactly one `predictions.jsonl` exists;
- no directory, symlink, `.tmp` output, `__pycache__`, or additional workspace entry exists;
- workspace inventory is exactly the seven setup inputs plus two downloaded assets, `predictions.jsonl`, and `score.json`.

Workspace mtimes are coherent with the reported sequence: inputs/witness/anchor predate the two downloaded assets; assets predate `predictions.jsonl`, `score.json`, and the observer file, all at 2026-12-08 17:19 UTC; the measurement report postdates them at 17:21:58 UTC. This is consistency evidence only, not proof of one invocation or absence of concealed retries.

## 7. Resource accounting and observer consistency

The external observer file exists at `/tmp/assay-reset-resource-observer.txt`, is 791 bytes, and currently has SHA-256 `49caedcb7531e8a94a155e988ba1324fd89793cdcdaecd9e316f6d3971095135`.

Each required GNU time label occurred exactly once and parsed:

| observer quantity | parsed value | cap result |
|---|---:|---|
| user time | 1.71 s | user + system = 2.01 s <= 1,800 s |
| system time | 0.30 s | user + system = 2.01 s <= 1,800 s |
| elapsed wall clock (`0:03.23`) | 3.23 s | <= 1,800 s |
| maximum resident set size | 225,644 KiB = 231,059,456 bytes | <= 1,073,741,824 bytes |
| exit status | 0 | required |

The report's resource table exactly matches these parsed values. Resource compliance is therefore supported by the observer evidence.

Internal `score.json` accounting is also internally consistent:

- wall through its stated pre-final-close boundary: 3.15010518708732 s;
- CPU through that boundary: 1.9321247019999999 s;
- peak RSS: 231,059,456 bytes, exactly equal to observer maximum RSS;
- downloaded payload bytes: 14,494,301 = 2,397,074 + 12,097,227;
- retained written output bytes: 15,243,536 = 749,235 + 2,397,074 + 12,097,227;
- accounting-boundary string exactly matches the frozen string.

Observer elapsed exceeds internal wall by about 0.0798948129 s and observer user+system exceeds internal CPU by about 0.077875298 s, which is consistent with the declared final-close boundary rather than contradictory. The report accurately discloses that internal accounting does not cover final `score.json` serialization/close and that final close is externally observed rather than completely self-measured.

## 8. Measurement-report claim-cap validation

The measurement report was compared against the design's §3 maximum-claim cap and §13 forbidden-output list.

Verified:

- all artifact hashes, counts, rates, losses, saving, false-positive rates, resource values, environment values, and anchor identifiers quoted in the report match the terminal artifacts or independent recomputation exactly;
- the report calls the evidence retrospective fixed-frame concordance only;
- it explicitly states spectrum bias, strict-control enrichment, rubric shadow, retrospective contamination, clustered-unit dependence, comparator bundling, label/oracle trust limits, hosted-anchor trust limits, and the final-close accounting limitation;
- it states there is no sampling inference, bootstrap, or confidence interval;
- it states the assay strict-control false-positive rate is high in absolute terms;
- it does not assert assay-wide validation, semantic validation, natural-prevalence transport, deployment economics, cost-model savings, executable/dynamic/RL/agent-trajectory validity, adapter ablation, rescue analysis, prospective/contamination-free performance, or statistical generalization;
- artifacts do not reproduce benchmark text, test-patch text, annotation notes, row-level labels, or row-level confusion classifications beyond required binary predictions.

The report's statements about pre-invocation inventory, exactly one invocation, and no post-invocation edit are operator-reported execution facts corroborated by the prefreeze/anchor reports and consistent with current state, but are not independently provable by this post hoc validator. That limitation is a provenance limitation, not a scientific-cap violation in the report text.

## 9. Discrepancies

**Measurement discrepancies found: none.**

The final independent validation run reported `all_checks_passed: true` and `discrepancy_count: 0`. One intermediate validator-script regex was initially too strict for GNU time's leading tab; that was a validation-script parsing defect, corrected before the final run, and was never a measurement-artifact discrepancy.

## 10. Binary publishability verdict

**ACCEPT.**

The terminal artifact schema, canonicalization, hashes, counts, prediction bytes, endpoint arithmetic, verdict arithmetic, resource accounting, observer evidence, hosted-anchor content, and narrow report claims all validate exactly. Publication remains acceptable only for the report's narrow retrospective fixed-frame claim, with all stated spectrum, rubric-shadow, contamination, clustering, comparator-bundling, label-trust, anchor-trust, final-close, and sole-invocation/provenance limitations attached. This verdict does not endorse any broader assay-wide, semantic, deployment, prospective, cost-saving, or statistical-generalization claim.
