## Slice 43: a positive control for the rebuild mechanism, narrowed by its own critique

**What and why.** The round-21 design proposed a 41-entry comparative held-out study of
`assay.rebuild` on unexecuted register tasks. Its adversarial critique showed the endpoint
could pass after inspecting one positive and zero controls, that the fixed-frame significance
calculation was invalid under outcome-dependent build failure, and that static absence of a
shuffle cannot establish negative truth. The comparative machinery was deleted, not repaired:
no control frame, no constant floors, no hypergeometric test, no power table, no kappa, no
`SUPPORTED` verdict. What remains is `docs/PRE-REGISTRATION-R9-REBUILD.md`: can the unchanged
rebuild mechanism reproduce two externally evidenced unseeded construction shuffles in
repositories unexecuted in tracked artifacts and attested unexecuted by this study. Source was
cloned and read before the freeze; that is not universal proof of non-execution. It is
detector-repair evidence only and says so in every output.

**Evidence.** `results/r9_rebuild_register/score.json`;
`results/r9_rebuild_register/frozen/validation.json` (regression gate: synthetic fixtures,
all eight `lab_bench` tasks `DIFFERS` at inspect_evals 0.18.0, `gsm8k`/`arc_easy`/`piqa`
`IDENTICAL`); freeze tag named in the score's `freeze` block.

| Stage | What was tried and why | Evidence | Decision / learning |
|---|---|---|---|
| design | 41-entry comparative study | round-21 design-critique | fatal endpoint flaws; narrowed to a positive control |
| provenance | pin the lint artifact the design named | `frozen/register_evidence.json` | the design's pin `218fbcf1` does not exist; the branch is rewritten by automation. Recovered commit recorded with the substitution disclosed |
| labels | lint + frozen source audit must agree | `frozen/source_audit.json` | exact shuffle lines and file hashes frozen before any execution; manta/narcbench indeterminate, never replaced |
