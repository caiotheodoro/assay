"""The shipped near-duplicate probe on natural suites with author-assigned templates.

Post hoc, pilot. `scripts/contamination_sensitivity.py` measures same-template
items on pseudo-word frames, and says it is not a rate for real suites. This
script regenerates two pilots that used real ones: `apple/GSM-Symbolic` (100
templates, 50 instances each) and the eight `jkkummerfeld/text2sql-data`
datasets that carry both a question split and a query split. Each is scored
twice: once with same-template siblings on both sides of the split, once with
none.

`docs/PREDECLARATION-NATURAL-TEMPLATES.md` was committed before this file and
fixes the sources, the split rules and the counts this must equal. The script
says whether it equalled them. It does not decide whether a flag on a sibling
is a true finding; prices are given under both readings.

`docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md` was committed before the
four additions marked "addendum" below: sibling coverage per arm, the price
rule that counts an exact-copy verdict as a catch, exact Jaccard on every
flag, and the five-block split on GSM-Symbolic.

The detector is `Contamination().check`, unmodified. No item text is written
(GSM-Symbolic is cc-by-nc-nd-4.0): counts and ids only.

Needs network the first time; files are cached in `.natural_cache/`.

    uv run python scripts/contamination_natural.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import resource
import sys
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from assay.adapter import BaseAdapter  # noqa: E402
from assay.costs import all_profiles  # noqa: E402
from assay.minhash import shingles  # noqa: E402
from assay.probes import contamination as shipped  # noqa: E402
from assay.runconfig import git_revision  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass, Item  # noqa: E402

GSM_REV = "93b5b3758d9d9841ffe81d6cd2ae2b030685b078"
T2S_REV = "5050bad2309a93636ea4788d3660c9202bf11e0e"
GSM_URL = f"https://huggingface.co/datasets/apple/GSM-Symbolic/resolve/{GSM_REV}/main/test.jsonl"
T2S_URL = f"https://raw.githubusercontent.com/jkkummerfeld/text2sql-data/{T2S_REV}/data/"
#: Every `data/*.json` at the pinned revision, with the SHA-256 it had when the
#: predeclaration was committed. A file that differs is refused, not scored.
SHA256 = {
    "gsm_symbolic_main_test.jsonl": "945055837b232bd9b56827b1e3a5aa019075f29e8ba4669d9a9df8b4439a291f",
    "academic.json": "0b23af718374e2c0a5176ea4a9f2c4f13c4e18efd6ed1b5fb8bed1db2a7cdb97",
    "advising.json": "ec8d6a2d570b1768b25ef51d2445bb599b537d9b3d802bf498513a70337599bd",
    "atis.json": "ce2d0bf341718061dc0e2ecc50d200b191121c762bb29c24b28749a2ebc9f4c7",
    "geography.json": "b20ad8ed357029c9efa49aa64434729f624591850f66b1137cabcc0e45273c1b",
    "imdb.json": "e1cca6cd1074408e156769fbdcf72e93446bd31d5ae71cd67e5dbfa30816115f",
    "restaurants.json": "f1fd300ac621761eb6f2b3f709668753990f13263bbf0c9caac8c78b0fb695d4",
    "scholar.json": "390dc4f1851d78e323adc0ffcbeeb7ac98a6d4ee74fedbdf544a4ba540d98e93",
    "spider.json": "d5616798d3127f7791b685f415a799179c97e8fae50d46e51f276185499dfcb7",
    "yelp.json": "4a43983e8fd04d169c7f1661eac22ee016e7b382af90a0bab394017fc71dea0b",
}

#: Copied from docs/PREDECLARATION-NATURAL-TEMPLATES.md, "Pass condition".
EXPECTED = {
    "gsm_symbolic": {
        "S": {"n_eval": 1000, "exact": 0, "near_dup": 11, "neardup_verdicts": 1},
        "T": {
            "n_eval_per_fold": 1000,
            "exact_per_fold": 0,
            "near_dup_per_fold": 0,
            "neardup_verdicts": 0,
            "n_folds": 5,
        },
    },
    "text2sql": {
        "n_datasets": 8,
        "Q": {"n_eval": 1602, "exact": 76, "near_dup": 9, "neardup_verdicts": 6},
        "S": {"n_eval": 2753, "exact": 3, "near_dup": 3, "neardup_verdicts": 1},
    },
}

Row = tuple[str, str, str]  # item id, template id, text


class Splits(BaseAdapter):
    def __init__(self, train: list[Row], evals: list[Row]):
        self._train = [Item(i, text) for i, _, text in train]
        self._evals = [Item(i, text) for i, _, text in evals]

    def train_items(self) -> list[Item]:
        return self._train

    def eval_items(self) -> list[Item]:
        return self._evals


def score(arm: tuple[list[Row], list[Row]]) -> dict:
    """Run the shipped probe on one reference/eval pair and count what it found."""
    train, evals = arm
    result = shipped.Contamination().check(Splits(train, evals), {})
    template = {i: t for i, t, _ in train} | {i: t for i, t, _ in evals}
    text = {i: x for i, _, x in train} | {i: x for i, _, x in evals}
    reference_templates = {t for _, t, _ in train}
    near = [f for f in result.findings if f.defect is DefectClass.CONTAMINATION_NEARDUP]
    exact = [f for f in result.findings if f.defect is DefectClass.CONTAMINATION_EXACT]

    def same(f) -> bool:
        return template[f.task_id] == template[f.evidence["train_item"]]

    def exact_jaccard(f) -> float:
        # Addendum rule 3: what the 128-permutation estimate is an estimate of.
        a, b = (shingles(text[i], shipped.SHINGLE_SIZE) for i in (f.task_id, f.evidence["train_item"]))
        return round(len(a & b) / len(a | b), 4)

    assert result.detail["near_dup_count"] == len(near)
    assert result.detail["exact_overlap"] == len(exact)
    return {
        "n_reference": len(train),
        "n_eval": len(evals),
        "eval_templates_also_in_reference": len({t for _, t, _ in evals} & reference_templates),
        # Addendum rule 1: an arm called "siblings present" need not have one for every item.
        "eval_items_with_a_sibling_in_reference": sum(t in reference_templates for _, t, _ in evals),
        "exact": len(exact),
        "exact_same_template": sum(same(f) for f in exact),
        "near_dup": len(near),
        "near_dup_same_template": sum(same(f) for f in near),
        "near_dup_rate": result.detail["near_dup_rate"],
        "exact_verdict": bool(exact),
        "neardup_verdict": bool(near),
        "near_dup_flags": [
            {
                "eval_item": f.task_id,
                "reference_item": f.evidence["train_item"],
                "estimated_jaccard": f.evidence["estimated_jaccard"],
                "exact_jaccard": exact_jaccard(f),
                "same_template": same(f),
            }
            for f in near
        ],
        "near_dup_with_exact_jaccard_below_threshold": sum(exact_jaccard(f) < shipped.THRESHOLD for f in near),
    }


# --- GSM-Symbolic ------------------------------------------------------------


def gsm_arms(rows: list[dict]) -> dict[str, tuple[list[Row], list[Row]]]:
    by_template: dict[int, list[dict]] = {}
    for r in rows:
        by_template.setdefault(r["original_id"], []).append(r)

    def item(r: dict) -> Row:
        return (f"{r['original_id']}:{r['instance']}", str(r["original_id"]), r["question"])

    train, evals = [], []
    for tid in sorted(by_template):
        ranked = sorted(by_template[tid], key=lambda r: r["instance"])
        cut = len(ranked) * 4 // 5
        train += [item(r) for r in ranked[:cut]]
        evals += [item(r) for r in ranked[cut:]]
    arms = {"S": (train, evals)}
    # Addendum rule 4: the same construction with each tenth-of-fifty block as eval.
    for b in range(5):
        ranked = {tid: sorted(by_template[tid], key=lambda r: r["instance"]) for tid in sorted(by_template)}
        arms[f"S_block{b}"] = (
            [item(r) for rs in ranked.values() for k, r in enumerate(rs) if k // 10 != b],
            [item(r) for rs in ranked.values() for k, r in enumerate(rs) if k // 10 == b],
        )
    fold = {tid: rank % 5 for rank, tid in enumerate(sorted(by_template))}
    for f in range(5):
        arms[f"T_fold{f}"] = (
            [item(r) for r in rows if fold[r["original_id"]] != f],
            [item(r) for r in rows if fold[r["original_id"]] == f],
        )
    return arms


# --- text2sql ----------------------------------------------------------------


def _side(labels: set[str]):
    """Map split labels to 'ref' / 'eval' / None, by the predeclared rule."""
    if labels & {"train", "dev", "test"}:
        return lambda v: "eval" if v == "test" else "ref" if v in ("train", "dev") else None
    ints = sorted(int(v) for v in labels if v.lstrip("-").isdigit())
    if not ints:
        return lambda v: None
    return lambda v: ("eval" if int(v) == ints[0] else "ref") if v.lstrip("-").isdigit() else None


def _text(sentence: dict) -> str:
    text = sentence["text"]
    for name in sorted(sentence["variables"], key=len, reverse=True):
        if sentence["variables"][name]:
            text = text.replace(name, sentence["variables"][name])
    return text


def t2s_arms(entries: list[dict]) -> tuple[dict[str, tuple[list[Row], list[Row]]], dict] | None:
    """Arms Q and S for one dataset, or None when the inclusion rule excludes it."""
    if not all("query-split" in e and all("question-split" in s for s in e["sentences"]) for e in entries):
        return None
    q_side = _side({str(s["question-split"]) for e in entries for s in e["sentences"]})
    s_side = _side({str(e["query-split"]) for e in entries})
    arms = {"Q": ([], []), "S": ([], [])}
    dropped = {"Q": 0, "S": 0}
    for ei, e in enumerate(entries):
        for si, s in enumerate(e["sentences"]):
            row = (f"{ei}:{si}", str(ei), _text(s))
            for arm, side in (("Q", q_side(str(s["question-split"]))), ("S", s_side(str(e["query-split"])))):
                if side is None:
                    dropped[arm] += 1
                else:
                    arms[arm][side == "eval"].append(row)
    if not all(train and evals for train, evals in arms.values()):
        return None
    return arms, dropped


# --- fetch -------------------------------------------------------------------


def fetch(cache: Path) -> tuple[dict[str, Path], int]:
    cache.mkdir(parents=True, exist_ok=True)
    paths, downloaded = {}, 0
    for name, digest in SHA256.items():
        path = cache / name
        if not path.exists():
            url = GSM_URL if name.endswith(".jsonl") else T2S_URL + name
            with urllib.request.urlopen(url, timeout=120) as resp:  # noqa: S310
                body = resp.read()
            path.write_bytes(body)
            downloaded += len(body)
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != digest:
            raise SystemExit(f"{name}: sha256 {got} is not the pinned {digest}; refusing to score")
        paths[name] = path
    return paths, downloaded


# --- price -------------------------------------------------------------------


def price(n_fired: int, n_silent_on_both_classes: int) -> dict:
    """What `n_fired` NEARDUP verdicts on the sibling-present suites cost.

    Two readings, because the repository has not decided which holds. If a
    sibling is not a defect, each verdict is one false alarm. If a sibling is
    the defect, each verdict is free and each suite on which neither
    contamination class fires is one HIGH miss (addendum rule 2). This used
    to count every suite without a NEARDUP verdict, which called a suite
    silent while `CONTAMINATION_EXACT` fired on all of its items.
    """
    severity = DEFAULT_SEVERITY[DefectClass.CONTAMINATION_NEARDUP]
    return {
        name: {
            "if_sibling_is_not_a_defect": n_fired * p.false_alarm,
            "if_sibling_is_the_defect": n_silent_on_both_classes * p.cost_of_miss(severity),
        }
        for name, p in all_profiles().items()
    }


def compare(gsm: dict, t2s: dict) -> dict:
    folds = [gsm[f"T_fold{f}"] for f in range(5)]
    observed = {
        "gsm_symbolic": {
            "S": {
                "n_eval": gsm["S"]["n_eval"],
                "exact": gsm["S"]["exact"],
                "near_dup": gsm["S"]["near_dup"],
                "neardup_verdicts": int(gsm["S"]["neardup_verdict"]),
            },
            "T": {
                "n_eval_per_fold": _one({f["n_eval"] for f in folds}),
                "exact_per_fold": _one({f["exact"] for f in folds}),
                "near_dup_per_fold": _one({f["near_dup"] for f in folds}),
                "neardup_verdicts": sum(f["neardup_verdict"] for f in folds),
                "n_folds": len(folds),
            },
        },
        "text2sql": {"n_datasets": len(t2s)}
        | {
            arm: {
                "n_eval": sum(d[arm]["n_eval"] for d in t2s.values()),
                "exact": sum(d[arm]["exact"] for d in t2s.values()),
                "near_dup": sum(d[arm]["near_dup"] for d in t2s.values()),
                "neardup_verdicts": sum(d[arm]["neardup_verdict"] for d in t2s.values()),
            }
            for arm in ("Q", "S")
        },
    }
    return {"expected": EXPECTED, "observed": observed, "reproduced": observed == EXPECTED}


def _one(values: set):
    return values.pop() if len(values) == 1 else sorted(values)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", default=str(ROOT / ".natural_cache"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="results/contamination_natural.json")
    args = ap.parse_args()

    started, cpu0 = time.time(), time.process_time()
    paths, downloaded = fetch(Path(args.cache))
    jobs: dict[tuple[str, str], tuple[list[Row], list[Row]]] = {}
    for arm, pair in gsm_arms(
        [json.loads(line) for line in paths["gsm_symbolic_main_test.jsonl"].read_text().splitlines() if line]
    ).items():
        jobs[("gsm_symbolic", arm)] = pair
    excluded, dropped = [], {}
    for name in sorted(n for n in SHA256 if n.endswith(".json")):
        built = t2s_arms(json.loads(paths[name].read_text()))
        if built is None:
            excluded.append(name)
            continue
        dropped[name[:-5]] = built[1]
        for arm, pair in built[0].items():
            jobs[(name[:-5], arm)] = pair

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        scored = dict(zip(jobs, pool.map(score, jobs.values()), strict=True))
    gsm = {arm: row for (src, arm), row in scored.items() if src == "gsm_symbolic" and "block" not in arm}
    blocks = {arm: row for (src, arm), row in scored.items() if src == "gsm_symbolic" and "block" in arm}
    t2s: dict[str, dict] = {}
    for (src, arm), row in scored.items():
        if src != "gsm_symbolic":
            t2s.setdefault(src, {"labels_dropped": dropped[src]})[arm] = row

    check = compare(gsm, t2s)
    q_fired = sum(d["Q"]["neardup_verdict"] for d in t2s.values())
    present = 1 + len(t2s)
    fired = int(gsm["S"]["neardup_verdict"]) + q_fired
    absent_arms = 5 + len(t2s)
    absent_fired = sum(gsm[f"T_fold{f}"]["neardup_verdict"] for f in range(5)) + sum(
        d["S"]["neardup_verdict"] for d in t2s.values()
    )
    present_rows = {"gsm_symbolic": gsm["S"]} | {name: d["Q"] for name, d in t2s.items()}
    no_neardup = sorted(n for n, r in present_rows.items() if not r["neardup_verdict"])
    silent = sorted(n for n in no_neardup if not present_rows[n]["exact_verdict"])
    counts = lambda rows: [r["near_dup"] for r in rows]  # noqa: E731
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    body = {
        "measurement": "the shipped near-duplicate probe on natural suites with author-assigned template ids",
        "post_hoc": True,
        "pilot": True,
        "predeclaration": "docs/PREDECLARATION-NATURAL-TEMPLATES.md",
        "addendum": "docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md",
        "harness": "uv run python scripts/contamination_natural.py",
        "assay_revision": git_revision(),
        "probe_setting": {
            "shingle_size": shipped.SHINGLE_SIZE,
            "num_perm": shipped.NUM_PERM,
            "threshold": shipped.THRESHOLD,
        },
        "read_this_first": (
            "Two sources, both opened by pilot teams before this file existed, so nothing here is "
            "confirmatory. `reproduced` says whether an independent rewrite from the predeclared rules "
            "gave the pilots' counts exactly. Rates are flag rates, not false-alarm rates: whether a "
            "flag on a same-template sibling is a defect is undecided, and `price` gives both readings. "
            "The text2sql datasets share authors and format and are not independent draws."
        ),
        "sources": {
            "gsm_symbolic": {
                "repo": "apple/GSM-Symbolic",
                "revision": GSM_REV,
                "file": "main/test.jsonl",
                "licence": "cc-by-nc-nd-4.0",
                "template_id": "original_id",
            },
            "text2sql": {
                "repo": "jkkummerfeld/text2sql-data",
                "revision": T2S_REV,
                "files": "data/*.json",
                "template_id": "entry index (one canonical SQL query)",
                "excluded_by_the_inclusion_rule": excluded,
            },
            "sha256": SHA256,
        },
        "arms": {
            "S (gsm_symbolic)": "siblings present: per template, first 80% of instances reference, last 20% eval",
            "T_fold* (gsm_symbolic)": "siblings absent: whole templates held out, five folds",
            "S_block* (gsm_symbolic_blocks)": "addendum: siblings present, each block of ten instances as eval in turn",
            "Q (text2sql)": "siblings possible: the dataset's question split",
            "S (text2sql)": "siblings absent: the dataset's query split",
        },
        "check": check,
        "summary": {
            "sibling_present_suites": present,
            "sibling_present_neardup_verdicts": fired,
            # A verdict can fire on a sibling-present suite without any flag
            # landing on a sibling. Class-level credit would not see the difference.
            "sibling_present_neardup_verdicts_with_a_same_template_flag": sum(
                r["near_dup_same_template"] > 0 for r in [gsm["S"]] + [d["Q"] for d in t2s.values()]
            ),
            "sibling_absent_arms": absent_arms,
            "sibling_absent_neardup_verdicts": absent_fired,
            "price_of_sibling_present_neardup_verdicts": price(fired, len(silent)),
            # --- addendum (docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md) ---
            "sibling_present_suites_without_a_neardup_verdict": no_neardup,
            "sibling_present_suites_silent_on_both_classes": silent,
            "sibling_present_suites_with_a_same_template_hit_of_either_class": sum(
                r["near_dup_same_template"] + r["exact_same_template"] > 0 for r in present_rows.values()
            ),
            "sibling_present_eval_items": sum(r["n_eval"] for r in present_rows.values()),
            "sibling_present_eval_items_with_a_sibling_in_reference": sum(
                r["eval_items_with_a_sibling_in_reference"] for r in present_rows.values()
            ),
            "exact_jaccard": {
                "what": "true 5-shingle Jaccard of each flagged pair; the probe thresholds a 128-permutation estimate",
                "near_dup_flags": sum(
                    r["near_dup"] for r in list(gsm.values()) + [d[a] for d in t2s.values() for a in "QS"]
                ),
                "below_threshold": sum(
                    r["near_dup_with_exact_jaccard_below_threshold"]
                    for r in list(gsm.values()) + [d[a] for d in t2s.values() for a in "QS"]
                ),
                "sibling_present_neardup_verdicts_resting_only_on_flags_below_threshold": sorted(
                    n
                    for n, r in present_rows.items()
                    if r["neardup_verdict"] and r["near_dup_with_exact_jaccard_below_threshold"] == r["near_dup"]
                ),
                "sibling_absent_neardup_verdicts_resting_only_on_flags_below_threshold": sorted(
                    n
                    for n, d in t2s.items()
                    if d["S"]["neardup_verdict"]
                    and d["S"]["near_dup_with_exact_jaccard_below_threshold"] == d["S"]["near_dup"]
                ),
                "not_a_detector_change": (
                    "exact verification was tried by a pilot and rejected; this is estimator error, reported"
                ),
            },
            "gsm_symbolic_split_sensitivity": {
                "near_dup_by_block": {arm: r["near_dup"] for arm, r in sorted(blocks.items())},
                "min": min(counts(blocks.values())),
                "max": max(counts(blocks.values())),
                "neardup_verdicts": sum(r["neardup_verdict"] for r in blocks.values()),
                "block4_is_arm_S": all(blocks["S_block4"][k] == gsm["S"][k] for k in gsm["S"]),
            },
            "unit": "one verdict per suite and defect class, as scripts/full_run.py prices a finding",
        },
        "gsm_symbolic": gsm,
        "gsm_symbolic_blocks": blocks,
        "text2sql": t2s,
        "effort_observed_on_the_machine_that_wrote_this": {
            "wall_seconds": round(time.time() - started, 1),
            "cpu_seconds_parent": round(time.process_time() - cpu0, 1),
            "cpu_seconds_workers": round(children.ru_utime + children.ru_stime, 1),
            "peak_rss_mb_largest_worker": round(children.ru_maxrss / 1024, 1),
            "workers": args.workers,
            "bytes_downloaded_this_run": downloaded,
            "bytes_scored": sum(p.stat().st_size for p in paths.values()),
            "eval_items_scored": sum(r["n_eval"] for r in scored.values()),
            "signature_comparisons": sum((r["n_eval"] - r["exact"]) * r["n_reference"] for r in scored.values()),
            "model_calls": 0,
            "human_labels": 0,
            "external_cost_usd": 0,
        },
    }
    (ROOT / args.out).write_text(json.dumps(body, indent=2) + "\n")
    for key, row in scored.items():
        print(
            f"{key[0]:13s} {key[1]:8s} ref {row['n_reference']:5d} eval {row['n_eval']:5d} "
            f"exact {row['exact']:3d} near-dup {row['near_dup']:3d}"
        )
    print(f"reproduced: {check['reproduced']}; wrote {args.out}")
    return 0 if check["reproduced"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
