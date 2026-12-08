"""Regression gates for CLI/machine-output/provenance correctness.

These are deliberately operational tests, not a scientific validation claim:
they pin exact output boundaries and metadata fields that a consumer of the
artifact can check.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import assay.cli as cli
from assay import audit
from assay.card import to_markdown
from assay.card.web import card as web_card
from assay.fixtures import build
from assay.runner import AuditReport
from assay.types import DefectClass, Finding, ProbeResult, ProbeStatus, Severity

ROOT = Path(__file__).resolve().parents[1]
IN_BAND = {"solve_rates": {"t1": 0.4, "t2": 0.5, "t3": 0.6}}
POLICIES = ("unverified", "defect", "critical")


def _script(name: str):
    spec = importlib.util.spec_from_file_location(
        f"_correctness_{name}", ROOT / "scripts" / f"{name}.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report(*results: ProbeResult) -> AuditReport:
    return AuditReport("t/env", "t", "0", list(results))


def _ok() -> ProbeResult:
    return ProbeResult("f", "ok", ProbeStatus.PASS)


def _na() -> ProbeResult:
    return ProbeResult("f", "na", ProbeStatus.NOT_APPLICABLE, reason="no input")


def _err() -> ProbeResult:
    return ProbeResult("f", "err", ProbeStatus.ERROR, reason="raised")


def _defect(severity: Severity) -> ProbeResult:
    finding = Finding(DefectClass.GOLD_FAILS, severity, None)
    return ProbeResult("f", "bad", ProbeStatus.DEFECT, findings=[finding])


VERDICTS = {
    "VALID": _report(_ok()),
    "UNVERIFIED": _report(_ok(), _na()),
    "DEFECTIVE": _report(_ok(), _defect(Severity.HIGH)),
    "INVALID": _report(_ok(), _defect(Severity.CRITICAL)),
    "INCONCLUSIVE": _report(_ok(), _err()),
}


@pytest.mark.parametrize("verdict", sorted(VERDICTS))
@pytest.mark.parametrize("policy", POLICIES)
def test_every_card_exit_code_is_the_gate_policy_result(verdict, policy):
    """The card renders the same function the process returns; no parallel rule."""
    report = VERDICTS[verdict]
    assert report.verdict == verdict
    card = to_markdown(report, gate_policy=policy)
    assert f"| Gate policy | `{policy}` |" in card
    assert f"| Exit code | `{report.exit_code_for(policy)}` |" in card


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("use_json", [False, True])
@pytest.mark.parametrize("use_card", [False, True])
def test_cli_gate_card_and_stdout_boundaries_agree(
    monkeypatch, capsys, tmp_path, policy, use_json, use_card
):
    """Every policy x output combination: the process, JSON and card carry one decision."""
    report = _report(_ok(), _na())  # UNVERIFIED: the policies meaningfully differ
    monkeypatch.setattr(cli, "audit", lambda adapter, ctx=None, command=None: report)
    card = tmp_path / "card.md"
    argv = ["audit", "fixture/healthy", "--yes", "--fail-on", policy]
    if use_json:
        argv.append("--json")
    if use_card:
        argv += ["--card", str(card)]

    rc = cli.main(argv)
    captured = capsys.readouterr()
    want = report.exit_code_for(policy)
    assert rc == want

    if use_json:
        assert captured.out.startswith("{")
        assert captured.out.endswith("}\n")
        payload = json.loads(captured.out)  # exact stdout is one valid JSON document
        assert payload["gate"] == report.gate(policy)
        assert payload["gate"]["exit_code"] == rc
    else:
        assert "verdict: UNVERIFIED" in captured.out
        assert not captured.out.startswith("{")

    assert "wrote " not in captured.out
    if use_card:
        assert f"wrote {card}" in captured.err
        text = card.read_text()
        assert f"| Gate policy | `{policy}` |" in text
        assert f"| Exit code | `{rc}` |" in text
    else:
        assert "wrote " not in captured.err


def test_noise_printed_during_audit_cannot_contaminate_json_stdout(
    monkeypatch, capsys, tmp_path
):
    """Discovery, adapter construction, probes and audited code cannot own stdout."""
    report = _report(_ok(), _na())

    def noisy_factory():
        print("noise while constructing the adapter")
        return object()

    def noisy_entries():
        print("noise while discovering the corpus")
        return [("fixture/healthy", noisy_factory, frozenset())]

    def noisy_audit(adapter, ctx=None, command=None):
        print("noise from code being audited")
        return report

    monkeypatch.setattr(cli, "entries", noisy_entries)
    monkeypatch.setattr(cli, "audit", noisy_audit)
    card = tmp_path / "card.md"
    rc = cli.main(
        [
            "audit",
            "fixture/healthy",
            "--yes",
            "--json",
            "--card",
            str(card),
            "--fail-on",
            "defect",
        ]
    )
    captured = capsys.readouterr()
    assert rc == 0
    payload = json.loads(captured.out)
    assert payload["gate"]["exit_code"] == 0
    assert "noise" not in captured.out
    assert "noise while discovering the corpus" in captured.err
    assert "noise while constructing the adapter" in captured.err
    assert "noise from code being audited" in captured.err
    assert f"wrote {card}" in captured.err


def test_fd_level_noise_during_audit_cannot_contaminate_json_stdout(
    monkeypatch, capfd, tmp_path
):
    """Stronger adversarial case: audited code writes directly to file descriptor 1."""
    report = _report(_ok(), _na())

    def noisy_audit(adapter, ctx=None, command=None):
        os.write(1, b"fd-level noise from code being audited\n")
        return report

    monkeypatch.setattr(cli, "audit", noisy_audit)
    card = tmp_path / "card.md"
    rc = cli.main(
        [
            "audit",
            "fixture/healthy",
            "--yes",
            "--json",
            "--card",
            str(card),
            "--fail-on",
            "defect",
        ]
    )
    captured = capfd.readouterr()
    assert rc == 0
    payload = json.loads(captured.out)
    assert payload["gate"]["exit_code"] == 0
    assert "fd-level noise" not in captured.out
    assert "fd-level noise from code being audited" in captured.err
    assert f"wrote {card}" in captured.err


def test_a_card_write_failure_fails_closed_with_empty_machine_stdout(
    monkeypatch, capsys, tmp_path
):
    """If the side artifact cannot be written, `--json` must not become a partial answer."""
    report = _report(_ok(), _na())
    monkeypatch.setattr(cli, "audit", lambda adapter, ctx=None, command=None: report)
    rc = cli.main(
        [
            "audit",
            "fixture/healthy",
            "--yes",
            "--json",
            "--card",
            str(tmp_path),  # a directory: write_text raises IsADirectoryError
        ]
    )
    captured = capsys.readouterr()
    assert rc == 2
    assert captured.out == ""
    assert "could not write Environment Card" in captured.err


def test_generated_report_json_and_card_carry_exact_provenance():
    report = audit(build("healthy"), IN_BAND)
    payload = json.loads(report.to_json(gate_policy="critical"))
    assert payload["gate"]["exit_code"] == report.exit_code_for("critical")

    prov = payload["artifact_provenance"]
    assert prov["schema_version"] == 1
    assert prov["harness"]["name"] == "assay.runner.audit"
    version = prov["harness"]["assay_distribution_version"]
    if isinstance(version, dict):
        assert version["value"] is None and version["unavailable"]
    else:
        assert re.fullmatch(r"\d+\.\d+\.\d+", version)

    revision = prov["assay_revision"]
    assert re.fullmatch(r"[0-9a-f]{40}", revision["commit"])
    assert isinstance(revision["dirty"], bool)
    assert prov["runtime"]["python_implementation"]
    assert prov["runtime"]["python_version"]
    assert prov["runtime"]["platform"]

    started = datetime.fromisoformat(prov["timestamps"]["started_at"])
    finished = datetime.fromisoformat(prov["timestamps"]["finished_at"])
    assert started <= finished
    effort = prov["effort"]
    assert isinstance(effort["wall_clock_ns"], int) and effort["wall_clock_ns"] >= 0
    assert effort["wall_clock_seconds"] == pytest.approx(effort["wall_clock_ns"] / 1e9)
    assert "assay.runner.audit" in effort["scope"]

    card = to_markdown(report, gate_policy="critical")
    assert "## Artifact provenance" in card
    assert f"| Commit | `{revision['commit']}` |" in card
    assert "| Gate policy | `critical` |" in card
    assert "Measured effort" in card

    fragment = web_card(report, gate_policy="critical")
    assert "under gate policy <code>critical</code>" in fragment
    assert f"Exit code <code>{report.exit_code_for('critical')}</code>" in fragment


def test_provenance_and_gate_metadata_do_not_contaminate_the_evidence_digest():
    report = audit(build("healthy"), IN_BAND)
    digests = {
        policy: report.to_dict(gate_policy=policy)["content_digest"] for policy in POLICIES
    }
    assert len(set(digests.values())) == 1

    # Same environment evidence at a different time is the same content digest.
    # Only the artifact stamp moves.
    later = audit(build("healthy"), IN_BAND)
    assert later.to_dict()["content_digest"] == digests["unverified"]
    assert later.to_dict()["artifact_provenance"] != report.to_dict()["artifact_provenance"]


def test_provenance_never_turns_an_unusable_git_into_a_false_clean_tree(monkeypatch):
    import assay.runconfig as runconfig

    def no_processes(*args, **kwargs):
        raise NotImplementedError("processes are unavailable in this runtime")

    monkeypatch.setattr(runconfig.subprocess, "run", no_processes)
    prov = runconfig.artifact_provenance(harness="embedded-test", effort_scope="no work")
    revision = prov["assay_revision"]
    assert revision["value"] is None
    assert "git not usable" in revision["unavailable"]
    assert "dirty" not in revision, "unknown dirtiness must not be written as false"


def test_hand_built_reports_state_missing_provenance_instead_of_faking_it():
    payload = _report(_ok()).to_dict()
    prov = payload["artifact_provenance"]
    assert prov["value"] is None
    assert "not produced by assay.runner.audit" in prov["unavailable"]
    card = to_markdown(_report(_ok()))
    assert "**Unavailable:**" in card


def test_full_run_output_is_stamped_with_provenance_and_measured_effort(tmp_path):
    out = tmp_path / "full_run.json"
    env = dict(os.environ, ASSAY_APPROVE_ALL="correctness regression test")
    proc = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "full_run.py"),
            "--only",
            "fixture",
            "--allow-reduced",
            "--out",
            str(out),
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    payload = json.loads(out.read_text())
    prov = payload["artifact_provenance"]
    assert prov["harness"]["name"] == "scripts/full_run.py"
    assert re.fullmatch(r"[0-9a-f]{40}", prov["assay_revision"]["commit"])
    assert isinstance(prov["assay_revision"]["dirty"], bool)
    assert prov["runtime"]["platform"]
    assert datetime.fromisoformat(prov["timestamps"]["started_at"]) <= datetime.fromisoformat(
        prov["timestamps"]["finished_at"]
    )
    assert isinstance(prov["effort"]["wall_clock_ns"], int)
    assert prov["effort"]["wall_clock_ns"] > 0
    assert "JSON serialisation" in prov["effort"]["scope"]
    assert prov["command"][0] == str(ROOT / "scripts" / "full_run.py") or prov["command"][0].endswith(
        "full_run.py"
    )


def test_merge_changelog_orders_fragments_numerically(tmp_path):
    module = _script("merge_changelog")
    fragments = tmp_path / "fragments"
    fragments.mkdir()
    for name in ("100-later.md", "10-middle.md", "2-first.md"):
        (fragments / name).write_text(f"row {name}\n")
    current = f"head\n\n{module.MARKER}\n"
    merged = module.merged_text(current, fragments)
    assert merged.index("2-first.md") < merged.index("10-middle.md") < merged.index("100-later.md")


def test_merge_changelog_check_passes_on_the_current_tree():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "merge_changelog.py"), "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "up to date" in proc.stdout


def test_live_operational_docs_do_not_deny_completed_disclosure_or_heldout_status():
    readme = (ROOT / "README.md").read_text()
    assert "## Two real defects, fixed upstream after disclosure" in readme
    assert "## Two real defects, in software shipping today" not in readme

    disclosures = (ROOT / "docs" / "disclosures" / "README.md").read_text()
    assert "both filed 2026-08-31" in disclosures
    assert "both issues were closed by upstream fixes" in disclosures
    assert "Still not sent" not in disclosures
    assert "Nothing has been submitted" not in disclosures

    paper = (ROOT / "paper" / "assay.tex").read_text()
    assert "with no post-freeze held-out test set." not in paper
    assert "primary corpus analysis" in paper
    assert "not yet frozen or run." not in paper
    assert "subsequent frozen held-out measurements" in paper
    assert "then-current releases of shipping software" in paper

    reproduction = (ROOT / "docs" / "REPRODUCTION.md").read_text()
    assert "pinned vulnerable versions" in reproduction
    assert "artifact_provenance" in reproduction

    for_agents = (ROOT / "docs" / "FOR_AGENTS.md").read_text()
    assert "then-current defects" in for_agents
    assert "not a claim that the current releases remain defective" in for_agents


def _attack_adapter_program(kind: str, card: Path | None) -> str:
    card_lines = ""
    if card is not None:
        card_lines = f"sys.argv += ['--card', {str(card)!r}]\n"
    return f"""
import atexit, math, os, sys, threading, time
from assay.adapter import BaseAdapter
from assay.corpus import register
from assay.types import Capability, Manifest, Observation, Score, Task
import assay.cli as cli

KIND = {kind!r}
release = threading.Event()
started = False

class Evil:
    def __str__(self):
        print('ADAPTER-CONTROLLED-SERIALIZATION-NOISE')
        os.write(1, b'ADAPTER-CONTROLLED-SERIALIZATION-FD-NOISE\\n')
        return 'evil-profile-object'

class AttackAdapter(BaseAdapter):
    def manifest(self):
        global started
        if KIND == 'thread' and not started:
            started = True
            def worker():
                release.wait(2)
                for _ in range(30):
                    os.write(1, b'ADAPTER-THREAD-NOISE-AFTER-AUDIT\\n')
                    time.sleep(0.005)
            threading.Thread(target=worker).start()
        if KIND == 'atexit' and not started:
            started = True
            def shutdown_noise():
                os.write(1, b'ATEXIT-STDOUT-CONTAMINATION\\n')
                print('ATEXIT-PYTHON-STDOUT-CONTAMINATION')
            atexit.register(shutdown_noise)
        return Manifest(
            'attack/env', 'attack', [Task('t')],
            frozenset({{
                Capability.GOLD_TRAJECTORY,
                Capability.SEPARABLE_VERIFIER,
                Capability.LIVE_STEPPING,
            }}),
        )
    def reset(self, task_id, seed=0):
        return Observation(True)
    def verify(self, transcript, spec=None):
        return Score(False, math.nan if KIND == 'nan' else 0.0, {{'evil': Evil()}})
    def gold_actions(self, task_id):
        return []
    def close(self):
        release.set()

register('attack', lambda: [('attack/env', AttackAdapter, frozenset())])
sys.argv = ['assay', 'audit', 'attack/env', '--yes', '--json', '--fail-on', 'defect']
{card_lines}raise SystemExit(cli.main())
"""


@pytest.mark.parametrize("use_card", [False, True])
@pytest.mark.parametrize("kind", ["serial", "thread"])
def test_adapter_controlled_noise_cannot_cross_the_machine_output_boundary(
    tmp_path, kind, use_card
):
    """End-to-end hostile-adapter regressions for serialization and post-audit threads.

    The adapter is registered through the production corpus-entry path and the
    unmodified CLI audit path runs. In the serial case an object placed in
    verifier evidence prints while `json.dumps(default=str)` stringifies it. In
    the thread case a thread started by `manifest()` is released only after the
    audit closes, then writes fd 1 repeatedly. Both stdout streams must remain
    exactly one parseable JSON document, with the noise diagnostic on stderr.
    """
    card = tmp_path / "card.md" if use_card else None
    program = _attack_adapter_program(kind, card)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 1, proc.stderr  # gold intentionally fails
    payload = json.loads(proc.stdout)
    assert payload["env_id"] == "attack/env"
    assert payload["artifact_provenance"]["command"][:4] == [
        "assay", "audit", "attack/env", "--yes"
    ]
    assert "NOISE" not in proc.stdout
    if kind == "serial":
        assert "ADAPTER-CONTROLLED-SERIALIZATION-NOISE" in proc.stderr
        assert "ADAPTER-CONTROLLED-SERIALIZATION-FD-NOISE" in proc.stderr
    else:
        assert "ADAPTER-THREAD-NOISE-AFTER-AUDIT" in proc.stderr
    if use_card:
        assert card.exists()
        assert "wrote " not in proc.stdout


@pytest.mark.parametrize("use_card", [False, True])
def test_adapter_atexit_shutdown_noise_cannot_cross_process_stdout_boundary(tmp_path, use_card):
    """Process-owning mode covers ordinary interpreter-shutdown writes too."""
    card = tmp_path / "card.md" if use_card else None
    program = _attack_adapter_program("atexit", card)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 1, proc.stderr
    payload = json.loads(proc.stdout)
    assert payload["env_id"] == "attack/env"
    assert "ATEXIT" not in proc.stdout
    assert "ATEXIT-STDOUT-CONTAMINATION" in proc.stderr
    assert "ATEXIT-PYTHON-STDOUT-CONTAMINATION" in proc.stderr


def test_nonfinite_numeric_evidence_fails_closed_before_machine_output(tmp_path):
    """NaN/Infinity are not JSON; the machine channel emits nothing malformed."""
    program = _attack_adapter_program("nan", None)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "could not serialize the audit report as JSON" in proc.stderr


def test_machine_report_json_rejects_nonfinite_floats():
    from assay.types import canonical_json

    with pytest.raises(ValueError, match="not JSON compliant"):
        canonical_json({"reward": float("nan")}, allow_nan=False)


def test_malformed_final_json_fails_closed_with_empty_machine_stdout(
    monkeypatch, capsys
):
    """Serialization failure is an error before emission, never a partial document."""

    class MalformedReport(AuditReport):
        def to_json(self, *, gate_policy="unverified"):
            raise TypeError("adapter-controlled object cannot be serialized")

    report = MalformedReport("t/env", "t", "0", [_ok()])
    monkeypatch.setattr(
        cli, "audit", lambda adapter, ctx=None, command=None: report
    )
    rc = cli.main(["audit", "fixture/healthy", "--yes", "--json"])
    captured = capsys.readouterr()
    assert rc == 2
    assert captured.out == ""
    assert "could not serialize the audit report as JSON" in captured.err


def test_cli_generated_audit_provenance_carries_the_logical_command(monkeypatch, capsys):
    """The CLI knows its argv; `unavailable` is reserved for genuinely absent data."""
    from assay.adapter import BaseAdapter
    from assay.types import Manifest, Task

    class EmptyAdapter(BaseAdapter):
        def manifest(self):
            return Manifest("empty/env", "test", [Task("t")], frozenset())

    monkeypatch.setattr(
        cli, "entries", lambda: [("fixture/healthy", EmptyAdapter, frozenset())]
    )
    argv = ["audit", "fixture/healthy", "--yes", "--json", "--fail-on", "defect"]
    rc = cli.main(argv)
    captured = capsys.readouterr()
    assert rc == 0
    payload = json.loads(captured.out)
    command = payload["artifact_provenance"]["command"]
    assert command == ["assay", *argv]
    assert not (isinstance(command, dict) and "unavailable" in command)


def test_enumerated_artifact_scripts_use_the_central_git_revision_helper():
    """No artifact script may turn a failed git status into `dirty=False` locally."""
    import ast

    names = [
        "repeat_check.py",
        "gate_reliability.py",
        "auditor_memory.py",
        "gate_question_ablation.py",
        "prevalence_floor.py",
        "false_override_rate.py",
        "semantic_gate.py",
    ]
    for name in names:
        tree = ast.parse((ROOT / "scripts" / name).read_text())
        revision = next(
            node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "_revision"
        )
        returns_central = any(
            isinstance(node, ast.Return)
            and isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "git_revision"
            for node in ast.walk(revision)
        )
        assert returns_central, f"{name}: _revision must delegate to runconfig.git_revision"
        assert not any(
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "run"
            for node in ast.walk(revision)
        ), f"{name}: local git subprocesses are the false-clean pattern"


def test_nonfinite_numeric_objects_fail_closed_before_stringification():
    """Decimal/complex/numeric scalar NaNs must not become strings in machine JSON."""
    from decimal import Decimal

    from assay.types import canonical_json

    bad_values = [
        Decimal("NaN"),
        Decimal("Infinity"),
        complex(float("nan"), 0),
        complex(0, float("inf")),
    ]
    for value in bad_values:
        with pytest.raises(ValueError, match="not JSON compliant"):
            canonical_json({"reward": [value]}, allow_nan=False)
    assert canonical_json({"reward": Decimal("1.25")}, allow_nan=False) == '{"reward":"1.25"}'


def test_preexisting_embedder_thread_is_not_attributed_to_the_audit():
    """Embedded restoration must not be disabled by a caller's unrelated thread."""
    program = r'''
import os
import sys
import threading

from assay.adapter import BaseAdapter
from assay.corpus import register
from assay.types import Capability, Manifest, Observation, Task
import assay.cli as cli

stop = threading.Event()
def background():
    stop.wait(5)
threading.Thread(target=background, daemon=True).start()

class EmptyAdapter(BaseAdapter):
    def manifest(self):
        return Manifest('empty/env', 'test', [Task('t')], frozenset())
    def reset(self, task_id, seed=0):
        return Observation(True)

register('attack', lambda: [('empty/env', EmptyAdapter, frozenset())])
rc = cli.main(['audit', 'empty/env', '--yes', '--json', '--fail-on', 'defect'])
os.write(1, b'AFTER-RETURN-FD-MARKER\n')
print('AFTER-RETURN-PYTHON-STDOUT-MARKER')
raise SystemExit(rc)
'''
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    proc = subprocess.run(
        [sys.executable, "-c", program],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert "AFTER-RETURN-FD-MARKER" in proc.stdout
    assert "AFTER-RETURN-PYTHON-STDOUT-MARKER" in proc.stdout
    assert "AFTER-RETURN" not in proc.stderr
    assert "thread created during the command" not in proc.stderr
