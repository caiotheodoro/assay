"""Exact-byte provenance exemption for the three cost-profile derivation comments.

The exemption is deliberately narrower than the provenance failure it answers:
only the three issue-required scenario profiles, only one declared first-line
comment, and only when removing those declared bytes reproduces the bytes at
the stamped producer revision. Both frozen-run deviation ledgers must carry the
same byte binding. Everything else remains an unexempted producer change.
"""

from __future__ import annotations

import ast
import copy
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


# -- behaviour-preserving module-split provenance -----------------------------

MODULE_SPLIT_FIXTURE = "tests/fixtures/module_split_fingerprints.json"


class _StripTypeOnlySyntax(ast.NodeTransformer):
    """Remove syntax that static typing needs but runtime behaviour does not.

    Import levels are also normalised because moving a definition one package
    level down requires exactly that mechanical adjustment. The imported module
    and names remain part of the fingerprint, so a wrong target is not hidden.
    """

    def visit_arg(self, node):
        node.annotation = None
        return self.generic_visit(node)

    def visit_FunctionDef(self, node):
        node.returns = None
        node.type_comment = None
        return self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node):
        node.returns = None
        node.type_comment = None
        return self.generic_visit(node)

    def visit_Assign(self, node):
        node.type_comment = None
        return self.generic_visit(node)

    def visit_AnnAssign(self, node):
        self.generic_visit(node)
        if isinstance(node.target, ast.Name):
            return ast.Assign(targets=[node.target], value=node.value)
        return node

    def visit_ImportFrom(self, node):
        node.level = 0
        return self.generic_visit(node)


def behaviour_node_digest(node: ast.AST) -> str:
    normalized = _StripTypeOnlySyntax().visit(copy.deepcopy(node))
    ast.fix_missing_locations(normalized)
    return sha256(ast.dump(normalized, include_attributes=False).encode("utf-8"))


def behaviour_nodes(source: str) -> dict[str, ast.AST]:
    """Top-level behavioural nodes, excluding imports and module docstrings."""

    result: dict[str, ast.AST] = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if node.name in result:
                raise AssertionError(f"duplicate top-level behavioural node {node.name}")
            result[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    if target.id in result:
                        raise AssertionError(f"duplicate top-level behavioural node {target.id}")
                    result[target.id] = node
    return result


def validate_module_split_exemptions(root: Path, stamped_commit: str, show_file: ShowFile) -> frozenset[str]:
    """Validate the exact module-split relocation fingerprints, then exempt them.

    This is deliberately narrower than the provenance failure it answers. It
    covers only the modules split for issue #13, only against the pre-split
    producer revision recorded in the fixture, and only when every top-level
    behavioural node hashes exactly to that revision modulo type-only syntax
    and unavoidable relative-import levels. Compatibility seams and the shared
    rebinding installer are exact-byte pinned.

    The node fingerprint is strong evidence for moved top-level definitions,
    not a proof of every dynamic behaviour: imports, module-global rebinding,
    import-time effects, and external dependencies are outside an individual
    node's AST. Those compatibility seams therefore have separate regression
    tests; an edit to a moved node still invalidates this exemption, but this
    exemption does not claim to prove every possible semantic edit impossible.
    """

    fixture_path = root / MODULE_SPLIT_FIXTURE
    try:
        fixture = json.loads(fixture_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise AssertionError(f"{MODULE_SPLIT_FIXTURE} cannot be read for module-split provenance: {exc}") from exc
    if fixture.get("schema") != "assay-module-split-fingerprints-v3":
        raise AssertionError(f"{MODULE_SPLIT_FIXTURE} has an unknown schema")
    if fixture.get("source_commit") != stamped_commit:
        raise AssertionError(
            f"module-split fixture source {fixture.get('source_commit')} does not match "
            f"stamped producer {stamped_commit}"
        )

    exempted: set[str] = set()
    for path, expected_digest in sorted(fixture.get("support_files", {}).items()):
        if sha256((root / path).read_bytes()) != expected_digest:
            raise AssertionError(f"{path} split-compatibility support differs from the pinned fingerprint")
        exempted.add(path)

    for module_name, record in sorted(fixture.get("modules", {}).items()):
        legacy_nodes: dict[str, ast.AST] = {}
        for legacy in record["legacy_sources"]:
            legacy_path = legacy["path"]
            legacy_bytes = show_file(stamped_commit, legacy_path)
            if sha256(legacy_bytes) != legacy["sha256"]:
                raise AssertionError(f"{legacy_path} bytes at the stamped producer revision do not match the fixture")
            try:
                source_nodes = behaviour_nodes(legacy_bytes.decode("utf-8"))
            except (UnicodeDecodeError, SyntaxError) as exc:
                raise AssertionError(f"{legacy_path} at the stamped producer revision cannot be parsed: {exc}") from exc
            overlap = set(legacy_nodes) & set(source_nodes)
            if overlap:
                raise AssertionError(f"{module_name} legacy sources both define behavioural nodes: {sorted(overlap)}")
            legacy_nodes.update(source_nodes)
            if legacy["disposition"] == "removed":
                if (root / legacy_path).exists():
                    raise AssertionError(f"{legacy_path} still exists beside the split package")
            elif legacy["disposition"] != "compatibility-shim":
                raise AssertionError(f"{legacy_path} has unknown split disposition {legacy['disposition']!r}")
            exempted.add(legacy_path)

        for compatibility_path, expected_digest in sorted(record["compatibility_paths"].items()):
            if sha256((root / compatibility_path).read_bytes()) != expected_digest:
                raise AssertionError(
                    f"{compatibility_path} compatibility seam differs from the pinned split fingerprint"
                )
            exempted.add(compatibility_path)

        seen: set[str] = set()
        implementations = record["implementations"]
        for path, expected in sorted(implementations.items()):
            implementation = root / path
            try:
                nodes = behaviour_nodes(implementation.read_text(encoding="utf-8"))
            except (OSError, SyntaxError) as exc:
                raise AssertionError(f"{path} cannot be parsed for module-split provenance: {exc}") from exc
            expected_nodes = expected["nodes"]
            if set(nodes) != set(expected_nodes):
                raise AssertionError(
                    f"{path} behavioural node set differs: missing {sorted(set(expected_nodes) - set(nodes))}, "
                    f"extra {sorted(set(nodes) - set(expected_nodes))}"
                )
            corrections = record.get("authorized_node_corrections", {}).get(path, {})
            if set(corrections) - set(expected_nodes):
                raise AssertionError(f"{path} correction entries name nodes outside the split manifest")
            wrong = []
            corrected = []
            for name, fixture_digest in expected_nodes.items():
                if name not in legacy_nodes:
                    raise AssertionError(f"{path} claims ownership of {name}, absent from the pre-split source")
                independent_digest = behaviour_node_digest(legacy_nodes[name])
                if fixture_digest != independent_digest:
                    raise AssertionError(
                        f"{path} fixture digest for {name} does not reproduce from the pre-split source"
                    )
                current_digest = behaviour_node_digest(nodes[name])
                if current_digest == independent_digest:
                    continue
                correction = corrections.get(name)
                if (
                    correction
                    and correction.get("corrected_digest") == current_digest
                    and correction.get("date")
                    and correction.get("reason")
                ):
                    corrected.append(name)
                else:
                    wrong.append(name)
            if set(corrected) != set(corrections):
                raise AssertionError(
                    f"{path} has stale or partial correction entries: "
                    f"declared {sorted(corrections)}, exact-current {sorted(corrected)}"
                )
            if wrong:
                raise AssertionError(f"{path} behavioural fingerprints differ for {wrong}")
            overlap = seen & set(nodes)
            if overlap:
                raise AssertionError(
                    f"{module_name} defines nodes in more than one implementation module: {sorted(overlap)}"
                )
            seen.update(nodes)
            exempted.add(path)
    return frozenset(exempted)


def module_split_paths(root: Path) -> frozenset[str]:
    try:
        fixture = json.loads((root / MODULE_SPLIT_FIXTURE).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return frozenset()
    paths: set[str] = set(fixture.get("support_files", {}))
    for record in fixture.get("modules", {}).values():
        paths.update(legacy["path"] for legacy in record["legacy_sources"])
        paths.update(record["compatibility_paths"])
        paths.update(record["implementations"])
    return frozenset(paths)


def remove_valid_cost_profile_exemptions(
    changed_paths: list[str], root: Path, stamped_commit: str, show_file: ShowFile
) -> list[str]:
    """Remove validated byte-exact exemptions from a producer diff.

    The cost-profile exemption keeps this function's historical name for its
    existing callers. The module-split exemption is equally narrow and is
    validated only when one of its paths is actually present.
    """

    changed = sorted(set(changed_paths))
    exempted: set[str] = set()
    if set(changed) & COST_PROFILE_PATHS:
        exempted.update(validate_cost_profile_comment_exemptions(root, stamped_commit, show_file))
    split_paths = module_split_paths(root)
    if set(changed) & split_paths:
        exempted.update(validate_module_split_exemptions(root, stamped_commit, show_file))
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
