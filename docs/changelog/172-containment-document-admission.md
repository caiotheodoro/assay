# Containment document admission (2026-12-12)

**Decision.** A future `docs/CONTAINMENT.md` is deliberately admitted as reviewer-facing documentation before that document exists. It is a live document, not a historical exemption: it will describe the repository's current containment and approval boundary for reviewer inspection, so its prose must remain honest as implementation behavior and custody change. It is therefore admitted to `LIVE_DOCS` in `tests/test_published_claims.py`.

Because the future containment matrix is expected to cite exact implementation and test paths for a reviewer to open, the future document is also admitted to `DOCS_THAT_CITE_PATHS` in the same file. That enumeration subjects those citations to the existing resolution and tracked-file gates. This fragment creates no broader numeric-claim exemption, no historical exemption, and no weakening of any existing gate.

This is admission and scope machinery only. It creates no `docs/CONTAINMENT.md`, no containment matrix, no security proof, no card authenticity or identity evidence, no approval capability, no measurement, no owner decision, no external security review, and no implementation authorization.

The future L2 lane is the `sequence2-authority-card-sandbox` boundary recorded in `docs/lane-ownership.json`: `docs/CONTAINMENT.md`, `src/assay/card/__init__.py`, `src/assay/card/render.py`, `src/assay/card/web.py`, `src/assay/cli.py`, `src/assay/sandbox/__init__.py`, `src/assay/sandbox/approval.py`, `src/assay/sandbox/docker.py`, `src/assay/sandbox/policy.py`, `tests/fixtures/module_split_fingerprints.json`, `tests/test_card.py`, and `tests/test_sandbox.py`. This fragment does not redraw that boundary. The future L2 lane may not edit this admission surface, including `tests/test_published_claims.py`, this fragment, or `docs/decision_dates.json`, and it may not treat admission as approval of its implementation.

Validation for this change is limited to the focused admission, citation, and decision-custody tests followed by one full `make validate` run at the committed content, with the exact run evidence recorded in the implementation report rather than in this fragment.
