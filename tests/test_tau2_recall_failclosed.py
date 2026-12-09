"""The tau2 recall artifact must not be rewritten from a crashed battery."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from assay.runner import AuditReport
from assay.types import ProbeResult, ProbeStatus

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "tau2_recall.py"
spec = importlib.util.spec_from_file_location("tau2_recall_script", SCRIPT)
tau2_recall = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tau2_recall)


def report(*results: ProbeResult) -> AuditReport:
    return AuditReport("tau2/test", "tau2", "test", list(results))


def test_probe_error_invalidates_recall_instead_of_reading_as_no_detection():
    bad = report(
        ProbeResult("family", "crashed", ProbeStatus.ERROR, reason="dependency missing")
    )
    with pytest.raises(RuntimeError, match="probe ERROR invalidates"):
        tau2_recall.reject_probe_errors(bad, "test audit")


def test_clean_or_declined_probes_do_not_block_the_measurement():
    ok = report(
        ProbeResult("family", "ran", ProbeStatus.PASS),
        ProbeResult(
            "family",
            "declined",
            ProbeStatus.NOT_APPLICABLE,
            reason="environment does not expose the input",
        ),
    )
    tau2_recall.reject_probe_errors(ok, "test audit")


def test_recall_command_carries_the_locked_tau2_runtime_extras():
    script_text = SCRIPT.read_text()
    assert "uv run --extra tau2 --extra sweep python scripts/tau2_recall.py" in script_text
    assert "uv run --extra tau2 python scripts/tau2_recall.py" not in script_text
    assert "--extra sab python scripts/tau2_recall.py" not in script_text

    root = Path(__file__).resolve().parents[1]
    reproduction = (root / "docs" / "REPRODUCTION.md").read_text()
    assert "uv run --extra tau2 --extra sweep python scripts/tau2_recall.py" in reproduction
    assert "--extra sab python scripts/tau2_recall.py" not in reproduction

    adapter = (root / "src" / "assay" / "adapters" / "tau2.py").read_text()
    assert "uv sync --extra tau2 --extra sweep" in adapter
    assert "docstring_parser" in adapter
