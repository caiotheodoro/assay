# Decisions

There is no extracted decision index. The decision record is append-only human prose in `docs/changelog/`; read whole fragments and later corrections. `docs/decision_dates.json` is a byte/date consistency cache, not proof of truth, authority, time, or currentness. Numeric prefixes are not unique identities. The former generated index was withdrawn because extraction was unreliable; its bytes remain in Git history.

Start with `docs/changelog/README.md`. When precision matters, cite the full fragment filename and the commit hash being read. A correction, narrowing, retraction, or supersession is another whole fragment; no machine decides that relationship.

The cache checker is `scripts/decision_custody.py`. It validates filenames, dates, digest consistency, and fragment/cache bijection only. It does not parse Markdown, infer meaning, establish ownership, or activate evidence.
