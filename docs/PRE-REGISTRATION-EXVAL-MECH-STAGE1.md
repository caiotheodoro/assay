# Pre-registration: EXVAL-MECH stage-one vocabulary freeze and candidate census

Written for the amended EXVAL-MECH design. This document freezes only stage one. It does not freeze labels, a frame draw, adapters, comparator implementations, a scoring harness, or a validation endpoint. Nothing in this stage is external validation.

## Stage model

The critique of the round-28 design required a two-stage registration because adapter capability cannot honestly be frozen before the census is known, and cannot honestly be edited after outcomes are known. The amended order is:

1. **Stage one, before candidate enumeration:** freeze detector and probe vocabulary, taxonomy, scoring vocabulary, trivial-floor vocabulary, comparator vocabulary boundaries, exact-power arithmetic, this protocol, and the census harness. The artifact is `results/exval_mech/frozen/stage1_vocabulary.json`.
2. **Stage-one census, without outcomes:** enumerate public candidate units at pinned upstream revisions; record provenance, licenses, pins, reach requirements, exact openedness searches, deduplication hashes, independence clusters, disclosure-contamination flags, selection strata, provider errors, and mechanical evidence availability. No candidate is executed and no Assay audit outcome is produced.
3. **Stage two, not implemented here:** after an immutable external deposit of the stage-one census, freeze any needed adapters, the frame-selection rule, independent oracle details, comparator implementations, labels protocol, utility-power model, and scoring harness in a separate amendment. Stage-two objects are listed as open in the vocabulary artifact and carry `validation_ready: false`.

The vocabulary freeze is therefore necessary but not sufficient for validation. This implementation does not perform an external immutable deposit because external publication is forbidden for the run. The local git commit orders the artifacts but is not proof of a public registration clock.

## Scope ceiling

This stage supports only census feasibility and registration hygiene. It does not support statements that Assay is externally validated, that the full 11-probe battery is externally validated, that any comparator has been beaten, or that a negative environment is clean. It produces no labels and no scoring.

## Mechanical evidence states

The census uses three states per mechanism:

- `POSITIVE_EVIDENCE`: direct mechanically checkable evidence exists, such as an unseeded randomish construction call in the statically visible default factory path. This is evidence availability, not final truth.
- `RESTRICTED_GRAMMAR_NEGATIVE_PROOF`: absence is proved only inside a frozen restricted grammar whose calls are finite and visible. For construction this requires a single-file statically named construction path with no opaque external or attribute calls, no dynamic dispatch or reflection, and no randomish shuffle/sample/choice/permutation call. For scorer acceptance this is limited to a single-file exact-equality scorer with no opaque calls or dynamic constructs, and only for constant-string/substring acceptance.
- `UNKNOWN`: everything else.

Absence of a lint hit, absence of a changelog entry, absence of an upstream issue, and absence of a shuffle string in unrestricted Python are never negative evidence. An `UNKNOWN` cell is not counted as clean, positive, or specific.

## Census requirements and fail-closed gate

The census must treat provider enumeration failure as `ERROR` or `EMPTY_ENUMERATION`, never as an empty universe. A census with a provider error is infeasible even if other providers enumerate successfully.

For each scored mechanical mechanism, the strict gate requires at least 12 positive-evidence independent upstream repository clusters and 12 restricted-grammar negative-proof independent upstream repository clusters. Independence is counted conservatively at repository level: multiple packages inside one upstream repository do not inflate independence. If either minimum is unmet, the census verdict is `PILOT_UNDERPOWERED`. If provider enumeration or minimum ecosystem representation fails, the verdict is `INFEASIBLE`. There is no substitution, imputation, relaxed threshold, or dilution into unknowns.

Strict candidates must be in `NO_TRACKED_OPENING_EVIDENCE`, non-duplicate, immutably source-pinned, and free of pre-registered exclusions. Candidates with prior outcome observation are regression controls only. Candidates with prior frame or metadata exposure are sensitivity strata only. The exact openedness boundary is recorded in `results/exval_mech/openedness.json`: a negative search of tracked artifacts does not prove that no untracked scratch execution or reading ever happened.

## Exact power arithmetic

`src/assay/exval_stage1.py` computes the binary detection power table with integer combinations and `fractions.Fraction`. The artifact is `results/exval_mech/frozen/power_reference.json`. The sharp null is random assignment of the same number of flags over the fixed positive and negative independent clusters. The calculation is exact only under the registered independent-cluster Bernoulli design model; it is not exact under cross-cluster dependence. The artifact corrects the round-28 arithmetic error for 10 positive/10 negative clusters and binds every displayed decimal to the generating script.

No utility-power number exists in stage one. The utility effect model is a stage-two open object and may not be invented after labels or outcomes are observed.

## Admission and exclusion vocabulary

Stage one never emits `ADMITTED`, because no construction or execution occurs. Allowed admission-reach statuses are:

- `ADMISSION_UNTESTED`;
- `EXCLUDED_PRE_RUN`;
- `CAPABILITY_MISSING`;
- `METADATA_ONLY_NOT_EXECUTABLE`;
- `PROVIDER_ERROR_STRATUM`.

Pre-run exclusions are limited to criteria visible without outcomes: required secret or paid/human judging service, GPU or resource cap excess, license restriction, duplicate or near-duplicate of an earlier canonical candidate, missing immutable source pin, or an unpinned external service dependency. Unknown license, dependency, download size, dataset mutability, and adapter capability are recorded as unknown rather than converted into either exclusion or admission.

## Comparator and disclosure contamination

The static lint vocabulary is registered only as `IEBP010 -> NONDETERMINISM` and `IEBP011 -> NONDETERMINISM`. Its implementation, pin, input access, and applicability are stage-two open. Register-lint metadata is flagged as comparator-overlapping and cannot be strict independent-label evidence. The independent repeated-construction comparator is also stage-two open and may not import `assay.rebuild`.

Candidates connected to filed project disclosures are flagged. Prior outcome-observed candidates are marked `PLAUSIBLE_PROJECT_INFLUENCE` where later upstream fixes could be project-influenced. This flag is provenance metadata, not an accusation and not a label.

## Effort accounting

The census records measured wall seconds, process CPU seconds, child CPU seconds, high-water RSS, cache bytes where measurable, download bytes as `null` when unmeasured, model calls/tokens, GPU seconds, USD, human labels, and retries. Model calls, GPU seconds, USD, human labels, and retries are expected to be zero in this stage. Network byte counts are not instrumented and are `null`, never zero. Elapsed researcher time is not reported as effort.

## Forbidden in stage one

Assay audits, probe runs, comparator runs, candidate execution, model calls, human labels, scoring, labels, comparator outcomes, retries for a preferred result, external publication, and claims of validation readiness or external validation are forbidden.
