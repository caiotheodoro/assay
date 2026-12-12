# Execution custody admission (2026-12-12)

**Decision.** Recorded under the user's standing autonomous-integrator delegation, this fragment is explicit, bounded authorization/scope machinery for one future technical sequence2 execution-custody lane. It authorizes work to begin only inside the exact surface below. It is not evidence, not a measurement, not independent human review, not a security proof, not merge acceptance, and not approval of any future implementation or its claims.

Commit `a78b6635f5d06335a8b48c3b89246d37e5e84c21` is terminal and is not a correction base. Any implementation starts from canonical `794d0085bc9b98d128242d1e9c8e457a379a14c2` or a later canonical commit, and independently rederives only those ideas that are justified by the current design problem. The rejected line's architecture is not presumed sound, imported as a patch series, or treated as a base to be corrected.

For the technical lane boundary only, this fragment supersedes and redraws the relevant portion of `172-containment-document-admission.md` and the prior `sequence2-authority-card-sandbox` entry in `docs/lane-ownership.json`. It does not withdraw fragment 172's admission of a future live containment document, alter byte/date-cache semantics, make lane ownership authoritative, or redraw governance, auditor-core, strict-evidence, scanner/browser, results, or reproduction ownership.

The admitted technical implementation paths, with their bounded purposes, are exactly:

- `src/assay/execution_custody.py` — new internal custody module for consent-decision and execution-event records, canonical byte-safe representation, digest binding, and reconciliation primitives; not exported through the byte-pinned sandbox compatibility seam.
- `src/assay/sandbox/policy.py` — exact one-shot, persistent-session-capability, unattended-standing-authority, refusal-cache, and in-process-capability consent semantics plus truthful prompt/summary wording.
- `src/assay/sandbox/approval.py` — approval decision plumbing and approver classifications needed for those semantics.
- `src/assay/sandbox/docker.py` — private mediation of repository-controlled Docker run/exec/cleanup/removal/timeout paths and emission of linked custody events.
- `src/assay/card/render.py` — structural byte-safe Markdown custody rendering, decision/event reconciliation, self-attestation wording, and custody nonclaims.
- `src/assay/card/web.py` — only if HTML output changes beyond escaping the Markdown it already embeds.
- `src/assay/cli.py` — flags/help, unattended-authority, backend-acknowledgement, and self-attestation wording consistent with the admitted semantics.
- `src/assay/runner.py` — additive custody export and custody digest only; no probe, scoring, verdict, or scientific `content_digest` change.
- `src/assay/adapters/harbor.py` — custody metadata and approval-log surfacing only; no probe or scientific-semantics change.
- `src/assay/adapters/inspect_ai_adapter.py` — custody events and consent wording only.
- `tests/test_execution_custody.py` — new behavior/fake-substrate/static-mediation/byte-rendering/matrix test module.
- `tests/test_card.py` — card reconciliation and structural-injection test corrections.
- `tests/test_sandbox.py` — sandbox mediation and consent-semantics test corrections.
- `tests/fixtures/module_split_fingerprints.json` — only exact authorized node corrections, each dated and justified by the implementation change it records.
- `docs/CONTAINMENT.md` — live contract registry with behavior-bound controls and explicit limits, not proof theater.

`src/assay/sandbox/__init__.py` is not admitted. The implementation must preserve its exact bytes and keep its pinned broad compatibility description true through behavior elsewhere; if that is impossible, the implementation stops for further governance rather than editing the pinned seam or its fixture. `src/assay/card/__init__.py` is likewise outside this admission.

Documentation reconciliation remains sequence0-owned in `AGENTS.md`, `README.md`, `docs/FOR_AGENTS.md`, and `docs/COVERAGE.md`. The future implementation may not merge unless matching sequence0 companion corrections exist or an explicitly admitted integration-train hunk covers the exact needed corrections. If a conflict appears with strict-evidence, scanner/browser, auditor, results, or reproduction lanes, the execution-custody lane stops or waits for the integration train; it does not edit outside this admitted surface. The fingerprint fixture remains the sole intentional cross-sequence overlap, exactly as constrained by the lane table.

No result artifact, historical card, `results/example-card.md`, frozen evidence, comparator output, measurement artifact, probe semantic, scanner/browser machinery, or example regeneration is authorized. No model call, endpoint use, paid API, external review, owner decision, human label, scientific measurement, or implementation evidence is created by this admission.
