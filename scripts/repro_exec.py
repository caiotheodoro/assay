#!/usr/bin/env python
"""Collect durable execution evidence for the documented reproduction sequence.

This is infrastructure only. Running it is not itself a reproduction pass claim:
the manifest records child-process exit codes and raw output, and readers must
inspect those fields rather than treating evidence collection as success.

The harness deliberately does not serialize the process environment. Platform
facts are limited to a small whitelist. Child stdout and stderr are written as
unmodified bytes; nothing in the output is scrubbed, summarized, or repaired.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_V1 = "assay-repro-exec-v1"
SCHEMA = "assay-repro-exec-v2"
SCRATCH_BUNDLE_FORMAT = "assay-scratch-bundle-v1"
NETWORK_SCOPE = (
    "host-wide non-loopback /proc/net/dev byte counters; includes unrelated traffic "
    "on a shared host and is not process-isolated"
)
CACHE_OBSERVATION_BOUNDARY = (
    "explicitly supplied cache roots only; sizes and content digests are cache-state evidence, not network-byte proof"
)
REAL_MODE = "real"
SELF_TEST_MODE = "self-test"
SYNTHETIC_MODE = "synthetic"
REAL_COMMAND_TIMEOUT_SECONDS = 4 * 60 * 60
PROCESS_KILL_GRACE_SECONDS = 2.0


class ReproExecError(Exception):
    """A harness or evidence-integrity failure, never a child-command verdict."""


@dataclass(frozen=True)
class CommandSpec:
    name: str
    argv: tuple[str, ...]
    timeout_seconds: float | None = None
    scratch_dir: Path | None = None


def utc_now() -> str:
    # Keep timezone.utc rather than datetime.UTC: the harness interface is a plain
    # `python scripts/repro_exec.py` command and may meet a pre-3.11 system Python.
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")  # noqa: UP017


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def update_tree_digest(digest: Any, path: str, file_sha: str, size: int) -> None:
    digest.update(path.encode("utf-8"))
    digest.update(b"\0")
    digest.update(file_sha.encode("ascii"))
    digest.update(b"\0")
    digest.update(str(size).encode("ascii"))
    digest.update(b"\n")


def hash_tree(base: Path, *, exclude_prefix: str | None = None) -> dict[str, Any]:
    """Hash regular files below one tree in deterministic path order.

    ``exclude_prefix`` is a single relative directory prefix, not a class of
    evidence. The harness uses it only for its active output directory so prior
    execution evidence remains represented in result-tree snapshots.
    """

    if not base.exists():
        return {"present": False, "file_count": 0, "tree_sha256": None, "files": []}
    files: list[dict[str, Any]] = []
    tree_digest = hashlib.sha256()
    for path in sorted(base.rglob("*"), key=lambda p: p.relative_to(base).as_posix()):
        if path.is_symlink() or not path.is_file():
            continue
        relative = path.relative_to(base).as_posix()
        if exclude_prefix and relative.startswith(exclude_prefix.rstrip("/") + "/"):
            continue
        file_sha, size = sha256_file(path)
        files.append({"path": relative, "sha256": file_sha, "size_bytes": size})
        update_tree_digest(tree_digest, relative, file_sha, size)
    return {
        "present": True,
        "file_count": len(files),
        "tree_sha256": tree_digest.hexdigest(),
        "files": files,
    }


def summarize_tree(base: Path) -> dict[str, Any]:
    """Summarize a cache or artifact tree without embedding every file entry."""

    snapshot = hash_tree(base)
    return {
        "present": snapshot["present"],
        "file_count": snapshot["file_count"],
        "regular_file_bytes": sum(item["size_bytes"] for item in snapshot["files"]),
        "tree_sha256": snapshot["tree_sha256"],
    }


def read_non_loopback_net_bytes(proc_net_dev: Path = Path("/proc/net/dev")) -> tuple[int, int] | None:
    """Read host-wide non-loopback interface counters when Linux exposes them."""

    try:
        lines = proc_net_dev.read_text(encoding="ascii").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    rx_total = 0
    tx_total = 0
    found = False
    for line in lines[2:]:
        if ":" not in line:
            continue
        interface, fields_text = line.split(":", 1)
        if interface.strip() == "lo":
            continue
        fields = fields_text.split()
        if len(fields) < 16:
            continue
        try:
            rx_total += int(fields[0])
            tx_total += int(fields[8])
        except ValueError:
            continue
        found = True
    return (rx_total, tx_total) if found else None


def network_record(before: tuple[int, int] | None, after: tuple[int, int] | None) -> dict[str, Any]:
    available = before is not None and after is not None
    if available:
        assert before is not None and after is not None
        before_rx, before_tx = before
        after_rx, after_tx = after
        delta_rx = after_rx - before_rx
        delta_tx = after_tx - before_tx
    else:
        before_rx = before_tx = after_rx = after_tx = delta_rx = delta_tx = None
    return {
        "available": available,
        "source": "/proc/net/dev",
        "scope": NETWORK_SCOPE,
        "before_rx_bytes": before_rx,
        "before_tx_bytes": before_tx,
        "after_rx_bytes": after_rx,
        "after_tx_bytes": after_tx,
        "delta_rx_bytes": delta_rx,
        "delta_tx_bytes": delta_tx,
    }


def parse_cache_observation(value: str) -> tuple[str, Path]:
    label, separator, raw_path = value.partition("=")
    if not separator or not label or not raw_path:
        raise argparse.ArgumentTypeError("cache observations must use LABEL=PATH")
    return label, Path(raw_path).expanduser().resolve()


def harness_facts() -> dict[str, Any]:
    script = Path(__file__).resolve()
    script_sha, script_size = sha256_file(script)
    return {
        "script_path": str(script),
        "script_sha256": script_sha,
        "script_size_bytes": script_size,
        "schema": SCHEMA,
        "operational_boundary": (
            "execution-evidence collection only; no scientific comparison semantics "
            "are changed or judged by this harness"
        ),
        "cache_observation_boundary": CACHE_OBSERVATION_BOUNDARY,
    }


def safe_relative_path(path: str) -> bool:
    parts = Path(path).parts
    return bool(path) and not path.startswith("/") and ".." not in parts


def copy_scratch_bundle(scratch_dir: Path, snapshot: dict[str, Any], out_dir: Path) -> dict[str, Any]:
    """Copy scratch files into content-addressed evidence objects before cleanup."""

    root_name = "scratch-bundle"
    object_root = out_dir / root_name
    object_root.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for item in snapshot["files"]:
        relative = item["path"]
        if not safe_relative_path(relative):
            raise ReproExecError(f"scratch artifact path is unsafe: {relative!r}")
        source = scratch_dir / relative
        if not source.is_file() or source.is_symlink():
            raise ReproExecError(f"scratch artifact vanished or is not a regular file: {relative!r}")
        object_relative = f"{root_name}/{item['sha256']}"
        destination = out_dir / object_relative
        if destination.exists():
            actual_sha, actual_size = sha256_file(destination)
            if actual_sha != item["sha256"] or actual_size != item["size_bytes"]:
                raise ReproExecError(f"content-addressed scratch object collision or corruption: {object_relative}")
        else:
            shutil.copyfile(source, destination)
        entries.append(
            {
                "path": relative,
                "sha256": item["sha256"],
                "size_bytes": item["size_bytes"],
                "object": object_relative,
            }
        )
    return {"format": SCRATCH_BUNDLE_FORMAT, "root": root_name, "files": entries}


def results_exclusion_prefix(cwd: Path, out_dir: Path) -> str | None:
    """Relative prefix for the active output directory inside ``results``."""

    results = (cwd / "results").resolve()
    try:
        relative = out_dir.resolve().relative_to(results)
    except (OSError, ValueError):
        return None
    return relative.as_posix()


def command_output_digest(path: Path, data: bytes) -> dict[str, Any]:
    path.write_bytes(data)
    return {"path": path.name, "sha256": sha256_bytes(data), "size_bytes": len(data)}


def capture_git(cwd: Path) -> dict[str, Any]:
    def git(*args: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True, check=False)

    revision_proc = git("rev-parse", "HEAD")
    status_proc = git("status", "--porcelain=v1")
    if revision_proc.returncode != 0 or status_proc.returncode != 0:
        return {
            "available": False,
            "revision": None,
            "dirty": None,
            "status_porcelain_sha256": None,
            "status_porcelain_size_bytes": None,
        }
    status = status_proc.stdout
    return {
        "available": True,
        "revision": revision_proc.stdout.decode("ascii", errors="replace").strip(),
        "dirty": bool(status),
        "status_porcelain_sha256": sha256_bytes(status),
        "status_porcelain_size_bytes": len(status),
    }


def version_command(argv: list[str]) -> str | None:
    if shutil.which(argv[0]) is None:
        return None
    try:
        proc = subprocess.run(argv, capture_output=True, check=False, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    first_line = proc.stdout.decode("utf-8", errors="replace").splitlines()
    return first_line[0].strip() if first_line else None


def platform_facts() -> dict[str, Any]:
    docker_version = version_command(["docker", "--version"])
    return {
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_count": os.cpu_count(),
        "uv_version": version_command(["uv", "--version"]),
        "docker_present": docker_version is not None,
        "docker_version": docker_version,
    }


def child_usage() -> tuple[float, float, int]:
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime, usage.ru_stime, usage.ru_maxrss


def terminate_process(proc: subprocess.Popen[bytes]) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        proc.kill()


def run_one(spec: CommandSpec, index: int, cwd: Path, out_dir: Path) -> dict[str, Any]:
    prefix = f"{index:02d}-{spec.name.replace(' ', '-')}"
    stdout_path = out_dir / f"{prefix}.stdout.bin"
    stderr_path = out_dir / f"{prefix}.stderr.bin"
    started_at = utc_now()
    started_monotonic = time.monotonic()
    user_before, system_before, _max_rss_before = child_usage()
    proc = subprocess.Popen(
        list(spec.argv),
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        start_new_session=True,
    )
    timed_out = False
    output_complete = True
    try:
        stdout, stderr = proc.communicate(timeout=spec.timeout_seconds)
    except subprocess.TimeoutExpired as first_timeout:
        timed_out = True
        partial_stdout = first_timeout.output or b""
        partial_stderr = first_timeout.stderr or b""

        def merge_captured(first: bytes, second: bytes) -> bytes:
            # CPython may report the same pipe prefix in both TimeoutExpired
            # objects without consuming it. Avoid doubling that prefix while
            # still concatenating implementations that return only new bytes.
            return second if second.startswith(first) else first + second

        terminate_process(proc)
        try:
            rest_stdout, rest_stderr = proc.communicate(timeout=PROCESS_KILL_GRACE_SECONDS)
            stdout = merge_captured(partial_stdout, rest_stdout)
            stderr = merge_captured(partial_stderr, rest_stderr)
        except subprocess.TimeoutExpired as second_timeout:
            # A descendant outside the process group can keep a pipe open after the
            # direct child dies. Preserve the bytes already captured and finish
            # bounded evidence rather than hanging forever on that orphan.
            stdout = merge_captured(partial_stdout, second_timeout.output or b"")
            stderr = merge_captured(partial_stderr, second_timeout.stderr or b"")
            output_complete = False
            for stream in (proc.stdout, proc.stderr):
                if stream is not None:
                    stream.close()
            try:
                proc.wait(timeout=PROCESS_KILL_GRACE_SECONDS)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
    ended_monotonic = time.monotonic()
    ended_at = utc_now()
    user_after, system_after, max_rss_after = child_usage()
    return {
        "index": index,
        "name": spec.name,
        "argv": list(spec.argv),
        "cwd": str(cwd),
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_seconds": ended_monotonic - started_monotonic,
        "exit_code": proc.returncode,
        "timed_out": timed_out,
        "timeout_seconds": spec.timeout_seconds,
        "output_complete": output_complete,
        "stdout": command_output_digest(stdout_path, stdout),
        "stderr": command_output_digest(stderr_path, stderr),
        "resource_usage": {
            "source": (
                "resource.getrusage(RUSAGE_CHILDREN); CPU fields are deltas, max RSS is the post-command high watermark"
            ),
            "user_cpu_seconds": user_after - user_before,
            "system_cpu_seconds": system_after - system_before,
            "max_rss_after": max_rss_after,
            "max_rss_units": "kibibytes" if sys.platform.startswith("linux") else "platform-native",
        },
    }


def real_commands(scratch_dir: Path) -> list[CommandSpec]:
    return [
        CommandSpec("make fetch", ("make", "fetch"), timeout_seconds=REAL_COMMAND_TIMEOUT_SECONDS),
        CommandSpec("make validate", ("make", "validate"), timeout_seconds=REAL_COMMAND_TIMEOUT_SECONDS),
        CommandSpec(
            "make reproduce",
            ("make", "reproduce", f"TMP={scratch_dir}"),
            timeout_seconds=REAL_COMMAND_TIMEOUT_SECONDS,
            scratch_dir=scratch_dir,
        ),
        CommandSpec("make reproduce-v2", ("make", "reproduce-v2"), timeout_seconds=REAL_COMMAND_TIMEOUT_SECONDS),
    ]


def python_command(name: str, code: str, timeout_seconds: float | None = None) -> CommandSpec:
    return CommandSpec(name, (sys.executable, "-c", code), timeout_seconds=timeout_seconds)


def self_test_commands() -> list[CommandSpec]:
    byte_writer = (
        "import os;os.write(1,b'out\\x00\\xff control:\\x1b unicode:\\xce\\xa9\\n');os.write(2,b'err\\xff\\x1b[31m\\n')"
    )
    nonzero = "import os,sys;os.write(2,b'intentional nonzero\\n');sys.exit(7)"
    sleeper = "import time;time.sleep(30)"
    recovery = "import os;os.write(1,b'continued after nonzero and timeout\\n')"
    return [
        python_command("synthetic bytes", byte_writer),
        python_command("synthetic nonzero", nonzero),
        python_command("synthetic timeout", sleeper, timeout_seconds=0.2),
        python_command("synthetic continued", recovery),
    ]


def prepare_out_dir(path: Path) -> None:
    if path.exists() and any(path.iterdir()):
        raise ReproExecError(f"out dir is not empty; refusing to overwrite evidence: {path}")
    path.mkdir(parents=True, exist_ok=True)


def run_harness(
    out_dir: Path,
    commands: list[CommandSpec],
    *,
    cwd: Path = ROOT,
    mode: str = SYNTHETIC_MODE,
    require_git: bool = False,
    cache_roots: list[tuple[str, Path]] | None = None,
) -> dict[str, Any]:
    git_state = capture_git(cwd)
    if require_git and not git_state["available"]:
        raise ReproExecError(f"git revision is unavailable in {cwd}; refusing to collect incomplete evidence")
    prepare_out_dir(out_dir)

    results_exclusion = results_exclusion_prefix(cwd, out_dir)
    initial_artifacts = hash_tree(cwd / "results", exclude_prefix=results_exclusion)
    cache_state = [
        {"label": label, "path": str(path), "snapshot": summarize_tree(path)} for label, path in (cache_roots or [])
    ]
    entries: list[dict[str, Any]] = []
    for index, spec in enumerate(commands, start=1):
        net_before = read_non_loopback_net_bytes()
        entry = run_one(spec, index, cwd, out_dir)
        net_after = read_non_loopback_net_bytes()
        cache_observations: list[dict[str, Any]] = []
        for cache in cache_state:
            after = summarize_tree(Path(cache["path"]))
            cache_observations.append(
                {
                    "label": cache["label"],
                    "path": cache["path"],
                    "before": cache["snapshot"],
                    "after": after,
                }
            )
            cache["snapshot"] = after
        entry["network_bytes"] = network_record(net_before, net_after)
        entry["cache_observations"] = cache_observations
        artifacts: dict[str, Any] = {"results": hash_tree(cwd / "results", exclude_prefix=results_exclusion)}
        entry["scratch_bundle"] = None
        if spec.scratch_dir is not None:
            artifacts["scratch"] = hash_tree(spec.scratch_dir)
            entry["scratch_bundle"] = copy_scratch_bundle(spec.scratch_dir, artifacts["scratch"], out_dir)
        entry["artifacts_after"] = artifacts
        entries.append(entry)

    manifest = {
        "schema": SCHEMA,
        "mode": mode,
        "created_at": utc_now(),
        "git": git_state,
        "platform": platform_facts(),
        "harness": harness_facts(),
        "initial_artifacts": {"results": initial_artifacts},
        "commands": entries,
        "harness_exit_meaning": (
            "zero means evidence collection completed; inspect commands[].exit_code for child verdicts"
        ),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return manifest


def valid_hex(value: Any, length: int = 64) -> bool:
    return isinstance(value, str) and len(value) == length and all(c in "0123456789abcdef" for c in value)


def parse_timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo is not None else None


def artifact_entries_digest(files: list[dict[str, Any]]) -> str:
    digest = hashlib.sha256()
    for item in files:
        update_tree_digest(digest, item["path"], item["sha256"], item["size_bytes"])
    return digest.hexdigest()


def check_exact_keys(record: dict[str, Any], expected: set[str], label: str, errors: list[str]) -> bool:
    keys = set(record)
    if keys != expected:
        errors.append(
            f"{label}: keys differ from schema: missing {sorted(expected - keys)}, extra {sorted(keys - expected)}"
        )
        return False
    return True


def check_git_state(record: Any, errors: list[str]) -> None:
    expected = {"available", "revision", "dirty", "status_porcelain_sha256", "status_porcelain_size_bytes"}
    if not isinstance(record, dict) or not check_exact_keys(record, expected, "git", errors):
        errors.append("git state is missing or malformed")
        return
    if not isinstance(record["available"], bool):
        errors.append("git availability is not boolean")
        return
    if record["available"]:
        revision = record["revision"]
        if not (valid_hex(revision, 40) or valid_hex(revision, 64)):
            errors.append("git revision is missing or malformed")
        if not isinstance(record["dirty"], bool):
            errors.append("git dirty state is not boolean")
        if not valid_hex(record["status_porcelain_sha256"]):
            errors.append("git status digest is malformed")
        if not isinstance(record["status_porcelain_size_bytes"], int) or record["status_porcelain_size_bytes"] < 0:
            errors.append("git status size is malformed")
    elif any(record[key] is not None for key in expected - {"available"}):
        errors.append("unavailable git state carries non-null fields")


def check_platform_facts(record: Any, errors: list[str]) -> None:
    expected = {
        "python_version",
        "python_implementation",
        "platform",
        "machine",
        "cpu_count",
        "uv_version",
        "docker_present",
        "docker_version",
    }
    if not isinstance(record, dict) or not check_exact_keys(record, expected, "platform", errors):
        errors.append("platform facts are missing or malformed")
        return
    for key in ("python_version", "python_implementation", "platform", "machine"):
        if not isinstance(record[key], str) or not record[key]:
            errors.append(f"platform fact {key} is missing or malformed")
    if record["cpu_count"] is not None and (not isinstance(record["cpu_count"], int) or record["cpu_count"] < 1):
        errors.append("platform cpu_count is malformed")
    for key in ("uv_version", "docker_version"):
        if record[key] is not None and not isinstance(record[key], str):
            errors.append(f"platform fact {key} is malformed")
    if not isinstance(record["docker_present"], bool):
        errors.append("platform docker_present is not boolean")
    elif record["docker_present"] != (record["docker_version"] is not None):
        errors.append("platform docker presence and version are inconsistent")


def check_resource_usage(record: Any, label: str, errors: list[str]) -> None:
    expected = {"source", "user_cpu_seconds", "system_cpu_seconds", "max_rss_after", "max_rss_units"}
    if not isinstance(record, dict) or not check_exact_keys(record, expected, f"{label} resource usage", errors):
        errors.append(f"{label}: resource usage is missing or malformed")
        return
    if not isinstance(record["source"], str) or not record["source"]:
        errors.append(f"{label}: resource usage source is malformed")
    for key in ("user_cpu_seconds", "system_cpu_seconds"):
        if not isinstance(record[key], int | float) or record[key] < 0:
            errors.append(f"{label}: resource usage {key} is malformed")
    if not isinstance(record["max_rss_after"], int) or record["max_rss_after"] < 0:
        errors.append(f"{label}: resource usage max_rss_after is malformed")
    if not isinstance(record["max_rss_units"], str) or not record["max_rss_units"]:
        errors.append(f"{label}: resource usage max_rss_units is malformed")


def check_log(manifest_dir: Path, record: Any, label: str, errors: list[str]) -> None:
    if not isinstance(record, dict):
        errors.append(f"{label}: log record is not an object")
        return
    if not check_exact_keys(record, {"path", "sha256", "size_bytes"}, label, errors):
        return
    name = record.get("path")
    if not isinstance(name, str) or Path(name).name != name:
        errors.append(f"{label}: log path is missing, absolute, or contains a directory")
        return
    path = manifest_dir / name
    if not path.is_file():
        errors.append(f"{label}: missing log file {name}")
        return
    expected_size = record.get("size_bytes")
    expected_sha = record.get("sha256")
    if not isinstance(expected_size, int) or expected_size < 0 or not valid_hex(expected_sha):
        errors.append(f"{label}: invalid recorded size or sha256")
        return
    actual_sha, actual_size = sha256_file(path)
    if actual_size != expected_size:
        errors.append(f"{label}: size mismatch for {name}: manifest {expected_size}, file {actual_size}")
    if actual_sha != expected_sha:
        errors.append(f"{label}: sha256 mismatch for {name}")


def check_artifact_snapshot(snapshot: Any, label: str, errors: list[str]) -> None:
    expected = {"present", "file_count", "tree_sha256", "files"}
    if not isinstance(snapshot, dict) or not check_exact_keys(snapshot, expected, label, errors):
        errors.append(f"{label}: malformed artifact snapshot")
        return
    if not isinstance(snapshot["present"], bool):
        errors.append(f"{label}: artifact present flag is not boolean")
        return
    files = snapshot["files"]
    if not isinstance(files, list) or snapshot["file_count"] != len(files):
        errors.append(f"{label}: artifact file count is inconsistent")
        return
    if not snapshot["present"]:
        if files or snapshot["file_count"] != 0 or snapshot["tree_sha256"] is not None:
            errors.append(f"{label}: absent artifact tree carries files or a digest")
        return
    if not valid_hex(snapshot["tree_sha256"]):
        errors.append(f"{label}: artifact tree digest is malformed")
        return
    seen: set[str] = set()
    entries_valid = True
    for item in files:
        if not isinstance(item, dict) or not check_exact_keys(item, {"path", "sha256", "size_bytes"}, label, errors):
            errors.append(f"{label}: artifact entry is not a schema-conformant object")
            entries_valid = False
            continue
        path = item["path"]
        if not isinstance(path, str) or path.startswith("/") or ".." in Path(path).parts or path in seen:
            errors.append(f"{label}: unsafe or duplicate artifact path")
            entries_valid = False
            continue
        seen.add(path)
        if not valid_hex(item["sha256"]) or not isinstance(item["size_bytes"], int) or item["size_bytes"] < 0:
            errors.append(f"{label}: malformed artifact digest for {path}")
            entries_valid = False
    if entries_valid and artifact_entries_digest(files) != snapshot["tree_sha256"]:
        errors.append(f"{label}: artifact tree digest does not match its file entries")


def check_tree_summary(record: Any, label: str, errors: list[str]) -> None:
    expected = {"present", "file_count", "regular_file_bytes", "tree_sha256"}
    if not isinstance(record, dict) or not check_exact_keys(record, expected, label, errors):
        errors.append(f"{label}: malformed tree summary")
        return
    if not isinstance(record["present"], bool):
        errors.append(f"{label}: present flag is not boolean")
        return
    for key in ("file_count", "regular_file_bytes"):
        if not isinstance(record[key], int) or record[key] < 0:
            errors.append(f"{label}: {key} is malformed")
    if record["present"]:
        if not valid_hex(record["tree_sha256"]):
            errors.append(f"{label}: tree digest is malformed")
    elif record["file_count"] != 0 or record["regular_file_bytes"] != 0 or record["tree_sha256"] is not None:
        errors.append(f"{label}: absent tree carries files, bytes, or a digest")


def check_harness_facts(record: Any, errors: list[str]) -> None:
    expected = {
        "script_path",
        "script_sha256",
        "script_size_bytes",
        "schema",
        "operational_boundary",
        "cache_observation_boundary",
    }
    if not isinstance(record, dict) or not check_exact_keys(record, expected, "harness", errors):
        errors.append("harness facts are missing or malformed")
        return
    if not isinstance(record["script_path"], str) or not record["script_path"]:
        errors.append("harness script path is missing or malformed")
    if not valid_hex(record["script_sha256"]):
        errors.append("harness script sha256 is malformed")
    if not isinstance(record["script_size_bytes"], int) or record["script_size_bytes"] < 0:
        errors.append("harness script size is malformed")
    if record["schema"] != SCHEMA:
        errors.append("harness schema does not match the v2 manifest schema")
    for key in ("operational_boundary", "cache_observation_boundary"):
        if not isinstance(record[key], str) or not record[key]:
            errors.append(f"harness {key} is missing or malformed")


def check_network_bytes(record: Any, label: str, errors: list[str]) -> None:
    expected = {
        "available",
        "source",
        "scope",
        "before_rx_bytes",
        "before_tx_bytes",
        "after_rx_bytes",
        "after_tx_bytes",
        "delta_rx_bytes",
        "delta_tx_bytes",
    }
    if not isinstance(record, dict) or not check_exact_keys(record, expected, f"{label} network bytes", errors):
        errors.append(f"{label}: network byte record is missing or malformed")
        return
    if not isinstance(record["available"], bool):
        errors.append(f"{label}: network availability is not boolean")
        return
    for key in ("source", "scope"):
        if not isinstance(record[key], str) or not record[key]:
            errors.append(f"{label}: network {key} is missing or malformed")
    edge_keys = ("before_rx_bytes", "before_tx_bytes", "after_rx_bytes", "after_tx_bytes")
    delta_keys = ("delta_rx_bytes", "delta_tx_bytes")
    if record["available"]:
        if any(not isinstance(record[key], int) or record[key] < 0 for key in edge_keys):
            errors.append(f"{label}: available network edge counters are malformed")
            return
        if any(not isinstance(record[key], int) for key in delta_keys):
            errors.append(f"{label}: available network deltas are malformed")
            return
        if record["delta_rx_bytes"] != record["after_rx_bytes"] - record["before_rx_bytes"]:
            errors.append(f"{label}: network receive delta is inconsistent")
        if record["delta_tx_bytes"] != record["after_tx_bytes"] - record["before_tx_bytes"]:
            errors.append(f"{label}: network transmit delta is inconsistent")
    elif any(record[key] is not None for key in edge_keys + delta_keys):
        errors.append(f"{label}: unavailable network record carries byte counters")


def check_cache_observations(record: Any, label: str, errors: list[str]) -> None:
    if not isinstance(record, list):
        errors.append(f"{label}: cache observations are missing or not a list")
        return
    labels: set[str] = set()
    for index, item in enumerate(record, start=1):
        item_label = f"{label} cache observation {index}"
        if not isinstance(item, dict) or not check_exact_keys(
            item, {"label", "path", "before", "after"}, item_label, errors
        ):
            errors.append(f"{item_label}: malformed cache observation")
            continue
        if not isinstance(item["label"], str) or not item["label"] or item["label"] in labels:
            errors.append(f"{item_label}: missing or duplicate label")
        else:
            labels.add(item["label"])
        if not isinstance(item["path"], str) or not item["path"]:
            errors.append(f"{item_label}: path is missing or malformed")
        check_tree_summary(item.get("before"), f"{item_label} before", errors)
        check_tree_summary(item.get("after"), f"{item_label} after", errors)


def check_scratch_bundle(manifest_dir: Path, record: Any, label: str, errors: list[str]) -> None:
    if record is None:
        return
    if not isinstance(record, dict) or not check_exact_keys(
        record, {"format", "root", "files"}, f"{label} scratch bundle", errors
    ):
        errors.append(f"{label}: scratch bundle is malformed")
        return
    if record["format"] != SCRATCH_BUNDLE_FORMAT:
        errors.append(f"{label}: scratch bundle format is unsupported")
    root = record["root"]
    if not isinstance(root, str) or not safe_relative_path(root) or Path(root).name != root:
        errors.append(f"{label}: scratch bundle root is unsafe or malformed")
        return
    files = record["files"]
    if not isinstance(files, list):
        errors.append(f"{label}: scratch bundle files are not a list")
        return
    seen_paths: set[str] = set()
    seen_objects: set[str] = set()
    for index, item in enumerate(files, start=1):
        item_label = f"{label} scratch bundle file {index}"
        if not isinstance(item, dict) or not check_exact_keys(
            item, {"path", "sha256", "size_bytes", "object"}, item_label, errors
        ):
            errors.append(f"{item_label}: malformed scratch bundle entry")
            continue
        original = item["path"]
        obj = item["object"]
        if (
            not isinstance(original, str)
            or not safe_relative_path(original)
            or original in seen_paths
            or not isinstance(obj, str)
            or not safe_relative_path(obj)
            or obj in seen_objects
        ):
            errors.append(f"{item_label}: unsafe or duplicate path/object")
            continue
        seen_paths.add(original)
        seen_objects.add(obj)
        if not valid_hex(item["sha256"]) or not isinstance(item["size_bytes"], int) or item["size_bytes"] < 0:
            errors.append(f"{item_label}: malformed content digest or size")
            continue
        if obj != f"{root}/{item['sha256']}":
            errors.append(f"{item_label}: object path is not the content address")
            continue
        object_path = manifest_dir / obj
        if not object_path.is_file() or object_path.is_symlink():
            errors.append(f"{item_label}: missing content-addressed object")
            continue
        actual_sha, actual_size = sha256_file(object_path)
        if actual_sha != item["sha256"]:
            errors.append(f"{item_label}: object sha256 mismatch")
        if actual_size != item["size_bytes"]:
            errors.append(f"{item_label}: object size mismatch")


def check_manifest(path: Path) -> list[str]:
    errors: list[str] = []
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return [f"cannot read manifest: {exc}"]
    try:
        manifest = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return [f"manifest is not complete valid JSON: {exc}"]
    if not isinstance(manifest, dict):
        return ["manifest root is not an object"]
    schema = manifest.get("schema")
    expected_top_level = {
        "schema",
        "mode",
        "created_at",
        "git",
        "platform",
        "initial_artifacts",
        "commands",
        "harness_exit_meaning",
    }
    if schema == SCHEMA:
        expected_top_level |= {"harness"}
    elif schema != SCHEMA_V1:
        errors.append("schema is missing or unsupported")
    check_exact_keys(manifest, expected_top_level, "manifest", errors)
    if parse_timestamp(manifest.get("created_at")) is None:
        errors.append("created_at is missing, naive, or malformed")
    check_git_state(manifest.get("git"), errors)
    check_platform_facts(manifest.get("platform"), errors)
    if schema == SCHEMA:
        check_harness_facts(manifest.get("harness"), errors)
    if not isinstance(manifest.get("harness_exit_meaning"), str):
        errors.append("harness exit meaning is missing or malformed")
    if "environment" in manifest or "env" in manifest:
        errors.append("manifest must not contain a process-environment capture")
    mode = manifest.get("mode")
    if mode not in {REAL_MODE, SELF_TEST_MODE, SYNTHETIC_MODE}:
        errors.append("mode is missing or unsupported")
    commands = manifest.get("commands")
    if not isinstance(commands, list) or not commands:
        errors.append("commands is missing or empty")
        return errors

    log_names: set[str] = set()
    for expected_index, entry in enumerate(commands, start=1):
        label = f"command {expected_index}"
        if not isinstance(entry, dict):
            errors.append(f"{label}: entry is not an object")
            continue
        expected_command_keys = {
            "index",
            "name",
            "argv",
            "cwd",
            "started_at",
            "ended_at",
            "duration_seconds",
            "exit_code",
            "timed_out",
            "timeout_seconds",
            "output_complete",
            "stdout",
            "stderr",
            "resource_usage",
            "artifacts_after",
        }
        if schema == SCHEMA:
            expected_command_keys |= {"network_bytes", "cache_observations", "scratch_bundle"}
        check_exact_keys(entry, expected_command_keys, label, errors)
        if entry.get("index") != expected_index:
            errors.append(f"{label}: index is not consecutive")
        if not isinstance(entry.get("name"), str) or not entry["name"]:
            errors.append(f"{label}: name is missing or malformed")
        if not isinstance(entry.get("cwd"), str) or not entry["cwd"]:
            errors.append(f"{label}: cwd is missing or malformed")
        started = parse_timestamp(entry.get("started_at"))
        ended = parse_timestamp(entry.get("ended_at"))
        if started is None or ended is None:
            errors.append(f"{label}: start/end timestamp is missing, naive, or malformed")
        elif started > ended:
            errors.append(f"{label}: start timestamp is after end timestamp")
        if not isinstance(entry.get("argv"), list) or not all(isinstance(part, str) for part in entry["argv"]):
            errors.append(f"{label}: argv is malformed")
        if not isinstance(entry.get("exit_code"), int):
            errors.append(f"{label}: exit code is missing or not an integer")
        if not isinstance(entry.get("timed_out"), bool):
            errors.append(f"{label}: timed_out is missing or not boolean")
        timeout_seconds = entry.get("timeout_seconds")
        if timeout_seconds is not None and (not isinstance(timeout_seconds, int | float) or timeout_seconds <= 0):
            errors.append(f"{label}: timeout_seconds is neither null nor positive")
        if not isinstance(entry.get("output_complete"), bool):
            errors.append(f"{label}: output_complete is missing or not boolean")
        if not isinstance(entry.get("duration_seconds"), int | float) or entry["duration_seconds"] < 0:
            errors.append(f"{label}: duration is missing or negative")
        check_resource_usage(entry.get("resource_usage"), label, errors)
        if schema == SCHEMA:
            check_network_bytes(entry.get("network_bytes"), label, errors)
            check_cache_observations(entry.get("cache_observations"), label, errors)
            check_scratch_bundle(path.parent, entry.get("scratch_bundle"), label, errors)
        for stream in ("stdout", "stderr"):
            record = entry.get(stream)
            if isinstance(record, dict) and isinstance(record.get("path"), str):
                if record["path"] in log_names:
                    errors.append(f"{label}: duplicate log path {record['path']}")
                log_names.add(record["path"])
            check_log(path.parent, record, f"{label} {stream}", errors)
        artifacts = entry.get("artifacts_after")
        if not isinstance(artifacts, dict) or "results" not in artifacts:
            errors.append(f"{label}: missing results artifact snapshot")
        else:
            unexpected_scopes = set(artifacts) - {"results", "scratch"}
            if unexpected_scopes:
                errors.append(f"{label}: unexpected artifact scopes {sorted(unexpected_scopes)}")
            for scope, snapshot in artifacts.items():
                if scope in {"results", "scratch"}:
                    check_artifact_snapshot(snapshot, f"{label} artifacts {scope}", errors)

    initial = manifest.get("initial_artifacts")
    if not isinstance(initial, dict) or set(initial) != {"results"}:
        errors.append("initial results artifact snapshot is missing or has unexpected scopes")
    else:
        check_artifact_snapshot(initial["results"], "initial results", errors)

    if mode == REAL_MODE:
        expected = [("make", "fetch"), ("make", "validate"), ("make", "reproduce"), ("make", "reproduce-v2")]
        expected_names = ["make fetch", "make validate", "make reproduce", "make reproduce-v2"]
        if len(commands) != len(expected):
            errors.append("real mode does not have exactly four commands")
        else:
            for index, (entry, prefix) in enumerate(zip(commands, expected, strict=True), start=1):
                argv = entry.get("argv") if isinstance(entry, dict) else None
                if not isinstance(argv, list) or tuple(argv[:2]) != prefix:
                    errors.append(f"real command {index} is out of order or malformed")
                elif prefix == ("make", "reproduce"):
                    if len(argv) != 3 or not argv[2].startswith("TMP=") or argv[2] == "TMP=":
                        errors.append("real reproduce command lacks an explicit nonempty TMP directory")
                elif len(argv) != 2:
                    errors.append(f"real command {index} has extra or missing argv entries")
                if not isinstance(entry, dict) or entry.get("name") != expected_names[index - 1]:
                    errors.append(f"real command {index} name is out of order or malformed")
                if isinstance(entry, dict) and entry.get("timeout_seconds") != REAL_COMMAND_TIMEOUT_SECONDS:
                    errors.append(f"real command {index} does not record the frozen timeout")
    return errors


def run_cli(args: argparse.Namespace) -> int:
    out_dir = Path(args.out_dir)
    cwd = Path(args.cwd).resolve()
    cache_roots = getattr(args, "cache_roots", [])
    try:
        if args.self_test:
            manifest = run_harness(out_dir, self_test_commands(), cwd=cwd, mode=SELF_TEST_MODE, cache_roots=cache_roots)
        else:
            with tempfile.TemporaryDirectory(prefix="assay-repro-exec-") as scratch:
                manifest = run_harness(
                    out_dir,
                    real_commands(Path(scratch)),
                    cwd=cwd,
                    mode=REAL_MODE,
                    require_git=True,
                    cache_roots=cache_roots,
                )
    except (OSError, ReproExecError) as exc:
        print(f"repro-exec: evidence collection failed before completion: {exc}", file=sys.stderr)
        return 2
    nonzero = [entry["index"] for entry in manifest["commands"] if entry["exit_code"] != 0]
    timed_out = [entry["index"] for entry in manifest["commands"] if entry["timed_out"]]
    print(f"repro-exec: evidence written to {out_dir / 'manifest.json'}")
    print(f"repro-exec: nonzero child exit codes at command indices {nonzero or 'none'}")
    print(f"repro-exec: timed-out child commands at indices {timed_out or 'none'}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out-dir", help="write a new execution-evidence directory")
    parser.add_argument("--check", help="verify a manifest and its raw logs fail-closed")
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="run synthetic fast commands instead of the real corpus",
    )
    parser.add_argument(
        "--cwd",
        default=str(ROOT),
        help="repository working tree to execute in (default: the tree containing this script)",
    )
    parser.add_argument(
        "--observe-cache",
        action="append",
        default=[],
        metavar="LABEL=PATH",
        help="hash and size an explicitly controlled cache root before and after each child command",
    )
    args = parser.parse_args(argv)
    if bool(args.out_dir) == bool(args.check):
        parser.error("exactly one of --out-dir or --check is required")
    try:
        args.cache_roots = [parse_cache_observation(value) for value in args.observe_cache]
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))
    labels = [label for label, _path in args.cache_roots]
    if len(labels) != len(set(labels)):
        parser.error("cache observation labels must be unique")
    if args.check:
        errors = check_manifest(Path(args.check))
        if errors:
            for error in errors:
                print(f"repro-exec check failed: {error}", file=sys.stderr)
            return 1
        print("repro-exec check passed")
        return 0
    return run_cli(args)


if __name__ == "__main__":
    raise SystemExit(main())
