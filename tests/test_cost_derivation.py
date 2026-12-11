"""Tests for the no-network cost derivation artifact."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay.costs import load as load_cost_profile  # noqa: E402
from assay.types import Severity  # noqa: E402

ARTIFACT = ROOT / "results/cost_derivation.json"


def derive_costs_module():
    spec = importlib.util.spec_from_file_location("derive_costs", ROOT / "scripts" / "derive_costs.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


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
    sentence = next(
        x.text for x in inventory.by_id("cost-derivation-sentence") if dict(x.binding)["profile"] == "research-run"
    )
    assert sentence in readme
    assert "made-up number" not in readme
    for profile in ("research-run", "production-training", "benchmark-publication"):
        stake = next(
            x.text for x in inventory.by_id("cost-user-stakes-sentence") if dict(x.binding)["profile"] == profile
        )
        assert stake in readme


def test_readme_limits_name_the_assumed_ranges():
    readme = (ROOT / "README.md").read_text()
    limits = readme.split("## Limits", 1)[1].split("### Where Assay sits in the field", 1)[0]
    for text in (
        "notice 8–40 hours for research/production and 20–100 hours for publication",
        "diagnose/fix 8–40 hours",
        "rerun supervision 4–24 hours",
        "ship incident 200–1200 hours",
        "downstream correction 100–1200 hours",
        "false-alarm review 0.5–2, 1–4, or 4–16 hours by user",
    ):
        assert text in limits
    assert "nothing derives" not in limits


def test_cost_unit_context_is_explicit():
    artifact = load()
    cost_unit = json.loads((ROOT / "results/cost_unit.json").read_text())
    context = artifact["context"]["cost_unit"]
    assert context["path"] == "results/cost_unit.json"
    assert context["floor_range_engineer_hours"] == cost_unit["floor"]["range_engineer_hours"]
    assert context["ceiling_range_engineer_hours"] == cost_unit["ceiling"]["range_engineer_hours"]
    assert context["shipped_sits_inside_the_bound"] == cost_unit["shipped_sits_inside_the_bound"]
    assert context["crossover_from_cost_sensitivity"] == cost_unit["crossover_from_cost_sensitivity"]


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
            f"{_number(derived['critical_hours']['low'])} to "
            f"{_number(derived['critical_hours']['high'])} engineer-hours "
            f"({_number(derived['critical_usd']['low'])} to {_number(derived['critical_usd']['high'])} USD)"
        )
        false_alarm = (
            f"{_number(derived['false_alarm_hours']['low'])} to "
            f"{_number(derived['false_alarm_hours']['high'])} engineer-hours "
            f"({_number(derived['false_alarm_usd']['low'])} to {_number(derived['false_alarm_usd']['high'])} USD)"
        )
        assert critical in stake
        assert false_alarm in stake


def test_flat_is_exempt_with_reason():
    flat = load()["profiles"]["flat"]
    assert flat["derived"] is None
    assert flat["why"] == "theorem test, not a scenario"


def test_frozen_profiles_carry_derivation_pointer_and_byte_binding():
    module = derive_costs_module()
    artifact = load()
    bindings = module.profile_input_bindings()
    assert artifact["profile_input_bindings"] == bindings
    assert set(bindings) == {"research-run", "production-training", "benchmark-publication"}
    for name, binding in bindings.items():
        data = (ROOT / binding["path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == binding["sha256"]
        text = data.decode("utf-8")
        pointer = f"# derivation: results/cost_derivation.json#{name}"
        assert text.splitlines().count(pointer) == 1
        assert text.startswith(pointer + "\n")
        assert binding["derivation_artifact"] == "results/cost_derivation.json"
        assert dig(artifact, binding["derivation_key"]) == artifact["profiles"][name]


def test_derivation_comment_is_the_only_profile_byte_change():
    """Removing the declared first comment line reproduces the pre-change frozen bytes."""
    pre_change_sha256 = {
        "research-run": "e500a3ef51e9c08599e5f3ca19e52f6a902e7d2320ec5e624ec9da4506e1afd0",
        "production-training": "b5194f17517d7ed2ef9c2c6e305f00928a82275b0c0f55f8e5e36be11b4fae82",
        "benchmark-publication": "4a8168fbe38150563e4a35cdf0c2901f439efda14bdb36075855890645391ffd",
    }
    module = derive_costs_module()
    for name, binding in module.profile_input_bindings().items():
        data = (ROOT / binding["path"]).read_bytes()
        comment = f"# derivation: results/cost_derivation.json#{name}\n".encode()
        assert data.startswith(comment)
        assert hashlib.sha256(data[len(comment) :]).hexdigest() == pre_change_sha256[name]


def test_cost_comment_declarations_are_corrected_and_exact():
    pre_change_sha256 = {
        "research-run": "e500a3ef51e9c08599e5f3ca19e52f6a902e7d2320ec5e624ec9da4506e1afd0",
        "production-training": "b5194f17517d7ed2ef9c2c6e305f00928a82275b0c0f55f8e5e36be11b4fae82",
        "benchmark-publication": "4a8168fbe38150563e4a35cdf0c2901f439efda14bdb36075855890645391ffd",
    }
    module = derive_costs_module()
    for ledger_path in (
        ROOT / "results/r8_rebuild/deviations.json",
        ROOT / "results/v2_heldout/deviations.json",
    ):
        entries = json.loads(ledger_path.read_text())["post_freeze_changes"]
        for name, binding in module.profile_input_bindings().items():
            path_entries = [c for c in entries if c["path"] == binding["path"]]
            premature = next(c for c in path_entries if c["date"] == "2026-12-09")
            assert premature["declaration_error"] == (
                "false when written: the named comment line was not present in the file on 2026-12-09"
            )
            actual = next(c for c in path_entries if c["date"] == "2026-12-10")
            line = f"# derivation: results/cost_derivation.json#{name}"
            assert actual["corrects"] == (
                "the 2026-12-09 declaration for this path, which was false when written "
                "because the comment line was absent"
            )
            assert actual["byte_change"] == {
                "operation": "prepended exactly one UTF-8 YAML comment line",
                "line": line,
                "bytes_added": len((line + "\n").encode()),
                "sha256_before": pre_change_sha256[name],
                "sha256_after": binding["sha256"],
            }
            assert "no key or value changed" in actual["what"]


def test_profile_byte_tamper_fails_closed(tmp_path):
    module = derive_costs_module()
    name = "research-run"
    binding = module.PROFILE_INPUT_BINDINGS[name]
    target = tmp_path / binding["path"]
    target.parent.mkdir(parents=True)
    target.write_bytes((ROOT / binding["path"]).read_bytes() + b"\n")
    with pytest.raises(module.ProfileBindingError, match="without the explicit derivation binding"):
        module.verified_profile_bytes(tmp_path, name)


def test_derivation_artifact_tamper_fails_check(tmp_path):
    tampered = load()
    tampered["profiles"]["research-run"]["derived"]["false_alarm_usd"]["low"] = 999999.0
    out = tmp_path / "cost_derivation.json"
    out.write_text(json.dumps(tampered, indent=1, sort_keys=True) + "\n")
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts/derive_costs.py"), "--out", str(out), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 1
    assert "cost derivation differs" in proc.stderr


def test_derivation_check_requires_canonical_bytes(tmp_path):
    out = tmp_path / "cost_derivation.json"
    canonical = ARTIFACT.read_bytes()
    for mutated in (canonical + b"\n", canonical.replace(b"32.22", b"32.220", 1)):
        out.write_bytes(mutated)
        proc = subprocess.run(
            [sys.executable, str(ROOT / "scripts/derive_costs.py"), "--out", str(out), "--check"],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        assert proc.returncode == 1
        assert "cost derivation differs" in proc.stderr
