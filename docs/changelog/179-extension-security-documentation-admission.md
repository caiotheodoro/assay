# Extension/security documentation admission (2026-12-13)

**Decision.** Recorded under the user's standing autonomous-integrator delegation, this fragment is governance-only lane allocation for at most one future extension/reusability-interface and containment-boundary documentation implementation candidate. It is allocation only. It is not implementation, evidence of implementation, a security review, scientific evidence, measurement, owner evidence, human review, merge authorization, a pull request, or approval of any future implementation claim.

The controlling adjudication is external measurement custody, not repository evidence:

```text
path=/home/ubuntu/research-measurements/round94-implementation-wave1/assay-extension-security-adjudication.md
bytes=21816
sha256=705cfd45d16af8897f40310b96bfc153288d4eb363612ba5d77f4967ed88d97d
status=AUTHORIZE
```

If those bytes differ when implementation is considered, or if the adjudication and this fragment conflict, the lane stops. This fragment narrows the adjudication into repository governance; it does not expand it.

The exact canonical base on which this governance act was written is `fa1f70d67c2ab720d0d392fa68a66d348f4b4c33`. Implementation may start only after this exact fragment and its byte/date cache entry are part of then-current canonical, and then only from then-current canonical or an accepted canonical descendant. If canonical has advanced before implementation, implementation must use then-current canonical only after a fresh defect/conflict audit at that exact commit is recorded. Under no circumstances may the candidate branch from, descend from, cherry-pick, copy, mine, mechanically transform, patch-template, or otherwise reuse a terminal object.

## Allocated lane

The single allocated lane is **current-interface and containment documentation with finite conformance tests**. It may document and behavior-bind only then-current canonical behavior. It must be independently authored from canonical source, tests, and pre-existing canonical documentation. It must not implement plugin discovery, execution custody, publication-truthfulness scanning, runtime-input machinery, v2 science, artifact/provenance/r8 machinery, or production behavior.

For documentation governance only, this fragment explicitly reallocates the future `docs/CONTAINMENT.md` document path away from the sequence2 authority/card/sandbox and execution-custody contract-matrix context recorded in `172-containment-document-admission.md`, `173-execution-custody-admission.md`, and `174-execution-custody-terminality-and-fresh-start.md`. The reallocation is only to the bounded documentation-only purpose stated here. It must not be represented as fulfilling execution custody, the fragment-174 contract-matrix requirement, or any part of those closed implementation lines.

The implementation candidate may narrow but must not exceed these five paths:

```text
docs/EXTENDING.md
docs/CONTAINMENT.md
tests/test_extension_security_docs.py
tests/test_published_claims.py
README.md
```

Bounded purpose by path:

1. `docs/EXTENDING.md` — a concise current-interface guide covering only real canonical surfaces: declarative specs, the adapter protocol/capability model, probe result/status vocabulary at a high level, hard caps, and trusted in-process execution of custom Python. It must state plainly that canonical has no stable plugin API, no entry-point discovery, no versioned external schema compatibility promise, no backward-compatibility promise, no sandboxed extension model, and no extension certification.
2. `docs/CONTAINMENT.md` — a concise central threat-model/current-boundary document. It may describe audited Docker workloads, in-process third-party code, human and unattended approval, declarative spec input, custom extensions, optional model/backend use only within its actual non-scoring authority boundary, cards/approval records as self-attested operational records, mutable Docker/NLTK input limitations, and host/kernel/daemon/supply-chain/hidden-execution exclusions. It must state that canonical does not provide exact execution-custody evidence.
3. `tests/test_extension_security_docs.py` — finite structural/conformance checks only. Permitted checks are: extract and execute the documented declarative-spec JSON example through real parse/build/audit paths using existing non-network fixtures or fakes; bind documented matcher/capability/probe-status/verdict vocabulary and spec caps to real constants/enums/source; bind documented approval environment-variable names and sandbox defaults to real objects/source; check required nonclaim markers; and check that local path citations resolve insofar as existing gates do not already do so. It must not become a prose-semantics scanner, mutation matrix, proposition extractor, contradiction engine, or natural-language consistency proof.
4. `tests/test_published_claims.py` — only additive registration of `docs/EXTENDING.md` in the existing live-document and path-citation tuples. `docs/CONTAINMENT.md` is already registered at the inspected base. No existing entry, exemption, test, number gate, historical rule, or assertion may be weakened, reordered for semantic effect, or rewritten.
5. `README.md` — at most one navigational sentence or table row linking to the two documents. No number, scientific claim, containment claim, security claim, publication-status claim, or operating-rule change.

No other repository path is implementation-owned. The implementation candidate owns neither this fragment nor `docs/decision_dates.json` and must not treat admission as approval of its implementation.

`docs/EXTENDING.md` must distinguish at least: declarative spec input is capped data with derived capabilities, not executable plugin code; a custom Python adapter or probe is trusted in-process code with the auditor's authority, not a sandboxed plugin; canonical interfaces are pre-1.0 experimental interfaces, not a stable external contract; canonical has no entry-point discovery mechanism; and examples are conformance examples, not certification that an extension is correct or safe.

`docs/CONTAINMENT.md` must remain descriptive and current. It must disclose rather than solve: no exact execution-custody evidence; no hidden-execution control or exact-once execution evidence; no signed identity/authenticity/producer-causality evidence for cards or approval records; mutable/unpinned or at least not centrally realized Harbor/NLTK input evidence at the inspected base, unless then-current canonical has honestly changed that fact and independent governance confirms it; and Docker daemon/kernel/container escape, supply-chain, host mutability, hostile host dependencies, and external endpoint behavior outside the boundary. It must not correct or claim to correct false live Auditor-authority wording identified in the terminal custody review.

## Absolute exclusions

The implementation candidate must not touch or create:

```text
src/**
scripts/**
results/**
paper/**
.github/**
Makefile
pyproject.toml
uv.lock
AGENTS.md
SUBMISSION.md
llms.txt
docs/SCHEMAS.md
docs/PROVENANCE.md
docs/REPRODUCTION.md
docs/changelog/**
docs/decision_dates.json
docs/lane-ownership.json
tests/semantic_claim_templates.py
tests/test_semantic_doc_alignment.py
tests/postfreeze_publication_matrix.py
tests/postfreeze_publication_matrix.json
tests/test_postfreeze_publication_matrix.py
tests/test_extending_docs.py
```

It must not touch or create any execution-custody, sandbox, approval, card, adapter, CLI, runner, runtime-input, strict-evidence, v2, comparator, artifact/provenance, r8, frozen-registration, frozen-evidence, publication-scanner, artifact-producer, or result path. It must not add plugin discovery, dynamic importing, a public plugin loader, a stable API promise, schema-version compatibility, entry points, sandboxed plugins, or production behavior of any kind. If any excluded file must change for validation, the lane stops rather than amending scope.

## Validation required at exact final bytes

The implementation report must record all validation at the exact final immutable candidate commit, including at minimum:

```bash
uv run --extra dev --extra adapters --extra sweep --extra openenv --extra tau2 --extra space pytest -q \
  tests/test_extension_security_docs.py \
  tests/test_spec_adapter.py \
  tests/test_sandbox.py::test_the_inspect_scorer_gate_holds_without_docker \
  tests/test_sandbox.py::test_the_default_approver_asks_a_human_and_refuses_when_there_is_none \
  tests/test_sandbox.py::test_an_environment_standing_approval_is_explicit_and_carries_its_reason \
  tests/test_sandbox.py::test_what_the_approver_is_shown_before_it_answers \
  tests/test_card.py \
  tests/test_published_claims.py \
  tests/test_doc_facts.py \
  tests/test_readme_numbers.py \
  tests/test_local_links.py
make validate
git diff --check
```

The focused sandbox selection is limited to existing non-Docker approval/display tests. If ordinary full `make validate` executes conditional real-Docker tests because Docker is available, that fact must be reported exactly as pre-existing suite behavior. It is not new containment evidence and must not be represented as hostile-environment evaluation.

Required custody checks are exact base/parent/tree; exact diff path list equal to or narrower than the five-path ceiling; `README.md` diff only the admitted navigation hunk; `tests/test_published_claims.py` diff only additive registration of `docs/EXTENDING.md`; zero `results/**` diff; clean worktree after validation; terminal-object nonancestry checks for every object named here and any additional then-designated terminal objects; affirmative noncopying comparison against terminal publication/custody/runtime/r8/provenance objects sufficient to rule out blob or substantial nontrivial line-level reuse; and no network, endpoint, model, paid API, corpus execution, scientific measurement, Docker mutation, NLTK download/mutation, `make reproduce`, or `make validate-corpus` represented as validation of this lane.

Independent adversarial verification at exact final bytes must use fresh probes, not only registered tests, to:

1. verify the documented spec example really parses/builds/audits and that changing documented caps/matchers in a probe copy makes the conformance test fail rather than silently passing;
2. compare every documented sandbox default and approval claim against canonical source/behavior;
3. probe for overclaims of plugin discovery, stable API, schema compatibility, sandboxed extensions, execution custody, containment proof, hidden-execution control, exact-once execution, identity/authenticity, runtime-input pinning, hostile-environment evaluation, or security certification;
4. confirm the tests are finite interface/conformance checks rather than a semantic documentation scanner or mutation matrix;
5. confirm no terminal publication/custody/runtime/r8/provenance blob or substantial nontrivial prose/test copying;
6. confirm all citations resolve and the registry change strengthens rather than weakens existing gates;
7. run the same focused tests and one full `make validate` at exact final bytes.

## Active-lane inspection required before implementation

Immediately before implementation starts, the implementer must record a fresh same-day conflict inspection of canonical state, fragment numbering, ownership surfaces, visible worktrees, branches, and measurement-custody reports. If any active runtime-input closure, successor, integration, re-review, or ambiguous writer exists at that point, this lane waits or closes; it does not interleave governance or documentation bytes. The same inspection must identify any writer on `docs/EXTENDING.md`, `docs/CONTAINMENT.md`, `tests/test_extension_security_docs.py`, `tests/test_published_claims.py`, `README.md`, governance fragments, or the decision-date cache. Active-lane ownership ambiguity is terminal for the attempt, not a reason to proceed carefully.

The inspection recorded for this governance act was sequencing evidence only: canonical `refs/remotes/origin/main` and the newly created clean governance worktree were exactly `fa1f70d67c2ab720d0d392fa68a66d348f4b4c33` before this fragment was written; `docs/EXTENDING.md`, `docs/CONTAINMENT.md`, `tests/test_extension_security_docs.py`, `tests/test_plugin_conformance.py`, `src/assay/plugin.py`, and `src/assay/plugins.py` were absent at that base; the pre-write scan of other visible assay worktrees found them clean; no visible nonterminal writer on the five implementation paths was found; runtime-input candidate `813ed6e7b26da6a3420dfd56b0f29869f35c9023` was already rejected and terminal rather than an active implementation owner. This paragraph does not eliminate the implementation-time inspection.

## Terminal-object nonancestry and noncopying

Terminal objects may be used only as negative requirements. No terminal object bytes, prose, tests, schemas, matrices, implementation topology, patch series, or mechanical transformations may be copied, mined, cherry-picked, or represented as fresh work. At minimum the implementation candidate must check nonancestry and noncopying against:

- execution-custody objects `b2ebf9400dbaf46cba315cb56ee5b002e36ef34f` and `4d1b07e49f55aee5c54b948d1669dd38d1c52849`, plus terminal containment-correction object `a78b6635f5d06335a8b48c3b89246d37e5e84c21`;
- publication semantic-exactness/scanner candidates `17c8fac703da45b5c5b6b85366950065a5ff9aff` and `1679cedad2d1a754e8f61cb57d357933fc997aee`;
- runtime-input candidate `813ed6e7b26da6a3420dfd56b0f29869f35c9023`, which is rejected and terminal and must never be an ancestor, source, patch template, or reused object;
- strict future-evidence objects `01b68dd4b3ae71e1c8a192fea5c53ff2ac467025` and `ab16c53949d4f805f8431f2e2314bcf4e1e656ad`;
- r8 cost-accounting object `62bc2fc4e4015ab07ee8fdf5d136800949778ef2` and prior provenance terminal head `393f11c0da0254a568e7464d7fe2a709f44bbff9`;
- comparator/v2 terminal objects `4224d334341e09e72f4561bae0b92c39fd54e54e`, `acaaf66fcbd437339bb6eacbd897806a6a6e1745`, and `62347a13c39d12e78b6db25f0bb54db91689f4eb`.

This lane expressly does not revive execution-custody implementation, runtime mediation, consent/cardinality machinery, substrate mediation, hidden-execution control, exact-once execution, containment matrices as evidence, publication semantic-exactness/scanner lanes, mutation matrices, proposition extraction, proximity/negation machinery, contradiction engines, machine-verified prose consistency, the separate subtractive artifact-link publication successor possibility, runtime-input implementation retries or integration repair, v2 science, owner decisions, human labels, comparator execution, endpoint/model use, registrations, frames, measurement, artifact/provenance/r8 machinery, sidecars, general ledgers, strict future-evidence lanes, or terminal r8 arithmetic lines.

## Terminal-on-first-material-failure rule

Exactly one implementation candidate and exactly one independent adversarial verification pass are authorized. First material failure is terminal; there is no correction2, patch loop, salvage merge, cherry-pick, or retry under this governance. Immediate terminal conditions include: any path outside the ceiling or any production/script/result/paper/governance path in the implementation diff; any need for plugin discovery, dynamic import machinery, production API change, execution-custody behavior, CLI/source correction, runtime-input machinery, semantic scanner, mutation matrix, proposition extractor, or contradiction engine; any weakening of `tests/test_published_claims.py`, number gates, link gates, historical gates, or existing tests; copied, mined, cherry-picked, mechanically transformed, or patch-template-derived terminal implementation bytes, prose, tests, matrices, or object topology; false or materially misleading containment/security/extension statements; inability to document current behavior truthfully without changing production behavior; red required validation at exact final bytes; active-lane ownership ambiguity at implementation start; or endpoint/model/network/corpus/scientific measurement use, outward publication, PR, tag, release, upload, deposit, or merge action by the lane.

If any terminal condition occurs, the lane closes. Failure does not authorize expansion into production code, a smaller correction, or a second documentation candidate.

## Nonclaims

This fragment, the future lane, and its reports must never claim or imply a stable plugin API, entry-point discovery, plugin certification, backward-compatible schemas, or a versioned external extension contract; sandboxed or isolated execution of custom Python adapters/probes/extensions; containment proof, sandbox proof, Docker escape resistance, kernel/daemon security, supply-chain security, hidden-execution control, execution witnessing, exact-once execution, consent cardinality, execution custody, identity, authenticity, signatures, or producer causality; runtime-input pinning, historical artifact repair, artifact-production witnessing, provenance closure, licence clearance, or redistribution safety; detector improvement, scientific validation, external validation, human labels, comparator execution, endpoint verification, measured operational utility, cost/economic validity, v2 readiness, or closure of any scientific blocker; publication-truthfulness closure, machine-verified semantic documentation consistency, correction of the stale deposited paper, or substitution for the separate subtractive publication successor process; owner acceptance, maintainer approval, merge authorization, issue closure, rubric/score improvement, release, tag, upload, deposit, or external security review.

The only permissible positive claim after implementation and independent verification is narrow: whether two bounded documentation surfaces and finite conformance/structural tests were added at exact bytes, with exact validation evidence. Even that is not a merge decision.

This fragment creates no implementation bytes, result artifact, frozen evidence, run record, score artifact, comparator output, probe semantic, endpoint or model machinery or use, scientific measurement, security proof, external review, owner decision beyond the standing delegation, or evidence admission. It authorizes no network access, Docker mutation, corpus execution, model/inference/training, publication, push, pull request, tag, release, upload, deposit, or merge. Green validation and agent verification are not human merge approval.
