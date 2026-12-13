# Runtime-input envelope admission (2026-12-13)

**Decision.** Recorded under the user's standing autonomous-integrator delegation, this fragment is governance-only lane allocation for at most one future runtime-input-envelope implementation candidate. It is not implementation, evidence of implementation, measurement, scientific authorization, owner evidence, human review, merge authorization, or a pull request. The exact canonical base on which this governance act was written is `5cc595267f96532b75aed1d25b32a8c3662574be`; implementation may start only after this exact fragment and its byte/date cache entry are part of then-current canonical, and then only from then-current canonical or an accepted canonical descendant.

The bounded value is narrow: future fresh full-corpus `full_run.json` artifacts can carry input-realization evidence so reviewers and reproduction comparators can distinguish bounded same-input observations, post-run-only appearance, within-run drift, unavailability, and the committed historical artifact's legacy non-comparability rather than mistaking silence for pinning. This does not buy historical repair, true invocation pinning, execution witnessing, causal producer proof, scientific validation, environment reproduction proof, artifact custody, or proof that recorded inputs were the bytes invoked.

## Frozen design custody

The operative design is frozen by exact measurement-custody reference, not copied into the repository:

```text
path=/home/ubuntu/research-measurements/round94-implementation-wave1/assay-runtime-input-schema-design2.md
bytes=18103
sha256=08e8cadc02ee1cfe7b45474c1e49d160d51dc5e310fa18a077be4beda2475314
```

The clean independent stop/go design review required before governance already exists and is accepted only as design review, not implementation review:

```text
path=/home/ubuntu/research-measurements/round94-implementation-wave1/assay-runtime-input-schema-review2.md
bytes=9544
sha256=0f1405f0f7dd4fc2c6985314a19eccc91054b2a4ae1c887dd57994dcee91114a
status=ACCEPT / GO for the design-only gate
```

Controlling adjudication custody:

```text
path=/home/ubuntu/research-measurements/round94-implementation-wave1/assay-runtime-input-pinning-adjudication.md
bytes=38088
sha256=29b329f7e9018de9e71e60ccc47309d143dd49f7551bdca4281c5e21d6aabd62

path=/home/ubuntu/research-measurements/round94-implementation-wave1/assay-runtime-schema-postreject-adjudication.md
bytes=19441
sha256=b0f86a43c043756f7b891c0d48074bdfe47c567929be6a535f666a2d08edd751
```

If those measurement-custody bytes differ when implementation is considered, or if the frozen design and this fragment conflict, the lane stops. There is no schema amendment, clarification appendix, patch round, or reinterpretation.

## Operative envelope semantics frozen for governance

These semantics are stated here so the governance ceiling is self-contained; the exact byte-frozen design remains controlling for details:

1. The producer emits top-level `runtime_inputs` only for an unfiltered corpus selection: `--only` is absent and `--skip` is empty. Filtered invocations omit the key and fail closed if presented to full reproduction comparison. Provider reduction after capture remains independently rejected by existing full-corpus semantics.
2. Capture is read-only. It must not pull, run, tag, remove, or otherwise mutate Docker objects; download, extract, delete, or repair NLTK data; mutate caches; use TCP/network acquisition; alter adapters, sandbox behavior, corpus behavior, detector behavior, or scientific semantics; serialize host, user, process, environment, endpoint, Git, argv, timestamp, stdout, stderr, secret-shaped, or free-form error data; or write outside the artifact.
3. The envelope object has exactly `schema`, `repository`, `harbor`, and `nltk`; `schema` is exactly `assay.runtime_inputs.v1`. The closed JSON grammar, canonical measurement serialization, ordering, maximum 16384 canonical bytes, maximum operational depth 7, digest shape, positive-size domains, duplicate-key rejection, nonfinite-number rejection, and fixed array orders in the frozen design are part of the contract.
4. Repository witnesses are exactly `pyproject.toml` and `uv.lock` as immediate before-run byte witnesses. They are not environment-build proof and do not detect mutation during the run.
5. Harbor evidence is exactly the five fixed fixture declarations `broken-gold`, `healthy`, `self-graded`, `shared-tests`, and `vacuous-tests` in frozen order, each with declaration byte witness, exact unnormalized `environment.docker_image` scalar, before observation, after observation, and lifecycle status.
6. Docker observation has one constructor: read-only inspection through Unix socket `/var/run/docker.sock`, one exact encoded `GET /v1.41/images/<reference>/json` exchange, no CLI/shell/retry/TCP/mutation, one five-second deadline, one 1048576-byte cap, exact response framing and cardinality, 404 as machine-typed absence, 200 requiring exactly one well-formed `RepoDigests` digest-bearing string, digest-bearing declared references required to match that digest, and every other nonconformity inconclusive. Mutable tags are not rewritten and digest-bearing references are not normalized.
7. NLTK evidence is exactly `corpora/words`, with independent before/after capture of the module version string and one fixed flat admitted shape: sibling `words.zip` plus direct regular files `README`, `en`, and `en-basic` in schema order. No recursive scan, nested discovery, symlink following inside the resource shape, zip extraction, tree digest, alias resolution, cache traversal, or general NLTK resource model exists. Anything outside the admitted shape is inconclusive or absent according to the frozen machine-typed rules.
8. Harbor task and NLTK lifecycle status is exactly `bounded-same`, `post-run-only`, `drifted`, or `unavailable`, computed totally as: realized/resolved before and after with equal realization means `bounded-same`; absent before and realized/resolved after means `post-run-only`; realized/resolved before and after with different realization means `drifted`; every other combination means `unavailable`. `inconclusive` is only an observation state. No `not-required` state exists in v1 because filtered artifacts omit the envelope. `post-run-only` is never bounded or pinned.
9. tau2 is omitted entirely; `averaged_perceptron_tagger_eng` is omitted as an acquisition-only reproduction prerequisite outside the full-run producer input boundary.
10. Validation precedes comparison. A fresh full-corpus artifact is structurally valid only with a valid all-`bounded-same` envelope; missing, malformed, post-run-only, drifted, or unavailable input evidence fails the fresh structural gate. The committed historical artifact exactly matching the thirteen-key legacy shape is `legacy-absent`; absence outside that exact shape, malformed input, or unbounded input fails. Input acceptance never weakens existing provider, environment-set, unscored, unavailable, or bare-arm checks.
11. Reproduction comparison classifies input as `input-pass`, `input-fail`, or `input-legacy-not-comparable` under the frozen finite truth table. Exit 0 occurs only for `reproduction-pass input-pass science-pass` when both envelopes are bounded/deep-equal and science passes, or `reproduction-pass input-legacy-not-comparable science-pass` when the fresh envelope is bounded, the committed artifact is exactly legacy-absent, and science passes. Every malformed, missing, unbounded, nonlegacy-absent, internally drifted, unavailable, or different-envelope case is `input-fail`; every scientific mismatch is `science-fail`; all failure rows exit 1 with the exact frozen output line. `input-legacy-not-comparable` is not equality, pinning, or input pass. Only the exact top-level `runtime_inputs` member is removed before scientific payload comparison; `VOLATILE` remains exactly empty, and every other new top-level key remains failure.

## Maximum implementation ownership ceiling

A future implementation candidate may narrow but must not exceed exactly:

```text
scripts/runtime_input_snapshot.py
scripts/full_run.py
scripts/check_full_corpus.py
scripts/repro_diff.py
tests/test_runtime_input_snapshot.py
tests/test_full_run_runtime_inputs.py
tests/test_check_full_corpus.py
tests/test_repro_diff.py
docs/REPRODUCTION.md
```

Semantic bounds are those of the controlling adjudication: the snapshot helper is read-only observation plus closed-schema validation; `full_run.py` is additive capture/emission only; `check_full_corpus.py` is structural validation only; `repro_diff.py` is explicit validation/separation/comparison of the versioned object only; `docs/REPRODUCTION.md` is at most a small factual boundary update; tests use synthetic fixtures and fake Docker/NLTK/filesystem interfaces only. The implementation candidate owns no governance file, no fragment, no cache entry, and no lane-table surface.

## Hard exclusions

The implementation must not touch or create:

```text
results/**
src/assay/**
scripts/repro_exec.py
scripts/_harness.py
scripts/v2_evidence_schema.py
scripts/v2_*
scripts/tau2_fetch.py
scripts/repro_volatility.py
scripts/artifact_evidence_index.py
scripts/artifact_index_scope.json
scripts/artifact_provenance.py
scripts/r8_rebuild_cost_benefit.py
tests/test_r8_rebuild_cost_benefit.py
docs/PROVENANCE.md
docs/changelog/**
docs/decision_dates.json
docs/lane-ownership.json
README.md
AGENTS.md
SUBMISSION.md
llms.txt
docs/FOR_AGENTS.md
paper/**
Makefile
.github/**
tests/test_published_claims.py
tests/readme_number_allowlist.json
tests/test_repro_exec.py
tests/test_reproduction_entrypoints.py
```

It must not create `.provenance.json`, an artifact evidence index, a general scanner, a recursive bespoke tree digest, a sidecar, a hash chain, an activation or authority registry, a compare-only lock artifact, a plugin system, or a general corpus-input abstraction. It must not edit `pyproject.toml`, `uv.lock`, Harbor `task.toml` files, NLTK download behavior, frozen registrations, frozen protocols, frozen evidence, comparator machinery outside the ceiling, endpoint/model machinery, or publication surfaces. If any excluded file must change for validation, the lane stops rather than amending scope.

## Deferred work expressly not authorized

Changing Harbor task declarations to digest-pinned image references, implementing a verified pinned NLTK downloader, editing `Makefile` fetch behavior, editing adapter or sandbox invocation behavior, integrating strict-future-evidence machinery, modifying `scripts/repro_exec.py`, validating or revalidating tau2 caches, rewriting historical inputs or artifacts, and repairing the historical central evidence base are all deferred outside this lane. If any is necessary, the lane stops for separate governance rather than expanding.

## Terminal-object nonancestry and nonreuse

The implementation must not descend from, copy, cherry-pick, mine, mechanically transform, patch-template, or otherwise reuse terminal implementation bytes, schemas, tests, prose, patch structure, or architecture. Requirement-level lessons may be used as negative requirements only. Barred implementation sources include execution-custody objects `b2ebf9400dbaf46cba315cb56ee5b002e36ef34f` and `4d1b07e49f55aee5c54b948d1669dd38d1c52849`; publication candidates `17c8fac703da45b5c5b6b85366950065a5ff9aff` and `1679cedad2d1a754e8f61cb57d357933fc997aee` plus their spent governance objects as implementation inputs; offline-provenance terminal head `393f11c0da0254a568e7464d7fe2a709f44bbff9` and its implementation line; and strict-evidence terminal heads `01b68dd4b3ae71e1c8a192fea5c53ff2ac467025` and `ab16c53949d4f805f8431f2e2314bcf4e1e656ad` as implementation sources. Visible unmerged fragment numbers 176 and 177 are not reused; this fragment is 178 because those terminal-or-pending fragments remain visible outside canonical even though canonical stops at 175.

## Validation burden and adversarial probes

At exact final candidate bytes, minimum validation is focused adversarial tests for the snapshot helper, full-run emission, structural validation, and reproduction comparison using only synthetic fixtures/fakes; byte-determinism of the snapshot serializer under fixed fakes; focused runs of owned tests and the unmodified existing reproduction/full-corpus tests they interact with; exact path-diff containment; exact ancestry/nonreuse inspection; zero pre-existing `results/**` mutation; one full `make validate` at the unchanged final committed bytes with no deselection represented as green; and one independent adversarial verification pass at those bytes.

The independent verifier must write fresh synthetic probes covering at least the controlling classes: missing/malformed/leaking/nondeterministic envelopes; legacy/nonlegacy absence; mutation inside the envelope; unrelated new top-level keys; empty `VOLATILE`; Docker absent/timeout/malformed/ambiguous/digest-mismatch/before-after same/after-only/drift/unavailable cases; no Docker mutation; NLTK absent/wrong-shape/symlink/type/race/oversize/extra-file/version cases; no NLTK mutation; repository byte drift; comparator pass, input drift, within-run inconsistency, post-run-only visibility, malformed-input failure, reduced-corpus refusal, and unchanged full-corpus checks; terminal-object ancestry/nonreuse; and byte identity of pre-existing measurement, strict-future, operational reproduction, Makefile, CI, publication, and r8 files.

No real `make reproduce`, `make validate-corpus`, corpus execution, comparator execution, environment measurement, endpoint/model use, network fetch, human label, cloud/GPU job, or scientific measurement is required or authorized as implementation evidence by this fragment. Any later operational structural or reproduction run is separate public-path evidence and must not rewrite committed measurement artifacts.

## One candidate and terminal-on-rejection rule

Exactly one implementation candidate and exactly one independent adversarial verification pass are authorized. The first material failure is terminal. Terminal conditions include any path outside the ceiling; schema expansion after implementation begins; need for artifact indexing, sidecars, recursive custom tree digests, general scanners, execution custody, adapter/sandbox changes, true invocation pinning, fetch/downloader mutation, historical artifact rewriting, or strict-future-evidence integration; copied or transformed terminal content; red required validation at exact final bytes; pre-existing measurement or frozen artifact mutation; false pinning, witnessing, containment, producer-causality, licence, external-validation, or scientific language; secret/environment/host/user-path leakage; weakening exact scientific comparison or expanding `VOLATILE`; or discovery of an overlapping active writer.

There is no correction2, patch loop, integration child that repairs implementation behavior, cherry-pick, salvage merge, or second attempt under this governance. If rejected, the runtime-input recorder family closes again; reopening would require fresh owner/integrator evidence, a fresh explanation of why the rejected failure class is structurally impossible rather than patched, fresh schema/design review, fresh ownership availability, and a new governance act. Rejected bytes remain terminal forever.

## Nonclaims

This fragment and the future lane must not claim or imply true pinning of historical artifacts, retroactive runtime-input knowledge, proof that a recorded Docker digest was the bytes invoked, execution witnessing, execution custody, hidden-execution control, exact-once execution, consent cardinality, containment, sandbox proof, substrate mediation, escape resistance, producer causality, correction of weak or circular ground truth, detector improvement, external validation, human labels, endpoint verification, comparator execution, scientific replication, measured operational utility, cost or economic validity, publication/deposit/DOI/peer-review correction, licence clearance, legal advice, redistribution safety, complete third-party content audit, environment reproducibility merely because inputs match, tau2 cache revalidation, owner acceptance, maintainer approval, merge authorization, release, tag, upload, or deposit.

## Fresh conflict/priority finding recorded for this governance act

Immediately before writing, canonical `refs/remotes/origin/main` and this detached worktree were both exactly `5cc595267f96532b75aed1d25b32a8c3662574be` with a clean governance worktree. The committed `results/full_run.json` still had exactly its thirteen legacy top-level keys and no `runtime_inputs`; mutable `alpine:3.20` and unhash-pinned NLTK acquisition remained visible in canonical source/docs. The v2 owner-packet serialization point was satisfied because canonical is the PR-47 merge commit. The owner-packet implementation lane's only diff from that base was the disjoint `docs/v2/owner-requirements-and-pause.md`; it is therefore not an overlap. No dirty live worktree was visible. No active or plausible overlapping writer on runtime-input, reproduction, full-run, strict-future-evidence, publication, or central test surfaces was visible; existing strict/publication execution objects are terminal or already integrated rather than active overlapping writers, and the r8 lane is disjoint. Truth-base, external-validation, and full-comparator scientific lanes remain owner/human/external-resource blocked or terminal rather than available local implementation lanes.

Green validation and agent verification are not human merge approval. This fragment creates no result artifact, frozen evidence, run record, score artifact, comparator output, probe semantic, endpoint or model machinery or use, scientific measurement, security proof, external review, owner decision beyond the standing delegation, or evidence admission.
