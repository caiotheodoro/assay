# SWE-bench reset evidence package

This directory is a byte-exact integration copy of the independently validated
`assay-swebench-reset-v73` terminal evidence. It is evidence for one narrow,
retrospective fixed-frame measurement of one advisory lexical screening probe
behind a frozen static adapter. It is not an assay-wide validation result, a
deployment result, an economic result, or statistical generalization evidence.

`integration.json` is the integration manifest: every committed evidence file,
its byte count, its SHA-256, and the source path it was copied from. The test
suite recomputes those hashes and the endpoint arithmetic locally. Nothing in
this package requires network access or reruns the measurement.

## Layout

- `score.json` — terminal aggregate artifact, copied byte-exactly.
- `predictions.jsonl` — binary arm predictions only, copied byte-exactly. It
  deliberately carries no problem statements, test patches, annotation notes,
  row-level labels, or other benchmark text.
- `frozen/` — the amended design, freeze object, independent prefreeze witness
  object, and hosted-anchor object, copied byte-exactly.
- `validation/` — the resource observer, measurement report, independent
  post-measurement validation, round-three prefreeze red-team report, witness
  report, and hosted-anchor verification report, copied byte-exactly.
- `integration.json` — generated integration manifest and copy inventory.

## Deliberately not redistributed

The production source archive and the two downloaded public benchmark assets
are not committed. Their byte counts, hashes, URLs, and validation status are
recorded in `score.json`, `frozen/design.md`, and the validation reports. The
measurement harness source and requirements lock are likewise not redistributed;
their governance hashes are recorded in the freeze, witness, score, and audit
reports.

## Deviations

No deviation ledger entry is introduced. The integration copies terminal evidence
and writes claim-capped prose, but it does not alter frozen measurement evidence,
prior frozen repository evidence, or the measured production probe/adapter source
files. The independent post-measurement validation reported no measurement
discrepancy; its one corrected validator-regex issue was validation-side and is
described there as never having been a measurement-artifact discrepancy.

## Claim cap

The only supported reading is the one in `validation/measurement-report.md`:
retrospective fixed-frame concordance on public SWE-bench annotations, with the
exact rates and saving in `score.json`. The strict-control false-positive rate
is high. Spectrum bias, rubric shadow, retrospective contamination, clustered
units, comparator bundling, label/oracle trust limits, hosted-anchor trust
limits, and the final-close accounting limitation are intrinsic to the evidence
and must travel with any quotation of it.
