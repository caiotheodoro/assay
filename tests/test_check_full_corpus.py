"""Structural full-corpus validation refuses reduced or incomplete runs."""

import copy
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import check_full_corpus  # noqa: E402
import repro_diff  # noqa: E402

OUT_OF_SCOPE = {"agent_with_tools", "direct_prompt", "assay+auditor"}


def committed():
    return json.loads((ROOT / "results/full_run.json").read_text())


def bare_fresh():
    run = copy.deepcopy(committed())
    for key in ("arms", "arm_detections"):
        for name in OUT_OF_SCOPE:
            run[key].pop(name, None)
    for name in OUT_OF_SCOPE:
        run["arm_logs"].pop(name, None)
    return run


def test_committed_environment_shape_passes_as_a_structural_control():
    assert check_full_corpus.validate_full_corpus(bare_fresh(), committed()) == []
    assert set(bare_fresh()["arms"]) == set(repro_diff.BARE_MODEL_FREE_ARMS)


def test_a_missing_environment_is_refused():
    fresh = bare_fresh()
    env = sorted(fresh["per_env"])[0]
    del fresh["per_env"][env]
    bad = check_full_corpus.validate_full_corpus(fresh, committed())
    assert any("environment set differs" in row and env in row for row in bad)


def test_unavailable_provider_and_unscored_environment_are_refused():
    fresh = bare_fresh()
    env = sorted(fresh["per_env"])[0]
    fresh["unavailable"] = {"tau2": "missing snapshot"}
    fresh["unscored"] = {env: "test-induced holdout"}
    fresh["runtime_availability"]["tau2"] = "missing snapshot"
    bad = check_full_corpus.validate_full_corpus(fresh, committed())
    assert any("providers unavailable" in row for row in bad)
    assert any("held out of scoring" in row for row in bad)
    assert any("runtime providers not ok" in row for row in bad)


def test_missing_bare_arm_is_refused():
    fresh = bare_fresh()
    del fresh["arms"]["assay"]
    bad = check_full_corpus.validate_full_corpus(fresh, committed())
    assert any("bare model-free arms differ" in row and "assay" in row for row in bad)


def invoke(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/check_full_corpus.py"), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def test_missing_input_refuses_closed(tmp_path):
    proc = invoke("--fresh-run", str(tmp_path / "absent.json"))
    assert proc.returncode == 2
    assert "input refused" in proc.stderr
    assert "passed" not in proc.stdout


def test_malformed_input_refuses_closed(tmp_path):
    malformed = tmp_path / "malformed.json"
    malformed.write_text("{not json")
    proc = invoke("--fresh-run", str(malformed))
    assert proc.returncode == 2
    assert "input refused" in proc.stderr


def test_non_object_input_refuses_closed(tmp_path):
    non_object = tmp_path / "list.json"
    non_object.write_text("[]")
    proc = invoke("--fresh-run", str(non_object))
    assert proc.returncode == 2
    assert "must be JSON objects" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_reduced_run_cli_exits_nonzero(tmp_path):
    fresh = bare_fresh()
    del fresh["per_env"][sorted(fresh["per_env"])[0]]
    path = tmp_path / "fresh.json"
    path.write_text(json.dumps(fresh))
    proc = invoke("--fresh-run", str(path))
    assert proc.returncode == 1
    assert "environment set differs" in proc.stderr
