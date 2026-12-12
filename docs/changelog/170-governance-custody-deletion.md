# Governance custody deletion (2026-12-12)

**Decision.** The generated decision-extraction and changelog-duplication machinery is withdrawn rather than patched again. The decision record is whole human-prose fragments in `docs/changelog/`, read in context with later corrections. `docs/decision_dates.json` remains only a byte/date consistency cache: it can detect drift between a cache entry and current fragment bytes, but it does not prove truth, authority, time, custody, append-only history, owner approval, or currentness.

This migration deletes derived renderings and extraction machinery, not the underlying historical fragments. Every pre-existing numbered fragment remains byte-identical in this change. The generated decision rows, generated duplicated changelog tail, and supersession sidecar were derived surfaces; their withdrawal does not erase the fragments they were derived from, and their bytes remain in Git history as negative evidence. Corrections, amendments, narrowing, retraction, and supersession remain new whole fragments rather than edits to old ones.

`scripts/decision_custody.py` replaces the deleted writer only for narrow validation and append-only addition of a cache entry for a previously uncached new fragment. It validates strict JSON shape, calendar-date syntax, digest shape, fragment/cache bijection, and the digest binding `sha256(assay.decision-date/v1 NUL date NUL fragment-bytes)`. It does not parse Markdown, infer dates from Git or the clock, extract decisions or artifacts, classify use versus mention, infer supersession, update existing entries, or repair digest mismatches.

`docs/lane-ownership.json` is a nonauthoritative sequencing and disjointness review input. It does not activate work, approve work, establish ownership authority, record evidence readiness, or make parallel execution safe by itself. Human review remains the disposition mechanism.

The five owner decisions already listed in `docs/DESIGN-V2.md` remain unresolved. Strict-evidence admission remains inactive. This migration creates no owner-resolution object, activation object, owner packet, human label, external review, deposit, signed tag, endpoint authorization, comparator result, model result, scientific evidence, or issue closure.

Validation evidence for this change is the focused custody and lane-ownership test suite, deletion-surface tests, archive-without-Git checker probes, and the final full `make validate` run recorded in the implementation report.
