"""Does the 3-word shingle setting flag more *different* items on real text?

Post hoc. `scripts/contamination_sensitivity.py` chose between near-duplicate
settings on synthetic pseudo-word items, where a 3-word shingle can only
collide by construction. Natural language repeats short phrases, so the
obvious objection to moving from 5-word to 3-word shingles is false alarms on
real prose. The 33-environment corpus cannot answer it: only two distinct
train sets in it expose splits.

This script samples a train split and a held-out split from two public
datasets the corpus already audits through Inspect Evals (PAWS, BoolQ),
removes exact duplicates the way the probe does, and counts held-out items
whose best train match reaches the threshold under each setting. Every item
flagged by one setting and not the other is written out in full, so the
claim "the extra flags are real overlaps" is a thing a reader checks rather
than a thing this file asserts.

What this does not cover: none of the three sources is a templated suite, and
distinct items off one template are where 3-word shingles were later shown to
flag far more than 5-word ones (`scripts/contamination_sensitivity.py`, the
template control). The probe ships 5-word shingles; this file is kept as the
real-prose half of that comparison, not as support for a change.

Needs network (Hugging Face Hub) the first time.

    uv run --extra adapters python scripts/contamination_real_text.py
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from assay.minhash import estimated_jaccard, exact_signature, signature  # noqa: E402
from assay.probes import contamination as shipped  # noqa: E402
from assay.runconfig import git_revision  # noqa: E402

SETTINGS = {"s5_t0.8": 5, "s3_t0.8": 3}
THRESHOLD = 0.8
N_TRAIN = 1500
N_EVAL = 300


def scan(train: list[str], evals: list[str], seed: int) -> dict:
    rng = random.Random(seed)
    train = rng.sample(train, min(N_TRAIN, len(train)))
    evals = rng.sample(evals, min(N_EVAL, len(evals)))
    exact = {exact_signature(t) for t in train}
    n_exact = sum(exact_signature(e) in exact for e in evals)
    evals = [e for e in evals if exact_signature(e) not in exact]
    best: dict[str, list[tuple[float, int]]] = {}
    for name, size in SETTINGS.items():
        sigs = [signature(t, size, shipped.NUM_PERM) for t in train]
        rows = []
        for e in evals:
            sig = signature(e, size, shipped.NUM_PERM)
            scores = [estimated_jaccard(sig, t) for t in sigs]
            i = max(range(len(scores)), key=scores.__getitem__)
            rows.append((scores[i], i))
        best[name] = rows
    lengths = sorted(len(e.split()) for e in evals)
    flagged = {n: {i for i, (j, _) in enumerate(rows) if j >= THRESHOLD} for n, rows in best.items()}
    disagreements = []
    for i in sorted(flagged["s3_t0.8"] ^ flagged["s5_t0.8"]):
        j3, t3 = best["s3_t0.8"][i]
        disagreements.append(
            {
                "flagged_only_by": "s3_t0.8" if i in flagged["s3_t0.8"] else "s5_t0.8",
                "estimated_jaccard": {n: round(best[n][i][0], 4) for n in SETTINGS},
                "eval_item": evals[i],
                "best_train_item_s3": train[t3],
            }
        )
    return {
        "n_train_sampled": len(train),
        "n_eval_sampled_after_exact_dedup": len(evals),
        "exact_duplicates_removed": n_exact,
        "median_eval_words": lengths[len(lengths) // 2],
        "flagged": {n: len(f) for n, f in flagged.items()},
        "flagged_by_both": len(flagged["s3_t0.8"] & flagged["s5_t0.8"]),
        "disagreements": disagreements,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", default="results/contamination_real_text.json")
    args = ap.parse_args()

    from datasets import load_dataset

    paws = load_dataset("google-research-datasets/paws", "labeled_final")
    boolq = load_dataset("google/boolq")
    pair = lambda r: r["sentence1"] + " " + r["sentence2"]  # noqa: E731
    qp = lambda r: r["question"] + " " + r["passage"]  # noqa: E731
    sources = {
        "paws/sentence-pair": (
            "google-research-datasets/paws labeled_final, train vs test, the two sentences joined",
            [pair(r) for r in paws["train"]],
            [pair(r) for r in paws["test"]],
        ),
        "boolq/question+passage": (
            "google/boolq, train vs validation, question and passage joined; passages are "
            "shared across questions, so real train/held-out overlap exists here",
            [qp(r) for r in boolq["train"]],
            [qp(r) for r in boolq["validation"]],
        ),
        "boolq/question": (
            "google/boolq, train vs validation, the question alone (median 8 words)",
            [r["question"] for r in boolq["train"]],
            [r["question"] for r in boolq["validation"]],
        ),
    }
    body = {
        "measurement": "near-duplicate flags on real text, 5-word against 3-word shingles",
        "post_hoc": True,
        "harness": "uv run --extra adapters python scripts/contamination_real_text.py",
        "assay_revision": git_revision(),
        "seed": args.seed,
        "num_perm": shipped.NUM_PERM,
        "threshold": THRESHOLD,
        "read_this_first": (
            "A sample of 1500 train and 300 held-out items per source, not the full splits, "
            "and three sources from two datasets. It answers one question -- does a 3-word "
            "shingle flag pairs a reader would call different items -- and every disagreement "
            "between the two settings is listed so the answer can be read rather than trusted. "
            "These are not corpus environments and nothing here is scored."
        ),
        "sources": {},
    }
    for name, (what, train, evals) in sources.items():
        row = scan(train, evals, args.seed)
        body["sources"][name] = {"what": what, **row}
        print(
            f"{name}: n={row['n_eval_sampled_after_exact_dedup']} median {row['median_eval_words']} "
            f"words; flagged {row['flagged']}; disagreements {len(row['disagreements'])}"
        )
    (ROOT / args.out).write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
