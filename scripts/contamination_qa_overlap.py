"""The shipped contamination probe against human-labelled train-test question overlap.

Post hoc. Lewis, Stenetorp and Riedel (arXiv:2008.02637) had three annotators
mark, for about 1,000 test questions each of Natural Questions and
WebQuestions, whether the training split holds a paraphrase with the same
answer. That is the defect this probe's docstring names, labelled by people
with no connection to this repository. This script runs the probe on those
test questions against the full training split and counts how many labelled
items it flags.

`docs/PREDECLARATION-QA-OVERLAP.md` was committed before this file. It fixes
the sources, the construction, the outcomes and three predictions, and it has
no pass condition: the figure is published whatever it is.

The detector is `Contamination().check`, unmodified. The eval split is cut
into chunks only to run in parallel; each eval item is scored against the
whole reference split either way. No question text is written: counts and
row ids only (the annotations are CC BY-NC 4.0).

Needs network the first time; files are cached in `.natural_cache/qa_overlap/`.

    uv run --extra adapters python scripts/contamination_qa_overlap.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import resource
import statistics
import sys
import time
import urllib.request
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from assay.adapter import BaseAdapter  # noqa: E402
from assay.costs import all_profiles  # noqa: E402
from assay.minhash import normalize, shingles  # noqa: E402
from assay.probes import contamination as shipped  # noqa: E402
from assay.runconfig import git_revision  # noqa: E402
from assay.types import DEFAULT_SEVERITY, DefectClass, Item  # noqa: E402

FB = "https://dl.fbaipublicfiles.com/"
WQ_REV = "0e473cbe21d1e91ec18da343644498be6a3f5454"
QA_OVERLAP_REV = "80d65c9ce8745f32ed699229f537f21dea8fdabe"
#: name -> (url, SHA-256 from the predeclaration). A file that differs is refused.
FILES = {
    "nq-annotations.jsonl": (
        FB + "qaoverlap/data/nq-annotations.jsonl",
        "8d917f43fc2760b2a622b902892be324e49ca7dfa626a328264ea63ad38de5e2",
    ),
    "nq-test.qa.csv": (
        FB + "qaoverlap/data/nq-test.qa.csv",
        "480cfe1d5b81bedd879ffe7c6a9ec294d317811e71c44daabfe242ca9d719d46",
    ),
    "nq-train.qa.csv": (
        FB + "dpr/data/retriever/nq-train.qa.csv",
        "e542ca0876138cdba632967cd8dede0bb719438b5b8b7a2c71d7eee069663190",
    ),
    "webquestions-annotations.jsonl": (
        FB + "qaoverlap/data/webquestions-annotations.jsonl",
        "a88374fa8b0b3b50ad1bbcda809beb3cd0d78acf1f0331d72fd0747d7018ba74",
    ),
    "webquestions-test.qa.csv": (
        FB + "qaoverlap/data/webquestions-test.qa.csv",
        "0864b9498077ba9b74ca2460c37954a2b4ffe4179e51ae2a354593fd3d21ae41",
    ),
    "webquestions-train.parquet": (
        f"https://huggingface.co/datasets/stanfordnlp/web_questions/resolve/{WQ_REV}/data/train-00000-of-00001.parquet",
        "7b59a32059d001919540ec617afb30d5c06829cbd3159e3da5f915bbd1d973bc",
    ),
}
DATASETS = {
    "naturalquestions": ("nq-annotations.jsonl", "nq-test.qa.csv", "nq-train.qa.csv"),
    "webquestions": ("webquestions-annotations.jsonl", "webquestions-test.qa.csv", "webquestions-train.parquet"),
}
POSITIVE, NEGATIVE = "question_overlap", "no_question_overlap"
#: Copied from docs/PREDECLARATION-QA-OVERLAP.md, "Predictions".
PREDICTED = {"recall_below": 0.15, "flag_fraction_on_negatives_below": 0.02, "a_verdict_fires": True}

Row = tuple[str, str]  # item id, text


class Splits(BaseAdapter):
    def __init__(self, train: list[Row], evals: list[Row]):
        self._train = [Item(i, text) for i, text in train]
        self._evals = [Item(i, text) for i, text in evals]

    def train_items(self) -> list[Item]:
        return self._train

    def eval_items(self) -> list[Item]:
        return self._evals


def score(arm: tuple[list[Row], list[Row]]) -> list[dict]:
    """Run the shipped probe on one reference/eval pair; one record per finding."""
    train, evals = arm
    result = shipped.Contamination().check(Splits(train, evals), {})
    text = dict(train) | dict(evals)
    out = []
    for f in result.findings:
        near = f.defect is DefectClass.CONTAMINATION_NEARDUP
        assert near or f.defect is DefectClass.CONTAMINATION_EXACT
        a, b = (shingles(text[i], shipped.SHINGLE_SIZE) for i in (f.task_id, f.evidence["train_item"]))
        out.append(
            {
                "eval_item": f.task_id,
                "reference_item": f.evidence["train_item"],
                "kind": "near_dup" if near else "exact",
                "estimated_jaccard": f.evidence["estimated_jaccard"] if near else None,
                "exact_jaccard": round(len(a & b) / len(a | b), 4),
            }
        )
    return out


def questions(path: Path) -> list[str]:
    """The question column, read the way QA-Overlap's `evaluate.py` reads it."""
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        return pq.read_table(path, columns=["question"]).column("question").to_pylist()
    with path.open(newline="") as fh:
        return [line.rstrip("\r\n").split("\t")[0] for line in fh if line.strip()]


def build(annotations: list[dict], test: list[str], train: list[str]) -> tuple[list[Row], list[Row], dict[str, str]]:
    """Reference rows, eval rows and each eval row's label, by the predeclared rule."""
    assert [a["id"] for a in annotations] == list(range(len(test)))
    label = {}
    for a in annotations:
        got = {POSITIVE, NEGATIVE} & set(a["labels"])
        assert len(got) <= 1, a
        if got:
            label[str(a["id"])] = got.pop()
    return [(f"t{i}", q) for i, q in enumerate(train)], [(i, test[int(i)]) for i in label], label


# --- exact statistics, no scipy ----------------------------------------------


def _log_binom_pmf(k: int, n: int, p: float) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * math.log(p) + (n - k) * math.log1p(-p)


def _binom_cdf(k: int, n: int, p: float) -> float:
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    return min(1.0, sum(math.exp(_log_binom_pmf(i, n, p)) for i in range(k + 1)))


def clopper_pearson(k: int, n: int, alpha: float = 0.05) -> list[float]:
    def solve(f) -> float:  # f is decreasing in p; find its root
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
        return (lo + hi) / 2

    lower = 0.0 if k == 0 else solve(lambda p: alpha / 2 - (1 - _binom_cdf(k - 1, n, p)))
    upper = 1.0 if k == n else solve(lambda p: _binom_cdf(k, n, p) - alpha / 2)
    return [round(lower, 4), round(upper, 4)]


def fisher_one_sided(tp: int, fp: int, n_pos: int, n_neg: int) -> float:
    """P(at least `tp` of the `tp + fp` flags land on positives) under no association."""
    flagged, total = tp + fp, n_pos + n_neg
    log_c = lambda n, k: math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)  # noqa: E731
    return round(
        min(
            1.0,
            sum(
                math.exp(log_c(n_pos, k) + log_c(n_neg, flagged - k) - log_c(total, flagged))
                for k in range(tp, min(flagged, n_pos) + 1)
                if flagged - k <= n_neg
            ),
        ),
        6,
    )


def summarise(findings: list[dict], label: dict[str, str], n_reference: int, words: list[int]) -> dict:
    by_item = {f["eval_item"]: f for f in findings}
    assert len(by_item) == len(findings)
    cells = {}
    for name in (POSITIVE, NEGATIVE):
        ids = [i for i, lab in label.items() if lab == name]
        hits = [by_item[i] for i in ids if i in by_item]
        cells[name] = {
            "n": len(ids),
            "exact": sum(f["kind"] == "exact" for f in hits),
            "near_dup": sum(f["kind"] == "near_dup" for f in hits),
            "flagged": len(hits),
        }
    pos, neg = cells[POSITIVE], cells[NEGATIVE]
    flagged = pos["flagged"] + neg["flagged"]
    near = [f for f in findings if f["kind"] == "near_dup"]
    verdicts = {"CONTAMINATION_EXACT": any(f["kind"] == "exact" for f in findings), "CONTAMINATION_NEARDUP": bool(near)}
    fired = any(verdicts.values())
    recall = round(pos["flagged"] / pos["n"], 4)
    flag_fraction = round(neg["flagged"] / neg["n"], 4)
    severity = DEFAULT_SEVERITY[DefectClass.CONTAMINATION_NEARDUP]
    return {
        "n_reference": n_reference,
        "n_eval": len(label),
        "median_words_per_eval_question": statistics.median(words),
        "by_label": cells,
        "item_level": {
            "recall_on_question_overlap": recall,
            "recall_ci95": clopper_pearson(pos["flagged"], pos["n"]),
            "flag_fraction_on_no_question_overlap": flag_fraction,
            "flag_fraction_ci95": clopper_pearson(neg["flagged"], neg["n"]),
            "precision": round(pos["flagged"] / flagged, 4) if flagged else None,
            "fisher_p_one_sided": fisher_one_sided(pos["flagged"], neg["flagged"], pos["n"], neg["n"]),
            "missed_question_overlap_items": pos["n"] - pos["flagged"],
        },
        "class_level": {
            "verdicts": verdicts,
            "credited": fired,
            # Added after the first run; it restates `by_label`. Class-level
            # credit can rest wholly on an item the annotators labelled "no".
            "flags_on_question_overlap_items": pos["flagged"],
            "credit_rests_only_on_items_labelled_no_question_overlap": fired and pos["flagged"] == 0,
            "price_if_the_label_is_the_defect": {
                name: 0.0 if fired else p.cost_of_miss(severity) for name, p in all_profiles().items()
            },
        },
        "near_dup_with_exact_jaccard_below_threshold": sum(f["exact_jaccard"] < shipped.THRESHOLD for f in near),
        "predictions": {
            "recall_below": {"predicted": PREDICTED["recall_below"], "held": recall < PREDICTED["recall_below"]},
            "flag_fraction_on_negatives_below": {
                "predicted": PREDICTED["flag_fraction_on_negatives_below"],
                "held": flag_fraction < PREDICTED["flag_fraction_on_negatives_below"],
            },
            "a_verdict_fires": {"predicted": True, "held": fired},
        },
        "flags": [f | {"label": label[f["eval_item"]]} for f in sorted(findings, key=lambda f: int(f["eval_item"]))],
    }


def fetch(cache: Path) -> tuple[dict[str, Path], int]:
    cache.mkdir(parents=True, exist_ok=True)
    paths, downloaded = {}, 0
    for name, (url, digest) in FILES.items():
        path = cache / name
        if not path.exists():
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "assay"}), timeout=120) as r:
                body = r.read()
            path.write_bytes(body)
            downloaded += len(body)
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != digest:
            raise SystemExit(f"{name}: sha256 {got} is not the pinned {digest}; refusing to score")
        paths[name] = path
    return paths, downloaded


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cache", default=str(ROOT / ".natural_cache" / "qa_overlap"))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--chunk", type=int, default=125, help="eval items per parallel job; cannot change a result")
    ap.add_argument("--out", default="results/contamination_qa_overlap.json")
    args = ap.parse_args()

    started, cpu0 = time.time(), time.process_time()
    paths, downloaded = fetch(Path(args.cache))
    built, jobs = {}, []
    for name, (ann, test, train) in DATASETS.items():
        annotations = [json.loads(line) for line in paths[ann].read_text().splitlines() if line]
        reference, evals, label = build(annotations, questions(paths[test]), questions(paths[train]))
        built[name] = (reference, evals, label)
        jobs += [(name, (reference, evals[k : k + args.chunk])) for k in range(0, len(evals), args.chunk)]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        scored = list(pool.map(score, [arm for _, arm in jobs]))
    datasets = {}
    for name, (reference, evals, label) in built.items():
        findings = [f for (n, _), fs in zip(jobs, scored, strict=True) if n == name for f in fs]
        datasets[name] = summarise(findings, label, len(reference), [len(normalize(q)) for _, q in evals])

    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    body = {
        "measurement": "the shipped contamination probe against human-labelled train-test question overlap",
        "post_hoc": True,
        "predeclaration": "docs/PREDECLARATION-QA-OVERLAP.md",
        "harness": "uv run --extra adapters python scripts/contamination_qa_overlap.py",
        "assay_revision": git_revision(),
        "probe_setting": {
            "shingle_size": shipped.SHINGLE_SIZE,
            "num_perm": shipped.NUM_PERM,
            "threshold": shipped.THRESHOLD,
        },
        "read_this_first": (
            "The labels are Lewis et al.'s (arXiv:2008.02637), not this repository's. `question_overlap` means "
            "an annotator found a paraphrase with the same answer among up to 50 training questions with a "
            "similar answer; it is a lower bound, and the matching training question is not published, so a "
            "flag is compared with the item's label and not with the annotator's pair. An item labelled "
            "`no_question_overlap` can have a near-identical training question with a different answer. "
            "WebQuestions is scored against 3,778 training questions, a superset of the 3,417 the annotators "
            "used. Class-level credit needs one flagged item; read the item-level recall beside it. Not a "
            "corpus environment; no headline number moves."
        ),
        "sources": {
            "labels": {
                "repo": "facebookresearch/QA-Overlap",
                "revision": QA_OVERLAP_REV,
                "licence": "CC BY-NC 4.0",
                "paper": "arXiv:2008.02637",
            },
            "webquestions_train": {"repo": "stanfordnlp/web_questions", "revision": WQ_REV},
            "files": {name: {"url": url, "sha256": digest} for name, (url, digest) in FILES.items()},
            "not_scored": "TriviaQA",
        },
        "labels": {
            "positive": POSITIVE,
            "negative": NEGATIVE,
            "eval_split": "test items carrying either label; the rest have no human judgement",
        },
        "owner_acceptance_in_advance": False,
        "datasets": datasets,
        "effort_observed_on_the_machine_that_wrote_this": {
            "wall_seconds": round(time.time() - started, 1),
            "cpu_seconds_parent": round(time.process_time() - cpu0, 1),
            "cpu_seconds_workers": round(children.ru_utime + children.ru_stime, 1),
            "peak_rss_mb_largest_worker": round(children.ru_maxrss / 1024, 1),
            "workers": args.workers,
            "jobs": len(jobs),
            "bytes_downloaded_this_run": downloaded,
            "bytes_scored": sum(p.stat().st_size for p in paths.values()),
            "eval_items_scored": sum(d["n_eval"] for d in datasets.values()),
            "signature_comparisons": sum(
                (d["n_eval"] - sum(c["exact"] for c in d["by_label"].values())) * d["n_reference"]
                for d in datasets.values()
            ),
            "model_calls": 0,
            "human_labels_made_here": 0,
            "external_cost_usd": 0,
        },
    }
    (ROOT / args.out).write_text(json.dumps(body, indent=2) + "\n")
    for name, d in datasets.items():
        pos, neg = d["by_label"][POSITIVE], d["by_label"][NEGATIVE]
        print(
            f"{name:17s} ref {d['n_reference']:6d}  overlap flagged {pos['flagged']}/{pos['n']}  "
            f"no-overlap flagged {neg['flagged']}/{neg['n']}  verdicts {d['class_level']['verdicts']}"
        )
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
