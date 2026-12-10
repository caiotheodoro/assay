"""Exact-byte provenance exemption for the three cost-profile derivation comments.

The exemption is deliberately narrower than the provenance failure it answers:
only the three issue-required scenario profiles, only one declared first-line
comment, and only when removing those declared bytes reproduces the bytes at
the stamped producer revision. Both frozen-run deviation ledgers must carry the
same byte binding. Everything else remains an unexempted producer change.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import yaml

COST_PROFILE_PATHS = frozenset(
    {
        "src/assay/costs/profiles/research-run.yaml",
        "src/assay/costs/profiles/production-training.yaml",
        "src/assay/costs/profiles/benchmark-publication.yaml",
    }
)
DEVIATION_LEDGERS = (
    "results/r8_rebuild/deviations.json",
    "results/v2_heldout/deviations.json",
)
EXPECTED_OPERATION = "prepended exactly one UTF-8 YAML comment line"
BYTE_CHANGE_KEYS = frozenset({"operation", "line", "bytes_added", "sha256_before", "sha256_after"})
ShowFile = Callable[[str, str], bytes]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def expected_derivation_line(path: str) -> str:
    return f"# derivation: results/cost_derivation.json#{Path(path).stem}"


def git_file_bytes(root: Path) -> ShowFile:
    """Read a file at a commit as bytes, failing closed when git cannot."""

    def show(commit: str, path: str) -> bytes:
        proc = subprocess.run(
            ["git", "-C", str(root), "show", f"{commit}:{path}"],
            capture_output=True,
            check=False,
        )
        if proc.returncode != 0:
            detail = proc.stderr.decode("utf-8", errors="replace").strip()
            raise AssertionError(f"cannot read {path} at stamped producer revision {commit}: {detail}")
        return proc.stdout

    return show


def _byte_change_declarations(root: Path) -> dict[str, dict[str, Any]]:
    """Load exactly one matching byte declaration per profile from both ledgers."""

    ledgers: list[tuple[str, dict[str, dict[str, Any]]]] = []
    for ledger_rel in DEVIATION_LEDGERS:
        ledger_path = root / ledger_rel
        try:
            ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AssertionError(f"{ledger_rel} cannot be read for cost-profile provenance: {exc}") from exc
        entries = ledger.get("post_freeze_changes")
        if not isinstance(entries, list):
            raise AssertionError(f"{ledger_rel} has no post_freeze_changes list")

        bearing = [entry for entry in entries if isinstance(entry, dict) and "byte_change" in entry]
        if not all(isinstance(entry.get("path"), str) for entry in bearing):
            raise AssertionError(f"{ledger_rel} carries a byte_change declaration with a missing or non-string path")
        paths = sorted(entry["path"] for entry in bearing)
        if paths != sorted(COST_PROFILE_PATHS):
            raise AssertionError(
                f"{ledger_rel} must carry byte_change declarations for exactly the three scenario cost "
                f"profiles; found {paths}"
            )

        by_path: dict[str, dict[str, Any]] = {}
        for path in sorted(COST_PROFILE_PATHS):
            matches = [entry for entry in bearing if entry.get("path") == path]
            if len(matches) != 1:
                raise AssertionError(f"{ledger_rel} has {len(matches)} byte_change declarations for {path}")
            byte_change = matches[0]["byte_change"]
            if not isinstance(byte_change, dict) or set(byte_change) != BYTE_CHANGE_KEYS:
                raise AssertionError(
                    f"{ledger_rel} byte_change for {path} must have exactly {sorted(BYTE_CHANGE_KEYS)}"
                )
            by_path[path] = byte_change
        ledgers.append((ledger_rel, by_path))

    first_ledger, first = ledgers[0]
    for ledger_rel, other in ledgers[1:]:
        for path in sorted(COST_PROFILE_PATHS):
            if other[path] != first[path]:
                raise AssertionError(f"byte_change metadata for {path} differs between {first_ledger} and {ledger_rel}")
    return first


def _yaml_semantics(data: bytes, path: str, which: str) -> Any:
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise AssertionError(f"{path} is not UTF-8 in the {which} bytes") from exc
    try:
        return yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise AssertionError(f"{path} does not parse as YAML in the {which} bytes: {exc}") from exc


def validate_cost_profile_comment_exemptions(root: Path, stamped_commit: str, show_file: ShowFile) -> frozenset[str]:
    """Return the exemptable profile paths only after every exact check passes.

    A failure anywhere raises `AssertionError`, so no partial exemption is ever
    returned. The YAML semantics are compared explicitly even though exact bytes are
    stronger: a semantic mutation must fail even if a future edit to the
    byte-order check is attempted.
    """

    declarations = _byte_change_declarations(root)
    exempted: set[str] = set()
    for path in sorted(COST_PROFILE_PATHS):
        declared = declarations[path]
        line = expected_derivation_line(path)
        if declared["operation"] != EXPECTED_OPERATION:
            raise AssertionError(f"{path} has wrong byte_change operation: {declared['operation']!r}")
        if declared["line"] != line:
            raise AssertionError(f"{path} declares wrong derivation line: {declared['line']!r}")
        for digest_field in ("sha256_before", "sha256_after"):
            digest = declared[digest_field]
            if (
                not isinstance(digest, str)
                or len(digest) != 64
                or any(character not in "0123456789abcdef" for character in digest)
            ):
                raise AssertionError(f"{path} declares a malformed {digest_field}")

        prefix = (line + "\n").encode("utf-8")
        if type(declared["bytes_added"]) is not int or declared["bytes_added"] != len(prefix):
            raise AssertionError(f"{path} declares bytes_added {declared['bytes_added']}, expected {len(prefix)}")

        current = (root / path).read_bytes()
        if sha256(current) != declared["sha256_after"]:
            raise AssertionError(f"{path} current sha256 does not match declared sha256_after")
        if not current.startswith(prefix):
            raise AssertionError(f"{path} does not start with exactly the declared derivation comment line")
        remainder = current[len(prefix) :]

        current_text = current.decode("utf-8")
        if current_text.splitlines().count(line) != 1:
            raise AssertionError(f"{path} carries zero or repeated derivation comment lines")

        stamped = show_file(stamped_commit, path)
        if _yaml_semantics(current, path, "current") != _yaml_semantics(stamped, path, "stamped"):
            raise AssertionError(f"{path} parsed YAML semantics changed")
        if remainder != stamped:
            raise AssertionError(
                f"{path} current bytes minus the declared first line are not byte-identical to the "
                "stamped producer revision"
            )
        if sha256(stamped) != declared["sha256_before"]:
            raise AssertionError(f"{path} stamped-revision sha256 does not match declared sha256_before")
        if sha256(remainder) != declared["sha256_before"]:
            raise AssertionError(f"{path} sha256 after removing the declared first line is not sha256_before")
        exempted.add(path)
    return frozenset(exempted)


def remove_valid_cost_profile_exemptions(
    changed_paths: list[str], root: Path, stamped_commit: str, show_file: ShowFile
) -> list[str]:
    """Remove only the validated cost-profile exemptions from a producer diff."""

    changed = sorted(set(changed_paths))
    if not (set(changed) & COST_PROFILE_PATHS):
        return changed
    exempted = validate_cost_profile_comment_exemptions(root, stamped_commit, show_file)
    return sorted(path for path in changed if path not in exempted)


def assert_no_unexempted_producer_changes(
    changed_paths: list[str],
    root: Path,
    stamped_commit: str,
    show_file: ShowFile,
    failure_message: str,
) -> None:
    """Fail closed unless every changed path is absent or exactly exempted."""

    unexempted = remove_valid_cost_profile_exemptions(changed_paths, root, stamped_commit, show_file)
    if unexempted:
        raise AssertionError(f"{failure_message}: {unexempted}")
