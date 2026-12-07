# R9 evidence corrections — post hoc, authoritative errata

Written 2026-12-07 after independent verification of head
`e6d861a4796b06ebdaeae1ab426a7aed78ee1dc2`. This file corrects evidence wording without
rewriting any frozen input, run record, or `score.json`. It changes no label, frame, detector,
endpoint, verdict, or measurement. The frozen files remain byte-identical so the freeze manifest
continues to verify; where their wording is wrong, this erratum governs interpretation.

## 1. Openedness: cloned/read versus executed

The frozen protocol and `frozen/openedness.json` say, in part, that no frame repository had
been "cloned, installed, or executed" before the freeze. The first clause is literally false:
both positive upstream sources were cloned and read before the freeze to produce the frozen
source audit and source archives. That pre-freeze source reading was intentional and disclosed
elsewhere in the protocol.

The correct evidence statement is narrower:

- **performed before the freeze:** cloning and reading source; copying register/lint evidence;
  writing full source archives;
- **attested not performed before the freeze:** installing the frame repositories or executing
  their task factories;
- **not provable:** that nobody ever executed them in an untracked scratch directory or on
  another machine.

Accordingly, every use of "never executed" in the frozen protocol, run output, or score must be
read as **"unexecuted in tracked artifacts and attested unexecuted by this study before the
scored run."** It is not proof of universal non-execution.

## 2. Lint JSON provenance is normalized, not byte-for-byte

`frozen/lint_raw/*.json` was written through the harness's canonical JSON writer after parsing
upstream JSON. It is a normalized semantic copy, not byte-for-byte preservation of the upstream
lint files. Comparison against the still-existing pinned lint clone found all 72 frozen files
JSON-equal to their upstream counterparts and all 72 byte-unequal. The label evidence is
unaffected because the semantic lint content and rule-level findings were preserved, but no
claim of byte-for-byte lint provenance is valid. The exact upstream lint bytes are not
independently archived in the frozen inputs.

## 3. Execution-control mismatch in the scored run

The frozen protocol promised a 6 GB cache cap and a 2 GB minimum-free-disk stop rule. The scored
harness defined the constants but did not enforce the cache cap, and its disk check ran only
before starting an entry, not as a stop rule during builds. These are procedural deviations from
the frozen protocol even though both measured cache totals were far below 6 GB. They are now
dated in `results/r9_rebuild_register/deviations.json`. They were **not** retroactively repaired
in the frozen harness, and this corrective change deliberately leaves the frozen harness bytes
untouched. If a future-use harness gains these controls, it must be separately versioned and its
controls must never be represented as having applied to the scored run.

## 4. `validation.json` field correction

`frozen/validation.json`'s `"started"` field is mislabeled: the harness wrote it after the
validation loop, so it is approximately the completion time. The actual validation start time
was not recorded and cannot be reconstructed. The frozen artifact is left unchanged; the
machine-readable correction is `posthoc/validation_field_correction.json`.

## 5. Install digests and post hoc dependency text

The run records' `install_digest` values are SHA-256 checksums of `pip freeze` output. By
themselves they were non-reconstructive checksums, not dependency locks. Because the original
virtual environments still exist, their exact current `pip freeze` text is now stored as a
clearly post hoc supplement in `posthoc/resolved_env/`. The text hashes to the recorded digests
and package counts. That is consistency evidence only, not proof of original-time installation
state and not a hermetic reproduction mechanism; installation remains contingent on public
package indexes.

## 6. Endpoint machinery is not the evidence

The positive-only endpoint is a mechanistic gate, not proof of detector quality: a hypothetical
always-`DIFFERS` implementation would pass it. The deterministic references in the validation
gate are already-opened smoke tests and carry no inferential weight. The credible evidence is the
combination of externally visible unseeded shuffle source lines, the frozen label concordance,
and the reproduced same-multiset/different-order sample behavior. A bare verdict must never be
quoted without those qualifications.

## 7. The result remains exactly bounded

The accepted result is unchanged and no stronger than before:

**A narrow, externally sourced positive control demonstrating that the frozen rebuild mechanism
transplanted to two register repositories and reproduced their source-visible unseeded
sample-order permutations in the recorded environments.**

It is not a held-out validation of Assay or the 11-probe battery, not a sensitivity,
specificity, precision, cost/floor, or superiority-to-static-lint result, and not proof that the
repositories were never executed anywhere before.
