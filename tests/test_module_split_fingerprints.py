"""Behaviour fingerprints for the sweep, sandbox, and auditor package splits."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import assay_provenance
import pytest

from assay import auditor, sandbox, sweep

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = json.loads((ROOT / "tests/fixtures/module_split_fingerprints.json").read_text())


def test_split_fingerprint_matches_the_pre_split_producer_revision():
    commit = FIXTURE["source_commit"]
    present = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT).returncode == 0
    if not present:
        pytest.skip("archive or shallow checkout: pre-split producer object is unavailable")
    exempted = assay_provenance.validate_module_split_exemptions(ROOT, commit, assay_provenance.git_file_bytes(ROOT))
    assert exempted == assay_provenance.module_split_paths(ROOT)


def test_implementations_live_in_their_coherent_modules():
    assert sweep.enumerate_tasks.__module__ == "assay.sweep.discovery"
    assert sweep.static_filter.__module__ == "assay.sweep.discovery"
    assert sweep.state_reads.__module__ == "assay.sweep.filters"
    assert sweep.dynamic_filter.__module__ == "assay.sweep.filters"
    assert sweep.sweep_task.__module__ == "assay.sweep.execution"
    assert sweep.WildInspectAdapter.__module__ == "assay.sweep.execution"

    assert sandbox.SandboxPolicy.__module__ == "assay.sandbox.policy"
    assert sandbox.describe.__module__ == "assay.sandbox.policy"
    assert sandbox.AutoApprove.__module__ == "assay.sandbox.approval"
    assert sandbox.current_approver.__module__ == "assay.sandbox.approval"
    assert sandbox.DockerSandbox.__module__ == "assay.sandbox.docker"
    assert sandbox.SandboxSession.__module__ == "assay.sandbox.docker"

    assert auditor.Auditor.__module__ == "assay.auditor.core"
    assert auditor.Override.__module__ == "assay.auditor.core"
    assert auditor.decide.__module__ == "assay.auditor.parse"
    assert auditor._Resolved.__module__ == "assay.auditor.parse"


def test_sweep_pure_behaviour_fingerprints_are_unchanged():
    assert sweep.sample_indices(10, 3, 0) == [0, 6, 9]
    assert sweep.sample_indices(3, 25, 0) == [0, 1, 2]
    assert sweep.unsafe_reads(
        {"state.output.completion", "state.store.x", "state.input"},
        frozenset({"state.output.completion", "state.input"}),
    ) == ["state.store.x"]

    def factory(*, shuffle: bool = True):
        return shuffle

    assert sweep.deterministic_task_args(factory) == {"shuffle": False}
    exclusion = sweep.Exclusion("task", "package", "gate", "rule", "reason")
    assert exclusion.to_dict() == {
        "task": "task",
        "package": "package",
        "gate": "gate",
        "rule": "rule",
        "reason": "reason",
    }


def test_auditor_pure_behaviour_fingerprints_are_unchanged():
    override = auditor.Override(
        probe="probe",
        family="family",
        was="DEFECT",
        now="NOT_APPLICABLE",
        reason="reason",
        proposed_by="test",
    )
    assert override.to_dict()["evidence"] == {}
    assert auditor.decide({"verdict": "no_correct_answer", "compared_against": "nothing"}) == "no_correct_answer"
    assert auditor._slice("aa[field]bb[/field]cc", "[field]", "[/field]") == "bb"
    assert auditor._names_nothing("nothing; the score is summed from the reply") is True


def test_sandbox_pure_behaviour_fingerprints_are_unchanged():
    policy = sandbox.SandboxPolicy(
        image="img",
        network=False,
        cpus=1.5,
        memory="128m",
        pids=9,
        wall_seconds=4,
    )
    request = sandbox.ExecRequest(policy=policy, command=["echo", "x"], workdir="/tmp")
    assert list(sandbox.describe(request)) == [
        "  image        img",
        "  command      echo x",
        "  workdir      /tmp",
        "  network      off (--network none)",
        "  capabilities all dropped (--cap-drop ALL, --security-opt no-new-privileges)",
        "  limits       cpus=1.5 memory=128m pids=9 wall=4s read_only_root=True",
        "  mount        none",
    ]
    assert sandbox.summarise(request) == "`echo x` in `img`, network off"
    assert sandbox.AutoApprove("test")(request) is True
    assert sandbox.DenyAll()(request) is False
    assert isinstance(sandbox.DockerSandbox().approver, sandbox.DenyAll)


def test_child_process_compatibility_import_string_is_unchanged():
    source = (ROOT / "src/assay/sweep/execution.py").read_text()
    assert "from assay.sweep import enumerate_tasks, sweep_task" in source
