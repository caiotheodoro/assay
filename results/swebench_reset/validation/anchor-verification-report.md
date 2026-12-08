# Independent hosted anchor verification report — assay SWE-bench reset v73

**Verdict: accepted.** This successful completion is the §7.4 point of no return.

Verification time context: independent final read-only hosted audit after the workspace freeze, witness, and anchor objects already existed. No measurement was invoked. Neither pinned data asset was downloaded. No SWE-bench row payload, problem statement, test patch, FAIL_TO_PASS value, annotation note, row-level label, detector input, detector/comparator invocation, prediction, label comparison, or partial outcome was inspected.

## Verified facts

### Workspace file inventory

`/tmp/assay-swebench-reset-workspace-v73` contained exactly these seven regular files and no directories or other entries:

```text
assay-src.tar
assay_reset.py
design.md
freeze-anchor.json
freeze-witness.json
freeze.json
requirements-lock.txt
```

No output artifact, temporary artifact, or `__pycache__` entry was present. `/tmp/assay-reset-resource-observer.txt` was absent.

### Workspace hashes and canonical objects

Measured workspace file bytes and SHA-256 values:

| file | bytes | SHA-256 |
|---|---:|---|
| `assay_reset.py` | 49,551 | `6f7fb427387a68b3bdd9d820f7406b54043af2a9090de71ad90a2f198dc9ff11` |
| `assay-src.tar` | 15,411,200 | `5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c` |
| `requirements-lock.txt` | 16 | `c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f` |
| `design.md` | 72,601 | `ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299` |
| `freeze.json` | 468 | `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0` |
| `freeze-witness.json` | 799 | `9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6` |
| `freeze-anchor.json` | 484 | `1ae700ac051fc8a3203e9b1ffb46c0d7343261cdc8e8aa98af02bb02f8acb217` |

`requirements-lock.txt` bytes exactly equaled `b"pyarrow==25.0.1\n"`.

Each of `freeze.json`, `freeze-witness.json`, and `freeze-anchor.json` parsed as JSON, had exactly the required key set, and its exact file bytes equaled canonical serialization under §9.1 (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`, `allow_nan=False`, UTF-8, no trailing newline).

Schema and consistency checks all passed:

- `freeze.json` schema version exactly `assay-swebench-reset-freeze/1`; `before_outcome_inspection` exactly `true`.
- `freeze-witness.json` schema version exactly `assay-swebench-reset-witness/1`; verdict exactly `accepted`; the three required boolean attestations were exactly `true`; scope exactly `static pre-outcome audit and synthetic preflight only; no real rows inspected or executed`; auditor identity was a nonempty string within 128 characters.
- `freeze-anchor.json` schema version exactly `assay-swebench-reset-anchor/1`; repository host exactly `github.com`; repository exactly `caiotheodoro/assay`; branch exactly `assay-swebench-reset-freeze`; freeze path exactly `freeze.json`; witness path exactly `freeze-witness.json`; commit SHA-1 matched lowercase 40-hex grammar.
- Freeze and witness design hashes both matched current `design.md` SHA-256 `ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299`.
- Freeze and witness source hashes both matched current `assay_reset.py` SHA-256 `6f7fb427387a68b3bdd9d820f7406b54043af2a9090de71ad90a2f198dc9ff11`.
- Freeze and witness archive hashes both matched the required and actual archive SHA-256 `5201ccba1227dbd6ec6775e21203299561efcb995f90471f659f04baebe6214c`; archive byte count was exactly 15,411,200.
- Freeze and witness requirements hashes both matched the required and actual requirements SHA-256 `c8d942b4f137ab3dedb56cfe8ed0c5d82c211d37f3237882ff65ef31328e7e3f`.
- Witness `freeze_sha256`, anchor `freeze_sha256`, and actual `freeze.json` SHA-256 were all `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0`.
- Anchor `witness_sha256` and actual `freeze-witness.json` SHA-256 were both `9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6`.

Timestamp checks all passed:

| field | value |
|---|---|
| `created_at_utc` | `2026-12-08T16:46:26Z` |
| `audited_at_utc` | `2026-12-08T17:08:44Z` |
| `anchored_at_utc` | `2026-12-08T17:13:01Z` |

Each matched `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`, denoted a valid Gregorian UTC instant, had no fractional seconds, and satisfied `created_at_utc <= audited_at_utc <= anchored_at_utc`.

### Unauthenticated hosted-anchor verification

The recorded anchor commit was:

```text
f7ec9c88494500d9a32cbaa08feac515522de75d
```

The remote query was performed with an empty environment except `PATH`, an empty temporary `HOME`, `GIT_CONFIG_NOSYSTEM=1`, and `GIT_TERMINAL_PROMPT=0`; the URL was plain HTTPS with no embedded credential and no SSH. The command exited 0 and stdout was exactly one line consisting of the recorded commit, one tab, and the exact branch ref:

```text
f7ec9c88494500d9a32cbaa08feac515522de75d	refs/heads/assay-swebench-reset-freeze
```

A fresh temporary clone of only the anchor branch was created at:

```text
/tmp/assay-anchor-verify-v73-LTqH4i/repo
```

The remote-tracking tip exactly equaled the recorded commit:

```text
refs/remotes/origin/assay-swebench-reset-freeze -> f7ec9c88494500d9a32cbaa08feac515522de75d
```

`git rev-list --parents -n 1 f7ec9c88494500d9a32cbaa08feac515522de75d` output exactly the commit ID alone, proving the commit parentless.

The workspace file Git blob IDs were:

```text
freeze.json         b395cdbba095b54fb554a56ab51e9d6aa9235c3d
freeze-witness.json e12226f5dd6cf531ed392f61c67c1dea5c7fd19c
```

The commit root tree exactly equaled:

```text
100644 blob e12226f5dd6cf531ed392f61c67c1dea5c7fd19c	freeze-witness.json
100644 blob b395cdbba095b54fb554a56ab51e9d6aa9235c3d	freeze.json
```

Thus the root tree contained exactly two regular non-executable files, `freeze-witness.json` and `freeze.json`, and no directory, symlink, submodule, executable file, or third entry.

`git show <commit>:freeze.json` SHA-256 was `f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0`, exactly matching both the workspace file and the anchor record.

`git show <commit>:freeze-witness.json` SHA-256 was `9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6`, exactly matching both the workspace file and the anchor record.

## Boundary and trust notes

These checks verify exact content-addressed bytes and hosted ref state at verification time. As §7.4 states, this is not mathematical proof against later host tampering, force-push or deletion, key compromise, collusion, or SHA-1 collision attack. The shared hosted repository may have write-permitted accounts beyond a dedicated repository. Those limits do not alter the verified fact that the commit object whose ID was verified is parentless and reaches exactly the two verified file blobs.

No inference beyond the checks above is needed for acceptance: every required §7.4 hosted-anchor and workspace audit check passed exactly.

**accepted: true**
