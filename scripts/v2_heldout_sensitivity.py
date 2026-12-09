#!/usr/bin/env python3
"""Post hoc sensitivity for the v2 held-out run.

The registered frame said every task had never been built here. After the run,
adversarial verification found commit f454490: the 17 `risk_token:multimodal`
tasks had been opened in stalled wild-sweep runs and then removed from swept
scope. This script does not touch the frozen measurement. It recomputes the
same frozen arithmetic after removing exactly those 17 tasks, and writes the
result as a labelled post hoc sensitivity artifact.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay import heldout  # noqa: E402
from assay.costs import load  # noqa: E402

FROZEN = ROOT / heldout.FROZEN_DIR
RUNS = ROOT / heldout.RUNS_DIR
OUT = ROOT / "results" / "v2_heldout"
PROFILES = ["research-run", "production-training", "benchmark-publication", "flat"]
RULE = "risk_token:multimodal"
EVIDENCE_COMMIT = "f454490"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path: Path, payload) -> None:
    path.write_text(json.dumps(payload, indent=1, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> int:
    frame_all = read(FROZEN / "frame.json")["tasks"]
    excluded = sorted(r["task"] for r in frame_all if r["static_rule"] == RULE)
    frame = [r for r in frame_all if r["static_rule"] != RULE]
    runs = {p.stem: read(p) for p in sorted(RUNS.glob("*.json"))}
    result = heldout.score(
        frame,
        read(FROZEN / "labels.json"),
        read(FROZEN / "floor.json"),
        runs,
        {name: load(name) for name in PROFILES},
    )
    payload = {
        "measurement": "post hoc sensitivity: drop frame tasks opened in the stalled pre-freeze wild-sweep runs",
        "post_hoc": True,
        "reason": (
            "adversarial verification found that the registered 'never built' premise was false "
            "for the 17 risk_token:multimodal tasks; commit f454490 records those stalled runs"
        ),
        "evidence_commit": EVIDENCE_COMMIT,
        "excluded_static_rule": RULE,
        "excluded_tasks": excluded,
        "registered_score": "results/v2_heldout/score.json",
        "registered_result_remains_primary": True,
        **result,
    }
    path = OUT / "sensitivity_drop_previously_opened.json"
    write(path, payload)
    primary = result["intention_to_audit"]["profiles"][heldout.PRIMARY_PROFILE]["assay_saved_vs"][
        "transferred_constant_floor"
    ]
    print(
        f"wrote {path}: frame {len(frame)}, admitted {result['n_admitted']}, "
        f"ITT saving {primary['point']} {primary['ci95']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
