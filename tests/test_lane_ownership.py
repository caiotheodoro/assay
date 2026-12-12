"""Schema and disjointness probes for the nonauthoritative lane table."""

from __future__ import annotations

import copy
import json
from pathlib import Path, PurePosixPath
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
LANE_FILE = ROOT / "docs/lane-ownership.json"
FINGERPRINT_FIXTURE = "tests/fixtures/module_split_fingerprints.json"
FORBIDDEN_KEYS = {
    "activation",
    "approval",
    "authority",
    "evidence",
    "outcome",
    "owner",
    "readiness",
    "status",
}
GLOB_CHARS = set("*?[]{}")


class LaneSchemaError(ValueError):
    pass


def no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise LaneSchemaError(f"duplicate key {key!r}")
        out[key] = value
    return out


def load_strict(text: str) -> dict[str, Any]:
    try:
        payload = json.loads(text, object_pairs_hook=no_duplicate_keys)
    except LaneSchemaError:
        raise
    except json.JSONDecodeError as exc:
        raise LaneSchemaError(f"invalid JSON: {exc}") from exc
    if not isinstance(payload, dict):
        raise LaneSchemaError("top level must be an object")
    return payload


def normalized_relative_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value in {".", ".."}:
        return False
    if value.startswith("/") or "\\" in value or any(char in value for char in GLOB_CHARS):
        return False
    parts = PurePosixPath(value).parts
    if ".." in parts or "." in parts:
        return False
    return str(PurePosixPath(value)) == value


def mapping_keys(value: Any) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            keys.add(key)
            keys.update(mapping_keys(child))
    elif isinstance(value, list):
        for child in value:
            keys.update(mapping_keys(child))
    return keys


def paths_overlap(first: str, second: str) -> bool:
    return first == second or first.startswith(second + "/") or second.startswith(first + "/")


def validate_lane_payload(payload: dict[str, Any]) -> None:
    if set(payload) != {"schema", "nonauthoritative", "lanes"}:
        raise LaneSchemaError("top-level keys must be exactly schema, nonauthoritative, lanes")
    if payload["schema"] != "assay.lane-ownership/v1":
        raise LaneSchemaError("wrong schema")
    if payload["nonauthoritative"] is not True:
        raise LaneSchemaError("nonauthoritative must be true")
    lanes = payload["lanes"]
    if not isinstance(lanes, list) or not lanes:
        raise LaneSchemaError("lanes must be a nonempty list")
    if mapping_keys(payload) & FORBIDDEN_KEYS:
        raise LaneSchemaError("lane table contains authority/status/owner/evidence/readiness/outcome machinery")

    seen_lanes: set[str] = set()
    path_rows: list[tuple[str, int, str]] = []
    for lane in lanes:
        if not isinstance(lane, dict) or set(lane) != {"lane", "sequence", "paths"}:
            raise LaneSchemaError("each lane must have exactly lane, sequence, paths")
        lane_id = lane["lane"]
        sequence = lane["sequence"]
        paths = lane["paths"]
        if not isinstance(lane_id, str) or not lane_id or lane_id in seen_lanes:
            raise LaneSchemaError("lane IDs must be unique nonempty strings")
        seen_lanes.add(lane_id)
        if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
            raise LaneSchemaError("sequence must be a nonnegative integer")
        if not isinstance(paths, list):
            raise LaneSchemaError("paths must be a list")
        if len(paths) != len(set(paths)):
            raise LaneSchemaError("duplicate path inside a lane")
        if not all(normalized_relative_path(path) for path in paths):
            raise LaneSchemaError("paths must be normalized exact relative paths without globs")
        for path in paths:
            path_rows.append((lane_id, sequence, path))

    for index, (first_lane, first_sequence, first_path) in enumerate(path_rows):
        for second_lane, second_sequence, second_path in path_rows[index + 1 :]:
            if first_lane == second_lane or not paths_overlap(first_path, second_path):
                continue
            if first_sequence == second_sequence:
                raise LaneSchemaError("same-sequence lane paths overlap")
            if first_path != FINGERPRINT_FIXTURE and second_path != FINGERPRINT_FIXTURE:
                raise LaneSchemaError("only the fingerprint fixture may overlap across distinct sequences")


def load_lane_file() -> dict[str, Any]:
    payload = load_strict(LANE_FILE.read_text(encoding="utf-8"))
    validate_lane_payload(payload)
    return payload


def test_lane_ownership_file_validates() -> None:
    payload = load_lane_file()
    sequences = {lane["lane"]: lane["sequence"] for lane in payload["lanes"]}
    assert sequences["sequence0-governance-custody"] == 0
    assert sequences["sequence2-authority-card-sandbox"] == 2
    assert sequences["sequence3-operational-reproduction"] == 3


def test_strict_json_rejects_duplicate_keys() -> None:
    text = LANE_FILE.read_text(encoding="utf-8").replace(
        '"schema": "assay.lane-ownership/v1",',
        '"schema": "x",\n  "schema": "assay.lane-ownership/v1",',
        1,
    )
    with pytest.raises(LaneSchemaError, match="duplicate key"):
        load_strict(text)


def valid_payload() -> dict[str, Any]:
    return load_lane_file()


def expect_invalid(payload: dict[str, Any], message: str) -> None:
    with pytest.raises(LaneSchemaError, match=message):
        validate_lane_payload(payload)


@pytest.mark.parametrize("forbidden", sorted(FORBIDDEN_KEYS))
def test_authority_status_owner_evidence_readiness_outcome_fields_are_absent(forbidden: str) -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][0][forbidden] = "x"
    expect_invalid(payload, "machinery")


@pytest.mark.parametrize(
    "bad_path",
    [
        "/absolute/path",
        "../outside",
        "docs/../docs/x",
        "docs//x",
        "docs/*.md",
        "docs/x/",
        "docs\\x",
    ],
)
def test_paths_must_be_normalized_exact_relative_paths_without_globs(bad_path: str) -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][0]["paths"] = [bad_path]
    expect_invalid(payload, "normalized exact relative paths")


def test_same_sequence_overlap_is_rejected() -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][1]["paths"].append("scripts/v2_score.py")
    expect_invalid(payload, "same-sequence lane paths overlap")


def test_nonfixture_overlap_is_rejected_even_across_sequences() -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][1]["paths"].append("src/assay/cli.py")
    expect_invalid(payload, "only the fingerprint fixture")


def test_fingerprint_fixture_overlap_is_rejected_inside_one_sequence() -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][2]["paths"].append(FINGERPRINT_FIXTURE)
    expect_invalid(payload, "same-sequence lane paths overlap")


def test_sequence_must_be_an_integer() -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][0]["sequence"] = "0"
    expect_invalid(payload, "nonnegative integer")


def test_lane_ids_are_unique() -> None:
    payload = copy.deepcopy(valid_payload())
    payload["lanes"][1]["lane"] = payload["lanes"][0]["lane"]
    expect_invalid(payload, "unique")
