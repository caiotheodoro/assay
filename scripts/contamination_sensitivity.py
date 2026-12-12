#!/usr/bin/env python3
"""Post hoc: where the near-duplicate probe stops seeing, and whether to move it.

`probes/contamination.py` flags an eval item whose best MinHash-estimated
Jaccard against any train item is >= 0.8 on 5-word shingles. The only scored
near-duplicate catch in the corpus -- `fixture/paraphrased_splits`, three
~74-word tickets with one word changed -- sits at 0.844 against that 0.8. An
outside audit showed two changed words drop all three below it. A catch that
close to its own threshold says little about the probe and a lot about the
fixture, so this measures the operating curve instead of asserting it.

Four things are measured, with no model:

1. POSITIVES. Item length L in {10, 25, 75, 200} words, k in {1, 2, 3, 5, 10}
   word substitutions at random positions, DRAWS random items per cell: the
   fraction each candidate flags. One seed.
2. BOILERPLATE CONTROL. Two DIFFERENT items that share a boilerplate prefix (an
   instruction header, a rubric) covering a fraction f of their words. These
   are not contamination, and a detector that flags them at moderate f is
   flagging the template. Unrelated items (f = 0) are the trivial control. One
   seed.
3. TEMPLATE CONTROL. DISTINCT items generated from one template: a fixed
   L-word frame with slots interleaved through it at random positions, each
   item filling every slot from that slot's value pool, no two items with the
   same fill. TEMPLATE_TRAIN train items against TEMPLATE_EVAL eval items,
   scored the way the probe scores (best match over the train set), over
   lengths x slot densities x pool sizes x TEMPLATE_SEEDS seeds, a fresh
   template per seed. The boilerplate control cannot stand in for this one: a
   shared prefix leaves the rest of the two items unrelated, while a template
   with a few slots is, to a shingle Jaccard, a long item with a few edits --
   exactly the positive grid in (1).
4. THE CORPUS. Every registered environment that exposes train/eval splits,
   re-scored under each candidate: does `CONTAMINATION_NEARDUP` appear or
   disappear anywhere.

Candidates: (a) the setting shipped through paper-v2.0 (5-word shingles, 0.8); (b) a length-aware threshold -- the
Jaccard that survives EDIT_BUDGET isolated substitutions at that length,
clamped to [0.5, 0.8]; (c) 3-word shingles at 0.8; (d) a flat 0.6.

Decision rule, applied by `decide()` rather than by a reader:

  adopt a candidate only if it (i) raises the flag rate at 2-3 edits on
  75-word items by at least 0.25, (ii) changes no environment's
  CONTAMINATION_NEARDUP verdict in the corpus, (iii) flags the boilerplate
  control no more than the shipped setting does, within 0.05, at every
  shared fraction up to 0.8, and (iv) flags the template control no more
  than the shipped setting does, within 0.05 on the mean over seeds, in
  every cell. Otherwise keep the shipped setting and publish the curve as a
  stated limit.

The history of that rule, because an earlier revision of this docstring said
it was "written before the first run" and nothing in the repository can show
that -- script and artifact landed in one commit:

- (i) and (ii) are the campaign plan's rule.
- (iii) was added while writing the script, after seeing that (ii) is nearly
  empty: only 16 of 33 environments expose splits, and 15 of those are the
  same three tickets, so "no new false positive on the corpus" cannot tell a
  good threshold from a bad one. That count is recorded in the artifact as a
  finding in its own right.
- Under (i)-(iii) candidate (c) passed and `SHINGLE_SIZE` was changed to 3 on
  this branch. An independent verification then generated distinct items from
  three templates and found 3-word shingles flagging 0, 18 and 77 of 100 of
  them where 5-word shingles flagged 0, 0 and 7; a second reviewer's three
  templates gave 0, 0 and 3 against 0, 0 and 0. (iii) could not have seen
  either. (iv) and the control behind it were added after that, and after the
  default had been set back to 5. So (iv) is fitted to a known failure, not
  pre-specified, and it only ever acts in the direction of keeping the
  shipped setting.

Whether a same-template item with regenerated values *is* contamination is a
design question this script does not answer (`docs/LINEAGE.md` frames
same-generator overlap as the probe's target; `docs/COVERAGE.md` says the
probe does not see regenerated numbers). (iv) says only that a default must
not move the answer to that question as a side effect.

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
from concurrent.futures import ProcessPoolExecutor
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
TEMPLATE_LENGTHS = (30, 60, 100, 200)
TEMPLATE_SLOT_DENSITIES = (0.05, 0.1, 0.15, 0.2)
TEMPLATE_POOLS = (30, 1000)
TEMPLATE_SEEDS = 5
TEMPLATE_TRAIN = 300
TEMPLATE_EVAL = 100
TEMPLATE_MIN_SLOTS = 2
VOCAB = [f"w{i:04d}" for i in range(5000)]


def length_aware_threshold(n_words: int, shingle: int = 5, budget: int = EDIT_BUDGET) -> float:
    """Jaccard left after `budget` isolated substitutions, clamped to [0.5, 0.8]."""
    n = max(n_words - shingle + 1, 1)
    touched = min(budget * shingle, n)
    return min(0.8, max(0.5, (n - touched) / (n + touched)))


CANDIDATES = {
    "a_baseline_s5_t0.8": {
        "shingle": 5,
        "threshold": lambda n: 0.8,
        "what": "the setting shipped through paper-v2.0; the baseline every candidate is compared to",
    },
    "b_length_aware_s5": {
        "shingle": 5,
        "threshold": length_aware_threshold,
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
            estimated_jaccard(signature(a, size, shipped.NUM_PERM), signature(b, size, shipped.NUM_PERM))
            for a, b in pairs
        ]
    for name, cand in CANDIDATES.items():
        est = sigs[cand["shingle"]]
        flags = [j >= cand["threshold"](len(b.split())) for j, (_, b) in zip(est, pairs, strict=True)]
        out[name] = {
            "flag_rate": round(sum(flags) / len(flags), 4),
            "mean_estimated_jaccard": round(sum(est) / len(est), 4),
        }
    out["mean_exact_jaccard_s5"] = round(sum(exact_jaccard(a, b, 5) for a, b in pairs) / len(pairs), 4)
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
                "length": length,
                "edits": min(k, length),
                **score_pairs(pairs),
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
            "length": CONTROL_LENGTH,
            "shared_prefix_fraction": f,
            **score_pairs(pairs),
        }
    return out


def template_items(rng: random.Random, length: int, n_slots: int, pool: int, n: int) -> list[str]:
    """`n` distinct items from one template: a fixed frame, `n_slots` interleaved slots."""
    frame = _words(rng, length)
    slots = sorted(rng.sample(range(length), n_slots))
    seen: set[tuple[int, ...]] = set()
    items = []
    while len(items) < n:
        fill = tuple(rng.randrange(pool) for _ in slots)
        if fill in seen:
            continue
        seen.add(fill)
        words = list(frame)
        for slot, (pos, value) in enumerate(zip(slots, fill, strict=True)):
            words[pos] = f"s{slot}v{value}"
        items.append(" ".join(words))
    return items


def template_cell(
    seed: int, length: int, density: float, pool: int, n_train: int = TEMPLATE_TRAIN, n_eval: int = TEMPLATE_EVAL
) -> dict[str, float]:
    """Fraction of eval items each candidate flags, best match over the train set."""
    n_slots = max(TEMPLATE_MIN_SLOTS, round(length * density))
    rng = random.Random(f"{seed}:tmpl:{length}:{density}:{pool}")
    items = template_items(rng, length, n_slots, pool, n_train + n_eval)
    train, evals = items[:n_train], items[n_train:]
    best: dict[int, list[float]] = {}
    for size in sorted({c["shingle"] for c in CANDIDATES.values()}):
        tsigs = [signature(t, size, shipped.NUM_PERM) for t in train]
        best[size] = []
        for item in evals:
            sig = signature(item, size, shipped.NUM_PERM)
            best[size].append(max(estimated_jaccard(sig, t) for t in tsigs))
    return {
        name: round(sum(j >= cand["threshold"](length) for j in best[cand["shingle"]]) / n_eval, 4)
        for name, cand in CANDIDATES.items()
    }


def _template_job(job: tuple[int, int, float, int]) -> dict[str, float]:
    return template_cell(*job)


def template_control(
    seed: int,
    n_seeds: int = TEMPLATE_SEEDS,
    lengths=TEMPLATE_LENGTHS,
    densities=TEMPLATE_SLOT_DENSITIES,
    pools=TEMPLATE_POOLS,
    workers: int | None = None,
) -> dict:
    """Distinct same-template items, over lengths x slot densities x pools x seeds."""
    seeds = [seed + i for i in range(n_seeds)]
    cells = [(length, d, pool) for length in lengths for d in densities for pool in pools]
    jobs = [(s, *cell) for cell in cells for s in seeds]
    if workers == 1:
        results = [_template_job(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers) as ex:
            results = list(ex.map(_template_job, jobs))
    out: dict = {}
    for i, (length, d, pool) in enumerate(cells):
        per_seed = results[i * n_seeds : (i + 1) * n_seeds]
        row: dict = {
            "length": length,
            "slot_density": d,
            "n_slots": max(TEMPLATE_MIN_SLOTS, round(length * d)),
            "values_per_slot": pool,
            "seeds": seeds,
        }
        for name in CANDIDATES:
            rates = [r[name] for r in per_seed]
            row[name] = {
                "flag_rate_by_seed": rates,
                "mean_flag_rate": round(sum(rates) / len(rates), 4),
                "min": min(rates),
                "max": max(rates),
            }
        out[f"L{length}_d{d}_p{pool}"] = row
    return out


def corpus_scan() -> dict:
    """Re-run the near-duplicate comparison on every environment with splits."""
    os.environ.setdefault("ASSAY_APPROVE_ALL", "scripts/contamination_sensitivity.py: reads splits only")
    from assay import corpus
    from assay.adapter import closing_adapter
    from assay.types import Capability, DefectClass

    rows: dict = {}
    train_texts: dict[str, tuple[str, ...]] = {}
    registered = 0
    for env_id, factory, planted in corpus.entries():
        registered += 1
        with closing_adapter(factory()) as adapter:
            if not adapter.manifest().has(Capability.SPLITS):
                continue
            train, evals = adapter.train_items(), adapter.eval_items()
        train_texts[env_id] = tuple(sorted(exact_signature(i.text) for i in train))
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
    texts = {train_texts[env_id] for env_id, _, _ in corpus.entries() if env_id in rows}

    return {
        "n_registered": registered,
        "n_with_splits": len(rows),
        "n_distinct_train_sets": len(texts),
        "environments": rows,
    }


def decide(positives: dict, negatives: dict, scan: dict, templates: dict) -> dict:
    """Apply the rule in the module docstring. No judgement happens here."""
    verdicts = {}
    for name in CANDIDATES:
        if name == BASELINE:
            continue
        gain = min(
            positives[f"L75_k{k}"][name]["flag_rate"] - positives[f"L75_k{k}"][BASELINE]["flag_rate"] for k in (2, 3)
        )
        corpus_changes = sorted(
            env
            for env, row in scan["environments"].items()
            if row["candidates"][name]["neardup_reported"] != row["candidates"][BASELINE]["neardup_reported"]
        )
        control_excess = {
            key: round(row[name]["flag_rate"] - row[BASELINE]["flag_rate"], 4)
            for key, row in negatives.items()
            if row["shared_prefix_fraction"] <= 0.8
        }
        template_excess = {
            key: round(row[name]["mean_flag_rate"] - row[BASELINE]["mean_flag_rate"], 4)
            for key, row in templates.items()
        }
        template_worse = sorted(k for k, v in template_excess.items() if v > 0.05)
        ok = (
            gain >= 0.25
            and not corpus_changes
            and all(v <= 0.05 for v in control_excess.values())
            and not template_worse
        )
        verdicts[name] = {
            "min_gain_at_2_to_3_edits_L75": round(gain, 4),
            "i_raises_detection": gain >= 0.25,
            "corpus_verdicts_changed": corpus_changes,
            "ii_corpus_unchanged": not corpus_changes,
            "boilerplate_flag_rate_excess": control_excess,
            "iii_control_not_worse": all(v <= 0.05 for v in control_excess.values()),
            "template_flag_rate_excess": template_excess,
            "template_cells_worse": template_worse,
            "max_template_flag_rate_excess": max(template_excess.values()),
            "iv_template_not_worse": not template_worse,
            "passed_the_first_rule_i_to_iii": (
                gain >= 0.25 and not corpus_changes and all(v <= 0.05 for v in control_excess.values())
            ),
            "adopt": ok,
        }
    adopted = sorted(n for n, v in verdicts.items() if v["adopt"])
    return {
        "candidates": verdicts,
        "adopted": adopted,
        "outcome": (f"adopt {adopted}" if adopted else "keep the shipped setting; publish the curve as a stated limit"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--out", default="results/contamination_sensitivity.json")
    args = ap.parse_args()

    positives = positive_grid(args.seed)
    negatives = negative_control(args.seed)
    templates = template_control(args.seed)
    scan = corpus_scan()
    decision = decide(positives, negatives, scan, templates)

    body = {
        "measurement": "near-duplicate probe sensitivity and threshold decision",
        "post_hoc": True,
        "harness": (
            "uv run --extra adapters --extra sweep --extra openenv --extra tau2 "
            "python scripts/contamination_sensitivity.py"
        ),
        "assay_revision": git_revision(),
        "seed": args.seed,
        "seeds": (
            "the positive grid and the boilerplate control use one seed; the template "
            f"control uses {TEMPLATE_SEEDS} (seed .. seed+{TEMPLATE_SEEDS - 1}), a fresh template each"
        ),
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
        "template_control": {
            "what": (
                "distinct items generated from one template (a fixed frame with slots "
                "interleaved at random positions, no two items with the same fill); the "
                "fraction of eval items whose best match over the train items reaches each "
                "candidate's threshold"
            ),
            "read_this_first": (
                "Added after the fact: an independent verification showed 3-word shingles "
                "flagging distinct same-template items that the boilerplate control cannot "
                "represent, after this branch had already made 3 the default. The default was "
                "set back to 5 and this control was written to publish the size of the effect. "
                "The frames are pseudo-words and the slots are placed uniformly at random, so "
                "this is a grid over slot density, not a sample of real templated suites; a "
                "cell's rate depends on where the slots fall, which is why the per-seed rates "
                "are listed and the spread between seeds is wide. Whether a flagged "
                "same-template item is a false alarm or the probe's target is a design "
                "question this artifact does not settle."
            ),
            "n_train": TEMPLATE_TRAIN,
            "n_eval": TEMPLATE_EVAL,
            "n_seeds": TEMPLATE_SEEDS,
            "min_slots": TEMPLATE_MIN_SLOTS,
            "cells": templates,
        },
        "corpus": scan,
        "decision": decision,
    }
    path = ROOT / args.out
    path.write_text(json.dumps(body, indent=2) + "\n")

    names = list(CANDIDATES)
    print("flag rate; columns: " + "  ".join(names))
    for key, row in positives.items():
        print(
            f"  {key:10} "
            + "  ".join(f"{row[n]['flag_rate']:>6.3f}" for n in names)
            + f"   exact J(s5) {row['mean_exact_jaccard_s5']:.3f}"
        )
    print("boilerplate control (different items, shared prefix):")
    for key, row in negatives.items():
        print(
            f"  {key:10} "
            + "  ".join(f"{row[n]['flag_rate']:>6.3f}" for n in names)
            + f"   exact J(s5) {row['mean_exact_jaccard_s5']:.3f}"
        )
    print("template control (distinct items, one template), mean over seeds:")
    for key, row in templates.items():
        print(f"  {key:16} " + "  ".join(f"{row[n]['mean_flag_rate']:>6.3f}" for n in names))
    print(
        f"corpus: {scan['n_with_splits']} of {scan['n_registered']} environments expose "
        f"splits; {scan['n_distinct_train_sets']} distinct train sets among them"
    )
    for name, v in decision["candidates"].items():
        print(
            f"  {name}: gain {v['min_gain_at_2_to_3_edits_L75']}, corpus changed "
            f"{v['corpus_verdicts_changed']}, control excess "
            f"{v['boilerplate_flag_rate_excess']}, template cells worse "
            f"{len(v['template_cells_worse'])} of {len(templates)} (max excess "
            f"{v['max_template_flag_rate_excess']}) -> adopt={v['adopt']}"
        )
    print(f"decision: {decision['outcome']}\nwrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
