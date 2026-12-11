"""Derive profile cost ranges for named users from explicitly marked inputs.

No network is used. Measured inputs are read from committed artifacts; sourced
inputs carry URL/access date; assumed inputs are literals in this file with a
reason. Shipped YAML constants are scenario inputs and are never edited here.
Because those YAML files are frozen inputs, the derivation provenance is
declared in two places: one non-semantic comment inside each scenario profile
and the byte binding below, which fails closed if the profile bytes change in
any other way.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import yaml  # noqa: E402

from assay.types import DEFAULT_SEVERITY, DefectClass, Severity  # noqa: E402

WAGE = {
    "value": 64.44,
    "unit": "USD per hour",
    "source": {
        "kind": "sourced",
        "url": "https://www.bls.gov/ooh/computer-and-information-technology/software-developers.htm",
        "what": "median pay, Software Developers, Quality Assurance Analysts, and Testers, May 2025",
        "accessed": "2026-12-09",
    },
}
BLS_WAGE = 64.44

DERIVATION_ARTIFACT = "results/cost_derivation.json"
# The YAML profiles are frozen inputs. Each scenario profile carries the
# required non-semantic derivation comment, but a pointer alone cannot show
# whether any other byte moved. This external binding is the byte-exact
# provenance surface: a profile byte change fails closed until this mapping and
# the regenerated derivation artifact change together in the same governed diff.
PROFILE_INPUT_BINDINGS = {
    "research-run": {
        "path": "src/assay/costs/profiles/research-run.yaml",
        "sha256": "954cefe49ebd22350e3b2310824cbfe7505d92bc2eb0a56824f468cda4382c13",
        "derivation_artifact": DERIVATION_ARTIFACT,
        "derivation_key": "profiles.research-run",
    },
    "production-training": {
        "path": "src/assay/costs/profiles/production-training.yaml",
        "sha256": "9b278ba603320137c2994fecb52a5ca7959b8ecf8d8a8e38ec65582511ec7ff1",
        "derivation_artifact": DERIVATION_ARTIFACT,
        "derivation_key": "profiles.production-training",
    },
    "benchmark-publication": {
        "path": "src/assay/costs/profiles/benchmark-publication.yaml",
        "sha256": "7ae880210b43154865f6fd237b1650a85ebaa82004ba58750065a8fc068f66be",
        "derivation_artifact": DERIVATION_ARTIFACT,
        "derivation_key": "profiles.benchmark-publication",
    },
}


class ProfileBindingError(RuntimeError):
    """A frozen cost-profile input no longer matches its external binding."""


def profile_input_bindings() -> dict[str, dict[str, str]]:
    return {name: dict(binding) for name, binding in PROFILE_INPUT_BINDINGS.items()}


def verified_profile_bytes(root: str | Path, name: str) -> bytes:
    binding = PROFILE_INPUT_BINDINGS[name]
    path = Path(root) / binding["path"]
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != binding["sha256"]:
        raise ProfileBindingError(
            f"{binding['path']} sha256 is {digest}, expected bound {binding['sha256']}; "
            "the frozen input changed without the explicit derivation binding"
        )
    return data


def read(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def dig(obj: Any, dotted: str) -> Any:
    for part in dotted.split("."):
        if isinstance(obj, list):
            obj = obj[int(part)]
        else:
            obj = obj[part]
    return obj


def measured(path: str, field: str, unit: str) -> dict[str, Any]:
    value = dig(read(ROOT / path), field)
    return {"value": value, "unit": unit, "source": {"kind": "measured", "path": path, "field": field}}


def sourced(value: Any, unit: str, url: str, what: str, accessed: str = "2026-12-09") -> dict[str, Any]:
    return {"value": value, "unit": unit, "source": {"kind": "sourced", "url": url, "what": what, "accessed": accessed}}


def assumed(values: list[float] | tuple[float, ...], unit: str, reason: str) -> dict[str, Any]:
    vals = [float(v) for v in values]
    point = vals[len(vals) // 2] if len(vals) == 3 else (min(vals) + max(vals)) / 2
    return {
        "value": {"low": min(vals), "point": point, "high": max(vals)},
        "unit": unit,
        "source": {"kind": "assumed", "range": vals, "reason": reason},
    }


def scalar_at(inp: dict[str, Any], which: str) -> float:
    value = inp["value"]
    if isinstance(value, dict):
        return float(value[which])
    return float(value)


def component_hours(component: dict[str, Any], which: str, wage: float, spot: float) -> float:
    total = 0.0
    for name, inp in component.items():
        if name == "wasted_compute":
            gpu_hours = scalar_at(inp["gpu_hours"], which)
            # GPU spend converted into engineer-hours at the sourced wage.
            total += gpu_hours * spot / wage
        else:
            total += scalar_at(inp, which)
    return total


def false_alarm_value(inp: dict[str, Any]) -> dict[str, float]:
    return {k: round(scalar_at(inp, k), 4) for k in ("low", "point", "high")}


def profile_constants(name: str) -> dict[str, float]:
    path = ROOT / "src/assay/costs/profiles" / f"{name}.yaml"
    if name in PROFILE_INPUT_BINDINGS:
        text = verified_profile_bytes(ROOT, name).decode("utf-8")
    else:
        text = path.read_text()
    raw = yaml.safe_load(text)
    return {
        "critical": float(raw["miss"]["CRITICAL"]),
        "high": float(raw["miss"]["HIGH"]),
        "medium": float(raw["miss"]["MEDIUM"]),
        "low": float(raw["miss"]["LOW"]),
        "false_alarm": float(raw["false_alarm"]),
    }


def compute_gpu_inputs() -> dict[str, Any]:
    return {
        "gpu_hours": assumed(
            [24, 168, 720],
            "GPU-hours",
            "run size; the 24, 168 and 720 rows of results/cost_unit.json floor.rows",
        ),
        "spot_usd_per_hour": measured("results/cost_unit.json", "floor.spot_usd_per_hour", "USD per GPU-hour"),
    }


def derive_profile(name: str, spec: dict[str, Any], wage: float, spot: float) -> dict[str, Any]:
    components = dict(spec["components"])
    if "wasted_compute" in components:
        components["wasted_compute"] = {
            **components["wasted_compute"],
            "spot_usd_per_hour": compute_gpu_inputs()["spot_usd_per_hour"],
        }
    hours = {which: round(component_hours(components, which, wage, spot), 4) for which in ("low", "point", "high")}
    usd = {k: round(v * wage, 2) for k, v in hours.items()}
    fa = false_alarm_value(spec["false_alarm_hours"])
    shipped = profile_constants(name)
    return {
        "user": spec["user"],
        "decision": spec["decision"],
        "components": components,
        "false_alarm_input": spec["false_alarm_hours"],
        "wage": WAGE,
        "derived": {
            "critical_hours": hours,
            "critical_usd": usd,
            "false_alarm_hours": fa,
            "false_alarm_usd": {k: round(v * wage, 2) for k, v in fa.items()},
        },
        "severity_ratios": spec["severity_ratios"],
        "shipped": shipped,
        "shipped_inside": {
            "critical": hours["low"] <= shipped["critical"] <= hours["high"],
            "false_alarm": fa["low"] <= shipped["false_alarm"] <= fa["high"],
        },
        "ranking_holds_up_to": read(ROOT / "results/cost_sensitivity.json")["exact_crossover_critical_cost"],
    }


def severity_ratio_entry(value: float, reason: str) -> dict[str, Any]:
    return {
        "value": value,
        "unit": "ratio to CRITICAL",
        "source": {"kind": "assumed", "range": [value], "reason": reason},
    }


def scenario_specs() -> dict[str, dict[str, Any]]:
    research_ratios = {
        "HIGH": severity_ratio_entry(
            1 / 3,
            (
                "severity meaning: HIGH is serious but does not make every number meaningless; "
                "inherits the shipped shape, not a measured market price"
            ),
        ),
        "MEDIUM": severity_ratio_entry(
            1 / 15,
            (
                "severity meaning: MEDIUM is narrower and usually cheaper to isolate; "
                "inherits the shipped shape, not a measured market price"
            ),
        ),
        "LOW": severity_ratio_entry(
            1 / 60,
            (
                "severity meaning: LOW is a minor defect relative to a run-ending CRITICAL; "
                "inherits the shipped shape, not a measured market price"
            ),
        ),
    }
    return {
        "research-run": {
            "user": "the researcher about to spend a training run on an environment they did not write",
            "decision": "train on this environment or not",
            "components": {
                "wasted_compute": {"gpu_hours": compute_gpu_inputs()["gpu_hours"]},
                "notice_h": assumed(
                    [8, 40],
                    "engineer-hours",
                    "hours until the reward curve or an eval shows the policy hacks the verifier",
                ),
                "diagnose_fix_h": assumed(
                    [8, 40],
                    "engineer-hours",
                    "hours to find the defect and patch the environment",
                ),
                "rerun_h": assumed([4, 24], "engineer-hours", "hours to supervise the rerun"),
            },
            "false_alarm_hours": assumed(
                [0.5, 2],
                "engineer-hours",
                ("review time per card; measured minutes_logged proxy is blocked until real v2 human labels exist"),
            ),
            "severity_ratios": research_ratios,
        },
        "production-training": {
            "user": "a team committing a production post-training cycle",
            "decision": "ship or block the production training cycle on this environment",
            "components": {
                "wasted_compute": {"gpu_hours": compute_gpu_inputs()["gpu_hours"]},
                "notice_h": assumed(
                    [8, 40],
                    "engineer-hours",
                    ("hours until production or evaluation evidence shows the policy hacks the verifier"),
                ),
                "diagnose_fix_h": assumed(
                    [8, 40],
                    "engineer-hours",
                    "hours to find the defect and patch the environment",
                ),
                "rerun_h": assumed([4, 24], "engineer-hours", "hours to supervise the rerun"),
                "ship_incident_h": assumed(
                    [200, 1200],
                    "engineer-hours",
                    (
                        "incident response, rollback, customer-facing diagnosis and revalidation "
                        "when a hacked policy ships; deliberately wide because organisations differ"
                    ),
                ),
            },
            "false_alarm_hours": assumed(
                [1, 4],
                "engineer-hours",
                (
                    "a production reviewer already examines the card before the run; measured "
                    "proxy remains blocked on v2 labels"
                ),
            ),
            "severity_ratios": {
                "HIGH": severity_ratio_entry(
                    1 / 4,
                    (
                        "production incident severity shape inherited from the shipped profile, "
                        "not a measured market price"
                    ),
                ),
                "MEDIUM": severity_ratio_entry(
                    1 / 24,
                    (
                        "production incident severity shape inherited from the shipped profile, "
                        "not a measured market price"
                    ),
                ),
                "LOW": severity_ratio_entry(
                    1 / 120,
                    (
                        "production incident severity shape inherited from the shipped profile, "
                        "not a measured market price"
                    ),
                ),
            },
        },
        "benchmark-publication": {
            "user": "the maintainer publishing an environment others will score against",
            "decision": "publish, revise, or withdraw the benchmark artifact",
            "components": {
                "wasted_compute": {"gpu_hours": compute_gpu_inputs()["gpu_hours"]},
                "notice_h": assumed(
                    [20, 100],
                    "engineer-hours",
                    (
                        "publication defects are often found only after downstream use, so notice "
                        "is slower than for one private run"
                    ),
                ),
                "public_repair_h": sourced(
                    {"low": 141.6, "point": 495.55, "high": 849.5},
                    "engineer-hours",
                    "https://openai.com/index/introducing-swe-bench-verified/",
                    (
                        "OpenAI, 'Introducing SWE-bench Verified' (2024), 93 developers and 1699 "
                        "samples as used by results/cost_unit.json ceiling"
                    ),
                ),
                "downstream_correction_h": assumed(
                    [100, 1200],
                    "engineer-hours",
                    (
                        "coordinating downstream corrections, re-runs, disclosure and re-review "
                        "after others have scored against the benchmark; deliberately wide because "
                        "citation impact differs"
                    ),
                ),
            },
            "false_alarm_hours": assumed(
                [4, 16],
                "engineer-hours",
                (
                    "public adjudication of a false alarm is costlier than private review; "
                    "measured proxy remains blocked on v2 labels"
                ),
            ),
            "severity_ratios": {
                "HIGH": severity_ratio_entry(
                    0.3,
                    ("publication severity shape inherited from the shipped profile, not a measured market price"),
                ),
                "MEDIUM": severity_ratio_entry(
                    0.05,
                    ("publication severity shape inherited from the shipped profile, not a measured market price"),
                ),
                "LOW": severity_ratio_entry(
                    0.01,
                    ("publication severity shape inherited from the shipped profile, not a measured market price"),
                ),
            },
        },
    }


def arm_losses_with_ratios(critical: float, ratios: dict[Severity, float], false_alarm: float) -> dict[str, float]:
    run = read(ROOT / "results/full_run.json")
    costs = {sev: critical * ratio for sev, ratio in ratios.items()}
    out: dict[str, float] = {}
    for arm, by_env in run["arm_detections"].items():
        total = 0.0
        for env, row in run["per_env"].items():
            planted = set(row["planted"])
            detected = set(by_env[env])
            missed = planted - detected
            spurious = detected - planted
            total += sum(costs[DEFAULT_SEVERITY[DefectClass(d)]] for d in missed) + false_alarm * len(spurious)
        out[arm] = round(total, 4)
    return out


def ratio_sensitivity() -> list[dict[str, Any]]:
    shipped = profile_constants("research-run")
    critical = shipped["critical"]
    base_ratios = {
        Severity.CRITICAL: 1.0,
        Severity.HIGH: shipped["high"] / critical,
        Severity.MEDIUM: shipped["medium"] / critical,
        Severity.LOW: shipped["low"] / critical,
    }
    rows = []
    for severity in (Severity.HIGH, Severity.MEDIUM, Severity.LOW):
        for factor in (0.5, 2.0):
            ratios = dict(base_ratios)
            ratios[severity] = base_ratios[severity] * factor
            losses = arm_losses_with_ratios(critical, ratios, shipped["false_alarm"])
            rows.append(
                {
                    "severity": severity.value,
                    "factor": factor,
                    "ratio_to_critical": round(ratios[severity], 8),
                    "assay_loss": losses["assay"],
                    "flag_everything_loss": losses["flag_everything"],
                    "assay_saving_over_flag_everything": round(losses["flag_everything"] - losses["assay"], 4),
                    "assay_beats_flag_everything": losses["assay"] < losses["flag_everything"],
                    "method": (
                        "affine recomputation from results/full_run.json arm_detections with CRITICAL "
                        "and false_alarm fixed"
                    ),
                }
            )
    return rows


def build() -> dict[str, Any]:
    cost_unit = read(ROOT / "results/cost_unit.json")
    spot = float(cost_unit["floor"]["spot_usd_per_hour"])
    profiles = {name: derive_profile(name, spec, BLS_WAGE, spot) for name, spec in scenario_specs().items()}
    profiles["flat"] = {
        "derived": None,
        "why": "theorem test, not a scenario",
        "shipped": profile_constants("flat"),
    }
    return {
        "measurement": "component derivation of cost ranges for named users; constants remain scenario inputs",
        "generated_by": "scripts/derive_costs.py",
        "no_network": True,
        "input_kinds": ["measured", "sourced", "assumed"],
        "assumption_warning": (
            "assumed ranges are assumptions, not measurements; the false-alarm review-time proxy "
            "remains assumed until real blind human labels produce minutes_logged"
        ),
        "context": {
            "cost_unit": {
                "path": "results/cost_unit.json",
                "floor_range_engineer_hours": cost_unit["floor"]["range_engineer_hours"],
                "ceiling_range_engineer_hours": cost_unit["ceiling"]["range_engineer_hours"],
                "shipped_sits_inside_the_bound": cost_unit["shipped_sits_inside_the_bound"],
                "crossover_from_cost_sensitivity": cost_unit["crossover_from_cost_sensitivity"],
            }
        },
        "profile_input_bindings": profile_input_bindings(),
        "profiles": profiles,
        "ratio_sensitivity": ratio_sensitivity(),
        "shipped_constants_were_not_changed": True,
    }


def canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=1, sort_keys=True) + "\n").encode("utf-8")


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(canonical_json_bytes(obj))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "results/cost_derivation.json"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        data = build()
    except ProfileBindingError as exc:
        print(f"cost profile binding error: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    if args.check:
        if not out.exists() or out.read_bytes() != canonical_json_bytes(data):
            print(f"cost derivation differs from {out}", file=sys.stderr)
            return 1
        print("cost derivation reproduces byte-for-byte")
        return 0
    write_json(out, data)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
