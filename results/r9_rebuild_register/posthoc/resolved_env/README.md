# Post hoc resolved-environment supplement

Written 2026-12-07 after the scored R9 run. These files are **not frozen inputs**, are not
part of `frozen/manifest.json`, and were not available to the scored run. They do not change
any run record, score, label, frame, protocol, or verdict.

The two `*.pip-freeze.txt` files are exact `pip freeze` output captured from the still-existing
original task virtual environments under `/tmp/assay-r9-run/`:

- `hangman-bench.pip-freeze.txt`
- `openbookqa.pip-freeze.txt`

Their SHA-256 digests match the `install_digest` values recorded in the scored run records.
That is consistency evidence that the still-existing environments match those records now. It
is not proof of what was installed at the original time, because the digest alone was
non-reconstructive and the environments were not archived byte-for-byte. Even with this text,
installation reproduction remains contingent on public package indexes and installer behavior;
these files are inspection aids, not hermetic dependency locks. The task rows themselves are
`file:///tmp/assay-r9-run/...` direct references, which is further evidence that they describe
these particular local installations rather than a portable lock.
