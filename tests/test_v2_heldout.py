"""DESIGN-V2 held-out measurement: the arithmetic, the freeze, and the claims.

The run itself needs the network and an hour of CPU, so it is not repeated
here. What is checked is everything that can be: the frozen inputs still hash
to the manifest, the labels are a pure function of the codes, the score is a
pure function of the committed run records, and the endpoint logic cannot be
talked into a verdict it has not earned.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

from assay import heldout
from assay.costs import load
from assay.types import DefectClass

ROOT = Path(__file__).resolve().parents[1]
FROZEN = ROOT / "results/v2_heldout/frozen"
OUT = ROOT / "results/v2_heldout"
PROFILES = ["research-run", "production-training", "benchmark-publication", "flat"]


def _read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _script():
    spec = importlib.util.spec_from_file_location("_v2_heldout", ROOT / "scripts/v2_heldout.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["_v2_heldout"] = mod
    spec.loader.exec_module(mod)
    return mod


# -- statistics ---------------------------------------------------------------


def test_hypergeometric_tail_matches_hand_values():
    # 2 defective of 4, 2 flagged, both hits: 1 / C(4,2)
    assert heldout.hypergeom_sf(2, 4, 2, 2) == pytest.approx(1 / 6)
    assert heldout.hypergeom_sf(0, 10, 3, 4) == pytest.approx(1.0)
    assert heldout.hypergeom_sf(1, 10, 0, 4) == 1.0


def test_fisher_reproduces_the_published_external_gate_table():
    # README: 4 of 5 defective and 2 of 3 healthy stopped, Fisher p = 1.0
    assert heldout.fisher_two_sided(4, 1, 2, 1) == pytest.approx(1.0)
    assert heldout.fisher_two_sided(5, 0, 0, 5) == pytest.approx(2 / 252)


def _toy(n_clean=20, findings=()):
    frame = [{"task": f"t{i}", "package": f"p{i // 2}"} for i in range(n_clean + 2)]
    labels = {
        "entries": [
            {"package": "p0", "classes": ["NONDETERMINISM"], "tasks": ["t0"]},
            {"package": "p0", "classes": ["KNOWN_WRONG_PASSES"], "tasks": ["t1"]},
            {"package": "p1", "classes": []},
        ]
    }
    floor = {"flagged_classes": ["KNOWN_WRONG_PASSES", "GOLD_FAILS"]}
    runs = {r["task"]: {"status": "SWEPT", "findings": []} for r in frame}
    for task, defect in findings:
        runs[task]["findings"].append({"defect": defect})
    return frame, labels, floor, runs


def test_score_prices_a_caught_label_and_a_missed_one():
    frame, labels, floor, runs = _toy(findings=[("t0", "NONDETERMINISM")])
    out = heldout.score(frame, labels, floor, runs, {"research-run": load("research-run")})
    row = out["admitted"]["per_environment"]
    assert row["t0"]["caught"] == ["NONDETERMINISM"]
    assert row["t1"]["missed"] == ["KNOWN_WRONG_PASSES"]
    arms = out["admitted"]["profiles"]["research-run"]["arms"]
    profile = load("research-run")
    from assay.types import DEFAULT_SEVERITY

    miss = profile.cost_of_miss(DEFAULT_SEVERITY[DefectClass.KNOWN_WRONG_PASSES])
    assert arms["assay"]["expected_loss"] == miss
    # floor: catches KNOWN_WRONG_PASSES, misses NONDETERMINISM, 2 false alarms
    # on every environment except one each on the two labelled ones
    nd = profile.cost_of_miss(DEFAULT_SEVERITY[DefectClass.NONDETERMINISM])
    assert arms["transferred_constant_floor"]["expected_loss"] == nd + 2 * 22 - 1
    assert out["n_admitted"] == 22


def test_an_unadmitted_environment_is_priced_as_a_miss_in_intention_to_audit():
    frame, labels, floor, runs = _toy()
    runs["t1"] = {"status": "EXCLUDED", "reason": "multi_target: x", "findings": []}
    out = heldout.score(frame, labels, floor, runs, {"research-run": load("research-run")})
    assert "t1" not in out["admitted"]["per_environment"]
    itt = out["intention_to_audit"]["per_environment"]["t1"]
    assert itt["unchecked"] == ["KNOWN_WRONG_PASSES"] and itt["missed"] == []
    assert out["intention_to_audit"]["profiles"]["research-run"]["arms"]["assay"]["n_unchecked"] == 1


def test_verdict_cannot_be_supported_below_twenty_or_with_missing_runs():
    profiles = {"research-run": load("research-run")}
    frame, labels, floor, runs = _toy(n_clean=10)
    out = heldout.score(frame, labels, floor, runs, profiles)
    assert out["primary_endpoint"]["verdict"] == "PILOT_UNDERPOWERED"
    assert out["primary_endpoint"]["confirmatory"] is False

    frame, labels, floor, runs = _toy(n_clean=30)
    del runs["t5"]
    out = heldout.score(frame, labels, floor, runs, profiles)
    assert out["primary_endpoint"]["verdict"] == "INCOMPLETE"
    assert out["missing_runs"] == ["t5"]


def test_verdict_follows_the_lower_bound_and_nothing_else():
    profiles = {"research-run": load("research-run")}
    # Assay silent and correct on 28 clean environments, floor pays 2 each.
    frame, labels, floor, runs = _toy(n_clean=28, findings=[("t0", "NONDETERMINISM"), ("t1", "KNOWN_WRONG_PASSES")])
    out = heldout.score(frame, labels, floor, runs, profiles)
    assert out["primary_endpoint"]["verdict"] == "SUPPORTED"
    assert out["primary_endpoint"]["ci95"][0] > 0
    # Assay misses both labels and adds a false alarm everywhere.
    frame, labels, floor, runs = _toy(n_clean=28, findings=[(f"t{i}", "TRIVIAL_FLOOR_BREACH") for i in range(30)])
    out = heldout.score(frame, labels, floor, runs, profiles)
    assert out["primary_endpoint"]["verdict"] == "NOT_SUPPORTED"


def test_a_label_outside_the_frame_is_an_error():
    frame, labels, floor, runs = _toy()
    labels["entries"].append({"package": "p0", "classes": ["GOLD_FAILS"], "tasks": ["nope"]})
    with pytest.raises(ValueError):
        heldout.truth_from_labels(frame, labels)


def test_changelog_parser_reads_only_existing_evals_in_named_releases():
    text = "\n".join(
        [
            "## [0.19.0] — x",
            "### Existing Evals",
            "- Foo (v2-A): fixed.",
            "### Other",
            "- Foo: no.",
            "## [0.18.0] — x",
            "### Existing Evals",
            "- Foo: too early.",
        ]
    )
    got = heldout.changelog_entries(text)
    assert [(e["release"], e["line"]) for e in got] == [("0.19.0", 3)]
    assert heldout.entries_for_packages(got, {"foo": ["Foo"], "bar": ["Bar"]})[0]["package"] == "foo"


# -- frozen inputs ------------------------------------------------------------


def test_heldout_module_is_not_a_corpus_module():
    """`corpus.py` auto-registers `_*_corpus.py`; held-out must never be one."""
    assert not list((ROOT / "src/assay").glob("_*heldout*_corpus.py"))
    from assay import corpus

    assert not any("heldout" in name or name.startswith("v2") for name in corpus.ground_truth())
    # No absolute corpus size belongs here: optional ecosystems legitimately
    # disappear when their extras/runtime are absent, and tests/test_corpus_registry.py
    # owns availability/provenance accounting. This test is only the namespace guard.


def test_frozen_inputs_hash_to_the_manifest():
    manifest = _read(FROZEN / "manifest.json")
    for name, digest in manifest["frozen_files"].items():
        assert heldout.sha256_file(FROZEN / name) == digest, name


def test_frame_is_disjoint_from_everything_the_sweep_opened():
    frame = _read(FROZEN / "frame.json")
    tasks = {r["task"] for r in frame["tasks"]}
    assert len(tasks) == len(frame["tasks"]) == 87
    assert not tasks & set(frame["already_opened"])
    assert all(r["static_rule"].startswith("risk_token:") for r in frame["tasks"])
    from assay._inspect_evals_corpus import CATALOG

    assert not tasks & set(CATALOG)


def test_labels_are_a_pure_function_of_the_codes():
    codes, labels, frame = (_read(FROZEN / n) for n in ("codes.json", "labels.json", "frame.json"))
    assert labels["changelog"] == codes["changelog"]
    assert len(labels["entries"]) == len(codes["codes"]) == 68
    for e in labels["entries"]:
        code = codes["codes"][str(e["line"])]
        assert e["classes"] == code["classes"] == codes["codebook"][code["rule"]]["classes"]
        assert e["release"] in heldout.LABEL_RELEASES
        assert heldout.sha256_text(e["text"]) == e["sha256"]
    truth = heldout.truth_from_labels(frame["tasks"], labels)
    assert {t: sorted(c.value for c in cs) for t, cs in truth.items()} == labels["task_labels"]
    assert sum(1 for cs in truth.values() if cs) == labels["n_tasks_labelled_defective"] == 34


def test_floor_is_the_published_in_sample_floor_and_not_refitted():
    floor = _read(FROZEN / "floor.json")
    pf = _read(ROOT / "results/prevalence_floor.json")
    row = pf["splits"]["all"]["profiles"]["research-run"]
    assert floor["flagged_classes"] == row["prevalence_floor_flagged_classes"]
    assert len(floor["flagged_classes"]) == 11


def test_protocol_names_the_frozen_numbers():
    text = (ROOT / "docs/PRE-REGISTRATION-V2-HELDOUT.md").read_text(encoding="utf-8")
    for needle in (
        "87 tasks in 48 packages",
        "68 entries",
        "34 of the 87",
        "at least 20",
        "seed 11",
        "ffcbcc5",
        "cb6b934",
    ):
        assert needle in text, needle


# -- published result ---------------------------------------------------------

SCORE = OUT / "score.json"
needs_score = pytest.mark.skipif(not SCORE.exists(), reason="measurement not yet published")


@needs_score
def test_published_score_is_recomputed_from_the_committed_run_records():
    published = _read(SCORE)
    frame = _read(FROZEN / "frame.json")["tasks"]
    runs = {p.stem: _read(p) for p in sorted((OUT / "runs").glob("*.json"))}
    extra = {}
    if (OUT / "benchguard.json").exists():
        extra["benchguard_deterministic"] = _read(OUT / "benchguard.json")["detections"]
    again = heldout.score(
        frame,
        _read(FROZEN / "labels.json"),
        _read(FROZEN / "floor.json"),
        runs,
        {name: load(name) for name in PROFILES},
        extra,
    )
    again = json.loads(json.dumps(again))
    for key, value in again.items():
        assert published[key] == value, key


@needs_score
def test_every_run_was_made_at_the_freeze_tag_commit_and_only_once():
    published = _read(SCORE)
    assert published["post_hoc"] is False
    commit = published["freeze"]["tag_commit"]
    runs = [_read(p) for p in sorted((OUT / "runs").glob("*.json"))]
    assert {r["_run"]["tag_commit"] for r in runs} == {commit}
    assert published["all_runs_made_at_one_tag_commit"] is True
    assert len(runs) == published["n_run"] == published["frame_size"] - len(published["missing_runs"])
    tagged = published["freeze"]["tagger_date"].replace("+00:00", "Z")
    assert all(r["_run"]["started_utc"] > tagged for r in runs), "a run predates the freeze tag"


@needs_score
def test_frozen_paths_are_untouched_since_the_freeze_tag():
    published = _read(SCORE)
    commit = published["freeze"]["tag_commit"]
    have = subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=ROOT).returncode == 0
    if not have:
        pytest.skip("freeze commit not in this clone (shallow)")
    mod = _script()
    # Until 2026-12-04 this asserted that nothing under `src/assay` differed
    # from the tag. The detector has since been changed on purpose (the
    # determinism probe's chance collision), so the assertion is now: every
    # frozen path other than `src/assay` is byte-identical to the tag, the
    # scoring module is too, and each `src/assay` file that differs is declared
    # with a date and a reason in `deviations.json`. The run records are not
    # re-made under the changed detector and the score is not recomputed from
    # anything but them.
    fixed = [p for p in mod.FROZEN_PATHS if p != "src/assay"] + ["src/assay/heldout.py"]
    moved = subprocess.run(["git", "diff", "--quiet", commit, "HEAD", "--", *fixed], cwd=ROOT).returncode
    assert moved == 0, "a frozen path changed after the freeze tag"
    changed = subprocess.run(
        ["git", "diff", "--name-only", commit, "HEAD", "--", "src/assay"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    declared = {c["path"]: c for c in _read(OUT / "deviations.json")["post_freeze_changes"]}
    assert set(changed) <= set(declared), (
        f"undeclared detector change since the freeze: {sorted(set(changed) - set(declared))}"
    )
    assert all(c["date"] and c["why"] and c["effect_on_registered_result"] for c in declared.values())

    # The 2026-12-11 post-freeze amendment lets the registered sweep detector be
    # split into a package, with every added or deleted source path declared
    # above. What remains byte-binding is the detector exactly as frozen: hash
    # the complete `src/assay` tree at the tag with scripts/v2_heldout.py's
    # detector_hash method and require the manifest's original value. This is a
    # provenance check on the tagged input, never a re-run or re-score.
    h = hashlib.sha256()
    names = subprocess.run(
        ["git", "ls-tree", "-r", "--name-only", commit, "--", "src/assay"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    for rel in sorted(names):
        payload = subprocess.run(["git", "show", f"{commit}:{rel}"], cwd=ROOT, capture_output=True, check=True).stdout
        h.update(rel.encode())
        h.update(b"\0")
        h.update(payload)
        h.update(b"\0")
    assert h.hexdigest() == _read(FROZEN / "manifest.json")["detector_sha256"]


@needs_score
def test_readme_states_the_published_verdict():
    published = _read(SCORE)
    p = published["primary_endpoint"]
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert p["verdict"] in readme
    assert f"{published['n_admitted']} of {published['frame_size']}" in readme
    from canonical_measurement_templates import build_inventory

    inventory = build_inventory(ROOT)
    canonical_admitted = next(
        instance.text
        for instance in inventory.by_id("v2-paired-saving-sentence")
        if dict(instance.binding)["stratum"] == "admitted" and dict(instance.binding)["profile"] == "research-run"
    )
    assert canonical_admitted in " ".join(readme.split())
    # The unflattering half is bound too: a README that kept the 209.0 and
    # dropped what it means would pass the lines above.
    admitted, itt = published["admitted"], published["intention_to_audit"]
    rr = admitted["profiles"]["research-run"]
    assert rr["arms"]["assay"]["expected_loss"] == rr["arms"]["flag_nothing"]["expected_loss"]
    assert admitted["assay_cell_table"]["flagged_cells"] == 0
    assert "identical to `flag_nothing`" in " ".join(readme.split())
    assert "no finding on any of the 19" in readme
    assert f"0 of {admitted['n_labelled_defects']} on the admitted set" in readme
    assert f"0 of {itt['n_labelled_defects']} on the whole frame" in readme
    loss = itt["profiles"]["research-run"]["assay_saved_vs"]["transferred_constant_floor"]
    canonical_itt = next(
        instance.text
        for instance in inventory.by_id("v2-paired-saving-sentence")
        if dict(instance.binding)["stratum"] == "intention-to-audit"
        and dict(instance.binding)["profile"] == "research-run"
    )
    assert loss["point"] < 0 and canonical_itt in " ".join(readme.split())
    deviations = _read(OUT / "deviations.json")
    assert {d["task"] for d in deviations["deviations"] if d["task"]} == {
        t
        for t, r in ((p.stem, _read(p)) for p in (OUT / "runs").glob("*.json"))
        if r["status"] == "ERROR" and "exited -15" in (r.get("reason") or "")
    }
    assert "results/v2_heldout/deviations.json" in readme


@needs_score
def test_previously_opened_sensitivity_is_recomputed_and_disclosed():
    path = OUT / "sensitivity_drop_previously_opened.json"
    assert path.exists()
    published = _read(path)
    assert published["post_hoc"] is True
    assert published["excluded_static_rule"] == "risk_token:multimodal"
    assert len(published["excluded_tasks"]) == 17

    frame_all = _read(FROZEN / "frame.json")["tasks"]
    frame = [r for r in frame_all if r["static_rule"] != "risk_token:multimodal"]
    runs = {p.stem: _read(p) for p in sorted((OUT / "runs").glob("*.json"))}
    again = heldout.score(
        frame,
        _read(FROZEN / "labels.json"),
        _read(FROZEN / "floor.json"),
        runs,
        {name: load(name) for name in PROFILES},
    )
    again = json.loads(json.dumps(again))
    for key, value in again.items():
        assert published[key] == value, key

    assert published["frame_size"] == 70
    assert published["n_admitted"] == 9
    assert published["admitted"]["n_labelled_defects"] == 0
    itt = published["intention_to_audit"]["profiles"]["research-run"]["assay_saved_vs"]["transferred_constant_floor"]
    assert itt["point"] == -337.0
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "sensitivity_drop_previously_opened.json" in readme
    assert "17 multimodal tasks" in readme
    assert "negative intention-to-audit saving" in readme
