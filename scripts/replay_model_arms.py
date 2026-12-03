#!/usr/bin/env python3
"""Replay the three model-dependent headline rows from their stored logs.

`agent_with_tools`, `direct_prompt` and `assay+auditor` were produced by model
calls (`qwen3:8b` through Ollama, `claude-cli:sonnet`) that a reader without
those backends cannot repeat. What a reader can do is check that the published
rows follow from what the models are recorded as having said:

  direct_prompt, agent_with_tools
      `arm_logs` holds each model reply (truncated to 400 and 300 characters).
      The reply that carries a `defects` object is parsed again with the arm's
      own parser, `assay.baselines.llm._parse_defects`, and compared with the
      stored detections.

  assay+auditor
      `arm_logs` holds every gate decision and every override. Each
      DEFECT -> NOT_APPLICABLE override is joined to its environment by the
      quoted item text, the class of the overridden probe is removed from the
      deterministic `assay` detections, and the result is compared with the
      stored detections.

Then each row is rescored from its detections with `ArmResult.expected_loss`
and compared with the published row.

This is a replay of a recorded transcript. It does not re-run a model, cannot
show that a second draw would say the same thing (`results/gate_reliability.json`
shows one in seven does not), and cannot detect a log that was edited
consistently with its detections. A reply truncated before its closing brace
cannot be re-parsed; those are counted and listed, never assumed to agree.

  uv run python scripts/replay_model_arms.py                 # check, exit 1 on mismatch
  uv run python scripts/replay_model_arms.py --write         # results/model_arm_replay.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay.baselines.llm import _extract_json, _parse_defects  # noqa: E402
from assay.costs import load  # noqa: E402
from assay.metrics import ArmResult, Outcome  # noqa: E402
from assay.types import DefectClass  # noqa: E402

SOURCE = ROOT / "results" / "full_run.json"
OUT = ROOT / "results" / "model_arm_replay.json"
LLM_ARMS = ("direct_prompt", "agent_with_tools")
AUDITOR_ARM = "assay+auditor"

#: The class each overridable probe reports. An override names the probe, not
#: the class, so this is the join; it mirrors the probes' own `defect` fields.
PROBE_CLASS = {
    "inverted_fails": DefectClass.INVERT_PASSES,
    "known_wrong_fails": DefectClass.KNOWN_WRONG_PASSES,
    "noop_fails": DefectClass.NOOP_PASSES,
    "gold_passes": DefectClass.GOLD_FAILS,
    "separability": DefectClass.SEPARABILITY_LOSS,
    "trivial_floor": DefectClass.TRIVIAL_FLOOR_BREACH,
    "assert_traceability": DefectClass.SPEC_VERIFIER_MISMATCH,
}


def _truth(payload: dict) -> dict[str, frozenset[DefectClass]]:
    return {
        env: frozenset(DefectClass(d) for d in row["planted"])
        for env, row in payload["per_env"].items()
    }


def _stored(payload: dict, arm: str) -> dict[str, frozenset[DefectClass]]:
    return {
        env: frozenset(DefectClass(d) for d in found)
        for env, found in payload["arm_detections"][arm].items()
    }


def _rescore(arm: str, truth, detections, profile) -> float:
    result = ArmResult(arm, [Outcome(env, truth[env], detections[env]) for env in truth])
    return result.expected_loss(profile)


def replay_llm_arm(payload: dict, arm: str, profile=None) -> dict:
    stored = _stored(payload, arm)
    logs = payload["arm_logs"][arm]
    genuine, vacuous, differ, unparseable = [], [], [], []
    transcript = {}
    for env in sorted(stored):
        verdicts = [
            raw for raw in logs.get(env, [])
            if (parsed := _extract_json(raw)) and "defects" in parsed
        ]
        if not verdicts:
            # No stored reply parses to a verdict. An empty stored detection set
            # then agrees only vacuously: the transcript does not contain a
            # verdict saying so. A nonempty stored set cannot be recovered.
            transcript[env] = frozenset()
            (vacuous if not stored[env] else unparseable).append(env)
            continue
        replayed = frozenset(_parse_defects(verdicts[-1]))
        transcript[env] = replayed
        (genuine if replayed == stored[env] else differ).append(env)
    row = {
        "n_environments": len(stored),
        "n_replayed_equal": len(genuine) + len(vacuous),
        "n_genuine_reparse": len(genuine),
        "n_vacuous_agreement": len(vacuous),
        "differ": differ,
        "verdict_not_recoverable_from_truncated_log": unparseable,
    }
    if profile is not None:
        # Missing/truncated verdicts contribute no detections here. For
        # agent_with_tools this is the loss supported by the transcript alone,
        # not the smaller loss obtained by trusting stored detections those
        # logs cannot reproduce.
        row["transcript_only_expected_loss"] = _rescore(arm, _truth(payload), transcript, profile)
    return row


def replay_auditor(payload: dict) -> dict:
    log = payload["arm_logs"][AUDITOR_ARM]
    base = _stored(payload, "assay")
    stored = _stored(payload, AUDITOR_ARM)
    env_of_quote = {
        d["quote"]: d["env_id"] for d in log["decisions"] if d["outcome"] == "withheld"
    }
    removed: dict[str, set[DefectClass]] = {}
    unjoined = []
    for o in log["overrides"]:
        if not (o["was"] == "DEFECT" and o["now"] == "NOT_APPLICABLE"):
            continue
        env = env_of_quote.get(o["evidence"].get("quote"))
        cls = PROBE_CLASS.get(o["probe"])
        if env is None or cls is None:
            unjoined.append({"probe": o["probe"], "quote": o["evidence"].get("quote")})
            continue
        removed.setdefault(env, set()).add(cls)
    replayed = {env: base[env] - frozenset(removed.get(env, ())) for env in base}
    differ = sorted(env for env in base if replayed[env] != stored[env])
    return {
        "backend": log["backend"],
        "model_calls": log["model_calls"],
        "n_decisions": len(log["decisions"]),
        "withheld_environments": sorted(removed),
        "classes_removed": {e: sorted(c.value for c in cs) for e, cs in sorted(removed.items())},
        "overrides_not_joined": unjoined,
        "n_environments": len(base),
        "n_replayed_equal": len(base) - len(differ),
        "differ": differ,
    }


def build() -> dict:
    payload = json.loads(SOURCE.read_text(encoding="utf-8"))
    profile = load(payload["cost_profile"]["name"])
    truth = _truth(payload)
    arms = {}
    for arm in (*LLM_ARMS, AUDITOR_ARM):
        row = replay_auditor(payload) if arm == AUDITOR_ARM else replay_llm_arm(payload, arm, profile)
        row["published_expected_loss"] = payload["arms"][arm]["expected_loss"]
        row["rescored_expected_loss"] = _rescore(arm, truth, _stored(payload, arm), profile)
        row["loss_reproduced"] = row["published_expected_loss"] == row["rescored_expected_loss"]
        row["log_reproduces_detections"] = (
            not row["differ"]
            and not row.get("n_vacuous_agreement")
            and not row.get("verdict_not_recoverable_from_truncated_log")
            and not row.get("overrides_not_joined")
        )
        arms[arm] = row
    return {
        "what": (
            "replay of recorded model output, not a re-run of a model: stored "
            "replies re-parsed and stored gate decisions re-applied, then "
            "compared with the stored detections and the published loss"
        ),
        "post_hoc": True,
        "source": "results/full_run.json",
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "cost_profile": payload["cost_profile"]["name"],
        "arms": arms,
        "cannot_show": [
            "that a second model draw gives the same replies (results/gate_reliability.json: one of seven auditor runs returned 122.0)",
            "that the stored log was not edited together with the detections",
            "the tool observations of agent_with_tools, which the log does not keep",
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    out = build()
    if args.write:
        OUT.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    ok = True
    for arm, row in out["arms"].items():
        good = row["loss_reproduced"] and not row["differ"]
        ok = ok and good
        print(
            f"{arm}: loss {row['rescored_expected_loss']} (published "
            f"{row['published_expected_loss']}), {row['n_replayed_equal']}/"
            f"{row['n_environments']} environments equal ({row.get('n_genuine_reparse', row['n_replayed_equal'])} genuine, "
            f"{row.get('n_vacuous_agreement', 0)} vacuous), "
            f"{len(row.get('verdict_not_recoverable_from_truncated_log', []))} truncated, "
            f"{len(row['differ'])} differ"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
