# Changelog fragments

The continuation of `../CHANGELOG.md` is a directory of whole human-prose fragments. Read a fragment as a whole, then read later fragments that correct, narrow, complement, retract, or supersede it. No program merges these fragments into a generated table, extracts their operative sentences, or decides what they mean.

Name a new fragment `NN-slug.md`. The numeric prefix is an ordering hint only, not a unique identity; cite the full filename, and cite a commit hash when precision matters.

Ordinary governance work does not edit an existing fragment. Corrections and amendments are new fragments that name their target by full filename and state their scope in ordinary prose.

When a new fragment is added, add exactly one new entry for it in `docs/decision_dates.json` with `scripts/decision_custody.py`. That file is only a byte/date consistency cache: it can show that the cached date string, digest, and current fragment bytes agree. It does not prove truth, authority, time, custody, append-only history, or currentness. Git history and human review are the custody evidence.

A digest mismatch is a stop condition. Do not repair history by recomputing a digest over changed bytes.
