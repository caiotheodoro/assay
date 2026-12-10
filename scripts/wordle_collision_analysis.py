"""Static finite-vocabulary collision analysis for the pinned Wordle surface.

This is not a corpus run and does not measure Assay. It enumerates the public
NLTK word list through the same filtering rule TextArena Wordle uses, then
counts feedback classes for the fixed first guess ``crane``. The probabilities
are exact power sums under the explicitly idealized model in the output: two or
more independent uniform draws from that finite vocabulary. They are not exact
over all possible initial states of Python's global Mersenne Twister, and the
NLTK data are content-hashed here because ``uv.lock`` does not pin them.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from collections import Counter
from fractions import Fraction
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path

import nltk
from nltk import pos_tag
from nltk.corpus import words

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "wordle_collision_analysis.json"
GUESS = "crane"
WORD_LENGTH = 5


def feedback(secret: str, guess: str = GUESS) -> str:
    """Wordle feedback, matching textarena.envs.Wordle.env._evaluate_guess."""

    secret = secret.lower()
    guess = guess.lower()
    out: list[str | None] = [None] * len(guess)
    remaining: list[str | None] = list(secret)

    for index, letter in enumerate(guess):
        if letter == remaining[index]:
            out[index] = "G"
            remaining[index] = None

    for index, letter in enumerate(guess):
        if out[index] is not None:
            continue
        if letter in remaining:
            out[index] = "Y"
            remaining[remaining.index(letter)] = None
        else:
            out[index] = "X"
    return "".join(x or "" for x in out)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def pinned_openenv_revision() -> str | None:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r"OpenEnv\.git@([0-9a-f]{40})", text)
    return match.group(1) if match else None


def metadata_version(name: str) -> str | None:
    try:
        return package_version(name)
    except PackageNotFoundError:
        return None


def analyze() -> dict:
    raw = words.words("en-basic")
    word_list = sorted({word.lower() for word in raw if pos_tag([word])[0][1] == "NN" and len(word) == WORD_LENGTH})
    counts = Counter(feedback(secret) for secret in word_list)
    n = len(word_list)
    squared_sum = sum(count * count for count in counts.values())

    collision = {}
    for repetitions in (2, 3, 4, 5, 6, 7, 8):
        exact = sum(Fraction(count, n) ** repetitions for count in counts.values())
        collision[str(repetitions)] = {
            "fraction": f"{exact.numerator}/{exact.denominator}",
            "decimal": float(exact),
        }

    data_path = Path(os.fspath(words.abspath("en-basic")))
    artifact = {
        "schema": "assay.wordle-collision-analysis/v1",
        "producer": "scripts/wordle_collision_analysis.py",
        "scope": (
            "static finite-vocabulary analysis only; not a corpus run, not a detector measurement, "
            "and not a replacement canonical result"
        ),
        "surface": {
            "game": "openenv/textarena-wordle",
            "openenv_pinned_revision": pinned_openenv_revision(),
            "textarena_version": metadata_version("textarena"),
            "nltk_version": nltk.__version__,
            "nltk_words_file": "en-basic",
            "nltk_words_sha256": sha256_file(data_path),
            "nltk_data_hash_pinning": (
                "absent from uv.lock; the recorded digest identifies this analysis realization only"
            ),
        },
        "filter": {
            "corpus": "nltk.corpus.words.words('en-basic')",
            "rule": "pos_tag([word])[0][1] == 'NN' and len(word) == 5, lowercased and deduplicated",
        },
        "probe": {
            "structural_baseline_same_seed_resets": 2,
            "first_guess": GUESS,
            "first_guess_in_target_vocabulary": GUESS in word_list,
            "observation_model": (
                "one first-guess black-box fingerprint controlled by the feedback pattern; the secret is not exposed"
            ),
        },
        "vocabulary": {
            "unique_target_words": n,
            "distinct_feedback_classes": len(counts),
            "feedback_class_count_squared_sum": squared_sum,
            "class_sizes": dict(sorted(counts.items())),
        },
        "collision_probability_all_draws_same_feedback": collision,
        "idealized_model": {
            "assumption": "independent uniform secret draws from the enumerated finite vocabulary",
            "exact_two_draw_collision_fraction": collision["2"]["fraction"],
            "exact_two_draw_collision_decimal": collision["2"]["decimal"],
            "exact_eight_draw_collision_fraction": collision["8"]["fraction"],
            "exact_eight_draw_collision_decimal": collision["8"]["decimal"],
            "finite_vocabulary_floor": "no finite repetition count makes a same-secret collision impossible",
        },
        "caveats": [
            (
                "Python's global Mersenne Twister stream is deterministic conditional on its entropy seed; "
                "these are stochastic-design probabilities, not exact measures over all possible initial "
                "PRNG states."
            ),
            (
                "NLTK data are not hash-pinned by uv.lock, so the vocabulary counts are bound to the "
                "recorded data digest rather than universal constants."
            ),
            (
                "Equal fingerprints do not imply equal secret words; same-secret and different-secret/"
                "same-feedback collisions are observationally equivalent for this probe."
            ),
            (
                "Bootstrap intervals in results/intervals.json resample environments conditional on one "
                "realized detection vector and do not include this detection-collision noise."
            ),
        ],
    }
    return artifact


def rendered() -> str:
    """The exact bytes this static analysis publishes on a fixed data surface."""

    return json.dumps(analyze(), indent=2, sort_keys=True) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(OUT))
    parser.add_argument("--check", action="store_true", help="fail if --out differs from fresh static analysis")
    args = parser.parse_args()
    out = Path(args.out)
    text = rendered()
    if args.check:
        if not out.is_file() or out.read_text(encoding="utf-8") != text:
            print(f"{out} is stale; run scripts/wordle_collision_analysis.py", file=sys.stderr)
            return 1
        print(f"{out} reproduces exactly")
        return 0
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
