# Independent prefreeze witness report — assay SWE-bench reset v73

**Auditor identity:** `shared-vm-independent-prefreeze-auditor-round73`  
**Audit time (UTC):** 2026-12-08T17:08:44Z  
**Workspace audited:** `/tmp/assay-swebench-reset-workspace-v73`  
**Design audited:** `/home/ubuntu/repos/research-unit-campaign/quality940/round73/assay-anchor-amendment/design-anchor-amended.md`

## Verdict

Accepted for the narrow pre-outcome witness role. I wrote `/tmp/assay-swebench-reset-workspace-v73/freeze-witness.json` after completing the static/pre-outcome checks described here.

This is not measurement approval, not an anchor verification, and not a finding that the implementation is correct in every respect. It is an attestation that the required prefreeze checks I performed did not reveal a blocking mismatch.

## Boundary attestation

During this audit I did **not**:

- download either pinned data asset;
- open any real SWE-bench row payload;
- inspect any real problem statement, test patch, `FAIL_TO_PASS` value, annotation note, row-level label, or annotation payload;
- construct a real-row detector input;
- invoke a detector or comparator on a real row;
- compare predictions with labels;
- inspect partial outcomes;
- modify `/home/ubuntu/repos/assay`, any production checkout, `assay_reset.py`, `design.md`, `assay-src.tar`, `requirements-lock.txt`, or `freeze.json`.

The only workspace file I wrote was `freeze-witness.json`, as required.

## Exact pre-witness workspace listing

Command:

```bash
find /tmp/assay-swebench-reset-workspace-v73 -maxdepth 1 -printf '%f\t%y\t%s\n' | sort
```

Observed before writing the witness:

```text
assay-src.tar	f	15411200
assay-swebench-reset-workspace-v73	d	4096
assay_reset.py	f	49551
design.md	f	72601
freeze.json	f	468
requirements-lock.txt	f	16
```

Thus the candidate workspace contained exactly the five expected pre-witness regular files and no subdirectory, `__pycache__`, symlink, output artifact, downloaded asset, or additional file. The absence of `freeze-witness.json` and `freeze-anchor.json` at that point was correct for this stage: the witness must be written before the anchor object can exist.

## Hash verification

Command:

```bash
sha256sum \
  /home/ubuntu/repos/research-unit-campaign/quality940/round73/assay-anchor-amendment/design-anchor-amended.md \
  /tmp/assay-swebench-reset-workspace-v73/design.md \
  /tmp/assay-swebench-reset-workspace-v73/assay_reset.py \
  /tmp/assay-swebench-reset-workspace-v73/assay-src.tar \
  /tmp/assay-swebench-reset-workspace-v73/requirements-lock.txt \
  /tmp/assay-swebench-reset-workspace-v73/freeze.json
```

Verified hashes:

| object | SHA-256 |
|---|---|
| governing design source | `ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299` |
| workspace `design.md` | `ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299` |
| `assay_reset.py` | `6f7fb427387a68b3bdd9d820f7406b54043af2a9090de71ad90a2f198dc9ff11` |
| `assay-src.tar` | `5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c` |
| `requirements-lock.txt` | `c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f` |
| `freeze.json` before witnessing | `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0` |

`cmp -s` between the governing design and workspace `design.md` exited 0. `requirements-lock.txt` was exactly `b"pyarrow==25.0.1\n"` (16 bytes). `assay-src.tar` was exactly 15,411,200 bytes.

I also recomputed the four pinned production member digests from the archive without extracting the archive to disk. Each member was a regular file and matched exactly:

| archive member | SHA-256 |
|---|---|
| `src/assay/types.py` | `bb04f2ed263e67381755ab752a62992d231eb390c02aac2771f276e353ece314` |
| `src/assay/adapter.py` | `6217675ef728ddb6daab43f35a489d59a8c13dcc288a668698199f20fc3c7d8a` |
| `src/assay/probes/base.py` | `68de46f02ec5af3a7208a02004128f9e377c368bee9cd646faa2c6c3d191beac` |
| `src/assay/probes/specmatch.py` | `8ee454bbe51af733d2f15ba262339325eafb5683c80c895210de654f25087610` |

## Freeze object verification

`freeze.json` parsed as canonical JSON: re-serialization with the design's canonicalization exactly reproduced the file bytes. It had exactly these keys:

```text
assay_archive_sha256
before_outcome_inspection
created_at_utc
design_sha256
requirements_sha256
schema_version
source_sha256
```

Verified values included:

- `schema_version`: `assay-swebench-reset-freeze/1`
- `created_at_utc`: `2026-12-08T16:46:26Z`
- `before_outcome_inspection`: `true`
- design/source/archive/requirements hashes exactly matching the recomputed current file hashes above.

The timestamp matched the required UTC grammar and parsed as a valid Gregorian UTC instant. No witness or anchor timestamp ordering could be checked before those files existed; the witness timestamp written later is lexicographically after `created_at_utc`.

## Static source audit

I read all 1,253 lines of `/tmp/assay-swebench-reset-workspace-v73/assay_reset.py` and compared the implementation structure with the design. Relevant verified source locations are:

- standard-library-only top-level imports: lines 1-16;
- canonical JSON implementation: lines 178-185;
- detector-input construction and normalization: lines 222-247;
- pinned in-memory production loader: lines 250-291;
- static adapter: lines 294-316;
- probe interpretation and comparator: lines 319-353;
- synthetic fixtures/self-test invocation: lines 356-388;
- exact workspace input check: lines 391-399;
- governance hash/schema verification: lines 440-552;
- direct-child scan: lines 562-584;
- download loop: lines 632-675;
- annotation parsing/cohort assignment: lines 705-761;
- parquet validation and ID pre-scan: lines 764-802;
- intersecting-row validation without prediction: lines 818-836;
- prediction stream: lines 854-895;
- scoring after prediction serialization in `main`: lines 1228-1240;
- sole `if __name__ == "__main__"` guard: lines 1252-1253.

An AST scan showed top-level imports only of `csv`, `hashlib`, `io`, `json`, `math`, `os`, `platform`, `re`, `resource`, `sys`, `tarfile`, `time`, `types`, `urllib.request`, `zipfile`, and `Fraction` from `fractions`. `pyarrow` is imported inside `main` at lines 1199-1201, not at module top level. The only top-level control-flow execution is the `__main__` guard; no top-level measurement I/O was observed.

Prohibited child-process API strings were counted in the source with these results:

```text
subprocess 0
multiprocessing 0
concurrent.futures 0
ctypes 0
os.system 0
os.popen 0
os.fork 0
os.spawn 0
```

I also scanned `os.` uses. Observed uses were limited to path existence, fsync, replace, scandir, getsize, getpid, listdir, and file-status joining; I saw no direct or aliased invocation of the prohibited process-spawning APIs.

## Label-separation audit

Static control-flow observation:

- `build_detector_input` accepts only `instance_id`, `problem_statement`, `test_patch`, and `fail_to_pass_json` (lines 222-247).
- `invoke_pinned_probe_once` and `evaluate_coarse_comparator` consume the detector input and do not accept annotation labels (lines 319-353).
- Annotation labels are parsed for frame validation in `read_ensemble_csv_and_validate_distributions` (lines 705-761).
- In `main`, `atomic_write_jsonl("predictions.jsonl", prediction_rows)` occurs at line 1232 before `score_predictions(labels=annotations, predictions=prediction_rows)` at line 1235.

I saw no static path by which annotation severity values are supplied to detector-input construction, probe invocation, or comparator evaluation.

## Synthetic preflight personally executed

I personally executed the exact preflight sequence:

```bash
cd /tmp/assay-swebench-reset-workspace-v73
PYTHONDONTWRITEBYTECODE=1 python3 -B -c "import assay_reset; assay_reset.preflight_self_test()"
```

Observed stdout was exactly the success line:

```text
PREFLIGHT_SELFTEST_OK
```

No stderr text was observed in the captured command result. The process exit code was 0. Afterward, the workspace listing still contained only the same five pre-witness regular files; no `__pycache__`, bytecode, prediction, score, asset, temporary file, or other output appeared.

## Absence of outcome artifacts

Command:

```bash
for f in \
  /tmp/assay-reset-resource-observer.txt \
  /tmp/assay-swebench-reset-workspace-v73/predictions.jsonl \
  /tmp/assay-swebench-reset-workspace-v73/score.json \
  /tmp/assay-swebench-reset-workspace-v73/swe-bench-annotation-results.zip \
  /tmp/assay-swebench-reset-workspace-v73/test-00000-of-00001.parquet; do
  if test -e "$f"; then printf 'PRESENT %s\n' "$f"; else printf 'ABSENT %s\n' "$f"; fi
done
```

Observed:

```text
ABSENT /tmp/assay-reset-resource-observer.txt
ABSENT /tmp/assay-swebench-reset-workspace-v73/predictions.jsonl
ABSENT /tmp/assay-swebench-reset-workspace-v73/score.json
ABSENT /tmp/assay-swebench-reset-workspace-v73/swe-bench-annotation-results.zip
ABSENT /tmp/assay-swebench-reset-workspace-v73/test-00000-of-00001.parquet
```

## Witness written

I wrote canonical JSON to:

```text
/tmp/assay-swebench-reset-workspace-v73/freeze-witness.json
```

The witness object has exactly the required keys and values, including:

- `schema_version`: `assay-swebench-reset-witness/1`
- `auditor_identity`: `shared-vm-independent-prefreeze-auditor-round73`
- `audited_at_utc`: `2026-12-08T17:08:44Z`
- `freeze_sha256`: `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0`
- `synthetic_selftest_passed`: `true`
- `no_real_row_execution`: `true`
- `no_real_row_exposure`: `true`
- `verdict`: `accepted`
- `scope`: `static pre-outcome audit and synthetic preflight only; no real rows inspected or executed`

Independent recomputation after writing:

```text
witness SHA-256: 9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6
witness bytes: 799
canonical exact: true
trailing newline: false
```

Post-write workspace listing:

```text
assay-src.tar	f	15411200
assay-swebench-reset-workspace-v73	d	4096
assay_reset.py	f	49551
design.md	f	72601
freeze-witness.json	f	799
freeze.json	f	468
requirements-lock.txt	f	16
```

## Explicit attestation limits

1. My boolean witness fields are attestations within my direct audit boundary, not mathematical proof against collusion, concealed prior knowledge, host tampering, or actions outside the visible workspace.
2. I did not execute the measurement and did not verify any hosted anchor. The orphan-branch creation, `freeze-anchor.json`, unauthenticated remote verification, and point-of-no-return verification remain future required steps.
3. Static absence of prohibited child-process API strings and aliases in the single source file cannot prove that no transient child process could ever exist; the design's runtime `/proc` checkpoints remain necessary.
4. My audit checked the implementation against the design by manual reading plus targeted scripted checks. It is not a proof of total correctness or freedom from all implementation defects.
5. The synthetic preflight demonstrates the frozen synthetic wiring only. It is not evidence about real-row performance.
6. I did not inspect row-level data and therefore cannot attest to frame contents beyond the public schema/aggregate constants already fixed in the design.
7. My acceptance does not authorize editing the implementation, invoking measurement more than once, retrying after the point of no return, or broadening the scientific scope.
