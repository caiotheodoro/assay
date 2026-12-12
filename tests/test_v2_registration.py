"""Synthetic ordering and power-input tests for the unregistered v2 study."""

from __future__ import annotations

import errno
import json
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import _harness  # noqa: E402
import v2_evidence_schema as codec  # noqa: E402
import v2_power  # noqa: E402
import v2_study  # noqa: E402


def test_power_inputs_are_faithful_and_binding_n_is_55():
    data = v2_power.power_inputs(ROOT)
    assert data["faithfulness_checks"]["external_8_sum"]["computed"] == 76.0
    assert data["faithfulness_checks"]["corpus_33_sum"]["computed"] == 417.0
    binding = data["floors"]["transferred_constant_floor"]
    assert binding["mean"] == 5.625
    assert binding["sample_sd"] == 14.8414
    assert binding["required_n_ceiling"] == 55
    assert data["minimum_admitted"] == 55
    assert data["draft"] is True and data["registration_input_only"] is True


def test_power_check_reproduces_committed_draft():
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_power.py"),
            "--check",
            "--draft",
            str(ROOT / "results/v2_preparation/power_inputs_draft.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=True).stdout.strip()


def _commit_files(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    _git(repo, "add", "--", *files)
    _git(repo, "commit", "-m", message)
    return _git(repo, "rev-parse", "HEAD")


def _commit(repo: Path, name: str, text: str) -> str:
    return _commit_files(repo, {name: text}, name)


def test_registration_ordering_on_synthetic_git_history(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "synthetic@example.invalid")
    _git(repo, "config", "user.name", "Synthetic Test")
    detector_commit = _commit(repo, "detector.txt", "frozen detector\n")
    _git(repo, "tag", "v2-detector-freeze-test", detector_commit)
    registration_commit = _commit(repo, "protocol.md", "registration\n")
    _git(repo, "tag", "v2-prereg-test", registration_commit)
    first_run_commit = _commit(repo, "run.json", "{}\n")

    status = v2_study.ordering_status(repo, "v2-detector-freeze-test", "v2-prereg-test")
    assert status["detector_before_registration"] is True
    assert v2_study.registration_deposit_before_run(repo, registration_commit, first_run_commit) is True
    assert v2_study.label_freeze_before_probe(repo, registration_commit, first_run_commit) is True
    # Equality is not ordering: a tag pointing at the same commit cannot prove sequence.
    assert not v2_study.registration_deposit_before_run(repo, registration_commit, registration_commit)


def _synthetic_repo(path: Path) -> Path:
    path.mkdir()
    _git(path, "init")
    _git(path, "config", "user.email", "synthetic@example.invalid")
    _git(path, "config", "user.name", "Synthetic Test")
    return path


def test_mapping_freeze_before_comparator_output_on_synthetic_git_history(tmp_path):
    repo = _synthetic_repo(tmp_path / "ordered")
    mapping_commit = _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    output_commit = _commit(repo, "results/v2/auditor_runs/toy/task.json", "{}\n")
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "PASS"
    assert status["mapping_frozen_before_comparator_output"] is True
    assert status["first_mapping_addition_commit"] == mapping_commit
    assert status["first_comparator_output_commit"] == output_commit

    repo = _synthetic_repo(tmp_path / "output_first")
    first_output = _commit(repo, "results/v2/auditor_runs/toy/task.json", "{}\n")
    _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "FAIL"
    assert status["mapping_frozen_before_comparator_output"] is False
    assert status["first_comparator_output_commit"] == first_output

    repo = _synthetic_repo(tmp_path / "same_commit")
    _commit_files(
        repo,
        {
            "results/v2/frozen/auditor_mapping.json": "{}\n",
            "results/v2/auditor_runs/toy/task.json": "{}\n",
        },
        "same commit cannot prove order",
    )
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "FAIL"
    assert status["mapping_frozen_before_comparator_output"] is False

    repo = _synthetic_repo(tmp_path / "edited_after_output")
    _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    _commit(repo, "results/v2/auditor_runs/toy/task.json", "{}\n")
    edit_commit = _commit(repo, "results/v2/frozen/auditor_mapping.json", '{"edited": true}\n')
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "FAIL"
    assert status["addition_precedes_output"] is True
    assert status["post_output_mapping_commits"] == [edit_commit]
    assert status["mapping_frozen_before_comparator_output"] is False

    repo = _synthetic_repo(tmp_path / "no_output")
    _commit(repo, "results/v2/frozen/auditor_mapping.json", "{}\n")
    status = v2_study.mapping_freeze_ordering(repo)
    assert status["status"] == "NO_COMPARATOR_OUTPUT"
    assert status["mapping_frozen_before_comparator_output"] is False
    assert status["guard_is_vacuous_until_comparator_output_exists"] is True


def test_once_only_run_record_guard():
    good = [{"task": "a", "_run": {"tag_commit": "x"}}, {"task": "b", "_run": {"tag_commit": "x"}}]
    assert v2_study.one_run_record_guard(good)["once_only"] is True
    bad = [*good, {"task": "a", "_run": {"tag_commit": "x"}}]
    assert v2_study.one_run_record_guard(bad)["duplicate_tasks"] == ["a"]
    assert v2_study.one_run_record_guard([{"task": "a"}])["records_missing_run_block"] == ["a"]


def test_real_outcome_commands_refuse_before_registration():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_study.py"), "run"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "refuses" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (ROOT / "results/v2/runs").exists()
    assert not (ROOT / "results/v2/frozen").exists()


def test_bare_score_refuses_with_controlled_nonzero_exit():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/v2_study.py"), "score"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "score refuses" in proc.stderr
    assert "Traceback" not in proc.stderr
    assert not (ROOT / "results/v2/score.json").exists()


def _pool() -> list[dict[str, str]]:
    return [
        {"task": f"{stratum}-{index}", "stratum": stratum, "source_pin": "synthetic-pin"}
        for stratum in ("inspect", "openenv")
        for index in range(4)
    ]


def test_frame_dry_run_is_deterministic_parameterized_and_hash_bound(tmp_path):
    first = v2_study.stratified_frame_dry_run(_pool(), ["inspect-0"], frame_size=5, seed=7)
    second = v2_study.stratified_frame_dry_run(_pool(), ["inspect-0"], frame_size=5, seed=7)
    assert first == second
    assert first["synthetic_fixture"] is True and first["not_a_real_frame"] is True
    assert len(first["tasks"]) == 5
    assert "inspect-0" not in {row["task"] for row in first["tasks"]}
    assert len(first["input_pool_sha256"]) == len(first["eligible_pool_sha256"]) == 64
    changed_exclusion = v2_study.stratified_frame_dry_run(_pool(), ["inspect-1"], frame_size=5, seed=7)
    assert changed_exclusion["exclusions_sha256"] != first["exclusions_sha256"]
    mutated_pool = [dict(row, source_pin="different-pin") if row["task"] == "inspect-0" else row for row in _pool()]
    changed_pool = v2_study.stratified_frame_dry_run(mutated_pool, ["inspect-0"], frame_size=5, seed=7)
    assert changed_pool["input_pool_sha256"] != first["input_pool_sha256"]
    assert {row["stratum"] for row in first["tasks"]} == {"inspect", "openenv"}
    with pytest.raises(ValueError, match="probe/outcome"):
        v2_study.stratified_frame_dry_run([{**_pool()[0], "nested": {"probe_results": []}}], [], frame_size=1, seed=7)
    with pytest.raises(ValueError, match="blank or missing"):
        v2_study.stratified_frame_dry_run([{**_pool()[0], "source_pin": "  "}], [], frame_size=1, seed=7)

    pool_path = tmp_path / "pool.json"
    exclusions_path = tmp_path / "excluded.json"
    out = tmp_path / "frame-dry-run.json"
    pool_path.write_text(json.dumps(_pool()))
    exclusions_path.write_text(json.dumps(["inspect-0"]))
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_study.py"),
            "frame-dry-run",
            "--pool",
            str(pool_path),
            "--exclusions",
            str(exclusions_path),
            "--size",
            "5",
            "--seed",
            "7",
            "--synthetic",
            "--out",
            str(out),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text()) == first

    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/v2_study.py"),
            "frame-dry-run",
            "--pool",
            str(pool_path),
            "--exclusions",
            str(exclusions_path),
            "--size",
            "5",
            "--synthetic",
            "--out",
            str(ROOT / "results/v2/frozen/frame.json"),
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 2
    assert "may not be written inside" in proc.stderr
    assert not (ROOT / "results/v2").exists()


def test_openedness_and_owner_decision_schemas_reject_blank_evidence():
    tasks = ["inspect-0", "openenv-0"]
    valid_openedness = {
        "schema": "assay.v2.openedness/draft1",
        "tasks": {
            "inspect-0": {
                "state": "attested_not_performed",
                "evidence": {"actor_role": "owner", "action": "attestation", "evidence": "signed note"},
            },
            "openenv-0": {"state": "not_provable", "reason": "shared workstation logs absent"},
        },
    }
    assert v2_study.validate_openedness(valid_openedness, tasks) == []
    blank = json.loads(json.dumps(valid_openedness))
    blank["tasks"]["inspect-0"]["evidence"]["evidence"] = "  "
    blank["tasks"]["openenv-0"]["reason"] = ""
    errors = v2_study.validate_openedness(blank, tasks)
    assert any("evidence.evidence is blank" in error for error in errors)
    assert any("not_provable requires" in error for error in errors)

    decisions = {
        "schema": "assay.v2.owner-decisions/draft1",
        "decisions": {
            key: {"decided_by_owner": True, "decision": "x", "owner_words": "y", "evidence": "z"}
            for key in v2_study.OWNER_DECISION_KEYS
        },
    }
    assert v2_study.validate_owner_decisions(decisions) == []
    decisions["decisions"]["frame"]["owner_words"] = ""
    decisions["decisions"]["deposit"]["decided_by_owner"] = False
    errors = v2_study.validate_owner_decisions(decisions)
    assert "frame.owner_words is blank" in errors
    assert "deposit: decided_by_owner must be true" in errors


def test_admission_dry_run_and_manifest_verification_surfaces(tmp_path):
    frame = {"tasks": [{"task": "a"}, {"task": "b"}, {"task": "c"}]}
    valid = {"schema": "assay.v2.admission-dry-run/draft1", "admitted": ["a"], "not_admitted": {"b": "image too large"}}
    result = v2_study.validate_admission_dry_run(frame, valid)
    assert result["valid"] is True and result["n_admitted"] == 1
    leaky = {
        "schema": "assay.v2.admission-dry-run/draft1",
        "admitted": ["a", "a", "outside"],
        "not_admitted": {"a": []},
        "dynamic": {"nested": {"probe_results": []}},
    }
    result = v2_study.validate_admission_dry_run(frame, leaky)
    assert result["valid"] is False
    assert any("probe/outcome" in error for error in result["errors"])
    assert any("duplicates" in error for error in result["errors"])
    assert any("outside the frame" in error for error in result["errors"])

    frozen = tmp_path / "frozen"
    frozen.mkdir()
    payload = frozen / "frame.json"
    payload.write_text("{}\n")
    digest = v2_study.sha256_file(payload)
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"files": {"frame.json": digest}, "missing": []}))
    assert v2_study.verify_manifest_strict(frozen, manifest)["valid"] is True
    payload.write_text('{"mutated": true}\n')
    bad = v2_study.verify_manifest_strict(frozen, manifest)
    assert bad["valid"] is False and any("hash mismatch" in error for error in bad["errors"])
    manifest.write_text(json.dumps({"files": {"frame.json": digest}, "missing": ["floors.json"]}))
    incomplete = v2_study.verify_manifest_strict(frozen, manifest)
    assert incomplete["valid"] is False
    assert any("missing required files" in error for error in incomplete["errors"])


def test_every_real_outcome_command_refuses_before_registration_artifacts():
    for command in ("frame", "admit", "run", "comparator-pilot", "auditor"):
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/v2_study.py"), command],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        assert proc.returncode == 2, command
        assert "refuses" in proc.stderr
        assert "Traceback" not in proc.stderr
    assert not (ROOT / "results/v2/runs").exists()
    assert not (ROOT / "results/v2/frozen").exists()


# -- fresh strict codec and filesystem-admission boundary tests ----------------


def _codec_error(data: bytes, **kwargs) -> codec.StrictCodecError:
    with pytest.raises(codec.StrictCodecError) as caught:
        codec.strict_json_object_bytes(data, what="fixture", **kwargs)
    return caught.value


def test_strict_json_depth_boundaries_and_strings_containing_brackets():
    def nested(depth: int) -> bytes:
        return ('{"a":' + "[" * (depth - 1) + "0" + "]" * (depth - 1) + "}").encode()

    assert codec.strict_json_object_bytes(nested(63), what="fixture")["a"] is not None
    assert codec.strict_json_object_bytes(nested(64), what="fixture")["a"] is not None
    err = _codec_error(nested(65))
    assert err.code == "E_JSON_DEPTH_EXCEEDED"
    row = codec.strict_json_object_bytes(b'{"brackets":"[[[{{{\\"\\"","n":1}', what="fixture")
    assert row["n"] == 1


def test_strict_json_duplicate_keys_after_escape_decoding_at_every_depth():
    samples = [
        b'{"a":1,"a":2}',
        b'{"a":2,"a":1}',
        b'{"a":1,"\\u0061":2}',
        b'{"outer":{"a":1,"a":2}}',
        b'{"outer":[{"a":1,"\\u0061":2}]}',
    ]
    for data in samples:
        assert _codec_error(data).code == "E_JSON_DUPLICATE_KEY"


def test_strict_json_rejects_malformed_incomplete_and_nonobject_inputs():
    cases = [
        (b"\xff", "E_UTF8_INVALID"),
        (b"", "E_JSON_PARSE"),
        (b" \t\n", "E_JSON_PARSE"),
        (b'{"a":', "E_JSON_PARSE"),
        (b'{"a":1} trailing', "E_JSON_PARSE"),
        (b"[]", "E_JSON_ROOT_TYPE"),
        (b"null", "E_JSON_ROOT_TYPE"),
        (b"1", "E_JSON_ROOT_TYPE"),
    ]
    for data, code in cases:
        assert _codec_error(data).code == code


def test_strict_json_number_policy_is_typed():
    for data in (
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":-Infinity}',
        b'{"x":[1e999]}',
        b'{"x":9223372036854775808}',
        b'{"x":-9223372036854775809}',
        b'{"x":' + b"9" * 5000 + b"}",
    ):
        assert _codec_error(data).code == "E_JSON_NUMBER_POLICY"
    assert codec.strict_json_object_bytes(b'{"x":9223372036854775807}', what="fixture")["x"] == 9223372036854775807
    assert codec.strict_json_object_bytes(b'{"x":-9223372036854775808}', what="fixture")["x"] == -9223372036854775808


def test_strict_jsonl_blank_rows_have_row_numbers_and_final_newline_is_not_phantom():
    valid = b'{"a":1}\n{"b":2}\n'
    assert codec.strict_jsonl_object_bytes(valid, what="rows") == [{"a": 1}, {"b": 2}]
    for data, row_number in (
        (b'\n{"a":1}\n', 1),
        (b'{"a":1}\n   \n{"b":2}\n', 2),
        (b'{"a":1}\n\n', 2),
        (b'{"a":1}\n\t', 2),
    ):
        with pytest.raises(codec.StrictCodecError) as caught:
            codec.strict_jsonl_object_bytes(data, what="rows")
        assert caught.value.code == "E_JSONL_BLANK_ROW"
        assert f"row {row_number}" in caught.value.where
    with pytest.raises(codec.StrictCodecError) as caught:
        codec.strict_jsonl_object_bytes(b'{"a":1,"a":2}\n', what="rows")
    assert caught.value.code == "E_JSON_DUPLICATE_KEY"


def test_legacy_jsonl_consumer_boundary_fails_closed_on_blank_rows(tmp_path):
    path = tmp_path / "rows.jsonl"
    path.write_bytes(b'{"a":1}\n \n')
    with pytest.raises(ValueError, match="row 2"):
        _harness.read_jsonl(path)
    path.write_bytes(b'{"a":1}\n')
    assert _harness.read_jsonl(path) == [{"a": 1}]


def _write_json_record(path: Path, task: str = "task-a") -> None:
    path.write_text(
        '{"schema":"assay.v2.comparator-output/draft1","tool":"toy","task":"'
        + task
        + '","comparator_categories":[],"raw_output_sha256":"'
        + "0" * 64
        + '","license_note":{"status":"x","note":"y"},"command":{}}',
        encoding="utf-8",
    )


def test_classification_rejects_hostile_types_before_any_payload_open(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    _write_json_record(archive / "valid.json")
    os.mkfifo(archive / "zfifo.json")
    result = v2_study.validate_comparator_output_archive(archive)
    assert result["admission_status"] == "ADMISSION_REFUSED"
    assert result["valid"] is False
    assert result["file_sha256"] == {}
    assert result["tasks"] == []
    assert any(detail["code"] == "E_ENTRY_SPECIAL" for detail in result["error_details"])


def test_classification_rejects_symlinks_without_inspecting_targets(tmp_path):
    target = tmp_path / "target.json"
    _write_json_record(target)
    for name, dest in (("ordinary.json", target), ("dangling.json", tmp_path / "absent")):
        archive = tmp_path / ("archive-" + name)
        archive.mkdir()
        (archive / name).symlink_to(dest)
        result = v2_study.validate_comparator_output_archive(archive)
        assert result["admission_status"] == "ADMISSION_REFUSED"
        assert any(detail["code"] == "E_ENTRY_SYMLINK" for detail in result["error_details"])
    fifo_target = tmp_path / "fifo-target"
    os.mkfifo(fifo_target)
    archive = tmp_path / "archive-fifo-link"
    archive.mkdir()
    (archive / "link.json").symlink_to(fifo_target)
    result = v2_study.validate_comparator_output_archive(archive)
    assert any(detail["code"] == "E_ENTRY_SYMLINK" for detail in result["error_details"])


def test_root_symlink_missing_root_fifo_and_unexpected_child_directory_refuse(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    root_link = tmp_path / "root-link"
    root_link.symlink_to(real, target_is_directory=True)
    assert v2_study.validate_comparator_output_archive(root_link)["error_details"][0]["code"] == "E_ROOT_SYMLINK"
    assert (
        v2_study.validate_comparator_output_archive(tmp_path / "missing")["error_details"][0]["code"]
        == "E_ROOT_MISSING"
    )
    fifo_root = tmp_path / "fifo-root"
    os.mkfifo(fifo_root)
    assert v2_study.validate_comparator_output_archive(fifo_root)["error_details"][0]["code"] == "E_ROOT_SPECIAL"
    child = real / "child"
    child.mkdir()
    result = v2_study.validate_comparator_output_archive(real)
    assert any(detail["code"] == "E_ENTRY_UNEXPECTED_DIRECTORY" for detail in result["error_details"])


def test_non_json_fifo_socket_unexpected_file_and_hardlink_refuse_before_bytes(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    os.mkfifo(archive / "not-json.pipe")
    result = v2_study.validate_comparator_output_archive(archive)
    assert any(detail["code"] == "E_ENTRY_SPECIAL" for detail in result["error_details"])

    with tempfile.TemporaryDirectory(prefix="assay-sock-") as short_tmp:
        archive = Path(short_tmp) / "a"
        archive.mkdir()
        sock = socket.socket(socket.AF_UNIX)
        try:
            sock.bind(str(archive / "node.sock"))
            result = v2_study.validate_comparator_output_archive(archive)
            assert any(detail["code"] == "E_ENTRY_SPECIAL" for detail in result["error_details"])
        finally:
            sock.close()

    archive = tmp_path / "mixed"
    archive.mkdir()
    _write_json_record(archive / "valid.json")
    (archive / "note.txt").write_text("this byte string is never opened as JSON", encoding="utf-8")
    result = v2_study.validate_comparator_output_archive(archive)
    assert any(detail["code"] == "E_UNEXPECTED_FILE" for detail in result["error_details"])
    assert result["file_sha256"] == {}

    archive = tmp_path / "hardlink"
    archive.mkdir()
    original = archive / "original.json"
    _write_json_record(original)
    os.link(original, archive / "linked.json")
    result = v2_study.validate_comparator_output_archive(archive)
    assert any(detail["code"] == "E_HARDLINK_SHARED_INODE" for detail in result["error_details"])
    assert result["file_sha256"] == {}


def test_classification_order_is_deterministic_independent_of_creation_order(tmp_path):
    def make(root: Path, names: list[str]) -> None:
        root.mkdir()
        for name in names:
            _write_json_record(root / name, name.removesuffix(".json"))

    first = tmp_path / "first"
    second = tmp_path / "second"
    make(first, ["z.json", "a.json", "m.json"])
    make(second, ["a.json", "m.json", "z.json"])
    plans = [_harness.classify_shallow_archive(path) for path in (first, second)]
    assert [candidate.name for candidate in plans[0].candidates] == ["a.json", "m.json", "z.json"]
    assert [candidate.name for candidate in plans[0].candidates] == [
        candidate.name for candidate in plans[1].candidates
    ]


def test_open_race_and_type_mismatch_are_structured_rejections(tmp_path):
    archive = tmp_path / "archive"
    archive.mkdir()
    record = archive / "race.json"
    _write_json_record(record)
    plan = _harness.classify_shallow_archive(archive)
    candidate = plan.candidates[0]
    record.unlink()
    os.mkfifo(record)
    with pytest.raises(_harness.StrictAdmissionError) as caught:
        _harness.read_admitted_bytes_once(plan, candidate)
    assert caught.value.code in {"E_OPEN_TYPE_MISMATCH", "E_OPEN_RACE"}

    record.unlink()
    record.symlink_to(tmp_path / "nowhere")
    with pytest.raises(_harness.StrictAdmissionError) as caught:
        _harness.read_admitted_bytes_once(plan, candidate)
    assert caught.value.code == "E_OPEN_RACE"


def test_filesystem_resource_ceilings_fail_before_payload_bytes(tmp_path):
    many = tmp_path / "many"
    many.mkdir()
    for index in range(257):
        (many / f"{index:03}.json").write_text("{}", encoding="utf-8")
    result = v2_study.validate_comparator_output_archive(many)
    assert any(detail["code"] == "E_TOO_MANY_ENTRIES" for detail in result["error_details"])
    assert result["file_sha256"] == {}

    large = tmp_path / "large"
    large.mkdir()
    with (large / "large.json").open("wb") as handle:
        handle.truncate(1024 * 1024 + 1)
    result = v2_study.validate_comparator_output_archive(large)
    assert any(detail["code"] == "E_FILE_TOO_LARGE" for detail in result["error_details"])
    assert result["file_sha256"] == {}

    total = tmp_path / "total"
    total.mkdir()
    for index in range(17):
        with (total / f"{index:02}.json").open("wb") as handle:
            handle.truncate(1024 * 1024)
    result = v2_study.validate_comparator_output_archive(total)
    assert any(detail["code"] == "E_ARCHIVE_TOO_LARGE" for detail in result["error_details"])
    assert result["file_sha256"] == {}


def test_long_paths_and_control_or_surrogate_names_are_refused(tmp_path):
    archive = tmp_path / "long-root"
    archive.mkdir()
    _write_json_record(archive / "a.json")
    plan = _harness.classify_shallow_archive(archive, _harness.AdmissionPolicy(max_path_bytes=16))
    assert any(issue.code == "E_PATH_TOO_LONG" for issue in plan.issues)

    archive = tmp_path / "names"
    archive.mkdir()
    (archive / "bad\x7fname.json").write_text("{}", encoding="utf-8")
    result = v2_study.validate_comparator_output_archive(archive)
    assert any(detail["code"] == "E_NAME_INVALID" for detail in result["error_details"])

    archive = tmp_path / "surrogate-names"
    archive.mkdir()
    raw_name = os.fsencode(archive) + b"/bad-\xff.json"
    try:
        fd = os.open(raw_name, os.O_WRONLY | os.O_CREAT, 0o600)
    except OSError as exc:
        if exc.errno != errno.EILSEQ:
            raise
        assert _harness._valid_member_name("bad-\udcff.json") is not None
    else:
        try:
            os.write(fd, b"{}")
        finally:
            os.close(fd)
        result = v2_study.validate_comparator_output_archive(archive)
        assert any(detail["code"] == "E_NAME_INVALID" for detail in result["error_details"])
        assert result["file_sha256"] == {}


def test_strict_codec_byte_row_count_and_row_type_ceilings_are_typed():
    over_record = b'{"a":"' + b"x" * (codec.MAX_RECORD_BYTES - 7) + b'"}'
    assert len(over_record) > codec.MAX_RECORD_BYTES
    assert _codec_error(over_record).code == "E_BYTES_EXCEED_LIMIT"

    with pytest.raises(codec.StrictCodecError) as caught:
        codec.strict_jsonl_object_bytes(b'{"a":1}\n{"a":2}\n', what="rows", max_rows=1)
    assert caught.value.code == "E_BYTES_EXCEED_LIMIT"
    with pytest.raises(codec.StrictCodecError) as caught:
        codec.strict_jsonl_object_bytes(b'{"a":1}\n', what="rows", max_bytes=5)
    assert caught.value.code == "E_BYTES_EXCEED_LIMIT"
    with pytest.raises(codec.StrictCodecError) as caught:
        codec.strict_jsonl_object_bytes(b"[1]\n", what="rows")
    assert caught.value.code == "E_JSON_ROOT_TYPE"
