## Slice 43a: R9 evidence-discipline corrections, with the result deliberately unchanged

**What and why.** Independent verification reproduced the narrow positive-control observable
but rejected the exact head for evidence-discipline defects. The correction is procedural, not
scientific: no frozen input, run record, score, label, frame, detector, endpoint, or verdict is
rewritten, and the scored frame was not rerun. `results/r9_rebuild_register/CORRECTIONS.md` is
the authoritative erratum for wording the immutable frozen artifacts got wrong.

**Corrections.**

- Pre-freeze source cloning/reading is now distinguished from the narrower attestation that
  frame repositories were not installed and their task factories were not executed before the
  scored run. "Never executed" is never proof of universal non-execution.
- `frozen/lint_raw/*.json` is described as normalized semantic JSON, not byte-for-byte upstream
  lint provenance.
- The 6 GB cache cap and continuous 2 GB disk-stop rule promised by the frozen protocol were not
  implemented in the scored harness. Both mismatches are dated in
  `results/r9_rebuild_register/deviations.json`; they are not silently repaired retroactively.
- `frozen/validation.json`'s `started` field is corrected by post hoc erratum as an approximate
  completion time; the actual start was not recorded.
- Exact `pip freeze` text from the still-existing original virtual environments is stored in
  `results/r9_rebuild_register/posthoc/resolved_env/` as post hoc consistency evidence only.
- Live suite documentation now says **940 collected**, not that a 940-test zero-skip green run
  occurred. No such complete run artifact was present in the round-21 head.

**Bounded interpretation, exactly.** The only scientific claim left standing is a narrow,
externally sourced positive control demonstrating that the frozen rebuild mechanism transplanted
to two register repositories and reproduced their source-visible unseeded sample-order
permutations in the recorded environments. It is not a validation of Assay or the battery, not
sensitivity, specificity, precision, a cost/floor result, or superiority to static lint.
