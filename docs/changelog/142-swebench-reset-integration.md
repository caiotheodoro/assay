## The SWE-bench reset measurement enters as evidence, not as a headline

**What and why.** An independent fixed-frame measurement of the advisory lexical screening
`assert_traceability` probe on public SWE-bench annotations completed outside
this repository and validated byte-for-byte. The integration question was not
whether to make it a headline — the strict-control false-positive rate forbids
that — but whether the evidence could enter the tree without being inflated or
weakening the frozen production sources it measured.

**Evidence.** `results/swebench_reset/score.json`,
`results/swebench_reset/predictions.jsonl`, the byte-exact governance and audit
copies under `results/swebench_reset/`, and
`uv run --extra dev pytest -q tests/test_swebench_reset.py`.

**Decision.** Integrated as a bounded evidence package. The README reports only
retrospective fixed-frame concordance and carries the high false-positive rate
beside the small exact balanced-loss saving. The large production archive and
the two downloaded benchmark assets are not redistributed. The measured probe,
adapter, and base production files are unchanged; the new tests recompute the
artifact arithmetic and scan the public prose for inflation rather than rerunning
the measurement or touching the network.
