# Independent adversarial prefreeze implementation audit — round 3

**Audit target:** `/tmp/assay-swebench-reset-workspace-v73`  
**Design audited against:** `/home/ubuntu/repos/research-unit-campaign/quality940/round73/assay-anchor-amendment/design-anchor-amended.md`  
**Verdict:** **ACCEPTED — no blocking implementability defect found.**

I found no defect that I can verify as capable of affecting artifact bytes, terminal status, scientific validity, or exact protocol execution under the frozen invocation. This is an implementability audit only; it is not the witness object, does not inspect any real row, and does not authorize measurement by itself.

## Boundary compliance

Verified facts about my own audit actions:

- I did not download either pinned data asset.
- I did not open any real SWE-bench row payload, problem statement, test patch, row-level `FAIL_TO_PASS` value, annotation note, row-level label, or outcome artifact.
- I did not construct a real-row detector input, invoke a detector/comparator on a real row, compare predictions with labels, or inspect partial outcomes.
- I did not modify `/home/ubuntu/repos/assay` or any production checkout.
- I did not write inside the measurement workspace. For inspection I copied `assay_reset.py` to `/tmp/audit73src/assay_reset.py`; pinned production members were copied only to `/tmp/audit73prod` for static source inspection.
- The only executions were the exact synthetic preflight command, run in the workspace with `-B`/`PYTHONDONTWRITEBYTECODE=1`, and local static/hash checks.

## Workspace and freeze-input state

Observed workspace entries before and after preflight were exactly:

```text
assay-src.tar             regular file, 15,411,200 bytes
assay_reset.py            regular file, 49,551 bytes
design.md                 regular file, 72,601 bytes
freeze.json               regular file, 468 bytes
requirements-lock.txt     regular file, 16 bytes
```

There were no directories, no `__pycache__`, no outcome artifacts, no asset payloads, no `predictions.jsonl`, no `score.json`, and no temporary files. The absent `freeze-witness.json` and `freeze-anchor.json` are correct at this pre-witness/pre-anchor stage; the implementation correctly requires them later at measurement time (`assay_reset.py` lines 57-67 and 391-399).

Recomputed hashes:

```text
assay_reset.py         6f7fb427387a68b3bdd9d820f7406b54043af2a9090de71ad90a2f198dc9ff11
design.md              ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299
assay-src.tar          5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c
requirements-lock.txt  c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f
freeze.json            f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0
```

`design.md` is byte-identical to the governing design (`cmp` exit 0). `freeze.json` is canonical JSON, has the exact required key set/schema/boolean literal, and its design/source/archive/requirements hashes match the current files. Its timestamp `2026-12-08T16:46:26Z` satisfies the exact UTC grammar.

The four production member hashes independently matched the pinned constants:

```text
src/assay/types.py              bb04f2ed263e67381755ab752a62992d231eb390c02aac2771f276e353ece314
src/assay/adapter.py            6217675ef728ddb6daab43f35a489d59a8c13dcc288a668698199f20fc3c7d8a
src/assay/probes/base.py        68de46f02ec5af3a7208a02004128f9e377c368bee9cd646faa2c6c3d191beac
src/assay/probes/specmatch.py   8ee454bbe51af733d2f15ba262339325eafb5683c80c895210de654f25087610
```

## Personally executed synthetic preflight

I personally ran the exact required command shape in the workspace:

```bash
cd /tmp/assay-swebench-reset-workspace-v73
PYTHONDONTWRITEBYTECODE=1 python3 -B -c "import assay_reset; assay_reset.preflight_self_test()"
```

Verified result:

- exit status: `0`
- stdout byte length: `22`
- exact stdout bytes: `PREFLIGHT_SELFTEST_OK\n`
- stderr byte length: `0`
- workspace filename/type/size listing hash identical before and after
- no `__pycache__` or other write appeared

This is a verified synthetic-only wiring fact, not measurement evidence.

## Static conformance review

### Canonical JSON, duplicate keys, timestamps, governance

- Canonical serialization exactly uses sorted keys, compact separators, UTF-8, unescaped non-ASCII, and `allow_nan=False` (`assay_reset.py` lines 178-190). JSONL construction includes a final newline (lines 218-219).
- Governance JSON is strict UTF-8, parsed with `object_pairs_hook` that rejects duplicate keys, and byte-compared with canonical reserialization (lines 402-421).
- Freeze, witness, and anchor key sets, schema versions, constants, hash grammars, boolean literals, scope string, commit grammar, paths, timestamp ordering, and auditor identity constraints are checked in lines 440-545.
- Timestamp validation combines exact regex shape, seconds 00-59, and `time.strptime` Gregorian date validation (lines 428-437).
- Freeze/witness/anchor are never written or refreshed by measurement code; the only artifact writes are downloads, `predictions.jsonl`, and `score.json`.

### Production archive and module loading

`load_pinned_production` (lines 250-291) is textually equivalent to the design’s required loader: exact four members in order, no extraction, regular-file checks, member-hash verification before execution, synthetic package modules, no package `__init__.py`, in-memory decode/`compile`/`exec`, pre-insertion in `sys.modules`, and return of exactly `Task`, `Manifest`, `SpecVerifierMatch`, and `content_words`.

The pinned production files contain no prohibited child-process API use. The measurement wrapper classifies measured-object archive/member failures as `INVALID_ASSET` (lines 1165-1176). Whole-archive byte count/hash is verified before measurement loading in governance verification (lines 525-529).

### Detector input, adapter, probe, comparator, synthetic fixtures

- Problem-text normalization exactly matches the design regex/newline sequence, with no additional normalization (lines 222-224).
- `FAIL_TO_PASS` uses `json.loads`, requires a nonempty list of nonempty strings, and preserves order/duplicates (lines 225-231).
- Behavioral-line extraction uses exact `splitlines`, exact leading-plus/`+++` rules, one `.strip()`, the pinned regex, exact-string deduplication, and source order (lines 104-112 and 233-241).
- The detector input has exactly the four required keys (lines 242-247), and input hashes use canonical JSON (line 870).
- `SWEBenchStaticAdapter` matches the design constructor, manifest, and `verifier_asserts` semantics exactly (lines 294-316).
- `invoke_pinned_probe_once` constructs the adapter and invokes `production.SpecVerifierMatch().run(adapter, {})` once per invocation (lines 319-327); the real prediction stream invokes it once per census instance (lines 854-895).
- Probe interpretation implements positive only for `DEFECT` plus at least one `SPEC_VERIFIER_MISMATCH`, negative only for `PASS` with zero findings, and implementation error otherwise (lines 330-347).
- The comparator uses pinned `content_words`, joins only parsed `fail_to_pass` node IDs with `\n`, and flags exactly when intersections are absent (lines 350-353).
- The extraction fixture and two wiring cases are exactly the design constants (lines 114-155) and are the only synthetic executions in the preflight/self-test path (lines 356-388).

### Downloads, ZIP/CSV, parquet schema/join/validation

- Downloads occur in exact table order, exact filenames, exact URL/User-Agent/timeout/chunk size, final status 200, payload-count/hash accounting, `xb` temporary output, fsync, close/rename, no retry/cache/range/mirror, and wrong count/hash classification as `INVALID_ASSET` (lines 632-675). Per-chunk flush makes the required post-chunk disk checkpoint observe current file bytes; final fsync/rename semantics are preserved.
- The ZIP member name, uncompressed size, CRC, one member read, strict UTF-8 decode, and failure classification are exact (lines 678-692).
- CSV header, row cardinality, duplicate IDs, exact `float` finite-integer/range grammar, distributions, `filter_out` counts, and cohort counts are implemented in lines 695-761. Label values are used for validation/scoring cohort construction only, not detector construction or either arm.
- Parquet row/column metadata, exact column order, and exact `pyarrow.string()` type checks are lines 764-774.
- The identifier-only pre-scan uses batch size 1024, exact conversion idiom, nonempty string IDs, duplicate/cardinality validation, exact intersection cardinality, UTF-8 sort, and 12-cluster validation before text conversion (lines 777-802).
- The intersecting-row validation pass uses batch size 32, exact columns and conversion idioms, validates all three required fields before any arm invocation, stores no detector input, and requires exactly 1,699 rows (lines 805-836).

### Batching, invocation count, predictions, scoring, arithmetic

- The prediction stream uses batch size 32 and exact batch-ID/slice conversion rules, invokes the production probe once and comparator once per census instance, appends the two fixed arm rows, enforces the 3,398 upper bound, and checkpoints after each batch (lines 854-895).
- Prediction rows have exactly the six required keys (lines 839-847), fixed comparator grammar, exact input hashes, booleans, and no benchmark text/labels/notes.
- Exact count validation and UTF-8-instance/fixed-arm sort are lines 898-904.
- `predictions.jsonl` is written only after all invocations complete, through the required target-absence/`xb`/write/flush/fsync/close/`os.replace` procedure (lines 203-219 and 1231-1233).
- Scoring requires the exact 1,699 × 2 census grid, no duplicates/extras, valid arm names, valid instance IDs, input-hash grammar, and prediction booleans; excluded instances are skipped (lines 924-967).
- Confusion counts are integers. Rates/loss/Youden/saving/verdict comparisons are computed as exact `Fraction` objects before deterministic float rendering; zero is positive `0.0` and ranges are enforced (lines 907-989, 1101-1136). The verdict is exactly positive saving plus assay balanced loss `< 1` (lines 1104-1112).
- Negative-control rates are exactly `FP/(TN+FP)` on the 197 strict all-zero controls (lines 1124-1135).

### Score schema, terminal behavior, resources, child processes, prohibited APIs

- `score.json` top-level keys and nested implementation/assay/assets/frame/endpoint/control/resource/environment population rules match the design (lines 992-1136).
- Non-complete terminal scores use `{}` endpoint/control objects and mirror terminal status into verdict; failure to write a score exits nonzero, while a written terminal score exits 0 (lines 1154-1162 and 1242-1249).
- Resource accounting implements monotonic/process-time deltas, Linux `ru_maxrss * 1024`, logical downloaded payload bytes, retained pipeline-created workspace bytes, exact accounting-boundary string, and hard-cap checks (lines 587-629).
- Final reserve enforcement is exactly wall + 5.0 seconds, CPU + 0.25 seconds, RSS/download caps, and current workspace bytes plus exact serialized candidate-score length against 1 GiB (lines 1139-1151).
- `/proc` direct-child scanning by exact `PPid` equality is implemented without spawning anything (lines 562-584) and is invoked after startup validation, after production load/self-test, after download, after prediction writing, and before score writing (lines 1211-1238).
- Static search found no `subprocess`, `multiprocessing`, `concurrent.futures`, `ctypes`, `os.system`, `os.popen`, `os.fork`, or `os.spawn*` reference in the implementation or the four executed production files.
- Top-level measurement-module imports are standard library only; `pyarrow` is imported inside the measured `try` (lines 1-16 and 1199-1203). Importing `assay_reset` performs no measurement I/O and execution is under the `__main__` guard (lines 1194-1253).
- Under the exact invocations, `PYTHONDONTWRITEBYTECODE=1` and `-B` disable bytecode writing. Production source is executed from memory via `compile`/`exec`; the synthetic preflight produced no `__pycache__`.

## Inference separated from fact

- Because the real assets were deliberately not downloaded or opened, this audit cannot and does not certify that the live URLs remain available or that the real frame still matches the pinned hashes/distributions. Those are governed runtime terminal conditions, not pre-outcome facts established here.
- The exact synthetic preflight proves only the frozen wiring on the design’s two synthetic cases. It is not evidence of detector validity or measurement outcome.
- The implementation depends on the mandated external invocation flags (`PYTHONDONTWRITEBYTECODE=1` and `-B`) for bytecode behavior. That is consistent with the exact protocol command, not an independently enforced internal setting; I do not classify it as a defect because both required commands include those controls verbatim.
- The hosted anchor and witness do not yet exist in this workspace at this stage, as expected. This audit does not perform or replace those later governance acts.

## Conclusion

No blocking defect was identified. The implementation is accepted for the next prefreeze governance step, subject to the independent witness honestly attesting the required object and the exact external freeze-anchor procedure completing before any real-row access or measurement invocation.
