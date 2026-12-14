# Documentation-contradiction correction admission (2026-12-14)

**Decision.** Recorded under the user's explicit shared-VM swarm authorization, this fragment is governance-only lane allocation for at most one future deletion-first documentation-contradiction correction candidate. It is allocation only. It is not implementation, evidence of implementation, a reviewer verdict, integration, scientific progress, publication repair, owner approval, human review, merge authorization, a pull request, or approval of any future implementation claim.

The controlling adjudication is external measurement custody, not repository evidence:

```text
path=/home/ubuntu/research-measurements/round94-autonomous-measurements/targeted-candidate-adjudications/assay-docs-adjudication.md
bytes=16045
sha256=0e523b1e604836b1b95a1db32f8d18974680f97f4733ab295dfccded2f21db56
first_line=AUTHORIZE_ONE_LANE
canonical_object=561147aa615ae317d7280a488cfd1f5e04cc4c27
```

If those bytes differ when implementation is considered, or if the adjudication and this fragment conflict, the lane stops. This fragment narrows the adjudication into repository governance; it does not expand it.

The exact canonical base on which this governance act was written is `561147aa615ae317d7280a488cfd1f5e04cc4c27`. Implementation may start only after this exact fragment and its byte/date cache entry are part of then-current canonical, and then only from then-current canonical after a fresh defect/conflict audit at that exact commit is recorded. If canonical advances before implementation, implementation must re-audit the defects, path conflicts, active lanes, and terminal objects at the new exact canonical commit rather than assuming that this governance-time inspection still holds.

## Fresh defect inventory and priority rationale

The adjudication independently inspected canonical object `561147aa615ae317d7280a488cfd1f5e04cc4c27` and found a real, material, reader-facing documentation defect cluster:

1. `AGENTS.md` says the model-free battery “pays 16 false positives,” the gate “recovers 13,” and this is “the right answer on all 16,” while the same file later says there are 17 spurious findings.
2. Canonical `results/full_run.json` records for the `assay` arm exactly `n_missed=0`, `n_unchecked=1`, `n_spurious=17`, `precision=0.7571`, and `recall_on_checkable=1.0`.
3. `AGENTS.md` still says “One environment is still missed: `inspect_evals/boolq`,” although canonical `README.md` correctly treats boolq as unchecked/`NOT_APPLICABLE`, counted as `n_unchecked: 1`, and still priced at full miss cost.
4. Current-status stale boolq wording also exists in `docs/FOR_AGENTS.md`, `docs/RESULTS.md`, `docs/REPRODUCTION.md`, `docs/COVERAGE.md`, and `docs/METHOD.md`.
5. `README.md` overstates auditor uniformity when it says that on six of seven runs the gate recovers the no-answer false positives and leaves exactly the three τ² findings standing; canonical `results/gate_reliability.json` shows the non-catastrophic runs are not uniform and one run is catastrophic.
6. `docs/v2/owner-requirements-and-pause.md` exists, says v2 science is paused/blocked, and is non-evidentiary, but the primary v2 status sentence in `README.md` does not navigate to it.

The priority rationale is truthfulness of the shortest reviewer/agent orientation surfaces on precisely the artifact-alignment distinctions central to the project. It is not score capture, scientific correction, paper repair, or a general documentation-consistency program. Even complete success is at most a bounded documentation correction.

## Allocated lane and exact implementation ceiling

Exactly one implementation candidate and exactly one independent adversarial verification pass are authorized. The implementation candidate must be deletion-first, qualitative correction only. It may correct existing contradictory prose, but it must not add machinery, evidence, measurements, scientific interpretation, new files, or a general prose-consistency gate.

Only these seven existing implementation files may appear in the implementation diff, and only for these purposes:

| Path | Authorized purpose |
|---|---|
| `AGENTS.md` | Delete or minimally correct the stale `16`/`13`/`all 16` auditor passage; correct the boolq weakness bullet to unchecked/`NOT_APPLICABLE` while preserving full miss-cost pricing. Do not alter permissions, operating rules, ownership, or unrelated agent instructions. |
| `README.md` | Delete or minimally correct the false auditor-uniformity sentence; optionally replace the existing v2 status sentence with at most one navigational sentence naming the pause document accurately. Do not churn already-correct boolq prose. |
| `docs/FOR_AGENTS.md` | Correct the one machine-readable known-gap string so boolq is unchecked/not a scored detector miss, still priced at full miss cost. |
| `docs/RESULTS.md` | Correct the two present-tense boolq formulations that call it the documented/remaining miss. No results, numbers, tables, scientific interpretation, or historical narrative change. |
| `docs/REPRODUCTION.md` | Correct the exit-policy wording so boolq is an unchecked defective environment that may be let through, not a scored detector miss. Preserve the existing historical correction note. |
| `docs/COVERAGE.md` | Correct the coverage discussion so boolq is the unchecked/coverage-gap case while preserving the warning that inability to execute a probe is a real coverage gap. |
| `docs/METHOD.md` | Correct the reusable methodological distinction so boolq is unchecked/a coverage gap rather than a remaining detector miss. Preserve the later historical explanation. |

Deletion is preferred over duplicated numbers. The stale `AGENTS.md` count passage may simply be removed because the correct artifact-bound count already appears later in that file. The false `README.md` auditor-uniformity claim may likewise be deleted rather than replaced with a new run-distribution table.

The v2 component is optional and marginal. If present, it is one replacement navigational sentence in `README.md` only, semantically limited to: final v2 science is paused/blocked pending the owner decisions and non-agent prerequisites named in `docs/v2/owner-requirements-and-pause.md`; no final-v2 detection or comparator outcome is claimed. If that sentence cannot be written without implying owner approval, evidence, activation, readiness, endpoint resolution, comparator execution, labels, issue closure, score improvement, or scientific progress, it must be omitted.

Zero new files are authorized in the implementation candidate. No implementation may begin if an overlapping writer, unresolved ownership conflict, or inability to use the seven-file ceiling exists.

## Hard exclusions

The implementation diff must not touch or create any of the following:

- `paper/**`, `.zenodo.json`, or `CITATION.cff`;
- `results/**`, `src/**`, `scripts/**`, `tests/**`, `Makefile`, `.github/**`, dependency files, or lock files;
- pre-registrations, frozen protocols, `docs/RETRACTIONS.md`, changelogs, decision ledgers, lane-ownership files, historical evidence narratives, or frozen artifacts;
- `docs/v2/owner-requirements-and-pause.md` itself;
- `docs/DESIGN-V2.md`;
- custody, provenance, containment, extension, runtime-input, comparator, harness, plugin, security, or endpoint machinery;
- external hosted demos, datasets, videos, DOI/Zenodo/OSF objects, releases, tags, deposits, pull requests, issues, or external artifact metadata.

No semantic scanner, mutation matrix, broad prose-consistency test, contradiction detector, natural-language parser, publication matrix, generated artifact table, or machine-verified consistency claim is authorized. If validation cannot pass without touching tests or another excluded file, the lane stops; it does not amend scope.

## Binding semantic invariants

The final implementation prose must preserve all of these facts:

1. `assay` has `n_missed=0`, `n_unchecked=1`, and `n_spurious=17` in the canonical artifacts.
2. boolq is unchecked/`NOT_APPLICABLE`, not a scored detector miss under the current taxonomy.
3. boolq is still priced at full miss cost and is not clean, safe, passed, or covered.
4. boolq remains a coverage gap because the probe cannot execute as intended without a train split.
5. The catastrophic auditor false override remains disclosed; no replacement may present the semantic gate as uniformly successful or deterministic.
6. v2 remains paused/blocked and non-evidentiary. Linking the pause document creates no registration, owner decision, human labels, comparator, endpoint resolution, readiness, or measurement.
7. Frozen and historical documents remain byte-identical; historical uses of “missed” are not rewritten.
8. Existing numeric/provenance gates are not weakened, bypassed, deselected, or edited.
9. No terminal candidate bytes, prose templates, tests, scanner patterns, mutation cases, or implementation topology are copied or mechanically transformed.
10. The deposited paper and external artifacts remain untouched and unclaimed as repaired.

## Finite stale-formulation probes and required validation

Independent verification must be able to test, without network, model inference, endpoint access, scientific measurement, GPU work, or semantic enforcement machinery, that the edited current-status surfaces no longer contain:

- `pays 16 false positives`;
- `the right answer on all 16`;
- `One environment is still missed`;
- `inspect_evals/boolq missed` as a current known-gap string;
- present-tense formulations calling boolq the corpus's single/current/remaining/known/documented miss;
- the README claim that six of seven auditor runs uniformly recover the no-answer false positives and leave exactly the three τ² findings standing.

These are finite acceptance probes for known false formulations, not a general consistency scanner.

At exact final implementation bytes, the implementer and independent verifier must run and honestly report:

```bash
uv run --extra dev pytest \
  tests/test_doc_facts.py \
  tests/test_doc_alignment_round77.py \
  tests/test_published_claims.py \
  tests/test_readme_numbers.py \
  -q
make validate
git diff --check
```

Green validation is documentation validation only. It is not scientific validation, semantic-consistency proof, merge approval, owner approval, or external review.

## Custody, conflict inspection, and terminal-object nonreuse

Implementation acceptance must include exact base, parent, tree, ancestry, clean-tree, diff-path, zero-new-file, and byte-identity checks. In particular, `results/full_run.json`, `results/gate_reliability.json`, `paper/assay.tex`, `paper/assay.pdf`, and `docs/v2/owner-requirements-and-pause.md` must remain byte-identical to the implementation base. There must be zero changes under `results/`, `paper/`, `src/`, `scripts/`, `tests/`, `.github/`, frozen or historical evidence, changelogs, and dependency files.

Immediately before implementation starts, the implementer must record a fresh same-day conflict inspection of canonical state, fragment numbering, ownership surfaces, visible worktrees, branches, and measurement-custody reports. That inspection must identify any writer on `AGENTS.md`, `README.md`, `docs/FOR_AGENTS.md`, `docs/RESULTS.md`, `docs/REPRODUCTION.md`, `docs/COVERAGE.md`, `docs/METHOD.md`, governance fragments, or the decision-date cache. Active-lane ownership ambiguity is terminal for the attempt, not a reason to proceed carefully.

The inspection recorded for this governance act was sequencing evidence only, not implementation clearance: this clean governance worktree and canonical `origin/main` were exactly `561147aa615ae317d7280a488cfd1f5e04cc4c27` before the fragment was written; `docs/changelog/180-docs-contradiction-correction-admission.md` was absent; all visible assay worktrees with existing directories were clean by `git status --porcelain`; `docs/lane-ownership.json` did not assign the seven implementation documentation paths to an active implementation lane; visible terminal or stale objects existed but no visible nonterminal writer on the seven implementation paths was found. This paragraph does not eliminate the implementation-time fresh conflict audit.

Terminal publication, execution-custody, runtime-input, extension-security, provenance, r8, and comparator objects are barred as implementation ancestors, sources, patch templates, prose templates, test templates, scanner templates, mutation matrices, implementation topology, or mechanically transformed material. At minimum the implementation candidate must check nonancestry and noncopying against the terminal objects already named in canonical governance, including execution-custody objects `b2ebf9400dbaf46cba315cb56ee5b002e36ef34f` and `4d1b07e49f55aee5c54b948d1669dd38d1c52849`, containment-correction object `a78b6635f5d06335a8b48c3b89246d37e5e84c21`, publication semantic-exactness/scanner candidates `17c8fac703da45b5c5b6b85366950065a5ff9aff` and `1679cedad2d1a754e8f61cb57d357933fc997aee`, runtime-input candidate `813ed6e7b26da6a3420dfd56b0f29869f35c9023`, strict future-evidence objects `01b68dd4b3ae71e1c8a192fea5c53ff2ac467025` and `ab16c53949d4f805f8431f2e2314bcf4e1e656ad`, r8 cost-accounting object `62bc2fc4e4015ab07ee8fdf5d136800949778ef2`, prior provenance terminal head `393f11c0da0254a568e7464d7fe2a709f44bbff9`, and comparator/v2 terminal objects `4224d334341e09e72f4561bae0b92c39fd54e54e`, `acaaf66fcbd437339bb6eacbd897806a6a6e1745`, and `62347a13c39d12e78b6db25f0bb54db91689f4eb`. Any additional terminal extension-security, publication, provenance, custody, runtime-input, r8, or comparator object designated in then-current canonical or measurement custody is also barred.

This lane does not revive semantic exactness, publication machinery, execution custody, runtime mediation, runtime-input implementation, extension/security implementation, provenance or r8 machinery, comparator/v2 science, owner decisions, labels, endpoints, registrations, measurement, external-artifact repair, or any terminal implementation line.

## Terminal-on-first-material-failure rule

First material failure is terminal. There is no correction2, patch loop, salvage, cherry-pick, rebase of terminal objects, or retry. Immediate terminal conditions include:

1. any path outside the seven-file implementation ceiling or any new file;
2. any excluded file mutation, especially tests, results, paper, source, scripts, frozen/history, or the pause document itself;
3. any perceived need for semantic scanning, mutation generation, contradiction detection, broad prose policing, or test weakening;
4. any copied or mechanically transformed nontrivial terminal-candidate prose, tests, scanner patterns, mutation cases, or implementation bytes;
5. any red required validation at exact final bytes;
6. any new overclaim, factual misstatement, softened boolq weakness, hidden catastrophic auditor failure, or false v2 status implication;
7. any scientific measurement, endpoint/model use, network acquisition, human labeling, external mutation, upload, release, tag, deposit, pull request, merge, or owner-action representation as part of the lane;
8. any inability to establish clean ownership or fresh priority evidence.

If rejected, the candidate closes. Failure does not authorize expansion into paper correction, semantic enforcement, implementation machinery, or a second documentation candidate.

## Binding nonclaims

This fragment, the future lane, and its reports must never claim or imply scientific improvement, external validation, human labels, blind review, comparator execution, endpoint resolution, decisive v2 evidence, final-v2 readiness, measured operational utility, paper correction, replacement deposit, DOI update, publication-of-record repair, hosted-artifact synchronization, release, tag, owner authorization, external review, complete documentation correctness, contradiction freedom, machine-verified semantic consistency, a general natural-language gate, runtime-input pinning, artifact custody, provenance closure, containment, sandboxing, execution witnessing, extension stability, plugin conformance, security closure, closure of the stale-paper defect, closure of the external-artifact defect, closure of any scientific issue, or that green validation is scientific validation.

The only permissible positive claim after implementation and independent verification is narrow: whether a bounded set of current documentation contradictions was corrected, with at most one navigational improvement to the existing v2 pause document, subject to independent verification at exact bytes. Even that is not a merge decision.

This fragment creates no implementation bytes, result artifact, frozen evidence, run record, score artifact, comparator output, probe semantic, endpoint or model machinery or use, scientific measurement, external review, owner decision beyond the stated swarm authorization, or evidence admission. It authorizes no network access, Docker mutation, corpus execution, model, inference, training, publication, push, pull request, tag, release, upload, deposit, or merge. `docs/decision_dates.json` remains only a byte/date consistency cache for this fragment; it is not proof of truth, authority, time, custody, append-only history, owner approval, or currentness. Green validation and agent verification are not human merge approval.
