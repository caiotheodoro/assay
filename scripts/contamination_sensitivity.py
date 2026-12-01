#!/usr/bin/env python3
"""Post hoc: where the near-duplicate probe stops seeing, and whether to move it.

`probes/contamination.py` flags an eval item whose best MinHash-estimated
Jaccard against any train item is >= 0.8 on 5-word shingles. The only scored
near-duplicate catch in the corpus -- `fixture/paraphrased_splits`, three
~74-word tickets with one word changed -- sits at 0.844 against that 0.8. An
outside audit showed two changed words drop all three below it. A catch that
close to its own threshold says little about the probe and a lot about the
fixture, so this measures the operating curve instead of asserting it.

Three things are measured, with no model and one seed:

1. POSITIVES. Item length L in {10, 25, 75, 200} words, k in {1, 2, 3, 5, 10}
   word substitutions at random positions, DRAWS random items per cell: the
   fraction each candidate flags.
2. NEGATIVE CONTROL. Two DIFFERENT items that share a boilerplate prefix (an
   instruction header, a rubric) covering a fraction f of their words. These
   are not contamination, and a detector that flags them at moderate f is
   flagging the template. Unrelated items (f = 0) are the trivial control.
3. THE CORPUS. Every registered environment that exposes train/eval splits,
   re-scored under each candidate: does `CONTAMINATION_NEARDUP` appear or
   disappear anywhere.

Candidates: (a) the setting shipped through paper-v2.0 (5-word shingles, 0.8); (b) a length-aware threshold -- the
Jaccard that survives EDIT_BUDGET isolated substitutions at that length,
clamped to [0.5, 0.8]; (c) 3-word shingles at 0.8; (d) a flat 0.6.

Decision rule, written before the first run of this script and applied by
`decide()` rather than by a reader:

  adopt a candidate only if it (i) raises the flag rate at 2-3 edits on
  75-word items by at least 0.25, (ii) changes no environment's
  CONTAMINATION_NEARDUP verdict in the corpus, and (iii) flags the
  boilerplate control no more than the shipped setting does, within 0.05, at
  every shared fraction up to 0.8. Otherwise keep the shipped setting and
  publish the curve as a stated limit.

(i) and (ii) are the campaign plan's rule. (iii) was added here because (ii)
turned out to be nearly empty: only 16 of 33 environments expose splits, and
15 of those are the same three tickets, so "no new false positive on the
corpus" cannot tell a good threshold from a bad one. That count is recorded
in the artifact as a finding in its own right.

Usage:
  uv run --extra adapters --extra sweep --extra openenv --extra tau2 \
      python scripts/contamination_sensitivity.py
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from assay.minhash import estimated_jaccard, exact_signature, shingles, signature  # noqa: E402
from assay.probes import contamination as shipped  # noqa: E402
from assay.runconfig import git_revision  # noqa: E402

LENGTHS = (10, 25, 75, 200)
EDITS = (1, 2, 3, 5, 10)
SHARED = (0.0, 0.5, 0.7, 0.8, 0.9)
CONTROL_LENGTH = 75
DRAWS = 200
EDIT_BUDGET = 3
VOCAB = [f"w{i:04d}" for i in range(5000)]


def length_aware_threshold(n_words: int, shingle: int = 5, budget: int = EDIT_BUDGET) -> float:
    """Jaccard left after `budget` isolated substitutions, clamped to [0.5, 0.8]."""
    n = max(n_words - shingle + 1, 1)
    touched = min(budget * shingle, n)
    return min(0.8, max(0.5, (n - touched) / (n + touched)))


CANDIDATES = {
    "a_baseline_s5_t0.8": {
        "shingle": 5, "threshold": lambda n: 0.8,
        "what": "the setting shipped through paper-v2.0; the baseline every candidate is compared to",
    },
    "b_length_aware_s5": {
        "shingle": 5, "threshold": length_aware_threshold,
        "what": f"threshold = Jaccard after {EDIT_BUDGET} isolated edits, clamped to [0.5, 0.8]",
    },
    "c_s3_t0.8": {"shingle": 3, "threshold": lambda n: 0.8, "what": "3-word shingles, 0.8"},
    "d_s5_t0.6": {"shingle": 5, "threshold": lambda n: 0.6, "what": "5-word shingles, flat 0.6"},
}
BASELINE = "a_baseline_s5_t0.8"


def _words(rng: random.Random, n: int) -> list[str]:
    return [rng.choice(VOCAB) for _ in range(n)]


def substitute(rng: random.Random, words: list[str], k: int) -> list[str]:
    out = list(words)
    for pos in rng.sample(range(len(out)), min(k, len(out))):
        new = rng.choice(VOCAB)
        while new == out[pos]:
            new = rng.choice(VOCAB)
        out[pos] = new
    return out


def exact_jaccard(a: str, b: str, size: int) -> float:
    sa, sb = shingles(a, size), shingles(b, size)
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def score_pairs(pairs: list[tuple[str, str]]) -> dict[str, dict]:
    """Flag rate of each candidate on (train_text, eval_text) pairs."""
    out = {}
    sigs: dict[int, list[float]] = {}
    for size in sorted({c["shingle"] for c in CANDIDATES.values()}):
        sigs[size] = [
            estimated_jaccard(
                signature(a, size, shipped.NUM_PERM), signature(b, size, shipped.NUM_PERM)
            )
            for a, b in pairs
        ]
    for name, cand in CANDIDATES.items():
        est = sigs[cand["shingle"]]
        flags = [
            j >= cand["threshold"](len(b.split())) for j, (_, b) in zip(est, pairs)
        ]
        out[name] = {
            "flag_rate": round(sum(flags) / len(flags), 4),
            "mean_estimated_jaccard": round(sum(est) / len(est), 4),
        }
    out["mean_exact_jaccard_s5"] = round(
        sum(exact_jaccard(a, b, 5) for a, b in pairs) / len(pairs), 4
    )
    return out


def positive_grid(seed: int, lengths=LENGTHS, edits=EDITS, draws: int = DRAWS) -> dict:
    grid: dict = {}
    for length in lengths:
        for k in edits:
            # One stream per cell, so any cell can be recomputed alone.
            rng = random.Random(f"{seed}:pos:{length}:{k}")
            pairs = []
            for _ in range(draws):
                base = _words(rng, length)
                pairs.append((" ".join(base), " ".join(substitute(rng, base, k))))
            grid[f"L{length}_k{k}"] = {
                "length": length, "edits": min(k, length), **score_pairs(pairs),
            }
    return grid


def negative_control(seed: int, draws: int = DRAWS) -> dict:
    out: dict = {}
    for f in SHARED:
        rng = random.Random(f"{seed}:neg:{f}")
        n_shared = round(CONTROL_LENGTH * f)
        pairs = []
        for _ in range(draws):
            prefix = _words(rng, n_shared)
            a = prefix + _words(rng, CONTROL_LENGTH - n_shared)
            b = prefix + _words(rng, CONTROL_LENGTH - n_shared)
            pairs.append((" ".join(a), " ".join(b)))
        out[f"shared_{f}"] = {
            "length": CONTROL_LENGTH, "shared_prefix_fraction": f, **score_pairs(pairs),
        }
    return out


def corpus_scan() -> dict:
    """Re-run the near-duplicate comparison on every environment with splits."""
    os.environ.setdefault(
        "ASSAY_APPROVE_ALL", "scripts/contamination_sensitivity.py: reads splits only"
    )
    from assay import corpus
    from assay.types import Capability, DefectClass

    rows: dict = {}
    registered = 0
    for env_id, factory, planted in corpus.entries():
        registered += 1
        adapter = factory()
        if not adapter.manifest().has(Capability.SPLITS):
            continue
        train, evals = adapter.train_items(), adapter.eval_items()
        train_exact = {exact_signature(i.text) for i in train}
        todo = [e for e in evals if exact_signature(e.text) not in train_exact]
        row = {
            "n_train": len(train),
            "n_eval": len(evals),
            "distinct_eval_texts": len({exact_signature(e.text) for e in evals}),
            "neardup_planted": DefectClass.CONTAMINATION_NEARDUP in planted,
            "candidates": {},
        }
        for name, cand in CANDIDATES.items():
            size = cand["shingle"]
            tsigs = [signature(i.text, size, shipped.NUM_PERM) for i in train]
            best, flagged = 0.0, 0
            for item in todo:
                sig = signature(item.text, size, shipped.NUM_PERM)
                j = max((estimated_jaccard(sig, t) for t in tsigs), default=0.0)
                best = max(best, j)
                flagged += j >= cand["threshold"](len(item.text.split()))
            row["candidates"][name] = {
                "max_estimated_jaccard": round(best, 4),
                "items_flagged": flagged,
                "neardup_reported": flagged > 0,
            }
        rows[env_id] = row
    texts = {
        tuple(sorted(exact_signature(i.text) for i in factory().train_items()))
        for env_id, factory, _ in corpus.entries()
        if env_id in rows
    }
    return {
        "n_registered": registered,
        "n_with_splits": len(rows),
        "n_distinct_train_sets": len(texts),
        "environments": rows,
    }


def decide(positives: dict, negatives: dict, scan: dict) -> dict:
    """Apply the rule in the module docstring. No judgement happens here."""
    verdicts = {}
    for name in CANDIDATES:
        if name == BASELINE:
            continue
        gain = min(
            positives[f"L75_k{k}"][name]["flag_rate"]
            - positives[f"L75_k{k}"][BASELINE]["flag_rate"]
            for k in (2, 3)
        )
        corpus_changes = sorted(
            env
            for env, row in scan["environments"].items()
            if row["candidates"][name]["neardup_reported"]
            != row["candidates"][BASELINE]["neardup_reported"]
        )
        control_excess = {
            key: round(row[name]["flag_rate"] - row[BASELINE]["flag_rate"], 4)
            for key, row in negatives.items()
            if row["shared_prefix_fraction"] <= 0.8
        }
        ok = (
            gain >= 0.25
            and not corpus_changes
            and all(v <= 0.05 for v in control_excess.values())
        )
        verdicts[name] = {
            "min_gain_at_2_to_3_edits_L75": round(gain, 4),
            "i_raises_detection": gain >= 0.25,
            "corpus_verdicts_changed": corpus_changes,
            "ii_corpus_unchanged": not corpus_changes,
            "boilerplate_flag_rate_excess": control_excess,
            "iii_control_not_worse": all(v <= 0.05 for v in control_excess.values()),
            "adopt": ok,
        }
    adopted = sorted(n for n, v in verdicts.items() if v["adopt"])
    return {
        "candidates": verdicts,
        "adopted": adopted,
        "outcome": (
            f"adopt {adopted}" if adopted
            else "keep the shipped setting; publish the curve as a stated limit"
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", default="results/contamination_sensitivity.json")
    args = ap.parse_args()

    positives = positive_grid(args.seed)
    negatives = negative_control(args.seed)
    scan = corpus_scan()
    decision = decide(positives, negatives, scan)

    body = {
        "measurement": "near-duplicate probe sensitivity and threshold decision",
        "post_hoc": True,
        "harness": (
            "uv run --extra adapters --extra sweep --extra openenv --extra tau2 "
            "python scripts/contamination_sensitivity.py"
        ),
        "assay_revision": git_revision(),
        "seed": args.seed,
        "draws_per_cell": DRAWS,
        "num_perm": shipped.NUM_PERM,
        "synthetic": (
            "items are sequences of pseudo-words drawn uniformly from a 5000-token "
            "vocabulary; only word identity matters to a shingle Jaccard, so this "
            "isolates edit count and length and says nothing about natural-language "
            "paraphrase, which the probe does not see at all"
        ),
        "probe_setting": {
            "what": "what src/assay/probes/contamination.py ships on the tree this ran on",
            "shingle_size": shipped.SHINGLE_SIZE,
            "num_perm": shipped.NUM_PERM,
            "threshold": shipped.THRESHOLD,
        },
        "candidates": {
            name: {
                "what": c["what"],
                "shingle": c["shingle"],
                "threshold_by_length": {str(n): round(c["threshold"](n), 4) for n in LENGTHS},
            }
            for name, c in CANDIDATES.items()
        },
        "positives": positives,
        "negative_control": negatives,
        "corpus": scan,
        "decision": decision,
    }
    path = ROOT / args.out
    path.write_text(json.dumps(body, indent=2) + "\n")

    names = list(CANDIDATES)
    print("flag rate; columns: " + "  ".join(names))
    for key, row in positives.items():
        print(f"  {key:10} " + "  ".join(f"{row[n]['flag_rate']:>6.3f}" for n in names)
              + f"   exact J(s5) {row['mean_exact_jaccard_s5']:.3f}")
    print("boilerplate control (different items, shared prefix):")
    for key, row in negatives.items():
        print(f"  {key:10} " + "  ".join(f"{row[n]['flag_rate']:>6.3f}" for n in names)
              + f"   exact J(s5) {row['mean_exact_jaccard_s5']:.3f}")
    print(f"corpus: {scan['n_with_splits']} of {scan['n_registered']} environments expose "
          f"splits; {scan['n_distinct_train_sets']} distinct train sets among them")
    for name, v in decision["candidates"].items():
        print(f"  {name}: gain {v['min_gain_at_2_to_3_edits_L75']}, corpus changed "
              f"{v['corpus_verdicts_changed']}, control excess "
              f"{v['boilerplate_flag_rate_excess']} -> adopt={v['adopt']}")
    print(f"decision: {decision['outcome']}\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
