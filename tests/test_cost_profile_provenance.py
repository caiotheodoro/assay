"""Negative controls for the exact cost-profile provenance exemption."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import assay_provenance
import pytest

STAMP = "1" * 40


def _base_bytes(path: str) -> bytes:
    name = Path(path).stem
    return (
        f"name: {name}\ndescription: synthetic negative-control profile\nmiss:\n  CRITICAL: 120\nfalse_alarm: 1\n"
    ).encode()


def _byte_change(path: str, current: bytes, remainder: bytes) -> dict:
    line = assay_provenance.expected_derivation_line(path)
    return {
        "operation": assay_provenance.EXPECTED_OPERATION,
        "line": line,
        "bytes_added": len((line + "\n").encode()),
        "sha256_before": assay_provenance.sha256(remainder),
        "sha256_after": assay_provenance.sha256(current),
    }


def _write_ledgers(root: Path, declarations: dict[str, dict]) -> None:
    entries = [
        {
            "path": path,
            "date": "2026-12-10",
            "what": "synthetic exact byte-change declaration",
            "why": "negative control",
            "effect_on_registered_result": "none",
            "byte_change": copy.deepcopy(declarations[path]),
        }
        for path in sorted(assay_provenance.COST_PROFILE_PATHS)
    ]
    for ledger_rel in assay_provenance.DEVIATION_LEDGERS:
        ledger_path = root / ledger_rel
        ledger_path.parent.mkdir(parents=True, exist_ok=True)
        ledger_path.write_text(json.dumps({"post_freeze_changes": copy.deepcopy(entries)}, indent=1) + "\n")


def _case(tmp_path: Path):
    bases = {path: _base_bytes(path) for path in sorted(assay_provenance.COST_PROFILE_PATHS)}
    declarations = {}
    for path, base in bases.items():
        line = assay_provenance.expected_derivation_line(path)
        current = (line + "\n").encode() + base
        target = tmp_path / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(current)
        declarations[path] = _byte_change(path, current, base)
    _write_ledgers(tmp_path, declarations)

    def show_file(commit: str, path: str) -> bytes:
        assert commit == STAMP
        return bases[path]

    return bases, show_file


def _mutate_byte_changes(root: Path, path: str, mutate) -> None:
    for ledger_rel in assay_provenance.DEVIATION_LEDGERS:
        ledger_path = root / ledger_rel
        ledger = json.loads(ledger_path.read_text())
        matches = [
            entry["byte_change"]
            for entry in ledger["post_freeze_changes"]
            if entry.get("path") == path and "byte_change" in entry
        ]
        assert len(matches) == 1
        mutate(matches[0])
        ledger_path.write_text(json.dumps(ledger, indent=1) + "\n")


def _rewrite_and_sync(root: Path, path: str, current: bytes) -> None:
    (root / path).write_bytes(current)
    line = assay_provenance.expected_derivation_line(path)
    prefix = (line + "\n").encode()
    assert current.startswith(prefix)
    remainder = current[len(prefix) :]

    def sync(byte_change: dict) -> None:
        byte_change["bytes_added"] = len(prefix)
        byte_change["sha256_before"] = assay_provenance.sha256(remainder)
        byte_change["sha256_after"] = assay_provenance.sha256(current)

    _mutate_byte_changes(root, path, sync)


def _validate(root: Path, show_file) -> None:
    assay_provenance.validate_cost_profile_comment_exemptions(root, STAMP, show_file)


def test_exactly_the_issue_required_first_line_comments_are_exempted(tmp_path):
    _, show_file = _case(tmp_path)
    assert assay_provenance.validate_cost_profile_comment_exemptions(tmp_path, STAMP, show_file) == (
        assay_provenance.COST_PROFILE_PATHS
    )
    changed = sorted(assay_provenance.COST_PROFILE_PATHS)
    assert assay_provenance.remove_valid_cost_profile_exemptions(changed, tmp_path, STAMP, show_file) == []


def test_numeric_mutation_fails_closed_even_with_synced_metadata(tmp_path):
    bases, show_file = _case(tmp_path)
    path = "src/assay/costs/profiles/research-run.yaml"
    mutated = bases[path].replace(b"CRITICAL: 120", b"CRITICAL: 121", 1)
    line = assay_provenance.expected_derivation_line(path)
    _rewrite_and_sync(tmp_path, path, (line + "\n").encode() + mutated)
    with pytest.raises(AssertionError, match="parsed YAML semantics changed"):
        _validate(tmp_path, show_file)


def test_undeclared_additional_producer_path_fails_closed(tmp_path):
    _, show_file = _case(tmp_path)
    changed = sorted(assay_provenance.COST_PROFILE_PATHS) + ["scripts/gate_policy.py"]
    with pytest.raises(AssertionError, match="scripts/gate_policy.py"):
        assay_provenance.assert_no_unexempted_producer_changes(
            changed, tmp_path, STAMP, show_file, "unexempted producer changes"
        )


def test_missing_byte_change_declaration_fails_closed(tmp_path):
    _, show_file = _case(tmp_path)
    ledger_path = tmp_path / assay_provenance.DEVIATION_LEDGERS[0]
    ledger = json.loads(ledger_path.read_text())
    ledger["post_freeze_changes"] = [
        entry
        for entry in ledger["post_freeze_changes"]
        if entry["path"] != "src/assay/costs/profiles/research-run.yaml"
    ]
    ledger_path.write_text(json.dumps(ledger, indent=1) + "\n")
    with pytest.raises(AssertionError, match="exactly the three scenario cost profiles"):
        _validate(tmp_path, show_file)


def test_extra_byte_change_declaration_fails_closed(tmp_path):
    _, show_file = _case(tmp_path)
    ledger_path = tmp_path / assay_provenance.DEVIATION_LEDGERS[1]
    ledger = json.loads(ledger_path.read_text())
    ledger["post_freeze_changes"].append(copy.deepcopy(ledger["post_freeze_changes"][0]))
    ledger_path.write_text(json.dumps(ledger, indent=1) + "\n")
    with pytest.raises(AssertionError, match="exactly the three scenario cost profiles"):
        _validate(tmp_path, show_file)


@pytest.mark.parametrize(
    ("field", "bad_value", "message"),
    [
        ("sha256_after", "0" * 64, "sha256_after"),
        ("sha256_before", "0" * 64, "sha256_before"),
        ("line", "# derivation: results/cost_derivation.json#wrong", "wrong derivation line"),
        ("bytes_added", 999, "bytes_added"),
    ],
)
def test_wrong_declared_hash_line_or_byte_count_fails_closed(tmp_path, field, bad_value, message):
    _, show_file = _case(tmp_path)
    path = "src/assay/costs/profiles/research-run.yaml"

    def wrong(byte_change: dict) -> None:
        byte_change[field] = bad_value

    _mutate_byte_changes(tmp_path, path, wrong)
    with pytest.raises(AssertionError, match=message):
        _validate(tmp_path, show_file)


def test_byte_change_metadata_must_match_both_deviation_ledgers(tmp_path):
    _, show_file = _case(tmp_path)
    path = "src/assay/costs/profiles/research-run.yaml"
    ledger_path = tmp_path / assay_provenance.DEVIATION_LEDGERS[0]
    ledger = json.loads(ledger_path.read_text())
    entry = next(e for e in ledger["post_freeze_changes"] if e["path"] == path)
    entry["byte_change"]["sha256_after"] = "0" * 64
    ledger_path.write_text(json.dumps(ledger, indent=1) + "\n")
    with pytest.raises(AssertionError, match="differs between"):
        _validate(tmp_path, show_file)


def test_additional_comment_mutation_fails_closed_even_with_synced_metadata(tmp_path):
    bases, show_file = _case(tmp_path)
    path = "src/assay/costs/profiles/production-training.yaml"
    line = assay_provenance.expected_derivation_line(path)
    current = (line + "\n").encode() + b"# an added nonsemantic comment\n" + bases[path]
    _rewrite_and_sync(tmp_path, path, current)
    with pytest.raises(AssertionError, match="not byte-identical"):
        _validate(tmp_path, show_file)


def test_repeated_derivation_comment_fails_closed_even_with_synced_metadata(tmp_path):
    bases, show_file = _case(tmp_path)
    path = "src/assay/costs/profiles/benchmark-publication.yaml"
    line = assay_provenance.expected_derivation_line(path)
    current = (line + "\n").encode() + (line + "\n").encode() + bases[path]
    _rewrite_and_sync(tmp_path, path, current)
    with pytest.raises(AssertionError, match="zero or repeated derivation comment"):
        _validate(tmp_path, show_file)


def test_reordered_yaml_fails_closed_even_when_parsed_semantics_are_equal(tmp_path):
    bases, show_file = _case(tmp_path)
    path = "src/assay/costs/profiles/research-run.yaml"
    name = Path(path).stem
    reordered = (
        f"name: {name}\ndescription: synthetic negative-control profile\nfalse_alarm: 1\nmiss:\n  CRITICAL: 120\n"
    ).encode()
    assert reordered != bases[path]
    line = assay_provenance.expected_derivation_line(path)
    _rewrite_and_sync(tmp_path, path, (line + "\n").encode() + reordered)
    with pytest.raises(AssertionError, match="not byte-identical"):
        _validate(tmp_path, show_file)
