# Provenance document admission (2026-12-12)

**Decision.** A future `docs/PROVENANCE.md` is deliberately admitted as reviewer-facing documentation before that document exists. It is a live document, not a historical exemption: it will describe the repository's current artifact custody and provenance classifications, so its prose must remain honest as artifacts and custody classifications change. It is therefore admitted to `LIVE_DOCS` in `tests/test_published_claims.py`.

Because the future document is expected to cite exact artifact and script paths for a reviewer to open, it is also admitted to `DOCS_THAT_CITE_PATHS` in the same file. That enumeration subjects those citations to the existing resolution and tracked-file gates. This fragment creates no broader numeric-claim exemption, no historical exemption, and no weakening of any existing gate.

This is admission and scope machinery only. It creates no `docs/PROVENANCE.md`, no provenance ledger, no artifact classifier, no r8 arithmetic, no derived result artifact, no scientific evidence, no owner decision, no human review, and no authorization for any L4 lane to bypass independent implementation or review.

The future L4 implementation remains bounded to its six assigned paths: `docs/PROVENANCE.md`, `results/r8_rebuild_cost_benefit.json`, `scripts/artifact_provenance.py`, `scripts/r8_rebuild_cost_benefit.py`, `tests/test_artifact_provenance.py`, and `tests/test_r8_rebuild_cost_benefit.py`. It may not edit this admission surface, including `tests/test_published_claims.py`, this fragment, or `docs/decision_dates.json`, and it may not treat admission as approval of its implementation.

Validation for this change is limited to the focused admission, citation, and decision-custody tests followed by one full `make validate` run at the committed content, with the exact run evidence recorded in the implementation report rather than in this fragment.
