"""The three model-dependent headline rows follow from their stored logs.

Nobody without `qwen3:8b` and `claude-cli:sonnet` can re-run those arms. What
can be checked offline is that the published loss is what the stored model
output produces, and where the stored output is too truncated to say.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _mod():
    spec = importlib.util.spec_from_file_location("_replay_model_arms", ROOT / "scripts/replay_model_arms.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_replay_model_arms"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_published_artifact_is_what_the_script_builds_now():
    built = json.loads(json.dumps(_mod().build()))
    stored = json.loads((ROOT / "results/model_arm_replay.json").read_text(encoding="utf-8"))
    assert built == stored


def test_each_model_row_rescored_from_stored_detections_gives_the_published_loss():
    arms = _mod().build()["arms"]
    assert {a: r["rescored_expected_loss"] for a, r in arms.items()} == {
        "direct_prompt": 2343.0,
        "agent_with_tools": 2746.0,
        "assay+auditor": 44.0,
    }
    assert all(r["loss_reproduced"] and not r["differ"] for r in arms.values())


def test_direct_prompt_counts_vacuous_agreement_and_auditor_replays_completely():
    arms = _mod().build()["arms"]
    direct = arms["direct_prompt"]
    assert direct["n_replayed_equal"] == 33
    assert direct["n_genuine_reparse"] == 29
    assert direct["n_vacuous_agreement"] == 4
    assert direct["log_reproduces_detections"] is False
    assert direct["transcript_only_expected_loss"] == 2343.0
    aud = arms["assay+auditor"]
    assert aud["n_replayed_equal"] == 33 and aud["overrides_not_joined"] == []
    assert len(aud["withheld_environments"]) == 4


def test_the_tool_agent_row_is_only_partly_replayable_and_says_so():
    """Five verdicts were cut by the 300-character log; they are not assumed."""
    row = _mod().build()["arms"]["agent_with_tools"]
    assert row["n_replayed_equal"] == 28
    assert row["n_genuine_reparse"] == 25
    assert row["n_vacuous_agreement"] == 3
    assert len(row["verdict_not_recoverable_from_truncated_log"]) == 5
    assert row["transcript_only_expected_loss"] == 2778.0
    assert row["log_reproduces_detections"] is False


def test_a_tampered_log_is_caught():
    mod = _mod()
    payload = json.loads(mod.SOURCE.read_text(encoding="utf-8"))
    env = "fixture/artifact_splits"
    payload["arm_logs"]["direct_prompt"][env] = ['{"defects": ["GOLD_FAILS"]}']
    assert mod.replay_llm_arm(payload, "direct_prompt")["differ"] == [env]
    payload["arm_logs"]["assay+auditor"]["overrides"] = [
        o for o in payload["arm_logs"]["assay+auditor"]["overrides"] if o["probe"] != "separability"
    ]
    assert len(mod.replay_auditor(payload)["differ"]) == 3
