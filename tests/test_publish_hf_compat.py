"""Export-local compatibility for the deleted duplicate intervals artifact."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_publish_hf():
    spec = importlib.util.spec_from_file_location("_publish_hf_compat", ROOT / "scripts" / "publish_hf.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["_publish_hf_compat"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_the_duplicate_research_run_intervals_file_is_not_in_the_repository():
    assert not (ROOT / "results" / "intervals-research-run.json").exists()


def test_staging_writes_the_legacy_name_from_canonical_bytes(tmp_path, monkeypatch):
    module = load_publish_hf()
    from assay import publish as pub

    monkeypatch.setattr(pub, "build", lambda: object())
    monkeypatch.setattr(pub, "write", lambda payload, out: None)
    monkeypatch.setattr(module, "build_baselines", lambda ev: {})
    monkeypatch.setattr(module, "build_contamination", lambda payload: {})
    monkeypatch.setattr(module, "dataset_card", lambda ev, payload, baselines, contamination: "card")

    module.stage_dataset(object(), tmp_path)

    staged = tmp_path / "results" / "intervals-research-run.json"
    canonical = ROOT / "results" / "intervals.json"
    assert staged.read_bytes() == canonical.read_bytes()


def test_evidence_reads_research_run_from_the_canonical_intervals_file():
    module = load_publish_hf()
    assert module.intervals_path("research-run") == module.RESULTS / "intervals.json"
    assert module.intervals_path("flat") == module.RESULTS / "intervals-flat.json"


def test_canonical_measurements_bind_research_run_to_the_canonical_intervals_file():
    sys.path.insert(0, str(ROOT / "tests"))
    from canonical_measurement_templates import build_inventory

    inventory = build_inventory(ROOT)
    matches = [
        instance
        for instance in inventory.by_id("corpus-profile-paired-saving-sentence")
        if dict(instance.binding)["profile"] == "research-run"
    ]
    assert matches
    assert {instance.artifact for instance in matches} == {"results/intervals.json"}
