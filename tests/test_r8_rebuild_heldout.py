"""Rebuild-determinism held-out test: the arithmetic, the freeze, and the claims.

The run needs the network and about an hour of CPU, so it is not repeated
here. What is checked: the endpoint cannot be reached by silence or by
flagging everything, the frozen inputs hash to the manifest and are the bytes
at the freeze tag, no development task is in the frame, and the published
score is a pure function of the committed run records.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("inspect_ai")

from assay import rebuild  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/r8_rebuild"
FROZEN = OUT / "frozen"
SCORE = OUT / "score.json"
needs_score = pytest.mark.skipif(not SCORE.exists(), reason="the held-out run has not been scored")


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def mod():
    spec = importlib.util.spec_from_file_location("_r8_rebuild", ROOT / "scripts/r8_rebuild_heldout.py")
    m = importlib.util.module_from_spec(spec)
    sys.modules["_r8_rebuild"] = m
    spec.loader.exec_module(m)
    return m


def _toy(n_pos=8, n_neg=24):
    """One task per package: `n_pos` labelled packages, `n_neg` unlabelled."""
    tasks = [{"task": f"p{i}", "package": f"pkg_p{i}", "stratum": "U"} for i in range(n_pos)]
    tasks += [{"task": f"n{i}", "package": f"pkg_n{i}", "stratum": "U"} for i in range(n_neg)]
    labels = {
        "entries": [{"package": f"pkg_p{i}", "classes": ["NONDETERMINISM"], "strict": i < 2} for i in range(n_pos)]
    }
    return {"tasks": tasks}, labels


def _runs(frame, status_of):
    return {r["task"]: {"status": status_of(r["task"]), "_run": {}} for r in frame["tasks"]}


def _verdict(mod, frame, labels, runs):
    return mod.score(frame, labels, runs)["primary_endpoint"]


# -- the endpoint cannot be satisfied by silence -------------------------------


def test_a_probe_that_finds_nothing_is_not_supported(mod):
    frame, labels = _toy()
    p = _verdict(mod, frame, labels, _runs(frame, lambda t: rebuild.IDENTICAL))
    assert p["verdict"] == "NOT_SUPPORTED"
    assert p["assay_saved_vs"]["flag_nothing"]["point"] == 0.0
    assert p["assay_saved_vs"]["flag_nothing"]["ci95"] == [0.0, 0.0]


def test_a_probe_that_builds_nothing_is_not_supported(mod):
    frame, labels = _toy()
    out = mod.score(frame, labels, _runs(frame, lambda t: rebuild.NOT_BUILT))
    assert out["primary_endpoint"]["verdict"] == "NOT_SUPPORTED"
    assert out["intention_to_audit"]["confusion"]["missed_not_built"] == 8
    # a labelled task that was not built costs exactly what a miss costs
    assert out["primary_endpoint"]["loss"]["assay_rebuild"] == out["primary_endpoint"]["loss"]["flag_nothing"]


def test_a_probe_that_flags_everything_is_not_supported(mod):
    frame, labels = _toy()
    p = _verdict(mod, frame, labels, _runs(frame, lambda t: rebuild.DIFFERS))
    assert p["verdict"] == "NOT_SUPPORTED"
    assert p["assay_saved_vs"]["flag_nondeterminism_everywhere"]["point"] == 0.0


def test_a_probe_that_finds_every_labelled_task_and_nothing_else_is_supported(mod):
    frame, labels = _toy()
    p = _verdict(
        mod, frame, labels, _runs(frame, lambda t: rebuild.DIFFERS if t.startswith("p") else rebuild.IDENTICAL)
    )
    assert p["verdict"] == "SUPPORTED"
    assert p["loss"] == {"assay_rebuild": 0.0, "flag_nothing": 64.0, "flag_nondeterminism_everywhere": 24.0}


def test_finding_most_labelled_tasks_without_beating_the_floor_has_its_own_name(mod):
    frame, labels = _toy(8, 8)  # flag-everywhere loses 8; four misses lose 32
    p = _verdict(
        mod,
        frame,
        labels,
        _runs(frame, lambda t: rebuild.DIFFERS if t in ("p0", "p1", "p2", "p3") else rebuild.IDENTICAL),
    )
    assert p["assay_saved_vs"]["flag_nothing"]["ci95"][0] > 0
    assert p["assay_saved_vs"]["flag_nondeterminism_everywhere"]["point"] == 8.0 - 32.0
    assert p["verdict"] == "FINDS_BUT_DOES_NOT_BEAT_THE_FLOOR"


def test_true_findings_on_too_few_packages_are_not_supported(mod):
    """Two labelled packages found out of eight: the bootstrap can draw neither."""
    frame, labels = _toy()
    p = _verdict(
        mod, frame, labels, _runs(frame, lambda t: rebuild.DIFFERS if t in ("p0", "p1") else rebuild.IDENTICAL)
    )
    assert p["assay_saved_vs"]["flag_nothing"]["point"] == 16.0
    assert p["verdict"] == "NOT_SUPPORTED"


def test_a_missing_run_record_makes_the_verdict_incomplete(mod):
    frame, labels = _toy()
    runs = _runs(frame, lambda t: rebuild.DIFFERS if t.startswith("p") else rebuild.IDENTICAL)
    del runs["n3"]
    out = mod.score(frame, labels, runs)
    assert out["primary_endpoint"]["verdict"] == "INCOMPLETE" and out["missing_runs"] == ["n3"]


def test_strict_labels_price_a_finding_on_a_dropped_label_as_spurious(mod):
    frame, labels = _toy()
    out = mod.score(frame, labels, _runs(frame, lambda t: rebuild.DIFFERS if t.startswith("p") else rebuild.IDENTICAL))
    assert out["strict_labels"]["confusion"] == {
        "true_findings": 2,
        "spurious_findings": 6,
        "missed_admitted": 0,
        "missed_not_built": 0,
        "true_negatives": 24,
    }


def test_a_difference_seen_before_a_later_build_failed_still_counts_and_a_failure_alone_does_not(mod):
    frame, labels = _toy(1, 1)
    out = mod.score(
        frame,
        labels,
        {
            "p0": {"status": rebuild.DIFFERS, "reason": "build_failed"},
            "n0": {"status": rebuild.NOT_BUILT, "reason": "build_failed"},
        },
    )
    assert out["intention_to_audit"]["confusion"]["true_findings"] == 1
    assert out["not_built"] == {"n0": "build_failed"}


# -- the freeze ---------------------------------------------------------------


def test_frozen_inputs_hash_to_the_manifest(mod):
    assert _read(FROZEN / "manifest.json") == mod.build_manifest()


def test_no_development_task_is_in_the_frame_and_the_strata_are_the_static_filters(mod):
    frame = _read(FROZEN / "frame.json")
    in_frame = {r["package"] for r in frame["tasks"]}
    assert not in_frame & set(mod.DEVELOPMENT_PACKAGES)
    assert {r["package"] for r in frame["development_tasks"]} == set(mod.DEVELOPMENT_PACKAGES)
    assert frame["n_frame"] + len(frame["development_tasks"]) == frame["n_registered"] == 246
    for r in frame["tasks"]:
        assert r["stratum"] == mod.stratum(r["static_rule"])
    # the never-built stratum is exactly what the 2026-12-03 frame and the wild sweep left alone
    old = {t["task"] for t in _read(ROOT / "results/v2_heldout/frozen/frame.json")["tasks"]}
    assert not {r["task"] for r in frame["tasks"] if r["stratum"] == "U"} & old
    assert {r["task"] for r in frame["tasks"] if r["stratum"] == "O1"} <= old


def test_every_label_cites_a_third_party_source(mod):
    labels, lint = _read(FROZEN / "labels.json"), _read(FROZEN / "lint_shuffle_rules.json")
    assert lint["lint"]["version"] == "0.12.0" and lint["frame_packages_not_linted"] == []
    for e in labels["entries"]:
        assert e["classes"] == ["NONDETERMINISM"]
        assert e["lint_rules"] or e["upstream_fixes"], e["package"]
        statuses = lint["packages"].get(e["package"], {"rules": {}})["rules"]
        assert sorted(c for c, s in statuses.items() if s in ("fail", "warn")) == e["lint_rules"]
        assert all(len(f["commit"]) == 40 for f in e["upstream_fixes"])
        assert e["strict"] == bool("IEBP010" in e["lint_rules"] or e["upstream_fixes"])
    labelled = {e["package"] for e in labels["entries"]}
    for package, row in lint["packages"].items():
        if any(s in ("fail", "warn") for s in row["rules"].values()):
            assert package in labelled, "a lint hit was left out of the labels"


def test_power_was_computed_from_the_frozen_frame_and_says_silence_never_passes():
    power, frame = _read(FROZEN / "power.json"), _read(FROZEN / "frame.json")
    assert power["n_tasks"] == frame["n_frame"]
    assert power["false_positive_rate_of_the_rule_when_the_probe_is_silent"] == 0.0
    silent = power["loss_if_silent"]
    assert silent["assay_rebuild"] == silent["flag_nothing"] == 8.0 * power["n_labelled_tasks"]


def _tag_commit():
    published = _read(SCORE)
    commit = published["freeze"]["tag_commit"]
    if subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT).returncode:
        pytest.skip("freeze commit not in this clone (shallow)")
    return published, commit


@needs_score
def test_every_frozen_path_is_byte_identical_at_the_freeze_tag_or_its_change_is_declared(mod):
    """The detector, protocol, harness and inputs that produced the runs are the tagged ones.

    Later work may change a frozen source file; it must then be named, with a
    date and a reason, in `results/r8_rebuild/deviations.json`.
    """
    published, commit = _tag_commit()
    changed = subprocess.run(
        ["git", "diff", "--name-only", commit, "HEAD", "--", *mod.FROZEN_PATHS],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    declared = set()
    if (OUT / "deviations.json").exists():
        declared = {c["path"] for c in _read(OUT / "deviations.json").get("post_freeze_changes", [])}
    assert set(changed) <= declared, (
        f"changed after the freeze tag without a declaration: {sorted(set(changed) - declared)}"
    )
    for path in (mod.PROTOCOL, "scripts/r8_rebuild_heldout.py", "src/assay/rebuild.py"):
        assert path not in changed, f"{path} may not change after the freeze at all"
    at_tag = subprocess.run(
        ["git", "show", f"{commit}:src/assay/rebuild.py"], cwd=ROOT, capture_output=True, check=True
    ).stdout
    assert hashlib.sha256(at_tag).hexdigest() == _read(FROZEN / "manifest.json")["detector_sha256"]


@needs_score
def test_every_run_was_made_at_the_freeze_tag_commit_after_the_tag_and_only_once():
    published, commit = _tag_commit()
    assert published["post_hoc"] is False
    runs = [_read(p) for p in sorted((OUT / "runs").glob("*.json"))]
    assert {r["_run"]["tag_commit"] for r in runs} == {r["_run"]["head"] for r in runs} == {commit}
    assert len(runs) == published["n_run"] == published["frame_size"] and not published["missing_runs"]
    assert {r["task"] for r in runs} == {r["task"] for r in _read(FROZEN / "frame.json")["tasks"]}
    tagged = published["freeze"]["tagger_date"].replace("+00:00", "Z")
    assert all(r["_run"]["started_utc"] > tagged for r in runs), "a run predates the freeze tag"


@needs_score
def test_published_score_is_recomputed_from_the_committed_run_records(mod):
    published = _read(SCORE)
    runs = {p.stem: _read(p) for p in sorted((OUT / "runs").glob("*.json"))}
    fresh = mod.score(_read(FROZEN / "frame.json"), _read(FROZEN / "labels.json"), runs)
    for key, value in fresh.items():
        assert json.loads(json.dumps(value)) == published[key], key


@needs_score
def test_readme_states_the_published_verdict_and_both_comparators():
    published = _read(SCORE)
    p = published["primary_endpoint"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "results/r8_rebuild/score.json" in readme and p["verdict"] in readme
    from canonical_measurement_templates import build_inventory

    inventory = build_inventory(ROOT)
    for c in ("flag_nothing", "flag_nondeterminism_everywhere"):
        canonical = next(
            instance.text
            for instance in inventory.by_id("r8-paired-saving-sentence")
            if dict(instance.binding)["stratum"] == "primary"
            and dict(instance.binding)["profile"] == "research-run"
            and dict(instance.binding)["comparator"] == c
        )
        assert canonical in " ".join(readme.split()), c
    conf = published["intention_to_audit"]["confusion"]
    assert f"{conf['true_findings']} true findings" in readme
    assert f"{conf['spurious_findings']} spurious" in readme
    assert f"{published['intention_to_audit']['n_admitted']} of {published['frame_size']}" in readme
    # the never-built stratum is reported whatever it shows
    u = published["strata"]["U"]
    assert f"{u['confusion']['true_findings']} of {u['n_labelled_tasks']}" in readme
