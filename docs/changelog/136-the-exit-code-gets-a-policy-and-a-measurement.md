# The exit code gets a policy and a measurement; four front-door defects closed

**Post hoc.** `results/full_run.json` is untouched and no arm loss moves. The gate policies were
defined after every verdict on the corpus was known, and `results/gate_policy.json` says so.

An independent scoring round found that the advertised product, a nonzero exit code that blocks a
training run, was nonzero for every shipped environment and was scored by nothing.

- **`assay audit --fail-on {unverified,defect,critical}`.** `runner.GATE_POLICIES` names which
  verdicts exit 1. The default, `unverified`, is the behaviour that existed. `INCONCLUSIVE` exits 1
  under all three. `AuditReport.exit_code_for(policy)` is the library form.
- **The exit code is now measured.** `scripts/gate_policy.py` runs the deterministic battery over
  the 33 scored environments and refuses to write if a detection differs from
  `results/full_run.json` or the corpus is reduced. Defective blocked / healthy blocked:
  `unverified` 24 of 24 / 9 of 9; `defect` 23 of 24 / 5 of 9; `critical` 13 of 24 / 4 of 9. Exact
  95% intervals are in the artifact. Under `defect` the miss is `inspect_evals/boolq` and the 5
  healthy environments blocked are the five with no correct answer. On the 8 external environments
  `defect` gives 4 of 5 and 2 of 3, which separates nothing. This is in-sample description, and it
  is negative on the external split.
  Evidence: `ASSAY_APPROVE_ALL="gate policy measurement" uv run --extra adapters --extra sweep --extra openenv --extra tau2 python scripts/gate_policy.py`.
- **`scripts/cluster_intervals.py` and `scripts/prevalence_floor.py` refuse a partial registry.**
  With a provider missing both exited 0 and computed their "external" block on the wrong
  environments. Both now exit 2 and write nothing, as `scripts/corpus_splits.py` does.
- **The README's first command passes.** `uv sync --extra dev && uv run pytest -q` failed at
  `tests/test_published_claims.py` because a documented `assay audit inspect/always-correct` is not
  registered without `--extra adapters`. With a provider unavailable the gate now also accepts an
  environment the committed full run audited; with every provider present it is as strict as before.
- **Two history tests skip in a `git archive` export** and no longer raise `CalledProcessError`.
- **`scripts/tau2_fetch.py` checks sha256 before writing.** A digest over the 89 kept source files
  and one for each of the three verified-fork files. The tarball bytes are not hashed because
  GitHub does not promise a stable gzip stream.
- **The contamination docstring said "paraphrase".** The probe measures surface text overlap; the
  docstring now says so and cites 2 of 324 and 0 of 274 from `results/contamination_qa_overlap.json`.
- **"22s" and "Verify in 60 seconds" removed** from five places. `docs/RETRACTIONS.md` entry 28.
- **CI** runs the README's literal first command and the default suite in a `git archive` export.
