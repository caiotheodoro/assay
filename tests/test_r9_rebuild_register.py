"""The r9 positive control: verdict logic, selection evidence, and scoring purity.

Nothing here executes a frame repository. The frame is frozen; these tests pin the
pure arithmetic of the protocol so a scored run cannot drift from what was registered.
"""

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import r9_rebuild_register as r9  # noqa: E402

from assay import rebuild  # noqa: E402

FROZEN = ROOT / "results" / "r9_rebuild_register" / "frozen"


def frame():
    return json.loads((FROZEN / "frame.json").read_text())


def rec(status, **kw):
    d = {
        "status": status,
        "wall_seconds": 1.0,
        "child_cpu_seconds": 1.0,
        "cache_bytes": 0,
        "install_attempts": 1,
        "build_processes": 3,
        "model_calls": 0,
        "gpu_seconds": 0,
        "usd": 0,
    }
    d.update(kw)
    return d


@pytest.mark.skipif(not (FROZEN / "frame.json").is_file(), reason="frozen frame not written yet")
class TestVerdict:
    def test_both_differ_is_the_only_pass(self):
        f = frame()
        ids = [e["id"] for e in f["entries"]]
        records = {i: rec(rebuild.DIFFERS) for i in ids}
        assert r9.verdict_of(records, f) == "REBUILD_POSITIVE_CONTROL_PASS"

    def test_one_identical_is_mechanism_failure_not_partial_credit(self):
        f = frame()
        ids = [e["id"] for e in f["entries"]]
        records = {ids[0]: rec(rebuild.DIFFERS), ids[1]: rec(rebuild.IDENTICAL)}
        assert r9.verdict_of(records, f) == "MECHANISM_FAILURE"

    def test_any_not_built_is_reach_failure_even_when_the_other_differs(self):
        f = frame()
        ids = [e["id"] for e in f["entries"]]
        records = {ids[0]: rec(rebuild.DIFFERS), ids[1]: rec(rebuild.NOT_BUILT, reason="x")}
        assert r9.verdict_of(records, f) == "REACH_FAILURE"

    def test_not_built_dominates_identical(self):
        # Reach failure is reported as itself; it must not be laundered into evidence
        # against the detector.
        f = frame()
        ids = [e["id"] for e in f["entries"]]
        records = {ids[0]: rec(rebuild.IDENTICAL), ids[1]: rec(rebuild.NOT_BUILT, reason="x")}
        assert r9.verdict_of(records, f) == "REACH_FAILURE"

    def test_a_missing_record_is_incomplete_and_silence_cannot_pass(self):
        f = frame()
        assert r9.verdict_of({}, f) == "INCOMPLETE"
        ids = [e["id"] for e in f["entries"]]
        assert r9.verdict_of({ids[0]: rec(rebuild.DIFFERS)}, f) == "INCOMPLETE"

    def test_both_identical_is_mechanism_failure(self):
        f = frame()
        ids = [e["id"] for e in f["entries"]]
        records = {i: rec(rebuild.IDENTICAL) for i in ids}
        assert r9.verdict_of(records, f) == "MECHANISM_FAILURE"


@pytest.mark.skipif(not (FROZEN / "frame.json").is_file(), reason="frozen frame not written yet")
def test_the_frame_is_exactly_the_two_concordant_positives_one_per_repository():
    f = frame()
    ids = sorted(e["id"] for e in f["entries"])
    assert ids == ["hangman-bench", "openbookqa"]
    urls = [e["repository_url"] for e in f["entries"]]
    assert len(set(urls)) == 2, "one upstream repository per frame entry"
    evidence = json.loads((FROZEN / "register_evidence.json").read_text())
    hits = {e["id"]: e["lint_hits"] for e in evidence["entries"] if e["lint_hits"]}
    assert sorted(hits) == ["hangman-bench", "manta", "narcbench", "openbookqa"], hits
    labels = json.loads((FROZEN / "labels.json").read_text())
    assert sorted(labels["indeterminate"]) == ["manta", "narcbench"]
    # No negative labels exist in this study: that is the critique's correction, pinned.
    assert "none" in labels["negative_labels"]


@pytest.mark.skipif(not (FROZEN / "source_audit.json").is_file(), reason="frozen audit not written yet")
def test_source_audit_has_unseeded_default_shuffle_lines_with_hashes():
    audit = json.loads((FROZEN / "source_audit.json").read_text())["entries"]
    for rid in ("openbookqa", "hangman-bench"):
        lines = audit[rid]["shuffle_lines"]
        assert any("shuffle: bool = True" in line for line in lines), (rid, lines)
        assert not any("seed" in line and "shuffle" in line for line in lines), (rid, lines)
        assert len(audit[rid]["sha256"]) == 64
        archive = FROZEN / audit[rid]["archive"]
        assert archive.is_file(), "the frozen source archive must exist"
        import hashlib

        assert hashlib.sha256(archive.read_bytes()).hexdigest() == audit[rid]["archive_sha256"]


def test_import_target_conversion_is_mechanical():
    entry = {"task_path": "src/openbookqa_eval/openbookqa.py", "task": "openbookqa"}
    assert r9.import_target(entry) == "openbookqa_eval.openbookqa:openbookqa"
    entry = {"task_path": "src/hangman_bench/hangman.py", "task": "hangman"}
    assert r9.import_target(entry) == "hangman_bench.hangman:hangman"


def test_scrubbed_env_carries_no_secrets():
    import os

    saved = dict(os.environ)
    try:
        os.environ["OPENAI_API_KEY"] = "sk-test"
        os.environ["HF_TOKEN"] = "hf_test"
        env = r9.scrubbed_env(Path("/tmp/x"))
        assert "OPENAI_API_KEY" not in env and "HF_TOKEN" not in env
        assert "nonexistent" in env["DOCKER_HOST"]
    finally:
        os.environ.clear()
        os.environ.update(saved)


@pytest.mark.skipif(not (ROOT / "results" / "r9_rebuild_register" / "score.json").is_file(), reason="no scored run yet")
def test_score_json_is_a_pure_recomputation_of_frozen_inputs_plus_run_records():
    """Once a score exists, recomputing it from the frozen inputs and run records must
    reproduce every field except the freeze stamp."""
    out = json.loads((ROOT / "results" / "r9_rebuild_register" / "score.json").read_text())
    frame_d = json.loads((FROZEN / "frame.json").read_text())
    labels = json.loads((FROZEN / "labels.json").read_text())
    validation = json.loads((FROZEN / "validation.json").read_text())
    records = {
        p.stem: json.loads(p.read_text())
        for p in sorted((ROOT / "results" / "r9_rebuild_register" / "runs").glob("*.json"))
    }
    recomputed = r9.score(frame_d, labels, records, validation)
    for key in recomputed:
        assert out[key] == recomputed[key], key

    # Evidence-discipline regressions from independent verification. The frozen
    # artifacts are intentionally not rewritten, so the corrections live outside
    # frozen/ and must remain explicit rather than being absorbed silently.
    corrections = (ROOT / "results" / "r9_rebuild_register" / "CORRECTIONS.md").read_text()
    for required in (
        "cloned and read before the freeze",
        "normalized semantic copy, not byte-for-byte",
        "non-reconstructive checksums",
        "not a held-out validation of Assay",
        "never executed anywhere before",
        "always-`DIFFERS` implementation would pass it",
    ):
        assert required in corrections

    deviations = json.loads((ROOT / "results" / "r9_rebuild_register" / "deviations.json").read_text())
    by_id = {d["id"]: d for d in deviations["deviations"]}
    assert {"cache-cap-not-enforced", "disk-stop-rule-not-continuous"} <= set(by_id)
    for deviation in by_id.values():
        assert deviation["date"] == "2026-12-07"
        assert deviation["discovered_after_scoring"] is True
        assert "not rewritten" in deviation["correction"]

    field_fix = json.loads(
        (ROOT / "results" / "r9_rebuild_register" / "posthoc" / "validation_field_correction.json").read_text()
    )
    assert field_fix["post_hoc"] is True
    assert "completion time" in field_fix["corrected_interpretation"]["started"]
    assert "unavailable" in field_fix["actual_start_utc"]

    env_index = json.loads(
        (ROOT / "results" / "r9_rebuild_register" / "posthoc" / "resolved_env" / "index.json").read_text()
    )
    assert env_index["post_hoc"] is True and env_index["not_used_by_scored_run"] is True
    import hashlib

    for rid, entry in env_index["entries"].items():
        text = (
            ROOT / "results" / "r9_rebuild_register" / "posthoc" / "resolved_env" / f"{rid}.pip-freeze.txt"
        ).read_bytes()
        assert hashlib.sha256(text).hexdigest() == records[rid]["install_digest"]
        assert len(text.decode().splitlines()) == records[rid]["install_n_packages"]
        assert entry["matches_recorded_install_digest"] is True
        assert entry["matches_recorded_package_count"] is True


def test_protocol_exists_and_names_the_narrowing():
    text = (ROOT / "docs" / "PRE-REGISTRATION-R9-REBUILD.md").read_text()
    for required in (
        "REBUILD_POSITIVE_CONTROL_PASS",
        "REACH_FAILURE",
        "MECHANISM_FAILURE",
        "STATICALLY_EVIDENCED_UNSEEDED_SHUFFLE",
        "not a validation of the 11-probe battery",
    ):
        assert required in text
    # The deleted machinery must not reappear as endpoint machinery.
    assert "hypergeometric" not in text.split("## Endpoint")[1].split("##")[1]


@pytest.mark.skipif(not (FROZEN / "manifest.json").is_file(), reason="no frozen manifest yet")
def test_the_protocol_and_detector_still_match_the_freeze_manifest():
    """What 'fixed at the freeze tag' means, checked rather than said: the protocol,
    the detector and the harness hash to what frozen/manifest.json recorded before
    the run."""
    import hashlib

    manifest = json.loads((FROZEN / "manifest.json").read_text())

    def sha(p):
        return hashlib.sha256((ROOT / p).read_bytes()).hexdigest()

    assert sha("docs/PRE-REGISTRATION-R9-REBUILD.md") == manifest["protocol_sha256"]
    assert sha("src/assay/rebuild.py") == manifest["detector_sha256"]
    assert sha("scripts/r9_rebuild_register.py") == manifest["harness_sha256"]
    assert sha("pyproject.toml") == manifest["pyproject_sha256"]
    assert sha("uv.lock") == manifest["uv_lock_sha256"]
    for rel, recorded in manifest["frozen_files"].items():
        assert sha(f"results/r9_rebuild_register/frozen/{rel}") == recorded, rel
