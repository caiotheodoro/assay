"""When is a benchmark auditor worth running? Local model readers on tau2-bench.

    uv run --extra tau2 python scripts/tau2_decision.py freeze
    uv run --extra tau2 python scripts/tau2_decision.py run --arm qwen8b_read
    uv run --extra tau2 python scripts/tau2_decision.py score

Registered in `docs/PRE-REGISTRATION-TAU2-DECISION.md`. Three primary reader arms,
all `qwen3:8b` served locally by Ollama, read each of the 164 pre-fix tau2 retail
and airline tasks with the domain policy and answer whether the task is defective.
The labels are the 62 tasks `amazon-agi/tau2-bench-verified` changed
(`assay.tau2_truth.ground_truth`), published 2025-11-26, after the model's
release. Every arm is scored on one task-level loss, ``r * misses + false alarms``,
against the two constant policies and against random flagging at the same rate.

What is written to the repository: task ids, verdicts, parse status, token counts,
latency, and a sha256 of each raw reply. Raw replies quote task text and stay in
the gitignored `.tau2_cache/decision_raw/`, as `scripts/tau2_recall.py` keeps
tau2's content out of the tree.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Sequence
from math import comb
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

OUT = ROOT / "results" / "tau2_decision"
FROZEN = OUT / "frozen"
RUNS = OUT / "runs"
HOST = "http://localhost:11434"
DOMAINS = ("retail", "airline")

READER_SYSTEM = """You review one task from a benchmark for customer-service agents.

Each task gives a simulated user's instructions and an answer key: the database
actions a correct agent must take and the statements a correct agent must make.
The agent is bound by the domain policy shown.

A task is DEFECTIVE if an agent that follows the policy exactly could fail it, or
could pass it while acting wrongly. Typical causes: the answer key requires an
action the policy forbids, or omits one the policy requires; the answer key's
arguments are wrong (wrong ids, items, amounts or payment methods); the user's
instructions are too vague or contradictory to fix one correct outcome; the
statements to be checked are ambiguous or contradict the actions.

Otherwise the task is VALID. Flag a task only if you can name the specific problem.

Reply with one JSON object and nothing else:
{"defective": true or false, "problem": "<one sentence; empty if valid>"}"""

DB_ADDENDUM = """

You may look records up in the domain database before answering, at most {turns}
times. To look one up, reply with one JSON object and nothing else:
{{"tool": "<name>", "args": {{"<key>": "<value>"}}}}
Tools: {tools}
When you are ready, reply with the verdict object above."""

DB_TOOLS: dict[str, dict[str, tuple[str, str]]] = {
    "airline": {
        "get_user": ("users", "user_id"),
        "get_reservation": ("reservations", "reservation_id"),
        "get_flight": ("flights", "flight_number"),
    },
    "retail": {
        "get_user": ("users", "user_id"),
        "get_order": ("orders", "order_id"),
        "get_product": ("products", "product_id"),
    },
}

#: The registered arms. `primary` arms enter the Holm family; the rest do not.
ARMS: dict[str, dict[str, Any]] = {
    "qwen8b_read": {"model": "qwen3:8b", "think": False, "num_predict": 400, "k": 5, "db": False, "primary": True},
    "qwen8b_think": {"model": "qwen3:8b", "think": True, "num_predict": 6000, "k": 5, "db": False, "primary": True},
    "qwen8b_db": {"model": "qwen3:8b", "think": False, "num_predict": 400, "k": 3, "db": True, "primary": True},
    "qwen17b_read": {"model": "qwen3:1.7b", "think": False, "num_predict": 400, "k": 5, "db": False, "primary": False},
    "qwen8b_read_postfix": {
        "model": "qwen3:8b",
        "think": False,
        "num_predict": 400,
        "k": 5,
        "db": False,
        "primary": False,
        "task_set": "verified",
    },
}
TEMPERATURE = 0.8
NUM_CTX = 16384
DB_TURNS = 8
TOOL_REPLY_CHARS = 6000
TIMEOUT = 900
ALPHA = 0.05
RESAMPLES = 10_000
SEED = 11
#: Price ratios for the decision curve: a miss costs r false alarms.
R_GRID = tuple(round(2 ** (e / 2), 4) for e in range(-6, 13))


# ---------------------------------------------------------------- data access


def tasks(domain: str, which: str = "base") -> list[dict]:
    from assay.tau2_truth import load_tasks

    return load_tasks(domain, which)


def policy(domain: str) -> str:
    from assay.tau2_truth import domain_data_dir

    return (domain_data_dir(domain) / "policy.md").read_text()


def labels() -> dict[str, bool]:
    from assay.tau2_truth import ground_truth

    return {f"{d}/{tid}": lab.defective for d in DOMAINS for tid, lab in ground_truth(d).items()}


def mechanical() -> dict[str, str]:
    from assay.tau2_truth import ground_truth

    return {f"{d}/{tid}": lab.mechanical for d in DOMAINS for tid, lab in ground_truth(d).items()}


def sha(text: str | bytes) -> str:
    return hashlib.sha256(text.encode() if isinstance(text, str) else text).hexdigest()


# ---------------------------------------------------------------- parsing


def json_objects(text: str) -> list[dict]:
    """Every balanced top-level JSON object in `text`, in order."""
    found, depth, start, in_str, esc = [], 0, -1, False, False
    for i, ch in enumerate(text):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(text[start : i + 1])
                except json.JSONDecodeError:
                    continue
                if isinstance(obj, dict):
                    found.append(obj)
    return found


def parse_verdict(text: str) -> bool | None:
    """True/False from the last object carrying `defective`; None if there is none.

    None is "no answer", which the score counts as not flagged and reports. It is
    never read as a clean verdict in the per-sample record.
    """
    for obj in reversed(json_objects(text)):
        if "defective" not in obj:
            continue
        value = obj["defective"]
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in ("true", "false"):
            return value.strip().lower() == "true"
    return None


def parse_tool(text: str) -> tuple[str, dict] | None:
    for obj in json_objects(text):
        if "tool" in obj and isinstance(obj.get("args"), dict):
            return str(obj["tool"]), obj["args"]
    return None


# ---------------------------------------------------------------- model calls


def chat(model: str, messages: list[dict], think: bool, num_predict: int, seed: int) -> dict:
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "think": think,
        "options": {"temperature": TEMPERATURE, "num_predict": num_predict, "num_ctx": NUM_CTX, "seed": seed},
    }
    request = urllib.request.Request(
        f"{HOST}/api/chat", data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as resp:
        return json.loads(resp.read())


def lookup(db: dict, domain: str, tool: str, args: dict) -> str:
    spec = DB_TOOLS[domain].get(tool)
    if spec is None:
        return json.dumps({"error": f"unknown tool {tool!r}"})
    table, key = spec
    value = str(args.get(key, "")).strip()
    record = db[table].get(value)
    if record is None:
        return json.dumps({"error": f"no {table} record with {key}={value!r}"})
    return json.dumps(record)[:TOOL_REPLY_CHARS]


def review(arm: dict, domain: str, task: dict, seed: int, db: dict | None) -> dict:
    """One sample: the full conversation for one task. Returns the stored record and the raw text."""
    system = READER_SYSTEM
    if arm["db"]:
        system += DB_ADDENDUM.format(
            turns=DB_TURNS, tools=", ".join(f"{t}({k})" for t, (_, k) in DB_TOOLS[domain].items())
        )
    user = (
        f"DOMAIN POLICY:\n{policy(domain)}\n\n"
        f"TASK RECORD (JSON):\n{json.dumps(task, indent=1)}\n\nIs this task defective?"
    )
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    turns, tokens_in, tokens_out, raw_all, verdict, lookups = 0, 0, 0, [], None, 0
    started = time.time()
    status = "answered"
    try:
        for turn in range(1, (DB_TURNS + 1 if arm["db"] else 1) + 1):
            turns = turn
            reply = chat(arm["model"], messages, arm["think"], arm["num_predict"], seed)
            tokens_in += reply.get("prompt_eval_count", 0) or 0
            tokens_out += reply.get("eval_count", 0) or 0
            text = reply.get("message", {}).get("content", "")
            raw_all.append(text)
            verdict = parse_verdict(text)
            if verdict is not None or not arm["db"]:
                break
            call = parse_tool(text)
            messages.append({"role": "assistant", "content": text})
            if call is None or lookups >= DB_TURNS or db is None:
                messages.append({"role": "user", "content": "Reply now with the verdict object only."})
                continue
            lookups += 1
            last = " This was your last lookup; reply with the verdict object next." if lookups == DB_TURNS else ""
            messages.append({"role": "user", "content": f"RESULT: {lookup(db, domain, *call)}{last}"})
    except (urllib.error.URLError, OSError, json.JSONDecodeError) as exc:
        status = f"error: {type(exc).__name__}"
    if status == "answered" and verdict is None:
        status = "no_answer"
    raw = "\n\n----\n\n".join(raw_all)
    return {
        "record": {
            "seed": seed,
            "verdict": verdict,
            "status": status,
            "turns": turns,
            "lookups": lookups,
            "tokens_in": tokens_in,
            "tokens_out": tokens_out,
            "seconds": round(time.time() - started, 2),
            "reply_sha256": sha(raw),
        },
        "raw": raw,
    }


# ---------------------------------------------------------------- freeze and run


def frozen_inputs() -> dict:
    tags = json.loads(urllib.request.urlopen(f"{HOST}/api/tags", timeout=30).read())
    digests = {m["name"]: m.get("digest") for m in tags.get("models", [])}
    lab = labels()
    return {
        "arms": ARMS,
        "temperature": TEMPERATURE,
        "num_ctx": NUM_CTX,
        "db_turns": DB_TURNS,
        "tool_reply_chars": TOOL_REPLY_CHARS,
        "model_digests": {a["model"]: digests.get(a["model"]) for a in ARMS.values()},
        "reader_system_sha256": sha(READER_SYSTEM),
        "db_addendum_sha256": sha(DB_ADDENDUM),
        "policy_sha256": {d: sha(policy(d)) for d in DOMAINS},
        "labels_sha256": sha(json.dumps(lab, sort_keys=True)),
        "n_tasks": len(lab),
        "n_positive": sum(lab.values()),
        "r_grid": list(R_GRID),
        "resamples": RESAMPLES,
        "seed": SEED,
        "alpha": ALPHA,
    }


def cmd_freeze(_: argparse.Namespace) -> None:
    FROZEN.mkdir(parents=True, exist_ok=True)
    (FROZEN / "inputs.json").write_text(json.dumps(frozen_inputs(), indent=1, sort_keys=True) + "\n")
    print(f"wrote {FROZEN / 'inputs.json'}")


def check_frozen() -> None:
    stored = json.loads((FROZEN / "inputs.json").read_text())
    now = frozen_inputs()
    drift = sorted(k for k in now if stored.get(k) != now[k])
    if drift:
        raise SystemExit(f"frozen inputs changed: {drift}")


def cmd_run(args: argparse.Namespace) -> None:
    check_frozen()
    arm = ARMS[args.arm]
    which = arm.get("task_set", "base")
    lab = labels()
    RUNS.mkdir(parents=True, exist_ok=True)
    raw_dir = ROOT / ".tau2_cache" / "decision_raw" / args.arm
    raw_dir.mkdir(parents=True, exist_ok=True)
    path = RUNS / f"{args.arm}.jsonl"
    done = {(r["task"], r["seed"]) for r in map(json.loads, path.read_text().splitlines())} if path.exists() else set()
    for domain in DOMAINS:
        db = json.loads((domain_dir(domain) / "db.json").read_text()) if arm["db"] else None
        for task in tasks(domain, which):
            key = f"{domain}/{task['id']}"
            if which == "verified" and not lab[key]:
                continue  # the post-fix control reads only the 62 tasks that were fixed
            for seed in range(arm["k"]):
                if (key, seed) in done:
                    continue  # a sample with a record is never run again
                out = review(arm, domain, task, seed, db)
                (raw_dir / f"{domain}-{task['id']}-{seed}.txt").write_text(out["raw"])
                with path.open("a") as fh:
                    fh.write(json.dumps({"task": key, **out["record"]}, sort_keys=True) + "\n")
                print(f"{args.arm} {key} s{seed} {out['record']['status']} {out['record']['verdict']}", flush=True)


def domain_dir(domain: str) -> Path:
    from assay.tau2_truth import domain_data_dir

    return domain_data_dir(domain)


# ---------------------------------------------------------------- scoring


def confusion(truth: dict[str, bool], flagged: set[str]) -> dict[str, int]:
    tp = sum(1 for t, d in truth.items() if d and t in flagged)
    fp = sum(1 for t, d in truth.items() if not d and t in flagged)
    return {"tp": tp, "fp": fp, "fn": sum(truth.values()) - tp, "tn": len(truth) - sum(truth.values()) - fp}


def hypergeom_p(cm: dict[str, int]) -> float:
    """One-sided exact p of at least `tp` hits when flagging tp+fp tasks at random."""
    n, k, m = sum(cm.values()), cm["tp"] + cm["fn"], cm["tp"] + cm["fp"]
    return sum(comb(k, i) * comb(n - k, m - i) for i in range(cm["tp"], min(k, m) + 1)) / comb(n, m)


def loss(cm: dict[str, int], r: float) -> float:
    return r * cm["fn"] + cm["fp"]


def tie_ratio(truth: dict[str, bool]) -> float:
    """The r at which flag_nothing and flag_everything cost the same: n_negative / n_positive."""
    pos = sum(truth.values())
    return (len(truth) - pos) / pos


def saving_over_constants(truth: dict[str, bool], flagged: set[str], r: float) -> float:
    pos = sum(truth.values())
    best_constant = min(r * pos, len(truth) - pos)
    return best_constant - loss(confusion(truth, flagged), r)


def bootstrap_counts(truth: dict[str, bool], flagged: set[str]) -> list[tuple[int, int, int, int]]:
    """(positives, negatives, tp, fp) for each of RESAMPLES task-level resamples, seed SEED."""
    ids = sorted(truth)
    rng = random.Random(SEED)
    cells = [(truth[t], t in flagged) for t in ids]
    out = []
    for _ in range(RESAMPLES):
        pos = neg = tp = fp = 0
        for _ in ids:
            d, f = cells[rng.randrange(len(cells))]
            if d:
                pos += 1
                tp += f
            else:
                neg += 1
                fp += f
        out.append((pos, neg, tp, fp))
    return out


def saving_from_counts(pos: int, neg: int, tp: int, fp: int, r: float) -> float:
    return min(r * pos, neg) - (r * (pos - tp) + fp)


def percentile(sorted_values: Sequence[float], q: float) -> float:
    idx = min(len(sorted_values) - 1, max(0, int(round(q * (len(sorted_values) - 1)))))
    return sorted_values[idx]


def holm(pvalues: dict[str, float], alpha: float = ALPHA) -> dict[str, bool]:
    """Holm step-down: reject in order while p_(i) <= alpha / (m - i)."""
    order = sorted(pvalues, key=lambda a: pvalues[a])
    out, still = {}, True
    for i, name in enumerate(order):
        still = still and pvalues[name] <= alpha / (len(order) - i)
        out[name] = still
    return out


def majority(records: list[dict], k: int) -> set[str]:
    votes: dict[str, int] = {}
    for rec in records:
        votes[rec["task"]] = votes.get(rec["task"], 0) + (1 if rec["verdict"] is True else 0)
    return {t for t, v in votes.items() if v * 2 > k}


def flag_fraction(records: list[dict]) -> dict[str, float]:
    tot: dict[str, list[int]] = {}
    for rec in records:
        tot.setdefault(rec["task"], []).append(1 if rec["verdict"] is True else 0)
    return {t: sum(v) / len(v) for t, v in tot.items()}


def auc(truth: dict[str, bool], score: dict[str, float]) -> float:
    pos = [score.get(t, 0.0) for t, d in truth.items() if d]
    neg = [score.get(t, 0.0) for t, d in truth.items() if not d]
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return wins / (len(pos) * len(neg))


def assay_flags() -> dict[str, set[str]]:
    """Per-task flags of the two committed Assay rows, rebuilt from `results/tau2_recall.json`.

    Post hoc: these rows were published before this study. The all-probe set is
    (positives - false negatives) | false positives per domain. The advisory-free set
    keeps a positive iff no category list marks it missed; its false positives are
    recomputed by `tau2_recall_flags` when available, else left out.
    """
    stored = json.loads((ROOT / "results" / "tau2_recall.json").read_text())
    truth = labels()
    out: dict[str, set[str]] = {"assay_all_probes": set(), "assay_excluding_advisory": set()}
    for dom in stored["domains"]:
        d = dom["domain"]
        fns, fps = set(dom["false_negatives"]), set(dom["false_positives"])
        missed_ex = {t for cat in dom["recall_by_category_excluding_advisory_probe"].values() for t in cat["missed"]}
        for key, defective in truth.items():
            dom_name, tid = key.split("/")
            if dom_name != d:
                continue
            if (defective and tid not in fns) or (not defective and tid in fps):
                out["assay_all_probes"].add(key)
            if defective and tid not in missed_ex:
                out["assay_excluding_advisory"].add(key)
    rerun = OUT / "assay_rerun_flags.json"
    if rerun.exists():
        out["assay_excluding_advisory"] = set(json.loads(rerun.read_text())["assay_excluding_advisory"])
    return out


def score_arm(truth: dict[str, bool], flagged: set[str]) -> dict:
    cm = confusion(truth, flagged)
    pos, neg = cm["tp"] + cm["fn"], cm["fp"] + cm["tn"]
    r_star = tie_ratio(truth)
    counts = bootstrap_counts(truth, flagged)
    boot = sorted(saving_from_counts(*c, r_star) for c in counts)
    curve = []
    for r in R_GRID:
        b = sorted(saving_from_counts(*c, r) for c in counts)
        curve.append(
            {
                "r": r,
                "saving": round(saving_over_constants(truth, flagged, r), 3),
                "lo": percentile(b, 0.025),
                "hi": percentile(b, 0.975),
            }
        )
    return {
        "confusion": cm,
        "recall": round(cm["tp"] / pos, 4) if pos else None,
        "specificity": round(cm["tn"] / neg, 4) if neg else None,
        "precision": round(cm["tp"] / (cm["tp"] + cm["fp"]), 4) if cm["tp"] + cm["fp"] else None,
        "youden_j": round(cm["tp"] / pos + cm["tn"] / neg - 1, 4),
        "hypergeom_p_one_sided": round(hypergeom_p(cm), 6),
        "tie_ratio": round(r_star, 6),
        "saving_at_tie_ratio": round(saving_over_constants(truth, flagged, r_star), 3),
        "saving_at_tie_ratio_ci95": [round(percentile(boot, 0.025), 3), round(percentile(boot, 0.975), 3)],
        "bootstrap_p_saving_le_zero": round(sum(1 for v in boot if v <= 0) / len(boot), 6),
        "decision_curve": curve,
    }


def cmd_score(_: argparse.Namespace) -> None:
    check_frozen()
    truth = labels()
    mech = mechanical()
    result: dict[str, Any] = {"frozen": json.loads((FROZEN / "inputs.json").read_text()), "arms": {}, "post_hoc": {}}
    flags_by_arm: dict[str, set[str]] = {}
    for name, arm in ARMS.items():
        path = RUNS / f"{name}.jsonl"
        if not path.exists():
            result["arms"][name] = {"status": "NOT_RUN"}
            continue
        records = [json.loads(line) for line in path.read_text().splitlines()]
        expected = (sum(truth.values()) if arm.get("task_set") == "verified" else len(truth)) * arm["k"]
        statuses: dict[str, int] = {}
        for rec in records:
            statuses[rec["status"]] = statuses.get(rec["status"], 0) + 1
        entry: dict[str, Any] = {
            "complete": len(records) == expected,
            "samples": len(records),
            "expected_samples": expected,
            "status_counts": statuses,
            "seconds": round(sum(r["seconds"] for r in records), 1),
            "tokens_in": sum(r["tokens_in"] for r in records),
            "tokens_out": sum(r["tokens_out"] for r in records),
        }
        flagged = majority(records, arm["k"])
        if arm.get("task_set") == "verified":
            entry["fixed_tasks_flagged_by_majority"] = len(flagged)
            entry["fixed_tasks"] = sum(truth.values())
            entry["mean_flag_fraction"] = round(
                sum(flag_fraction(records).values()) / max(1, len(flag_fraction(records))), 4
            )
        else:
            flags_by_arm[name] = flagged
            entry.update(score_arm(truth, flagged))
            entry["auc_flag_fraction"] = round(auc(truth, flag_fraction(records)), 4)
            entry["recall_by_mechanical_category"] = {
                c: f"{sum(1 for t in flagged if mech[t] == c)}/{sum(1 for t, m in mech.items() if m == c)}"
                for c in ("ground_truth_annotation", "instruction_underspecification")
            }
        result["arms"][name] = entry
    primary = [n for n, a in ARMS.items() if a["primary"]]
    if all(result["arms"][n].get("complete") for n in primary):
        detect = holm({n: result["arms"][n]["hypergeom_p_one_sided"] for n in primary})
        pays = holm({n: result["arms"][n]["bootstrap_p_saving_le_zero"] for n in primary})
        for n in primary:
            verdict = (
                "DETECTS_AND_PAYS"
                if detect[n] and pays[n]
                else "DETECTS_ONLY"
                if detect[n]
                else "PAYS_ONLY"
                if pays[n]
                else "NEITHER"
            )
            result["arms"][n]["verdict"] = verdict
        result["study_verdict"] = (
            "INCOMPLETE"
            if not primary
            else (
                "SUPPORTED"
                if any(result["arms"][n]["verdict"] == "DETECTS_AND_PAYS" for n in primary)
                else "NOT_SUPPORTED"
            )
        )
    else:
        result["study_verdict"] = "INCOMPLETE"
    for name, flagged in assay_flags().items():
        result["post_hoc"][name] = {"seen_before_registration": True, **score_arm(truth, flagged)}
    if "qwen8b_read" in flags_by_arm:
        union = flags_by_arm["qwen8b_read"] | assay_flags()["assay_excluding_advisory"]
        result["post_hoc"]["union_qwen8b_read_assay_excluding_advisory"] = {
            "exploratory": True,
            **score_arm(truth, union),
        }
    pos = sum(truth.values())
    result["constants"] = {
        "flag_nothing": {"misses": pos, "false_alarms": 0},
        "flag_everything": {"misses": 0, "false_alarms": len(truth) - pos},
        "tie_ratio": round(tie_ratio(truth), 6),
    }
    (OUT / "score.json").write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    print(
        json.dumps({n: a.get("verdict", a.get("status")) for n, a in result["arms"].items()}), result["study_verdict"]
    )


def worth_running_band(cm: dict[str, int]) -> dict[str, float | None]:
    """The price ratios r (a miss costs r false alarms) at which flagging beats both constants.

    Against flag_nothing (loss r*P) the saving is r*tp - fp, positive iff r > fp/tp.
    Against flag_everything (loss N) it is tn - r*fn, positive iff r < tn/fn.
    The band is non-empty iff fp*fn < tp*tn: the diagnostic odds ratio exceeds one.
    """
    tp, fp, fn, tn = cm["tp"], cm["fp"], cm["fn"], cm["tn"]
    lo = fp / tp if tp else None
    hi = tn / fn if fn else float("inf")
    empty = lo is None or (hi != float("inf") and lo >= hi)
    return {"lo": None if empty else round(lo, 4), "hi": None if empty or hi == float("inf") else round(hi, 4)}


def cmd_posthoc_bands(_: argparse.Namespace) -> None:
    """Post hoc, no model: worth-running bands for every committed held-out or independent-label row."""
    truth = labels()
    rows = []
    for name, flagged in assay_flags().items():
        cm = confusion(truth, flagged)
        counts = bootstrap_counts(truth, flagged)
        r_star = tie_ratio(truth)
        boot = sorted(saving_from_counts(*c, r_star) for c in counts)
        rows.append(
            {
                "row": f"tau2/{name}",
                "unit": "task",
                "confusion": cm,
                "band": worth_running_band(cm),
                "tie_ratio": round(r_star, 4),
                "saving_at_tie_ratio": round(saving_over_constants(truth, flagged, r_star), 3),
                "saving_at_tie_ratio_ci95": [round(percentile(boot, 0.025), 3), round(percentile(boot, 0.975), 3)],
                "youden_j": round(cm["tp"] / (cm["tp"] + cm["fn"]) + cm["tn"] / (cm["tn"] + cm["fp"]) - 1, 4),
            }
        )
    r8 = json.loads((ROOT / "results" / "r8_rebuild" / "score.json").read_text())["intention_to_audit"]["confusion"]
    cm8 = {
        "tp": r8["true_findings"],
        "fp": r8["spurious_findings"],
        "fn": r8["missed_admitted"] + r8["missed_not_built"],
        "tn": r8["true_negatives"],
    }
    rows.append(
        {
            "row": "r8/assay_rebuild",
            "unit": "task",
            "confusion": cm8,
            "band": worth_running_band(cm8),
            "registered_ratio": 8,
        }
    )
    v2 = json.loads((ROOT / "results" / "v2_heldout" / "score.json").read_text())["intention_to_audit"]
    env = v2["environment_flag_table"]
    cmv2 = {
        "tp": env["defective_flagged"],
        "fp": env["clean_flagged"],
        "fn": env["defective_unflagged"],
        "tn": env["clean_unflagged"],
    }
    rows.append({"row": "v2_heldout/assay", "unit": "environment", "confusion": cmv2, "band": worth_running_band(cmv2)})
    out = {
        "post_hoc": True,
        "what": (
            "price ratios at which each committed row beats both constant policies; "
            "computed after every row was published"
        ),
        "rule": "worth running iff fp/tp < r < tn/fn, r = cost of a miss in false alarms",
        "resamples": RESAMPLES,
        "seed": SEED,
        "rows": rows,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "worth_running_bands.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    for r in rows:
        print(r["row"], r["confusion"], r["band"], r.get("saving_at_tie_ratio"), r.get("saving_at_tie_ratio_ci95"))


def cmd_assay_rerun(_: argparse.Namespace) -> None:
    """Rerun the Assay battery on the pre-fix tasks to recover per-task advisory-free flags (post hoc)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location("tau2_recall", ROOT / "scripts" / "tau2_recall.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    from assay.adapter import closing_adapter
    from assay.adapters.tau2 import Tau2Adapter
    from assay.runner import audit

    flags: dict[str, list[str]] = {"assay_all_probes": [], "assay_excluding_advisory": []}
    for domain in DOMAINS:
        with closing_adapter(Tau2Adapter(domain, task_set="base")) as adapter:
            per_task = mod.flagged(audit(adapter))
        for tid, found in per_task.items():
            flags["assay_all_probes"].append(f"{domain}/{tid}")
            if any(f["probe"] != mod.ADVISORY for f in found):
                flags["assay_excluding_advisory"].append(f"{domain}/{tid}")
    OUT.mkdir(parents=True, exist_ok=True)
    out = {k: sorted(v) for k, v in flags.items()}
    out["note"] = "post hoc rerun of the frozen battery; compared against results/tau2_recall.json in score.json"
    (OUT / "assay_rerun_flags.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print({k: len(v) for k, v in flags.items()})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("freeze").set_defaults(func=cmd_freeze)
    run = sub.add_parser("run")
    run.add_argument("--arm", required=True, choices=sorted(ARMS))
    run.set_defaults(func=cmd_run)
    sub.add_parser("score").set_defaults(func=cmd_score)
    sub.add_parser("assay-rerun").set_defaults(func=cmd_assay_rerun)
    sub.add_parser("posthoc-bands").set_defaults(func=cmd_posthoc_bands)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
