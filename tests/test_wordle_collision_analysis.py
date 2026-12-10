"""The Wordle collision figures must remain bound to their static-analysis artifact."""

import json
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/wordle_collision_analysis.py"
ARTIFACT = ROOT / "results/wordle_collision_analysis.json"


def _require_nltk_wordle_data() -> None:
    """The regeneration gate declares the two NLTK data inputs it actually uses."""
    try:
        import nltk
    except ImportError:
        pytest.skip("needs nltk: the Wordle collision analysis provider is unavailable")
    missing = []
    for resource in ("corpora/words", "taggers/averaged_perceptron_tagger_eng"):
        try:
            nltk.data.find(resource)
        except LookupError:
            missing.append(resource.rsplit("/", 1)[-1])
    if missing:
        pytest.skip(
            "needs NLTK data " + ",".join(missing) + ": download it before regenerating the Wordle collision analysis"
        )


def test_wordle_collision_artifact_is_internally_exact():
    artifact = json.loads((ROOT / "results/wordle_collision_analysis.json").read_text())
    assert artifact["schema"] == "assay.wordle-collision-analysis/v1"
    assert artifact["producer"] == "scripts/wordle_collision_analysis.py"
    assert (ROOT / artifact["producer"]).is_file()

    vocab = artifact["vocabulary"]
    n = vocab["unique_target_words"]
    sizes = vocab["feedback_class_count_squared_sum"], vocab["class_sizes"]
    squared_sum, class_sizes = sizes
    assert sum(class_sizes.values()) == n
    assert len(class_sizes) == vocab["distinct_feedback_classes"]
    assert sum(count * count for count in class_sizes.values()) == squared_sum

    collisions = artifact["collision_probability_all_draws_same_feedback"]
    for repetitions in range(2, 9):
        row = collisions[str(repetitions)]
        exact = sum(Fraction(count, n) ** repetitions for count in class_sizes.values())
        assert Fraction(row["fraction"]) == exact
        assert row["decimal"] == float(exact)

    assert collisions["2"]["fraction"] == "29/936"
    assert artifact["idealized_model"]["exact_two_draw_collision_fraction"] == "29/936"


def test_wordle_collision_artifact_carries_the_required_caveats():
    artifact = json.loads((ROOT / "results/wordle_collision_analysis.json").read_text())
    caveats = "\n".join(artifact["caveats"])
    assert "not exact measures over all possible initial PRNG states" in caveats
    assert "not hash-pinned" in caveats
    assert "do not include this detection-collision noise" in caveats
    assert artifact["surface"]["nltk_words_sha256"]
    assert artifact["surface"]["openenv_pinned_revision"] == "e059726da215f615c44dd10f60402970a3cb20ad"


def test_wordle_collision_analysis_regenerates_deterministically(tmp_path):
    _require_nltk_wordle_data()
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    for out in (first, second):
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "--out", str(out)],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        assert proc.returncode == 0, proc.stderr
    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes() == ARTIFACT.read_bytes()


def test_wordle_collision_analysis_check_gate_passes_the_committed_static_artifact():
    _require_nltk_wordle_data()
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--check"],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert "reproduces exactly" in proc.stdout


def test_wordle_collision_analysis_is_not_a_canonical_measurement_claim():
    artifact = json.loads(ARTIFACT.read_text())
    assert artifact["scope"] == (
        "static finite-vocabulary analysis only; not a corpus run, not a detector measurement, "
        "and not a replacement canonical result"
    )
    assert "canonical" not in artifact["schema"]
