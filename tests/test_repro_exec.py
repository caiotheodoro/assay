"""Synthetic evidence-harness tests; these never run the real corpus."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import repro_exec  # noqa: E402

SCRIPT = ROOT / "scripts/repro_exec.py"


def py_command(name: str, code: str, timeout: float | None = None) -> repro_exec.CommandSpec:
    return repro_exec.CommandSpec(name, (sys.executable, "-c", code), timeout_seconds=timeout)


def run_synthetic(
    tmp_path: Path,
    commands: list[repro_exec.CommandSpec],
    out_name: str = "evidence",
) -> tuple[Path, dict]:
    root = tmp_path / "root"
    root.mkdir(exist_ok=True)
    out_dir = tmp_path / out_name
    manifest = repro_exec.run_harness(out_dir, commands, cwd=root)
    return out_dir, manifest


def test_stdout_and_stderr_are_preserved_byte_for_byte(tmp_path):
    stdout_bytes = b"plain\x00\xff\n" + "unicode μ☃".encode() + b"\x1b[31mcontrol\x07"
    stderr_bytes = b"error\xff\xfe\x00\n" + "σφάλμα".encode() + b"\x1b[0m"
    code = f"import os;os.write(1,{stdout_bytes!r});os.write(2,{stderr_bytes!r})"
    out_dir, manifest = run_synthetic(tmp_path, [py_command("bytes", code)])
    entry = manifest["commands"][0]
    assert (out_dir / entry["stdout"]["path"]).read_bytes() == stdout_bytes
    assert (out_dir / entry["stderr"]["path"]).read_bytes() == stderr_bytes
    assert entry["stdout"]["sha256"] == hashlib.sha256(stdout_bytes).hexdigest()
    assert entry["stderr"]["sha256"] == hashlib.sha256(stderr_bytes).hexdigest()
    assert entry["resource_usage"]["user_cpu_seconds"] >= 0
    assert entry["resource_usage"]["system_cpu_seconds"] >= 0
    assert isinstance(entry["resource_usage"]["max_rss_after"], int)


def test_nonzero_exit_does_not_stop_later_commands(tmp_path):
    fail = py_command("fail", "import sys;sys.exit(7)")
    succeed = py_command("succeed", "import os;os.write(1,b'after failure\\n')")
    out_dir, manifest = run_synthetic(tmp_path, [fail, succeed])
    assert [entry["exit_code"] for entry in manifest["commands"]] == [7, 0]
    assert (out_dir / manifest["commands"][1]["stdout"]["path"]).read_bytes() == b"after failure\n"


def test_timeout_is_recorded_without_hiding_the_partial_output_or_failure(tmp_path):
    code = "import os,time;os.write(1,b'before timeout\\n');time.sleep(30)"
    out_dir, manifest = run_synthetic(tmp_path, [py_command("timeout", code, timeout=0.2)])
    entry = manifest["commands"][0]
    assert entry["timed_out"] is True
    assert entry["exit_code"] != 0
    assert (out_dir / entry["stdout"]["path"]).read_bytes() == b"before timeout\n"


def test_process_environment_and_secret_values_are_not_captured(tmp_path, monkeypatch):
    secret = "ASSAY_TEST_SECRET_1f2be873a7"
    monkeypatch.setenv("ASSAY_TEST_SECRET_TOKEN", secret)
    out_dir, manifest = run_synthetic(tmp_path, [py_command("quiet", "pass")])
    serialized = json.dumps(manifest, sort_keys=True)
    assert "environment" not in manifest
    assert "env" not in manifest
    assert secret not in serialized
    assert "ASSAY_TEST_SECRET_TOKEN" not in serialized
    for log in out_dir.glob("*.bin"):
        assert secret.encode() not in log.read_bytes()


def test_artifact_hashes_are_captured_before_and_after_commands(tmp_path):
    root = tmp_path / "root"
    results = root / "results"
    results.mkdir(parents=True)
    payload = b"synthetic artifact bytes\x00\xff"
    (results / "artifact.bin").write_bytes(payload)
    writer = py_command("writer", "from pathlib import Path;Path('results/new.bin').write_bytes(b'new')")
    manifest = repro_exec.run_harness(tmp_path / "evidence", [writer], cwd=root)
    initial = manifest["initial_artifacts"]["results"]["files"]
    after = manifest["commands"][0]["artifacts_after"]["results"]["files"]
    by_path = {row["path"]: row for row in after}
    assert initial[0]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert by_path["artifact.bin"]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert by_path["new.bin"]["sha256"] == hashlib.sha256(b"new").hexdigest()
    assert by_path["new.bin"]["size_bytes"] == 3


def test_scratch_outputs_are_preserved_in_a_content_addressed_bundle(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    payload = b"fresh reproduction bytes\x00\xff"
    target = str(scratch / "nested")
    code = f"from pathlib import Path;p=Path({target!r});p.mkdir();(p/'full_run.json').write_bytes({payload!r})"
    spec = repro_exec.CommandSpec("scratch-writer", (sys.executable, "-c", code), scratch_dir=scratch)
    out_dir = tmp_path / "evidence"
    manifest = repro_exec.run_harness(out_dir, [spec], cwd=root)
    entry = manifest["commands"][0]
    bundle = entry["scratch_bundle"]
    assert bundle["format"] == repro_exec.SCRATCH_BUNDLE_FORMAT
    assert bundle["files"] == [
        {
            "path": "nested/full_run.json",
            "sha256": hashlib.sha256(payload).hexdigest(),
            "size_bytes": len(payload),
            "object": f"scratch-bundle/{hashlib.sha256(payload).hexdigest()}",
        }
    ]
    assert (out_dir / bundle["files"][0]["object"]).read_bytes() == payload
    assert entry["artifacts_after"]["scratch"]["files"][0]["sha256"] == hashlib.sha256(payload).hexdigest()
    assert repro_exec.check_manifest(out_dir / "manifest.json") == []

    copied = copy_evidence(out_dir, tmp_path / "corrupt-scratch")
    object_name = bundle["files"][0]["object"]
    corrupted = copied.parent / object_name
    corrupted.write_bytes(corrupted.read_bytes()[:-1] + b"x")
    assert repro_exec.check_manifest(copied)


def test_cache_observations_and_network_byte_scope_are_schema_checked(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    cache = tmp_path / "cache"
    cache.mkdir()
    payload = b"controlled cache bytes"
    (cache / "wheel.bin").write_bytes(payload)
    out_dir, manifest = run_synthetic(tmp_path, [py_command("quiet", "pass")])
    assert manifest["commands"][0]["cache_observations"] == []

    out_dir2 = tmp_path / "evidence-cache"
    manifest2 = repro_exec.run_harness(
        out_dir2,
        [py_command("quiet", "pass")],
        cwd=root,
        cache_roots=[("uv-cache", cache)],
    )
    observation = manifest2["commands"][0]["cache_observations"][0]
    assert observation["label"] == "uv-cache"
    assert observation["before"] == observation["after"]
    assert observation["after"]["file_count"] == 1
    assert observation["after"]["regular_file_bytes"] == len(payload)
    network = manifest2["commands"][0]["network_bytes"]
    assert isinstance(network["available"], bool)
    assert "not process-isolated" in network["scope"]
    assert repro_exec.check_manifest(out_dir2 / "manifest.json") == []


def test_proc_net_dev_parser_excludes_loopback(tmp_path):
    fixture = tmp_path / "net-dev"
    receive_padding = "0 0 0 0 0 0 0"
    transmit_padding = "0 0 0 0 0 0 0"
    fixture.write_text(
        "Inter-| Receive | Transmit\n"
        " face |bytes packets errs drop fifo frame compressed multicast|bytes packets errs drop\n"
        f"    lo: 999 {receive_padding} 888 {transmit_padding}\n"
        f"  eth0: 100 {receive_padding} 200 {transmit_padding}\n"
        f"  eth1: 300 {receive_padding} 400 {transmit_padding}\n",
        encoding="ascii",
    )
    assert repro_exec.read_non_loopback_net_bytes(fixture) == (400, 600)


def test_committed_v1_execution_evidence_remains_checkable():
    manifest = ROOT / "results/execution-evidence/8de09b0ca5c66aa452de1438173c1ec6c01bd170/complete/manifest.json"
    assert json.loads(manifest.read_text())["schema"] == repro_exec.SCHEMA_V1
    assert repro_exec.check_manifest(manifest) == []


def checked_cli(manifest: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--check", str(manifest)],
        text=True,
        capture_output=True,
        check=False,
    )


def copy_evidence(source: Path, destination: Path) -> Path:
    shutil.copytree(source, destination)
    return destination / "manifest.json"


def test_check_passes_a_valid_manifest_and_raw_logs(tmp_path):
    out_dir, _manifest = run_synthetic(tmp_path, [py_command("ok", "print('ok')")])
    proc = checked_cli(out_dir / "manifest.json")
    assert proc.returncode == 0, proc.stderr
    assert "check passed" in proc.stdout


def test_check_fails_closed_for_missing_corrupt_or_truncated_logs(tmp_path):
    out_dir, manifest = run_synthetic(tmp_path, [py_command("bytes", "print('abcdef')")])
    source_manifest = out_dir / "manifest.json"
    stdout_name = manifest["commands"][0]["stdout"]["path"]

    missing = copy_evidence(out_dir, tmp_path / "missing")
    (missing.parent / stdout_name).unlink()
    assert checked_cli(missing).returncode == 1

    corrupt = copy_evidence(out_dir, tmp_path / "corrupt")
    log = corrupt.parent / stdout_name
    data = bytearray(log.read_bytes())
    data[0] ^= 1
    log.write_bytes(bytes(data))
    proc = checked_cli(corrupt)
    assert proc.returncode == 1
    assert "sha256 mismatch" in proc.stderr

    truncated = copy_evidence(out_dir, tmp_path / "truncated")
    log = truncated.parent / stdout_name
    log.write_bytes(log.read_bytes()[:-1])
    proc = checked_cli(truncated)
    assert proc.returncode == 1
    assert "size mismatch" in proc.stderr

    malformed = copy_evidence(out_dir, tmp_path / "malformed")
    malformed.write_bytes(malformed.read_bytes()[:20])
    assert checked_cli(malformed).returncode == 1
    assert source_manifest.is_file()


def test_check_detects_manifest_internal_inconsistency(tmp_path):
    out_dir, _manifest = run_synthetic(tmp_path, [py_command("ok", "pass")])
    inconsistent = copy_evidence(out_dir, tmp_path / "inconsistent")
    payload = json.loads(inconsistent.read_text())
    payload["commands"][0]["index"] = 2
    inconsistent.write_text(json.dumps(payload))
    proc = checked_cli(inconsistent)
    assert proc.returncode == 1
    assert "index is not consecutive" in proc.stderr


def test_real_mode_invokes_canonical_commands_in_order_with_explicit_scratch(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    invocation_log = tmp_path / "make-invocations.txt"
    fake_make = fake_bin / "make"
    fake_make.write_text(
        f"#!{sys.executable}\n"
        "import sys\n"
        "from pathlib import Path\n"
        f"Path({str(invocation_log)!r}).open('a').write(' '.join(sys.argv[1:]) + '\\n')\n"
    )
    fake_make.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = str(fake_bin) + os.pathsep + env.get("PATH", "")
    out_dir = tmp_path / "real-evidence"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--out-dir", str(out_dir)],
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    if not repro_exec.capture_git(ROOT)["available"]:
        assert proc.returncode == 2
        assert "git revision is unavailable" in proc.stderr
        return
    assert proc.returncode == 0, proc.stderr
    lines = invocation_log.read_text().splitlines()
    assert len(lines) == 4
    assert lines[0] == "fetch"
    assert lines[1] == "validate"
    assert lines[2].startswith("reproduce TMP=")
    scratch = Path(lines[2].split("TMP=", 1)[1])
    assert scratch.is_absolute()
    assert str(scratch).startswith(tempfile.gettempdir())
    assert not scratch.exists(), "the harness-owned temporary directory is cleaned up after hashing"
    assert lines[3] == "reproduce-v2"

    mutated = copy_evidence(out_dir, tmp_path / "real-extra-argv")
    payload = json.loads(mutated.read_text())
    payload["commands"][0]["argv"].append("unexpected")
    mutated.write_text(json.dumps(payload))
    proc = checked_cli(mutated)
    assert proc.returncode == 1
    assert "extra or missing argv" in proc.stderr


def test_active_output_is_excluded_but_prior_execution_evidence_is_hashed(tmp_path):
    root = tmp_path / "root"
    prior = root / "results" / "execution-evidence" / "prior"
    prior.mkdir(parents=True)
    (prior / "manifest.json").write_bytes(b"prior evidence")
    out_dir = root / "results" / "execution-evidence" / "current"
    writer = py_command("writer", "from pathlib import Path;Path('results/new.bin').write_bytes(b'new')")
    manifest = repro_exec.run_harness(out_dir, [writer], cwd=root)
    initial_paths = {row["path"] for row in manifest["initial_artifacts"]["results"]["files"]}
    after_paths = {row["path"] for row in manifest["commands"][0]["artifacts_after"]["results"]["files"]}
    assert "execution-evidence/prior/manifest.json" in initial_paths
    assert "execution-evidence/prior/manifest.json" in after_paths
    assert "new.bin" in after_paths
    assert not any(path.startswith("execution-evidence/current/") for path in after_paths)


def test_real_mode_refuses_to_collect_incomplete_evidence_without_git(tmp_path):
    root = tmp_path / "archive-like-root"
    root.mkdir()
    out_dir = tmp_path / "real-evidence"
    with pytest.raises(repro_exec.ReproExecError, match="git revision is unavailable"):
        repro_exec.run_harness(out_dir, [], cwd=root, require_git=True)
    assert not (out_dir / "manifest.json").exists()


def test_out_dir_refuses_to_overwrite_unrelated_evidence(tmp_path):
    out_dir = tmp_path / "evidence"
    out_dir.mkdir()
    sentinel = out_dir / "unrelated.txt"
    sentinel.write_bytes(b"do not overwrite")
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--self-test", "--out-dir", str(out_dir)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "refusing to overwrite" in proc.stderr
    assert sentinel.read_bytes() == b"do not overwrite"
    assert not (out_dir / "manifest.json").exists()


def test_self_test_mode_writes_checkable_synthetic_evidence(tmp_path):
    out_dir = tmp_path / "self-test"
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--self-test", "--out-dir", str(out_dir)],
        text=True,
        capture_output=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    manifest = json.loads((out_dir / "manifest.json").read_text())
    assert manifest["mode"] == "self-test"
    assert [entry["exit_code"] for entry in manifest["commands"]][1] == 7
    assert any(entry["timed_out"] for entry in manifest["commands"])
    assert repro_exec.check_manifest(out_dir / "manifest.json") == []
