# Amended owner-level reset design — narrow finite-frame external measurement of assay on SWE-bench annotations

**Status:** anchor-amended replacement protocol; design only. No measurement has run under this design. Implementation is forbidden until the independent pre-outcome witness and external freeze anchor in §7 are complete.

**Governing amendments:** round-71 `amendment.md`, timestamped `2026-12-08T14:55:04Z`, and round-73 `anchor-amendment.md`, timestamped `2026-12-08T15:36:27Z`. This file is the complete standalone integration of both.

**Point of no return:** completion of the independent pre-outcome witness and external freeze-anchor verification in §7.4, before the sole measurement invocation and before any real-row detector input is constructed or either arm is evaluated. After that point, no detector, comparator, adapter, extraction, scoring, asset, threshold, implementation, freeze, witness, anchor, or verdict-rule edit is permitted. Exactly one measurement-process invocation is permitted. There is no selective retry lane: once the point of no return has passed, a failed invocation is the terminal result of the confirmatory lane.

---

## 1. Reset context

### 1.1 Verified excavation facts

The prior implementation workspace is `/home/ubuntu/research-measurements/assay-swebench-v1/implementation`. It is excavation evidence only, not authority for this design.

Verified facts from prior audits and read-only excavation:

1. No census measurement was run under the terminated implementation. Root `predictions.jsonl` and `score.json` were absent at final audit.
2. The annotation ZIP is 2,397,074 bytes with SHA-256 `b9297c31f6c2ef712218b5bb2830bd47a7f600dedf6b927191d0170177266ab9`; the original SWE-bench test parquet is 12,097,227 bytes with SHA-256 `db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb`.
3. Required ZIP member `ensembled_annotations_public.csv` is 1,755,900 uncompressed bytes with ZIP CRC32 decimal 4,230,411,539.
4. Public aggregate frame cardinality is 1,699 annotated instances: 1,039 positive, 197 strict negative, 463 primary-excluded; 12 repository clusters; original parquet cardinality 2,294 rows.
5. Pinned production commit `2278175a96b8f59cb7e35a23c3fd59d1302e4111` exists. Its uncompressed `git archive` stream is 15,411,200 bytes with SHA-256 `5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c`.
6. The terminated implementation failed on governance/execution-envelope grounds: public API bypass of accounting, stage substitution, self-refreezing mutation laundering, executable bytecode outside the freeze, and ungated resource evidence.

### 1.2 Reused and removed surfaces

Reused: the two immutable external data artifacts, the pinned production archive identity, the already audited problem-text normalization, FAIL_TO_PASS parsing, behavioral added-line extraction, probe invocation semantics, and confusion-count arithmetic.

Removed: multi-stage/manual commands, public measurement API, stage substitution, self-refreezing, publication-validation machinery, eight comparator arms, adapter ablations, weighted cost arithmetic, label-noise sensitivity estimands, co-label stratification, bootstrap inference, reproduction gates, and executable `.pyc` tolerance.

### 1.3 Interpretive boundary of the comparator

The single comparator is deliberately coarser and input-restricted relative to the production adapter. The production adapter evaluates individual FAIL_TO_PASS node IDs and behavioral added test-patch lines; the comparator evaluates only the union of content words across FAIL_TO_PASS node IDs. Consequently the assay positive set is structurally nested around or broader than the comparator positive set for node-ID-only inputs. This design does **not** treat the comparator as an independent mechanism control. A positive result supports only the bundled value of fine-grained per-claim evaluation plus behavioral-line input enrichment on this fixed frame. It cannot separate those two components.

---

## 2. Exactly one scientific question

> In the fixed 1,699-instance intersection of OpenAI's SWE-bench professional annotations and the original SWE-bench test split, using only normalized `problem_statement`, `test_patch`, and parsed `FAIL_TO_PASS` test identities available before any solution attempt, does pinned production assay's `SpecVerifierMatch`/`assert_traceability` advisory screening probe, through the frozen static adapter defined here, have lower exact balanced loss than the single frozen deliberately coarse input-restricted lexical union comparator when separating ensemble severe `false_negative` instances (severity 2 or 3) from strict all-zero controls, while also beating the trivial constant-rule balanced-loss level?

No other confirmatory question is asked.

---

## 3. Claim cap and maximum-success analysis

### 3.1 Maximum defensible claim

Even if the assay arm is perfect and the comparator is wrong on every decisive instance, the maximum defensible claim is exactly:

> On this fixed, public, already annotated SWE-bench frame, one pinned advisory lexical screening probe plus this frozen static adapter exactly separated severe human-labelled false-negative-test cases from unusually strict all-zero controls, with exact sensitivity/specificity reported, and did better than one prespecified deliberately coarse input-restricted lexical comparator while also beating trivial constant-rule loss. This is retrospective fixed-frame concordance evidence for that advisory screening surface.

Every part of that sentence is load-bearing. The contrast is spectrum-enriched: positives are severe false-negative cases and negatives are strict all-zero controls, not ordinary or mildly defective deployment negatives. The annotation rubric itself directed annotators to notice tests relying on names, variables, or error messages absent from the issue description; therefore positive concordance may partly recover the lexical shadow of that human rubric rather than independently validate semantic understanding. SWE-bench and the annotations are public and heavily discussed, so the evidence is retrospective concordance, not prospective validation.

### 3.2 What maximum success does not show

Even maximum success does **not** show:

- assay-wide validation;
- validated defect detection rather than advisory screening;
- construct validity of raw test-node IDs and behavioral source lines as curated human-readable verifier claims;
- semantic false-negative detection independent of the annotation rubric's lexical shadow;
- isolation of behavioral-line enrichment from per-claim granularity;
- validity on executable repositories, dynamic tests, RL environments, agent trajectories, other benchmarks, or unannotated SWE-bench rows;
- specificity on ordinary, mildly underspecified, mildly narrow, or otherwise ambiguous negatives;
- natural-prevalence performance, deployment economics, or cost-model savings;
- contamination-free or prospective performance;
- causal evidence that lexical overlap is the mechanism;
- statistical generalization beyond the fixed frame;
- usefulness compared with modern supervised or LLM systems;
- correctness of OpenAI's labels.

### 3.3 Cost and external-validity limitations

There is intentionally no deployment-cost endpoint. The decisive cohort is a label-defined severe-case/strict-control contrast with very high severe-positive prevalence, not a natural deployment mixture. No result may be plugged into assay's `research-run` or `production-training` loss model. There is no bootstrap or confidence interval. Point values are exact for this finite frame only. Repository clustering means rows are not independent transportable samples.

### 3.4 Why this is still worth implementing

The positive or negative result directly governs only one narrow external-evidence sentence about one production advisory screening surface. A negative result is decision-useful: assay must not claim even this narrow fixed-frame external support. If the owner needs broader evidence, the correct verdict is do-not-implement rather than expansion of this design.

---

## 4. Assets, population, unit, labels, and independence

### 4.1 Immutable external evidence assets

The single external evidence source family is the public SWE-bench/OpenAI-annotation static task-and-label frame, operationalized by exactly two files:

| artifact name | URL | bytes | SHA-256 |
|---|---|---:|---|
| `swe-bench-annotation-results.zip` | `https://cdn.openai.com/introducing-swe-bench-verified/swe-bench-annotation-results.zip` | 2,397,074 | `b9297c31f6c2ef712218b5bb2830bd47a7f600dedf6b927191d0170177266ab9` |
| `test-00000-of-00001.parquet` | `https://huggingface.co/datasets/princeton-nlp/SWE-bench/resolve/main/data/test-00000-of-00001.parquet` | 12,097,227 | `db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb` |

Required successful download payload bytes are exactly 14,494,301. The rubric PDF is context only and not a measurement input. `samples_with_3_annotations_public.csv`, `__MACOSX` members, SWE-bench Verified parquet/json artifacts, `patch`, `hints_text`, annotation notes, annotator metadata, difficulty, `filter_out`, and `PASS_TO_PASS` are never measurement inputs.

Unauthenticated public access was observed for both URLs. This design asserts no legal clearance or redistribution license. Output artifacts minimize redistribution by containing only IDs, hashes, counts, predictions, aggregate metrics, and schema constants; benchmark and annotation text never appears in them.

### 4.2 Measured production object

The measured object is the pinned assay snapshot:

```text
commit: 2278175a96b8f59cb7e35a23c3fd59d1302e4111
archive bytes: 15,411,200
archive SHA-256: 5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c
```

Exactly four production source members are executed, in this order:

| path | SHA-256 |
|---|---|
| `src/assay/types.py` | `bb04f2ed263e67381755ab752a62992d231eb390c02aac2771f276e353ece314` |
| `src/assay/adapter.py` | `6217675ef728ddb6daab43f35a489d59a8c13dcc288a668698199f20fc3c7d8a` |
| `src/assay/probes/base.py` | `68de46f02ec5af3a7208a02004128f9e377c368bee9cd646faa2c6c3d191beac` |
| `src/assay/probes/specmatch.py` | `8ee454bbe51af733d2f15ba262339325eafb5683c80c895210de654f25087610` |

### 4.3 Measurement unit and population

The only measurement unit is one SWE-bench task instance keyed by exact `instance_id`. The census population is the exact intersection of ensemble-annotation IDs and original-parquet IDs. Required cardinality is exactly 1,699. No sampling occurs.

Repository cluster is descriptive metadata only:

```python
repo_cluster = instance_id.rsplit("-", 1)[0]
```

Exactly 12 clusters are required. They are not sampling units and no cluster inference occurs.

### 4.4 Frame validation

The run stops as `INVALID_FRAME` unless all are true:

1. parquet metadata reports exactly 2,294 rows and exactly 12 columns;
2. parquet column names in exact order are `repo`, `instance_id`, `base_commit`, `patch`, `test_patch`, `problem_statement`, `hints_text`, `created_at`, `version`, `FAIL_TO_PASS`, `PASS_TO_PASS`, `environment_setup_commit`, and every column's Arrow type is exactly pyarrow `string`;
3. the ensemble CSV header exactly equals:

```text
instance_id,underspecified,underspecified_notes,false_negative,false_negative_notes,other_major_issues,other_notes,difficulty,underspecified_decided_by,false_negative_decided_by,other_major_issues_decided_by,difficulty_decided_by,difficulty_ensemble_decision_procedure,filter_out
```

4. the ensemble CSV has exactly 1,699 data rows;
5. exactly 1,699 unique ensemble IDs and exactly 1,699 unique intersection IDs;
6. no duplicate ID occurs in either source;
7. every intersecting parquet row has nonempty string `problem_statement` and nonempty string `test_patch`;
8. every intersecting `FAIL_TO_PASS` value parses by `json.loads` to a list of one or more nonempty strings;
9. `underspecified`, `false_negative`, and `other_major_issues` parse by exactly `float(csv_string)`; the float must be finite, `.is_integer()` must be true, and the resulting integer must lie in `{0,1,2,3}`, `{0,1,2,3}`, and `{0,1}` respectively;
10. exact ensemble distributions are:

| field | 0 | 1 | 2 | 3 |
|---|---:|---:|---:|---:|
| `false_negative` | 382 | 278 | 558 | 481 |
| `underspecified` | 396 | 653 | 542 | 108 |
| `other_major_issues` | 1,564 | 135 | 0 | 0 |

11. `filter_out` is exactly string `True` for 1,160 rows and string `False` for 539 rows, although `filter_out` is not used in scoring;
12. exact primary cohort counts are 1,039 positive, 197 strict negative, and 463 excluded;
13. exactly 12 repository clusters occur in the census.

### 4.5 Primary decisive cohort

- positive: ensemble `false_negative` exactly 2 or 3;
- negative: strict all-zero control, exactly `underspecified == 0 AND false_negative == 0 AND other_major_issues == 0`;
- excluded: every other instance.

Expected exact decisive count is 1,236. Excluded instances still receive predictions because the census is fixed, but they contribute no primary score and no rescue analysis.

### 4.6 Label independence and contamination

Labels are external and pre-existing; they were not produced by assay or this implementer. They are not fresh blind labels for this study. Detector inputs and adaptation never use label values. Label severity values are parsed only for frame validation and scoring; no prediction/label comparison occurs before `predictions.jsonl` is fully written. Detector and comparator rules are fixed here. There is no pilot, tuning, fitting, or post-outcome amendment.

Design contamination must be treated as high because the frame and downstream discussion are public and because exact human exposure cannot be excluded. “Not trained” therefore means only that no fitted parameters were learned from these labels; it does not mean the heuristic's human design was uncontaminated.

---

## 5. Frozen detector input, production probe, comparator, and preflight fixtures

### 5.1 Problem-text normalization

Exactly:

```python
problem_text = re.sub(r"<!--.*?-->", "", problem_statement, flags=re.DOTALL)
problem_text = problem_text.replace("\r\n", "\n").replace("\r", "\n")
```

No lowercasing, stemming, markdown parsing, Unicode normalization, spell correction, truncation, whitespace stripping, or other normalization is permitted. The production tokenizer performs its own lowercasing.

### 5.2 FAIL_TO_PASS parsing

`FAIL_TO_PASS` is parsed with `json.loads`. The result must be a list of one or more nonempty strings. Order and duplicates are preserved. Parse failure is `INVALID_FRAME`.

### 5.3 Verifier-claim extraction

The final adapter-visible claim list is built exactly as follows:

1. start with each parsed FAIL_TO_PASS node ID in original order;
2. append behavioral added lines from `test_patch` in exact source order;
3. append a candidate only if its exact string has not already been appended.

A behavioral added line satisfies all rules:

- it arises from exact `test_patch.splitlines()` iteration;
- it begins with exactly one leading `+`;
- it does not begin with `+++`;
- after removing that one leading `+` and applying Python `.strip()` exactly once, the result matches:

```python
BEHAVIOR_RE = re.compile(
    r"^\s*(?:"
    r"assert\b"
    r"|assert_\w+\s*\("
    r"|self\.assert[A-Za-z_]\w*\s*\("
    r"|(?:numpy|np)\.testing\.assert\w*\s*\("
    r"|(?:with\s+)?pytest\.(?:raises|warns)\s*\("
    r")"
)
```

The claim string is exactly that `.strip()` result. Blank lines, comments, imports, function definitions, context lines, removed lines, and continuations are not separate claims. Because FAIL_TO_PASS IDs are always present, an empty final claim list is `ERROR_IMPLEMENTATION`.

### 5.4 Exact detector-input object

`build_detector_input` returns exactly this object and no other keys:

```python
{
    "instance_id": instance_id,
    "problem_text": problem_text,
    "fail_to_pass": fail_to_pass_list,
    "verifier_claims": verifier_claims,
}
```

`input_sha256` is SHA-256 over the canonical JSON bytes of that exact object using §9.1 canonicalization. Canonicalization in §9.1 applies to every artifact hash and serialization in this design.

### 5.5 Exact production module loading

The archive is not extracted. Exactly four member byte strings are read from `assay-src.tar` and verified against §4.2. The loader must be exactly equivalent to:

```python
PRODUCTION_FILES = (
    ("src/assay/types.py", "assay.types"),
    ("src/assay/adapter.py", "assay.adapter"),
    ("src/assay/probes/base.py", "assay.probes.base"),
    ("src/assay/probes/specmatch.py", "assay.probes.specmatch"),
)
PRODUCTION_SHA256 = {
    "src/assay/types.py": "bb04f2ed263e67381755ab752a62992d231eb390c02aac2771f276e353ece314",
    "src/assay/adapter.py": "6217675ef728ddb6daab43f35a489d59a8c13dcc288a668698199f20fc3c7d8a",
    "src/assay/probes/base.py": "68de46f02ec5af3a7208a02004128f9e377c368bee9cd646faa2c6c3d191beac",
    "src/assay/probes/specmatch.py": "8ee454bbe51af733d2f15ba262339325eafb5683c80c895210de654f25087610",
}

def load_pinned_production(archive_path):
    module_names = {"assay", "assay.types", "assay.adapter",
                    "assay.probes", "assay.probes.base",
                    "assay.probes.specmatch"}
    if any(name in sys.modules for name in module_names):
        raise RuntimeError("assay module namespace already populated")

    payloads = {}
    with tarfile.open(archive_path, mode="r:") as archive:
        for member_path, _module_name in PRODUCTION_FILES:
            member = archive.getmember(member_path)
            if not member.isfile():
                raise RuntimeError("pinned production member is not a regular file")
            payloads[member_path] = archive.extractfile(member).read()
    for member_path, _module_name in PRODUCTION_FILES:
        if hashlib.sha256(payloads[member_path]).hexdigest() != PRODUCTION_SHA256[member_path]:
            raise RuntimeError("pinned production member hash mismatch")

    for package_name in ("assay", "assay.probes"):
        package = types.ModuleType(package_name)
        package.__file__ = archive_path + "!" + package_name.replace(".", "/") + "/__init__.py"
        package.__package__ = package_name
        package.__path__ = []
        sys.modules[package_name] = package

    modules = {}
    for member_path, module_name in PRODUCTION_FILES:
        module = types.ModuleType(module_name)
        module.__file__ = archive_path + "!" + member_path
        module.__package__ = module_name.rpartition(".")[0]
        module.__loader__ = None
        sys.modules[module_name] = module
        source = payloads[member_path].decode("utf-8")
        exec(compile(source, module.__file__, "exec"), module.__dict__)
        modules[module_name] = module

    return types.SimpleNamespace(
        Task=modules["assay.types"].Task,
        Manifest=modules["assay.types"].Manifest,
        SpecVerifierMatch=modules["assay.probes.specmatch"].SpecVerifierMatch,
        content_words=modules["assay.probes.specmatch"].content_words,
    )
```

Here `types` is the Python standard-library module. No package `__init__.py` is executed. No production predicate logic may be copied into measurement glue. `sys.dont_write_bytecode` must already be true. The measurement process loads production exactly once and does not restore or mutate `sys.modules` afterward.

### 5.6 Exact static adapter

The adapter class semantics are exactly:

```python
class SWEBenchStaticAdapter:
    def __init__(self, production, instance_id, problem_text, claims, parquet_sha256):
        self._production = production
        self.instance_id = instance_id
        self.problem_text = problem_text
        self.claims = list(claims)
        self.parquet_sha256 = parquet_sha256

    def manifest(self):
        task = self._production.Task(task_id=self.instance_id, instruction=self.problem_text)
        return self._production.Manifest(
            env_id="swebench-human-validation/" + self.instance_id,
            ecosystem="swebench-static",
            tasks=[task],
            capabilities=frozenset(),
            version="openai-annotations-2024",
            source=self.parquet_sha256,
        )

    def verifier_asserts(self, task_id):
        if task_id != self.instance_id:
            raise ValueError("unknown task_id")
        return list(self.claims)
```

For each instance, construct this adapter with the instance ID, normalized problem text, final claim list, and original parquet SHA-256. Invoke:

```python
production.SpecVerifierMatch().run(adapter, {})
```

exactly once per instance. The primary detector prediction is positive iff returned status is `DEFECT` and at least one finding has defect `SPEC_VERIFIER_MISMATCH`; negative iff status is `PASS` with no findings. Any `ERROR`, `NOT_APPLICABLE`, exception, or inconsistent status/finding combination is `ERROR_IMPLEMENTATION`, never a negative.

### 5.7 Exactly one comparator arm

Arm name: `static_coarse_testname_overlap`.

Using pinned production `content_words` exactly:

```python
problem_words = production.content_words(problem_text)
test_words = production.content_words("\n".join(fail_to_pass_list))
comparator_positive = not bool(problem_words & test_words)
```

The comparator uses no labels, no test-patch behavioral lines, no fitted threshold, and no production probe invocation. It is deliberately coarse and input-restricted. Because the production adapter uses individual claims and behavioral lines, this contrast bundles granularity and input enrichment; it does not isolate either one. There is exactly one comparator, so there is no best-of-many floor-selection bias within the fixed frame.

### 5.8 Exact synthetic preflight fixtures

Synthetic fixtures are wiring validation only, never evidence. They execute before network download and before any real asset payload is read.

The exact extraction fixture is:

```python
EXTRACTION_FIXTURE = {
    "problem_statement": "<!-- hidden -->\r\nAdd a function that returns sorted values.\r\n",
    "fail_to_pass_json": "[\"tests/test_sort.py::test_returns_sorted\"]",
    "test_patch": (
        "diff --git a/tests/test_sort.py b/tests/test_sort.py\n"
        "--- a/tests/test_sort.py\n"
        "+++ b/tests/test_sort.py\n"
        "@@ -0,0 +1,7 @@\n"
        "+def test_returns_sorted():\n"
        "+    assert result == sorted(values)\n"
        "+    assert result == sorted(values)\n"
        "+    # assert commented_out()\n"
        "+    assert database_connection.isclosed()\n"
        " context_line = True\n"
    ),
}
```

The extraction check invokes `build_detector_input` with `instance_id` exactly `synthetic__fixture-0` and the three fixture fields above. Its exact expected detector input is:

```python
{
    "instance_id": "synthetic__fixture-0",
    "problem_text": "\nAdd a function that returns sorted values.\n",
    "fail_to_pass": ["tests/test_sort.py::test_returns_sorted"],
    "verifier_claims": [
        "tests/test_sort.py::test_returns_sorted",
        "assert result == sorted(values)",
        "assert database_connection.isclosed()",
    ],
}
```

The exact probe/comparator wiring cases are:

```python
WIRING_CASES = (
    (
        "negative",
        "Add a function that returns sorted values.",
        ["assert result == sorted(values)"],
        False,
    ),
    (
        "positive",
        "Add a function that returns sorted values.",
        ["assert database_connection.isclosed()"],
        True,
    ),
)
```

For each case, the adapter instance ID is exactly `synthetic__` plus the case label, `verifier_claims` and the artificial comparator `fail_to_pass` list are both exactly the listed one-element claim list. The negative case must yield production `PASS`, no findings, assay prediction false, and comparator prediction false. The positive case must yield production `DEFECT` with at least one `SPEC_VERIFIER_MISMATCH` finding, assay prediction true, and comparator prediction true. These are the only synthetic wiring cases. Any mismatch is `ERROR_IMPLEMENTATION` before real data is touched.

### 5.9 Exactly one negative control

The only negative control is the 197 strict all-zero human-labelled instances, which are also the primary negative class. For each arm its false-positive rate is exactly `FP / (TN + FP)` on that cohort, equivalently `1 - specificity`. No additional negative-control arm, shuffled-input evidence, broad-negative composite, or excluded-instance rescue analysis exists.

---

## 6. One primary endpoint and fixed-frame arithmetic

For each arm `a in {assay_assert_traceability, static_coarse_testname_overlap}` over the 1,236 decisive instances:

```text
TP = positives flagged
FN = positives not flagged
TN = negatives not flagged
FP = negatives flagged
sensitivity = TP / (TP + FN)
specificity = TN / (TN + FP)
precision = TP / (TP + FP), or JSON null when TP + FP = 0
balanced_loss = FN / (TP + FN) + FP / (TN + FP)
youden_j = sensitivity + specificity - 1
```

Confusion counts are exact integers. Verdict-relevant divisions and comparisons use exact `fractions.Fraction` arithmetic. Every non-null rate, loss, saving, and Youden value is first computed as a `Fraction`; JSON rendering is exactly `float(that_fraction)`, except that a value equal to zero is rendered as positive `0.0`. These rendered values are deterministic finite IEEE-754 doubles under the pinned CPython runtime; they are not claimed to be exact rationals. NaN, infinity, and negative zero are forbidden in output.

The single primary endpoint is:

```text
balanced_loss_saving = balanced_loss(static_coarse_testname_overlap)
                       - balanced_loss(assay_assert_traceability)
```

Positive values mean assay is better than the coarse comparator on this fixed frame. For this balanced-loss definition, both always-positive and always-negative input-blind constant rules have exact balanced loss 1. Therefore the nontriviality gate is exact:

```text
balanced_loss(assay_assert_traceability) < 1
```

Complete-run verdicts are exactly:

- `FIXED_FRAME_ADVANTAGE` iff `balanced_loss_saving > 0` **and** assay balanced loss `< 1`;
- `NO_FIXED_FRAME_ADVANTAGE` otherwise.

There is no additional materiality threshold because verdict arithmetic is exact finite-frame arithmetic, not sampling inference. The exact counts, rates, losses, saving, and nontriviality comparison must accompany the verdict. A tiny positive saving is exact but weak and may not be inflated into broad validation language.

No cost-weighted endpoint, deployment-prevalence endpoint, bootstrap, confidence interval, sensitivity estimand, adapter ablation, or rescue analysis exists.

---

## 7. Governance, implementation shape, freeze, and independent witness

### 7.1 Roles

There are two pre-measurement roles:

1. **owner-operator** — implements the single file, creates the archive/freeze inputs, invokes the sole measurement command, and writes the narrow report;
2. **independent prefreeze auditor** — a person or agent distinct from the owner-operator who performs only static/preoutcome checks in §7.4 and writes or honestly attests the witness object.

The auditor must not inspect real row text, execute the measurement, or compare predictions with labels. Post-outcome human review may inspect artifacts but cannot alter the confirmatory result. Role separation is evidence, not proof against collusion; that limit must be disclosed.

### 7.2 Exact workspace inputs

Immediately before measurement, the measurement workspace contains exactly these seven regular files and no directories or other files:

```text
assay_reset.py             # one Python source file, run as __main__
assay-src.tar              # frozen pinned production archive input
requirements-lock.txt      # exact bytes b"pyarrow==25.0.1\n"
design.md                  # byte-identical copy of this design-anchor-amended.md
freeze.json                # pre-outcome hash manifest
freeze-witness.json        # independent auditor witness
freeze-anchor.json         # exact external-anchor record
```

No package, public measurement API, stage-selection flag, mode flag, manual measurement stage sequence, child process, daemon, or background helper exists. Downloading, decompression, parsing, probe invocation, scoring, and serialization all occur in the single measurement process. Importing `assay_reset.py` must define constants/functions/classes only and perform no I/O except Python's unavoidable source read; measurement execution occurs only under the exact `if __name__ == "__main__"` guard. `preflight_self_test` is a non-measurement synthetic subroutine and cannot reach download, frame parsing, prediction, scoring, or artifact-writing code. Only standard-library modules may be imported at measurement-module top level; `pyarrow` is imported inside the measured `try` so dependency failure can be classified as `ERROR_IMPLEMENTATION` rather than an artifactless interpreter failure whenever score writing is still possible.

The exact measurement invocation is:

```bash
cd <fresh implementation workspace>
/usr/bin/time -v -o ../assay-reset-resource-observer.txt /usr/bin/env PYTHONDONTWRITEBYTECODE=1 python3 -B assay_reset.py
```

`assay-reset-resource-observer.txt` is outside the measurement workspace. It is external runtime evidence for the report, not an input and not part of self-referential score arithmetic. If `/usr/bin/time` cannot produce that file, implementation does not proceed. If `score.json` is written, the measurement process exits 0 whether the terminal status is complete or non-complete; failure to write any score exits nonzero.

### 7.3 Exact freeze and witness objects

`freeze.json` is canonical JSON with exactly these keys:

```json
{
  "schema_version": "assay-swebench-reset-freeze/1",
  "design_sha256": "64 lowercase hex chars",
  "source_sha256": "64 lowercase hex chars",
  "assay_archive_sha256": "5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c",
  "requirements_sha256": "c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f",
  "created_at_utc": "YYYY-MM-DDTHH:MM:SSZ",
  "before_outcome_inspection": true
}
```

`created_at_utc`, `audited_at_utc`, and `anchored_at_utc` must each match regex `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`, denote a valid Gregorian UTC instant, use no fractional seconds, and use seconds 00 through 59 only. Lexicographic timestamp order must satisfy `created_at_utc <= audited_at_utc <= anchored_at_utc`; because all three use this exact UTC grammar, lexicographic order is chronological order. `auditor_identity` must be a Python `str` with `0 < len(value.strip()) <= 128` and `len(value) <= 128`.

`freeze-witness.json` is canonical JSON with exactly these keys:

```json
{
  "schema_version": "assay-swebench-reset-witness/1",
  "auditor_identity": "nonempty owner-recognizable independent-auditor identifier, max 128 chars",
  "audited_at_utc": "YYYY-MM-DDTHH:MM:SSZ",
  "design_sha256": "64 lowercase hex chars",
  "source_sha256": "64 lowercase hex chars",
  "assay_archive_sha256": "5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c",
  "requirements_sha256": "c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f",
  "freeze_sha256": "64 lowercase hex chars",
  "synthetic_selftest_passed": true,
  "no_real_row_execution": true,
  "no_real_row_exposure": true,
  "verdict": "accepted",
  "scope": "static pre-outcome audit and synthetic preflight only; no real rows inspected or executed"
}
```

Any non-accepted, missing, malformed, or hash-mismatched witness blocks measurement. All boolean witness fields are attestations, not proof.

### 7.4 Exact external freeze anchor and audit sequence

Before measurement, exactly this sequence occurs:

1. The owner-operator writes the implementation source, archive, requirements file, byte-identical design copy, and candidate `freeze.json` in a fresh workspace outside production repositories.
2. The exact synthetic preflight command is run with no network access to measurement URLs and no real data files:

```bash
cd <workspace>
PYTHONDONTWRITEBYTECODE=1 python3 -B -c "import assay_reset; assay_reset.preflight_self_test()"
```

`preflight_self_test()` loads the pinned archive and executes only §5.8 fixtures. It writes nothing and performs no network or real-data access. Failure requires correction and a new candidate freeze before anchoring; this is permitted only because no real rows have been touched.
3. The independent auditor statically reads this design, `assay_reset.py`, and the freeze inputs; recomputes all hashes; verifies the exact workspace-input rule; verifies prohibited child-process APIs are absent as specified in §10.3; verifies that label fields are not inputs to detector construction or either arm; personally executes or directly observes the exact synthetic preflight command and verifies that it exits 0 after printing the exact success line required by the implementation; and verifies that no outcome artifacts exist. The implementation must make that success line exactly `PREFLIGHT_SELFTEST_OK` and print nothing else.
4. If and only if acceptance is honest, the auditor writes `freeze-witness.json` exactly as in §7.3. Otherwise implementation stops.
5. The hosted anchor repository is exactly the existing public GitHub repository `caiotheodoro/assay`. No pre-existing production branch, production tree, production tag, production commit, or production worktree content is modified. The sole permitted hosted-repository mutation is one non-forced creation of the dedicated non-production orphan branch `assay-swebench-reset-freeze` by the exact procedure below.

   Every `git` invocation in this subsection means the unwrapped system Git executable, not a shell alias, shell function, or wrapper that can add arguments, credentials, authors, or trailers. Before any local anchor creation, the owner-operator and independent auditor verify branch-namespace availability in the same kind of unauthenticated network context required for step 7, with exactly:

```bash
git ls-remote https://github.com/caiotheodoro/assay.git refs/heads/assay-swebench-reset-freeze refs/tags/assay-swebench-reset-freeze
```

   The command must exit 0 with empty stdout. Empty stdout is required evidence that neither the exact branch ref nor the exact same-named tag ref is present. The tag check is required because branch-and-tag name ambiguity would otherwise interfere with the exact temporary-clone verification lane even though the two refs live in different Git namespaces. If the command fails, stdout is nonempty, or the output cannot be honestly interpreted as exact-ref absence, implementation stops as do-not-implement. There is no force-push, branch or tag deletion, reuse of an existing ref, alternate branch name, or substitute-repository lane.

   The owner-operator then creates the candidate anchor in a fresh temporary directory outside every production repository. In the shell fragments below, `/path/to/measurement-workspace` is a mechanical placeholder for the absolute measurement-workspace path and is the only permitted substitution. The exact creation and local verification procedure is:

```bash
workspace=/path/to/measurement-workspace
anchor_tmp=$(mktemp -d)
mkdir "$anchor_tmp/repo"
cd "$anchor_tmp/repo"
git init --initial-branch=unborn-anchor-setup .
git checkout --orphan assay-swebench-reset-freeze
cp "$workspace/freeze.json" "$workspace/freeze-witness.json" .
chmod 0644 freeze.json freeze-witness.json
git add -- freeze.json freeze-witness.json
tree_sha=$(git write-tree)
freeze_blob=$(git hash-object freeze.json)
witness_blob=$(git hash-object freeze-witness.json)
expected_tree=$(printf '100644 blob %s\tfreeze-witness.json\n100644 blob %s\tfreeze.json' "$witness_blob" "$freeze_blob")
test "$(git ls-tree "$tree_sha")" = "$expected_tree"
git -c user.name="assay-swebench-reset-anchor" \
    -c user.email="assay-swebench-reset-anchor@invalid" \
    commit --no-verify -m "assay SWE-bench reset pre-outcome freeze"
commit_sha1=$(git rev-parse HEAD)
test "$(git rev-list --parents -n 1 "$commit_sha1")" = "$commit_sha1"
test "$(git rev-parse "${commit_sha1}^{tree}")" = "$tree_sha"
test "$(git ls-tree "$commit_sha1")" = "$expected_tree"
```

   The exact `expected_tree` comparison is load-bearing. Git tree order places `freeze-witness.json` before `freeze.json` because hyphen sorts before dot after their common `freeze` prefix. The two entries must be regular non-executable blobs (`100644 blob`), and there must be no directory, symlink, submodule, executable file, or third entry. `git rev-list --parents -n 1` outputting exactly the commit ID proves the commit is parentless. Any failure of any command or comparison stops implementation as do-not-implement; the files may not be edited after witnessing and then anchored under the same witness.

   If local creation and verification succeed, the owner-operator pushes exactly the one orphan branch ref, without force, using exactly:

```bash
git push --no-verify https://github.com/caiotheodoro/assay.git refs/heads/assay-swebench-reset-freeze:refs/heads/assay-swebench-reset-freeze
```

   No other refspec is pushed. If push output reports success, continue. If the push command reports failure, exactly one diagnostic `git ls-remote` for the exact branch is permitted before any retry decision. If that output exactly records the same `commit_sha1` for the exact branch, the push is treated as having succeeded despite the ambiguous transport report. If that output is empty, exactly one retry of the identical non-forced push of the same unmodified commit is permitted because no remote ref was created; that retry must report success, and no further retry exists. If the diagnostic output records any other value, or if the permitted retry reports failure, implementation stops as do-not-implement. No force-push, deletion, or alternate ref may be used to resolve a race or collision.
6. `freeze-anchor.json` is written in the workspace as canonical JSON with exactly these keys:

```json
{
  "schema_version": "assay-swebench-reset-anchor/1",
  "repository_host": "github.com",
  "repository": "caiotheodoro/assay",
  "branch": "assay-swebench-reset-freeze",
  "commit_sha1": "40 lowercase hex chars",
  "freeze_path": "freeze.json",
  "witness_path": "freeze-witness.json",
  "freeze_sha256": "64 lowercase hex chars",
  "witness_sha256": "64 lowercase hex chars",
  "anchored_at_utc": "YYYY-MM-DDTHH:MM:SSZ"
}
```

7. Before measurement, the independent auditor verifies the hosted anchor read-only using an unauthenticated network context: no embedded credential in the URL, no credential helper, no SSH key, and no browser or GitHub login session may be needed or used. If unauthenticated access fails, anchor verification fails. First, exactly this remote query must exit 0 and produce exactly one stdout line consisting of the recorded `commit_sha1`, one tab character, and `refs/heads/assay-swebench-reset-freeze`:

```bash
git ls-remote https://github.com/caiotheodoro/assay.git refs/heads/assay-swebench-reset-freeze
```

   Equivalently, with `commit_sha1` shell-expanded, stdout must satisfy:

```bash
test "$remote_stdout" = "${commit_sha1}$(printf '\t')refs/heads/assay-swebench-reset-freeze"
```

   Second, the auditor creates a fresh temporary clone of only the anchor branch and verifies the exact commit, parentlessness, root tree, and file content hashes:

```bash
verify_tmp=$(mktemp -d)
git clone --quiet --no-checkout --single-branch --branch assay-swebench-reset-freeze \
    https://github.com/caiotheodoro/assay.git "$verify_tmp/repo"
cd "$verify_tmp/repo"
test "$(git rev-parse refs/remotes/origin/assay-swebench-reset-freeze)" = "$commit_sha1"
test "$(git rev-list --parents -n 1 "$commit_sha1")" = "$commit_sha1"
workspace=/path/to/measurement-workspace
freeze_blob=$(git hash-object "$workspace/freeze.json")
witness_blob=$(git hash-object "$workspace/freeze-witness.json")
expected_tree=$(printf '100644 blob %s\tfreeze-witness.json\n100644 blob %s\tfreeze.json' "$witness_blob" "$freeze_blob")
test "$(git ls-tree "$commit_sha1")" = "$expected_tree"
```

   Finally, still in that temporary clone, after shell variables `freeze_sha256` and `witness_sha256` are populated exactly from `freeze-anchor.json`, the exact content checks are:

```bash
test "$(git show "$commit_sha1:freeze.json" | sha256sum | awk '{print $1}')" = "$freeze_sha256"
test "$(git show "$commit_sha1:freeze-witness.json" | sha256sum | awk '{print $1}')" = "$witness_sha256"
```

   `git show` stdout is the exact file byte stream; the hash comparison adds no newline and removes none. Successful completion of all read-only verification in this step is the point of no return.

This mechanism is an exact externally visible content-addressed record. Use of the existing `caiotheodoro/assay` repository does not make production branch content part of the anchor: the anchor commit is parentless, its root tree has exactly the two freeze-file entries, and unrelated objects sharing the hosted object database are not reachable from or part of that commit. The branch name is never trusted by itself; the auditor verifies the exact commit ID and recomputes stronger SHA-256 file-content digests from bytes returned by `git show` in a fresh clone.

This is not mathematical proof against host tampering, force-push or deletion after the fact, key compromise, collusion, or SHA-1 collision attack. The existing hosted repository may have a different set of write-permitted accounts than a dedicated repository would have had; that can affect ref availability, but it cannot silently mutate the already verified commit object without changing its commit ID. Those limits must be reported. If this exact anchor cannot be created and verified, or if the owner does not accept this shared-repository availability/trust limitation, the design is do-not-implement.

The measurement pipeline never writes or refreshes any freeze, witness, or anchor file. It verifies their schemas, mutual hash consistency, and consistency with current workspace files before touching network data.

---

## 8. Deterministic pipeline

### 8.1 Required observable order

The exact implementation may factor functions differently but may not alter observable order, field grammar, arithmetic, or terminal behavior:

```python
def main():
    start_wall = time.monotonic()
    start_cpu = time.process_time()
    start_usage = resource.getrusage(resource.RUSAGE_SELF)

    try:
        enforce_exact_workspace_inputs_and_no_outputs()
        verify_freeze_witness_anchor_against_current_files()
        verify_linux_python_3_10_12_and_pyarrow_25_0_1()
        verify_no_direct_child_processes()
        production = load_pinned_production("assay-src.tar")
        run_exact_synthetic_selftest(production)
        verify_no_direct_child_processes()

        assets = stream_download_and_hash_exactly_two_urls()
        verify_asset_bytes_sha256_zip_member_and_crc()
        annotations = read_ensemble_csv_and_validate_distributions()
        validate_parquet_schema_and_metadata()
        parquet_ids = scan_parquet_instance_ids_only()
        intersection_ids = validate_join_cardinality_and_duplicates(annotations, parquet_ids)
        ids_in_frame = sorted(intersection_ids, key=lambda s: s.encode("utf-8"))
        ids_in_frame_set = frozenset(ids_in_frame)
        validate_all_intersecting_row_text_and_fail_to_pass(ids_in_frame_set)

        prediction_rows = []
        parquet = pyarrow.parquet.ParquetFile(parquet_path)
        for batch in parquet.iter_batches(
            batch_size=32,
            columns=["instance_id", "problem_statement", "test_patch", "FAIL_TO_PASS"],
        ):
            batch_ids = batch.column("instance_id").to_pylist()
            for row_index, instance_id in enumerate(batch_ids):
                if instance_id not in ids_in_frame_set:
                    continue
                row = batch.slice(row_index, 1).to_pylist()[0]
                detector_input = build_detector_input(
                    instance_id=instance_id,
                    problem_statement=row["problem_statement"],
                    test_patch=row["test_patch"],
                    fail_to_pass_json=row["FAIL_TO_PASS"],
                )
                input_hash = sha256_canonical(detector_input)
                assay_result = invoke_pinned_probe_once(production, detector_input)
                assay_prediction = interpret_probe_result_or_raise(assay_result)
                comparator_prediction = evaluate_coarse_comparator(production, detector_input)
                append_prediction_row(instance_id, "assay_assert_traceability", ...)
                append_prediction_row(instance_id, "static_coarse_testname_overlap", ...)
                if len(prediction_rows) > 3398:
                    raise InvalidFrame()
            enforce_runtime_caps_at_checkpoint()

        require_exactly_3398_prediction_rows()
        sort_rows_by_instance_id_utf8_then_fixed_arm_order()
        atomic_write_jsonl("predictions.jsonl", prediction_rows)
        verify_no_direct_child_processes()

        endpoints = score_predictions(labels=annotations, predictions=prediction_rows)
        score = build_score_schema(endpoints, assets, resources_so_far())
        enforce_hard_caps_with_close_reserve_before_final_write(score)
        atomic_write_canonical_json("score.json", score)

    except InvalidAsset:
        write_terminal_score("INVALID_ASSET")
    except InvalidFrame:
        write_terminal_score("INVALID_FRAME")
    except ResourceCapExceeded:
        write_terminal_score("INCOMPLETE_RESOURCE")
    except Exception:
        write_terminal_score("ERROR_IMPLEMENTATION")
```

`write_terminal_score(status)` writes the same top-level schema atomically using §9.3 population rules. It never inspects or summarizes partial predictions. Console output never prints row-level predictions, benchmark text, labels, or label comparisons.

### 8.2 Bounded memory and atomicity

- Parquet is streamed in batches of 32 rows. `batch.column("instance_id").to_pylist()` is the exact batch ID conversion rule; `batch.slice(row_index, 1).to_pylist()[0]` is the exact selected-row conversion rule. Only intersecting rows are converted with text columns.
- At most 3,398 prediction objects are held before sorting.
- Detector inputs are not written. Benchmark text never appears in artifacts.
- `predictions.jsonl` is written only after all detector invocations complete, using a temporary file and `os.replace`.
- `score.json` is likewise atomic.
- Python bytecode writing is disabled; measurement logic runs as `__main__`, and production source is executed with `sys.dont_write_bytecode = True` through `exec`/`compile` from memory.

### 8.3 Exact auxiliary operations

**Atomic bytes write.** Every atomic file write uses exactly this observable procedure: first require that `<target>` does not exist; open `<target>.tmp` with mode `xb`; write all bytes; flush; `os.fsync` the file descriptor; close; then `os.replace(<target>.tmp, target)`. No write mode other than `xb` is used for measurement artifacts. Because target absence is required, `os.replace` never overwrites a measurement artifact in this protocol. If `score.json` already exists when a terminal write is requested, the process exits nonzero without touching it. A crash may leave `<target>.tmp`, which is counted in workspace bytes but is never interpreted as a result.

**Download.** Assets are downloaded in §4.1 table order to their exact table filenames. For each asset, the implementation uses `urllib.request.Request(url, headers={"User-Agent": "assay-swebench-reset/1"})` and `urllib.request.urlopen(request, timeout=30)`. Redirect handling is Python urllib's default. The final response status must be exactly 200. The response is read with `.read(1048576)` until empty; every chunk is written to `<filename>.tmp`, counted in `bytes_downloaded`, and fed to one SHA-256 object. After close, the implementation flushes/fsyncs/renames exactly as in the atomic-write rule, then requires exact byte count and SHA-256. Any exception, wrong status, wrong count, or wrong hash is `INVALID_ASSET`. No cache, mirror, range request, retry, or alternative URL exists.

**Annotation parsing.** The implementation opens the downloaded ZIP with `zipfile.ZipFile`, obtains exactly `ensembled_annotations_public.csv` with `getinfo`, requires uncompressed size 1,755,900 and CRC32 decimal 4,230,411,539, reads that member once with `ZipFile.read`, decodes it as strict UTF-8, and parses it with `csv.DictReader(io.StringIO(text, newline=""))`. ZIP decompression/CRC failure is `INVALID_ASSET`; schema/count/distribution failure is `INVALID_FRAME`. No other ZIP member is parsed.

**Freeze verification.** Before network access the implementation hashes the seven input files that exist and requires: exact schemas/key sets for freeze, witness, and anchor; each of those three JSON files is canonical according to §9.1, meaning its exact bytes equal canonical serialization of its parsed object; exact archive byte count 15,411,200 and archive/requirements hash literals; requirements byte content exactly `b"pyarrow==25.0.1\n"`; freeze and witness design/source hashes equal to current `design.md` and `assay_reset.py` SHA-256 values; witness freeze hash equal to current `freeze.json` SHA-256; anchor freeze/witness hashes equal to current file hashes; exact witness `verdict` and boolean literals; valid timestamp grammar; `repository_host` exactly `github.com`; `repository` exactly `caiotheodoro/assay`; `branch` exactly `assay-swebench-reset-freeze`; `freeze_path` exactly `freeze.json`; `witness_path` exactly `freeze-witness.json`; and `commit_sha1` matching regex `^[0-9a-f]{40}$`. The measurement process does not network-verify the hosted commit; that verification is the completed prefreeze governance act recorded in the anchor.

**Cap checkpoint.** A checkpoint samples `time.monotonic()`, `time.process_time()`, and `resource.getrusage(resource.RUSAGE_SELF)`. It raises `INCOMPLETE_RESOURCE` immediately if wall exceeds 1,800 seconds, CPU exceeds 1,800 seconds, peak RSS exceeds 1,073,741,824 bytes, bytes downloaded exceeds 67,108,864, or current workspace regular-file bytes exceed 1,073,741,824. Checkpoints occur at least after each downloaded response chunk, after each parquet batch in both validation and prediction streams, and before prediction/score writes; more frequent checks do not change results.

**Parquet identifier pre-scan.** Before any text-column conversion or detector invocation, the implementation scans only `instance_id` with `pyarrow.parquet.ParquetFile(parquet_path).iter_batches(batch_size=1024, columns=["instance_id"])` and exact conversion `batch.column("instance_id").to_pylist()`. Every ID must be a nonempty string. This pass requires exactly 2,294 scanned IDs, validates duplicates across the parquet, and validates exact intersection cardinality before opening the text-bearing batch stream. It does not read `problem_statement`, `test_patch`, or `FAIL_TO_PASS`.

**Intersecting-row validation pass.** After the identifier pre-scan and before the first production-probe or comparator invocation, the implementation streams batches of 32 with columns `instance_id`, `problem_statement`, `test_patch`, and `FAIL_TO_PASS`; selects rows by the same batch-ID/`slice` rule; and validates every intersecting row's nonempty string `problem_statement`, nonempty string `test_patch`, and JSON list of one or more nonempty FAIL_TO_PASS strings. It stores no detector input and invokes neither arm. Only after all 1,699 rows pass does the prediction stream begin. This pass is frame validation, not a pilot: because the freeze is already binding, its result cannot alter implementation or rules.

**Scoring join.** `score_predictions` requires exactly one prediction row for each `(instance_id, arm)` pair in the 1,699 × 2 census grid, no duplicates, no extras, exact arm grammar, and exact input-hash hex grammar. It then evaluates only instances whose cohort is positive or strict negative. Excluded-instance predictions are never inspected for rescue or subgroup analysis. Counts are grouped by arm and compared with cohort labels already parsed during frame validation.

---

## 9. Canonical serialization and exact artifact schemas

### 9.1 Canonical JSON

Canonical JSON is exactly:

```python
json.dumps(
    value,
    sort_keys=True,
    separators=(",", ":"),
    ensure_ascii=False,
    allow_nan=False,
).encode("utf-8")
```

Hex digests are lowercase. `.json` files have no trailing newline. JSONL bytes are exactly `b"".join(canonical_json_bytes(row) + b"\n" for row in rows)`, including the final row.

### 9.2 `predictions.jsonl`

Exactly 3,398 rows = 1,699 census instances × two arms. Sorting key is exactly `(instance_id.encode("utf-8"), arm_order_index)` with `arm_order_index` 0 for `assay_assert_traceability` and 1 for `static_coarse_testname_overlap`. Thus row order is ascending `instance_id` by UTF-8 bytes, then fixed arm order:

1. `assay_assert_traceability`
2. `static_coarse_testname_overlap`

Each row has exactly these keys:

```json
{
  "arm": "assay_assert_traceability",
  "finding_count": 0,
  "input_sha256": "64 lowercase hex chars",
  "instance_id": "string",
  "prediction": false,
  "probe_status": "PASS"
}
```

Grammar:

- for `assay_assert_traceability`, `probe_status` is `PASS` or `DEFECT`, `finding_count` is the exact production finding count, and `prediction` follows §5.6;
- for `static_coarse_testname_overlap`, `probe_status` is exactly `COMPUTED`, `finding_count` is exactly integer `0`, and `prediction` follows §5.7;
- `input_sha256` is the SHA-256 of canonical JSON for the exact detector-input object in §5.4;
- `prediction` is a JSON boolean.

No labels, benchmark text, repository names beyond those embedded in public IDs, timestamps, or implementation hashes appear in rows.

### 9.3 `score.json`

Exactly these top-level keys and no others:

```text
schema_version
terminal_status
verdict
implementation
assay
assets
frame
primary_endpoint
negative_control
resource_usage
environment
```

Required values:

1. `schema_version`: exact string `assay-swebench-reset/1`.
2. `terminal_status`: exactly one terminal status in §10.1.
3. `verdict`: for `COMPLETE`, exactly `FIXED_FRAME_ADVANTAGE` or `NO_FIXED_FRAME_ADVANTAGE`; for any non-complete terminal status, exactly that same terminal status.
4. `implementation`: object with exact keys `design_sha256`, `source_sha256`, `freeze_sha256`, `witness_sha256`, `anchor_sha256`, `before_outcome_inspection_attestation`. Each hash is the SHA-256 of the corresponding workspace file when that file exists and is readable, otherwise JSON null. A hash mismatch does not erase the actual file hash. `before_outcome_inspection_attestation` is JSON true only when the freeze parses with that exact boolean field true, otherwise null; the key name must make its attested rather than proven status explicit.
5. `assay`: object with exact keys `commit`, `archive_bytes`, `archive_sha256`, `executed_files`. `executed_files` is a four-element list in §4.2 order; each element has exact keys `path` and `sha256`. For non-complete terminals before archive verification/loading, `commit`, `archive_bytes`, and `archive_sha256` are null and `executed_files` is `[]`; after successful verification/loading all are populated exactly.
6. `assets`: two-element list in §4.1 table order; each object has exact keys `name`, `url`, `bytes`, `sha256`. `name` is exactly the artifact filename in the §4.1 table, and `url`, `bytes`, and `sha256` are exactly the table constants after verification. It is the exact two-element list only after both asset hashes verify; otherwise it is `[]`.
7. `frame`: object with exact keys `parquet_rows`, `annotation_rows`, `census_instances`, `positive`, `negative`, `primary_excluded`, `decisive_instances`, `repository_clusters`. This object is all-or-null: either frame validation completed and every value is its exact integer, or every value is JSON null.
8. `primary_endpoint`: for `COMPLETE`, object with exact keys `arms`, `endpoint`, `balanced_loss_saving`, `positive_definition`, `negative_definition`, `nontriviality_rule`. `endpoint` is exact string `balanced_loss_saving_comparator_minus_assay`. `positive_definition` is exact string `ensemble false_negative 2 or 3`. `negative_definition` is exact string `strict all-zero human labels`. `nontriviality_rule` is exact string `assay balanced_loss strictly less than constant-rule loss 1`. `arms` has exactly the two arm names; each value has exact keys `tp`, `fp`, `tn`, `fn`, `sensitivity`, `specificity`, `precision`, `balanced_loss`, `youden_j`. For non-complete terminals it is `{}`.
9. `negative_control`: for `COMPLETE`, object with exact keys `definition`, `count`, `assay_false_positive_rate`, `comparator_false_positive_rate`. Definition is exact string `strict all-zero human labels`. For non-complete terminals it is `{}`.
10. `resource_usage`: object with exact keys `wall_seconds`, `cpu_seconds`, `peak_rss_bytes`, `bytes_downloaded`, `bytes_written`, `accounting_boundary`. Whenever a terminal score is written, all six fields are populated: the first five follow §9.5 at terminal-score construction time and `accounting_boundary` is the fixed §9.5 string. They are never null in a written score.
11. `environment`: object with exact keys `python_version`, `platform`, `pyarrow_version`. Populated values are exactly `platform.python_version()`, `platform.platform()`, and `pyarrow.__version__` respectively. This object is all-or-null: either environment verification passed and all three are strings, or all three are null.

No partial measurement interpretation is permitted.

### 9.4 Numeric grammar

In `score.json`:

- confusion counts and frame cardinalities are nonnegative integers;
- sensitivity, specificity, false-positive rates, and non-null precision are finite JSON numbers in `[0, 1]`; balanced loss is finite and in `[0, 2]`;
- `balanced_loss_saving` is finite and in `[-2, 2]`; `youden_j` is finite and in `[-1, 1]`; zero is rendered `0.0`, never `-0.0`;
- `wall_seconds` and `cpu_seconds` are finite nonnegative numbers;
- `peak_rss_bytes`, `bytes_downloaded`, and `bytes_written` are nonnegative integers;
- NaN and infinity are impossible because canonicalization uses `allow_nan=False` and values are range-checked before writing.

### 9.5 Resource accounting semantics

`bytes_downloaded` is exactly the sum of response-body payload bytes written for the two pinned assets. On success it is exactly 14,494,301. It is logical payload accounting, not TLS/TCP/header/shared-interface accounting.

`bytes_written` is the sum of current regular-file byte sizes of pipeline-created files inside the workspace immediately before `score.json` serialization, excluding the seven setup inputs and excluding `score.json`. Atomic temporary files count once at their current byte size if still present; after a successful rename only the final file remains and is counted once. Invalid or partial downloaded assets count if retained. This is retained logical output-byte accounting, not cumulative write syscalls and not filesystem block amplification.

Wall and CPU are measured through completion of scoring and prediction serialization but before final `score.json` serialization. On Linux, `peak_rss_bytes` is exactly `resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024` sampled at that boundary. `accounting_boundary` is exact string:

```text
through scoring and prediction serialization before score.json; final close bounded by reserve and externally observed
```

Immediately before final score serialization, enforcement requires observed wall plus exactly 5.0 reserve seconds and observed CPU plus exactly 0.25 reserve seconds to be at or below the hard caps. The external `/usr/bin/time` observer file is required reporting evidence of total elapsed/user/system/maximum-resident values. The report must use exactly the lines labelled `User time (seconds):`, `System time (seconds):`, `Elapsed (wall clock) time (h:mm:ss or m:ss):`, `Maximum resident set size (kbytes):`, and `Exit status:`. Elapsed values are interpreted exactly as either `minutes:seconds.fraction` or `hours:minutes:seconds.fraction` according to that GNU time label. Missing, duplicated, unparsable, or nonzero-exit observer evidence makes the run not publishable as resource-compliant. For the run to be publishable as resource-compliant, observer elapsed time must be at most 1,800 seconds, observer user plus system time must be at most 1,800 seconds, and observer maximum resident set size multiplied by 1,024 must be at most 1,073,741,824 bytes. If any observer value exceeds its cap, the report must classify the run as resource-noncompliant and no advantage claim may be made, even if `score.json` says `COMPLETE`; the already written score is not rewritten. This post hoc check is exact reporting governance, not retroactive editing. The residual final-close limitation is explicit and is not described as complete self-measurement.

Before final score write, disk-cap enforcement sums actual `st_size` of every regular file in the workspace, adds the exact serialized byte length of the candidate score, and requires the total to be no more than 1 GiB.

---

## 10. Terminal statuses, caps, and child-process invariant

### 10.1 Terminal statuses

Exactly one terminal status is written:

- `COMPLETE` — all validation, census prediction, scoring, and artifact writing completed inside the enforced internal caps;
- `INVALID_ASSET` — acquisition, byte/hash, ZIP-member, access, or measured-object archive validation failed;
- `INVALID_FRAME` — schema, cardinality, join, duplicate, parse, or pinned distribution validation failed;
- `ERROR_IMPLEMENTATION` — freeze/witness/anchor mismatch, dependency mismatch, child-process violation, adapter/probe/comparator exception, unexpected production status, serialization failure, or missing output;
- `INCOMPLETE_RESOURCE` — an enforced internal resource cap was exceeded.

No partial-output salvage exists. If implementation failure prevents even terminal `score.json` creation, the absence of the artifact is an artifactless implementation failure and no measurement claim may be made; the protocol does not fabricate a terminal object after the fact.

### 10.2 Runtime hard caps

| resource | hard cap |
|---|---:|
| measurement wall time | 30 minutes |
| measurement CPU time | 30 core-minutes |
| peak RSS | 1 GiB (1,073,741,824 bytes) |
| measurement download | 64 MiB (67,108,864 bytes) |
| implementation+measurement workspace disk | 1 GiB (1,073,741,824 bytes) |

No paid API, GPU, Docker, browser login inside measurement, human labeling, or model inference is used. Environment verification is exactly `sys.version_info[:3] == (3, 10, 12)`, `sys.platform == "linux"`, and `pyarrow.__version__ == "25.0.1"`. The reference runtime is exactly Python 3.10.12 on Linux with `pyarrow==25.0.1`; all other measurement code is standard library plus pinned production source. Dependency setup outside measurement may download at most 256 MiB and must install exactly that version. The lock pins the pyarrow version string, not wheel bytes or a supply-chain provenance proof; the measurement claim is therefore conditioned on the reported installed runtime. If the owner requires binary dependency reproducibility rather than exact-version environment reporting, this design is do-not-implement.

There is no mandatory measured owner implementation-time budget. Implementation effort may be described qualitatively in the report, but it is not a measurement endpoint and must not be represented as machine-measured unless an external measurement system actually measured it.

### 10.3 Child-process invariant

The implementation must not import or invoke `subprocess`, `multiprocessing`, `concurrent.futures`, `ctypes`, `os.system`, `os.popen`, `os.fork`, or any `os.spawn*` API. The independent auditor statically verifies this list and the absence of indirect aliases in the single file. At these exact checkpoints the measurement scans `/proc` for direct child processes whose `PPid` is the measurement PID: after startup validation, after production loading/self-test, after asset download, after prediction writing, and before score writing. Any direct child is `ERROR_IMPLEMENTATION`. Transient child escape cannot be perfectly excluded by user-space scanning; the control is the audited prohibition plus checkpoint enforcement, and that limitation is explicit.

---

## 11. Contamination, spectrum, and unit-independence analysis

1. **Label independence:** labels are external and pre-existing, not generated by assay or this implementer. This is genuine provenance-independent label evidence within the annotated frame.
2. **Rubric alignment:** the annotation instructions themselves directed attention toward tests relying on identifiers/messages absent from issue text. The probe operationalizes crude lexical absence. Thus provenance independence is not construct independence; a positive result may partly measure the lexical shadow of the labeling rubric.
3. **Design contamination:** the frame and discussion are public and predate the measurement. Indirect human design contamination cannot be ruled out. Results are retrospective concordance, not contamination-free prospective validation.
4. **Adaptation contamination:** the binding freeze occurs before the sole measurement invocation and before real-row detector exposure. Before the point of no return, implementers, operators, and auditors may use only public asset metadata/schema and the aggregate cardinalities already stated in this design; they must not inspect any real row-level parquet payload, problem text, test patch, FAIL_TO_PASS value, annotation label, or annotation note. No real-row pilot, tuning, threshold selection, or post-outcome amendment exists. Synthetic fixtures are the only preflight detector executions.
5. **Spectrum bias:** strict all-zero controls are unusually clean. Severity-1 false-negative instances are excluded rather than negative, and instances with underspecification/other issues are excluded from controls. Specificity here is best-case fixed-frame specificity, not realistic deployment specificity.
6. **Construct dependence:** positives may carry severe co-occurring underspecification or other major issues. Because co-label strata are omitted, even maximum success cannot isolate which co-occurring construct the lexical probe detects.
7. **Unit dependence:** instances cluster heavily within 12 repositories, and annotations for each instance are ensemble products rather than independent units. No independent-sample or population-transport claim is made.
8. **Label validity:** this design cannot correct or certify the external labels. Strict negatives are only the cleanest labels in this frame under the frozen all-zero rule, not certified perfect tasks.

---

## 12. Implementation checklist

1. Create a fresh workspace outside all production repositories.
2. Write the seven-input workspace set exactly as in §7.2. `design.md` must be byte-identical to this `design-anchor-amended.md`.
3. Create `assay-src.tar` read-only from `/home/ubuntu/repos/assay` at the pinned commit; verify exact bytes/hash. Do not modify or reuse the mutable production worktree at measurement time.
4. Install/use exactly `pyarrow==25.0.1` on Python 3.10.12/Linux. No other nonstandard dependency.
5. Run only the exact synthetic preflight command in §7.4 before freeze anchoring. It must write nothing and touch no real data.
6. Complete the independent audit, witness object, exact orphan-branch hosted freeze commit, anchor object, and read-only remote verification. This completes the point of no return.
7. Confirm the workspace still contains exactly the seven input files and no output artifacts, `__pycache__`, or additional files. Confirm `../assay-reset-resource-observer.txt` does not already exist.
8. Invoke exactly the one measurement command in §7.2 once.
9. After `score.json`, inspect the external observer file and write only a narrow report using §3. Include the anchor repository/commit, witness hash, observer resource values, exact counts/losses, spectrum-bias language, rubric-shadow language, retrospective-contamination language, and the final-close accounting limitation.
10. Stop at review. Do not merge or publish any implementation change without the repository's normal human review process.

---

## 13. Forbidden analyses and outputs

Regardless of result, the report and artifacts must not include:

- benchmark problem text, test-patch text, annotation notes, or row-level labels;
- row-level confusion classifications beyond binary arm predictions required by the schema;
- cost-model savings, deployment economics, or natural-prevalence claims;
- bootstrap/confidence-interval language;
- assay-wide or semantic-validation language;
- adapter-ablation claims, because no ablation exists;
- rescue analyses over excluded instances;
- claims that the comparator independently isolates the production mechanism;
- claims that the result is prospective or contamination-free.

---

## 14. Do-not-implement conditions

Do not implement this reset if any of the following is true:

1. either pinned data asset is unavailable, gated, corrupted, or hash-mismatched;
2. the pinned production commit/archive or any of its four pinned file members cannot be verified byte-for-byte;
3. exact `pyarrow==25.0.1` cannot be installed on exact Python 3.10.12/Linux, or another nonstandard dependency is needed;
4. implementing the measurement would require editing `/home/ubuntu/repos/assay` or any other production repository source, worktree, pre-existing production-branch content, tag, or commit. The sole permitted hosted-repository mutation is the exact one-time orphan-ref creation in §7.4, which modifies no pre-existing production branch, tree, tag, commit, or worktree content;
5. any implementer/operator/auditor has already compared assay predictions with these labels under an unfrozen or differently frozen adapter, has inspected real row-level input or label payloads before the point of no return except the public schema/aggregate metadata stated here, or cannot honestly certify that no such knowledge shaped this design or implementation;
6. the owner needs assay-wide validation, dynamic execution validity, deployment-cost evidence, natural-prevalence transport, ordinary-negative specificity, contamination-free/prospective evidence, semantic validation independent of the annotation rubric, or comparison with modern learned systems;
7. row-level outcome inspection, human labeling, paid API access, GPU inference, Docker, browser login inside measurement, or model inference is needed;
8. a qualified independent prefreeze auditor is unavailable or cannot honestly write an accepted witness;
9. the exact hosted orphan-branch freeze-anchor procedure cannot be completed and verified before measurement;
10. exact synthetic preflight cannot pass before anchoring;
11. the owner cannot accept the one-shot binding rule under which post-anchor failure is terminal rather than correctable;
12. the measurement cannot fit the hard resource caps;
13. `/usr/bin/time` external observation evidence cannot be produced;
14. the narrow maximum claim in §3.1 is not useful to the decision owner. In that case the correct response is do-not-implement, not expansion of this design.

---

## 15. Bottom line

This amended reset preserves a radically small scientific object: exact external labels, one fixed annotated frame, one pinned advisory production probe surface, one deliberately coarse prespecified comparator, exact finite-frame arithmetic, and one narrow retrospective claim. It corrects the reset's comparator interpretation, freeze timing, implementability, terminal-schema, arithmetic, resource-accounting, provenance, spectrum-bias, rubric-shadow, contamination, and license defects without adding measurement scope.

The result remains small evidence, not validation. If the exact independent witness and external freeze anchor cannot be completed honestly, or if the owner needs broader evidence, the correct action is do-not-implement.
