"""Tests for the no-network cost derivation artifact."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay.costs import load as load_cost_profile  # noqa: E402
from assay.types import Severity  # noqa: E402

ARTIFACT = ROOT / "results/cost_derivation.json"


def load() -> dict[str, Any]:
    return json.loads(ARTIFACT.read_text())


def dig(obj: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        obj = obj[int(part)] if isinstance(obj, list) else obj[part]
    return obj


def inputs(obj: Any):
    if isinstance(obj, dict):
        if isinstance(obj.get("source"), dict) and "kind" in obj["source"]:
            yield obj
        for value in obj.values():
            yield from inputs(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from inputs(value)


def test_every_input_is_marked():
    artifact = load()
    marked = list(inputs(artifact))
    assert marked
    for inp in marked:
        source = inp["source"]
        assert source["kind"] in {"measured", "sourced", "assumed"}
        assert "value" in inp and "unit" in inp
        if source["kind"] == "measured":
            assert source["path"] and source["field"]
            assert dig(json.loads((ROOT / source["path"]).read_text()), source["field"]) == inp["value"]
        elif source["kind"] == "sourced":
            assert source["url"].startswith("https://")
            assert source["accessed"]
        else:
            assert source["range"] and source["reason"]


def test_derivation_reproduces(tmp_path):
    out = tmp_path / "cost_derivation.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/derive_costs.py"), "--out", str(out)],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(out.read_text()) == load()
    check = subprocess.run(
        [sys.executable, str(ROOT / "scripts/derive_costs.py"), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert check.returncode == 0, check.stderr


def test_shipped_values_are_the_yaml_values():
    artifact = load()
    for name in ("research-run", "production-training", "benchmark-publication", "flat"):
        load_profile = load_cost_profile(name)
        shipped = artifact["profiles"][name]["shipped"]
        assert shipped["critical"] == load_profile.miss[Severity.CRITICAL]
        assert shipped["false_alarm"] == load_profile.false_alarm


def test_shipped_inside_is_computed_not_written():
    for name in ("research-run", "production-training", "benchmark-publication"):
        row = load()["profiles"][name]
        derived = row["derived"]
        shipped = row["shipped"]
        assert row["shipped_inside"]["critical"] == (
            derived["critical_hours"]["low"] <= shipped["critical"] <= derived["critical_hours"]["high"]
        )
        assert row["shipped_inside"]["false_alarm"] == (
            derived["false_alarm_hours"]["low"] <= shipped["false_alarm"] <= derived["false_alarm_hours"]["high"]
        )


def test_readme_quotes_the_derivation():
    sys.path.insert(0, str(ROOT / "tests"))
    from canonical_measurement_templates import build_inventory

    inventory = build_inventory(ROOT)
    readme = (ROOT / "README.md").read_text()
    sentence = next(x.text for x in inventory.by_id("cost-derivation-sentence") if dict(x.binding)["profile"] == "research-run")
    assert sentence in readme
    assert "made-up number" not in readme
    for profile in ("research-run", "production-training", "benchmark-publication"):
        stake = next(x.text for x in inventory.by_id("cost-user-stakes-sentence") if dict(x.binding)["profile"] == profile)
        assert stake in readme


def test_user_stakes_render_hours_and_usd_for_misses_and_false_alarms():
    sys.path.insert(0, str(ROOT / "tests"))
    from canonical_measurement_templates import _number, build_inventory

    inventory = build_inventory(ROOT)
    artifact = load()
    for profile in ("research-run", "production-training", "benchmark-publication"):
        row = artifact["profiles"][profile]
        derived = row["derived"]
        wage = row["wage"]["value"]
        for category in ("critical", "false_alarm"):
            for bound in ("low", "point", "high"):
                assert derived[f"{category}_usd"][bound] == round(derived[f"{category}_hours"][bound] * wage, 2)
        stake = next(
            x.text for x in inventory.by_id("cost-user-stakes-sentence") if dict(x.binding)["profile"] == profile
        )
        critical = (
            f"{_number(derived['critical_hours']['low'])} to {_number(derived['critical_hours']['high'])} engineer-hours "
            f"({_number(derived['critical_usd']['low'])} to {_number(derived['critical_usd']['high'])} USD)"
        )
        false_alarm = (
            f"{_number(derived['false_alarm_hours']['low'])} to {_number(derived['false_alarm_hours']['high'])} engineer-hours "
            f"({_number(derived['false_alarm_usd']['low'])} to {_number(derived['false_alarm_usd']['high'])} USD)"
        )
        assert critical in stake
        assert false_alarm in stake


def test_flat_is_exempt_with_reason():
    flat = load()["profiles"]["flat"]
    assert flat["derived"] is None
    assert flat["why"] == "theorem test, not a scenario"


def test_yaml_profiles_point_at_the_derivation_in_comments_only():
    for name in ("research-run", "production-training", "benchmark-publication"):
        text = (ROOT / "src/assay/costs/profiles" / f"{name}.yaml").read_text()
        assert f"# derivation: results/cost_derivation.json#{name}" in text
