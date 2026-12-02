"""Gates on the post hoc analyses: what they claim must be what a rerun gives.

Three analyses were added after the paper was deposited, and each is the kind
of thing that is easy to publish once and never recompute:

- `results/intervals_cluster.json` -- the headline savings resampled by
  ecosystem and Bonferroni-adjusted, beside the per-environment interval.
- the `test-asserted-fixtures` / `not-test-asserted` rows of
  `results/corpus_splits.json` -- the corpus without the environments a test
  forces Assay to get right.
- `results/contamination_sensitivity.json` -- the near-duplicate probe's flag
  rate by item length and edit count, on distinct same-template items, and
  the decision rule under which the probe keeps the shingle size it shipped
  with. An earlier revision of this branch changed that size; the gates below
  are what hold the reversal.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _artifact(name: str) -> dict:
    path = ROOT / "results" / name
    # A missing artifact fails. Skipping here let these gates pass silently on
    # a tree that had lost the thing they hold.
    assert path.exists(), f"results/{name} is not present"
    return json.loads(path.read_text())


def _script(name: str):
    if str(SCRIPTS) not in sys.path:
        sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# --- the corpus without the environments a test asserts ---------------------


def test_the_no_circularity_split_removes_exactly_what_a_test_asserts():
    """The caveat used to say a test asserts all 15 in-process environments.

    `tests/test_probes_fire.py` parametrizes over `assay.fixtures.CATALOG`,
    which is 12. The other three are where that split's loss of 12.0 comes
    from, so the old sentence described a failing build as the published state.
    """
    from assay.fixtures import CATALOG

    splits = _artifact("corpus_splits.json")
    asserted = {f"fixture/{variant}" for variant in CATALOG}
    assert set(splits["test_asserted"]) == asserted
    assert f"exactly those {len(asserted)} environments" in splits["caveat"]

    full = _artifact("full_run.json")
    corpus = set(full["per_env"])
    assert asserted <= corpus

    held = splits["splits"]["test-asserted-fixtures"]
    rest = splits["splits"]["not-test-asserted"]
    assert held["n_environments"] == len(asserted)
    assert rest["n_environments"] == len(corpus) - len(asserted)
    # Tautological by construction, and the artifact has to say so by being zero.
    assert held["profiles"]["research-run"]["assay"]["expected_loss"] == 0.0
    # Every unit of Assay's loss is outside the asserted set.
    whole = splits["splits"]["all"]["profiles"]["research-run"]["assay"]["expected_loss"]
    assert rest["profiles"]["research-run"]["assay"]["expected_loss"] == whole
    for name in ("test-asserted-fixtures", "not-test-asserted", "subset_constant_floor"):
        assert name in splits["post_hoc"]


def test_every_split_reports_the_constant_floor_fitted_to_that_split():
    """`flag_everything` is the floor a subset flatters; the fitted one is not.

    The numbers must be the ones `scripts/prevalence_floor.py` already publishes
    for the two subsets both artifacts cover -- one analysis, not two.
    """
    splits = _artifact("corpus_splits.json")["splits"]
    floor = _artifact("prevalence_floor.json")["splits"]
    for name, row in splits.items():
        block = row["subset_constant_floor"]
        assert block["post_hoc"] is True, name
        for key in ("prevalence_floor", "prevalence_floor_loo"):
            saved = block["assay_saved_vs"][key]
            lo, hi = saved["ci95"]
            assert lo <= saved["point"] <= hi, (name, key)
            assert saved["separated"] == (lo > 0 or hi < 0), (name, key)
    for shared in ("all", "external-envs"):
        published = floor[shared]["profiles"]["research-run"]["assay_saved_vs"]
        ours = splits[shared]["subset_constant_floor"]["assay_saved_vs"]
        for key in ("prevalence_floor", "prevalence_floor_loo"):
            assert ours[key]["point"] == published[key]["point"], (shared, key)
            assert ours[key]["ci95"] == published[key]["ci95"], (shared, key)
    # The unflattering reading, held so it cannot be quietly dropped: without
    # the asserted fixtures the saving over the fitted floor is still separated,
    # and on the external environments it is not.
    rest = splits["not-test-asserted"]["subset_constant_floor"]["assay_saved_vs"]
    assert rest["prevalence_floor"]["separated"] is True
    external = splits["external-envs"]["subset_constant_floor"]["assay_saved_vs"]
    assert external["prevalence_floor"]["separated"] is False


# --- ecosystem-clustered and Bonferroni intervals ---------------------------


def test_the_cluster_artifact_restates_the_published_environment_intervals():
    """A second interval file must not become a second set of headline numbers."""
    cluster = _artifact("intervals_cluster.json")
    assert cluster["post_hoc"] is True
    rows = cluster["subsets"]["all"]["research-run"]["assay_saved_vs"]

    intervals = _artifact("intervals.json")["arms"]["assay"]["loss_saved_vs"]
    for arm in ("flag_everything", "flag_present"):
        if arm not in intervals:
            continue
        assert rows[arm]["point"] == intervals[arm]["point"]
        assert rows[arm]["ci95_environment"] == intervals[arm]["ci95"]
    floor = _artifact("prevalence_floor.json")["splits"]
    for subset, split in (("all", "all"), ("external", "external-envs")):
        published = floor[split]["profiles"]["research-run"]["assay_saved_vs"]
        ours = cluster["subsets"][subset]["research-run"]["assay_saved_vs"]
        for arm in ("flag_everything", "flag_present", "prevalence_floor"):
            assert ours[arm]["point"] == published[arm]["point"], (subset, arm)
            assert ours[arm]["ci95_environment"] == published[arm]["ci95"], (subset, arm)


def test_the_headline_survives_clustering_and_multiplicity_and_says_how_much_wider():
    cluster = _artifact("intervals_cluster.json")
    rows = cluster["subsets"]["all"]["research-run"]["assay_saved_vs"]
    for arm in ("flag_everything", "flag_present", "prevalence_floor"):
        row = rows[arm]
        env_lo, env_hi = row["ci95_environment"]
        lo, hi = row["ci95_ecosystem_cluster"]["total"]
        # Resampling eight ecosystems cannot be more certain than resampling 33
        # environments drawn from them.
        assert lo <= env_lo and hi >= env_hi, arm
        b_lo, b_hi = row["ci_bonferroni_environment"]
        assert b_lo <= env_lo and b_hi >= env_hi, arm
        assert row["separated_ecosystem_cluster"] is (lo > 0)
        assert row["separated_bonferroni"] is (b_lo > 0)
        loo = row["leave_one_ecosystem_out"]
        values = [v["saved"] for v in loo["by_dropped_ecosystem"].values()]
        assert loo["min"] == min(values) and loo["max"] == max(values)
        assert loo["all_positive"] is (min(values) > 0)
    assert cluster["bonferroni"]["m"] >= 32


def test_a_cluster_bootstrap_over_three_ecosystems_is_withheld_not_published():
    """Three clusters gave [60, 93] where environments give [-4, 121].

    Narrower, and excluding zero, for want of anything to resample. Publishing
    it would have turned the repository's most unflattering row into a
    separated one by changing the resampling unit.
    """
    cluster = _artifact("intervals_cluster.json")
    for profile, row in cluster["subsets"]["external"].items():
        assert row["n_clusters"] < cluster["min_clusters_for_bootstrap"]
        assert row["cluster_bootstrap_reported"] is False
        for arm, saved in row["assay_saved_vs"].items():
            assert saved["ci95_ecosystem_cluster"] is None, (profile, arm)
            assert saved["separated_ecosystem_cluster"] is None, (profile, arm)
    external = cluster["subsets"]["external"]["research-run"]["assay_saved_vs"]
    assert external["flag_everything"]["separated_environment"] is False
    assert external["flag_everything"]["separated_bonferroni"] is False


def test_the_cluster_intervals_recompute_from_the_committed_run():
    module = _script("cluster_intervals")
    cluster = _artifact("intervals_cluster.json")
    payload = _artifact("full_run.json")
    from assay.costs import load

    profile = load("research-run")
    envs, saved = module.saved_by_env(payload, profile)
    assert len(envs) == cluster["n_environments"]
    published = cluster["subsets"]["all"]["research-run"]["assay_saved_vs"]
    for arm in module.FLOORS:
        assert round(sum(saved[arm]), 4) == published[arm]["point"]
    totals, rescaled = module.cluster_draws(envs, saved["flag_everything"], 2000, cluster["seed"])
    assert len(totals) == len(rescaled) == 2000
    again, _ = module.cluster_draws(envs, saved["flag_everything"], 2000, cluster["seed"])
    assert totals == again, "the cluster bootstrap is not deterministic under its seed"
    assert {module.ecosystem(e) for e in envs} == set(
        cluster["subsets"]["all"]["research-run"]["clusters"]
    )


# --- near-duplicate sensitivity: a default that was changed and set back ----

BASELINE = "a_baseline_s5_t0.8"
S3 = "c_s3_t0.8"


def test_the_probe_ships_the_baseline_and_the_published_decision_adopts_nothing():
    """`SHINGLE_SIZE` went 5 -> 3 on this branch and back to 5 before merging.

    The first rule had no control that could see distinct same-template items.
    With one, no candidate is adopted, and the probe must ship the setting the
    artifact calls the baseline -- not whichever one a rerun happens to like.
    """
    from assay import minhash
    from assay.probes import contamination

    artifact = _artifact("contamination_sensitivity.json")
    assert artifact["decision"]["adopted"] == []
    assert artifact["decision"]["outcome"].startswith("keep the shipped setting")
    baseline = artifact["candidates"][BASELINE]
    assert contamination.SHINGLE_SIZE == baseline["shingle"] == 5
    assert set(baseline["threshold_by_length"].values()) == {contamination.THRESHOLD}
    assert artifact["probe_setting"]["shingle_size"] == contamination.SHINGLE_SIZE
    assert artifact["num_perm"] == contamination.NUM_PERM
    # The library default and the probe agree, so nothing calling
    # `minhash.signature()` bare uses a different shingle than the probe.
    assert minhash.signature.__defaults__[0] == contamination.SHINGLE_SIZE
    assert minhash.shingles.__defaults__[0] == contamination.SHINGLE_SIZE


def test_the_sensitivity_curve_and_its_decision_recompute():
    """Two cells of the grid, the whole boilerplate control and two template
    cells, redrawn.

    The decision is then re-derived from the committed cells by the script's
    own rule, so the artifact cannot say "adopt" over numbers that say "keep".
    """
    module = _script("contamination_sensitivity")
    artifact = _artifact("contamination_sensitivity.json")
    seed = artifact["seed"]

    cells = module.positive_grid(seed, lengths=(75,), edits=(2, 3), draws=artifact["draws_per_cell"])
    for key, row in cells.items():
        assert row == artifact["positives"][key], key
    assert module.negative_control(seed, artifact["draws_per_cell"]) == artifact["negative_control"]

    templates = artifact["template_control"]
    redrawn = module.template_control(
        seed, n_seeds=templates["n_seeds"], lengths=(30,), densities=(0.05, 0.2), pools=(30,),
        workers=1,
    )
    for key, row in redrawn.items():
        assert row == templates["cells"][key], key

    decision = module.decide(
        artifact["positives"], artifact["negative_control"], artifact["corpus"], templates["cells"]
    )
    assert decision == artifact["decision"]


def test_the_sensitivity_artifact_states_both_sides_of_the_shingle_tradeoff():
    """3-word shingles catch more edited copies and flag more distinct items.

    Both halves are held, so neither can be quoted without the other.
    """
    artifact = _artifact("contamination_sensitivity.json")
    pos = artifact["positives"]
    # what 3-word shingles would gain
    assert pos["L75_k2"][S3]["flag_rate"] - pos["L75_k2"][BASELINE]["flag_rate"] >= 0.25
    assert pos["L75_k3"][S3]["flag_rate"] - pos["L75_k3"][BASELINE]["flag_rate"] >= 0.25
    # what no setting reaches: a 10-word item with one changed word
    assert pos["L10_k1"][S3]["flag_rate"] < 0.25
    assert pos["L10_k1"][BASELINE]["flag_rate"] < 0.25
    # the control the first rule had: 3-word shingles pass it
    for key, row in artifact["negative_control"].items():
        if float(key.split("_")[1]) <= 0.8:
            assert row[S3]["flag_rate"] <= row[BASELINE]["flag_rate"] + 0.05, key
    verdict = artifact["decision"]["candidates"][S3]
    assert verdict["passed_the_first_rule_i_to_iii"] is True
    assert verdict["corpus_verdicts_changed"] == []
    assert artifact["corpus"]["n_distinct_train_sets"] <= 3
    # the control it did not have: 3-word shingles fail it, and are not adopted
    assert verdict["iv_template_not_worse"] is False
    assert verdict["template_cells_worse"]
    assert verdict["max_template_flag_rate_excess"] > 0.25
    assert verdict["adopt"] is False


def test_the_template_control_is_a_grid_over_seeds_not_one_draw():
    """Multiple lengths, slot densities, pool sizes and seeds, each seed listed.

    And the shipped setting is not clean on it either: that is a limit of the
    probe, published, not a property only of the rejected candidates.
    """
    module = _script("contamination_sensitivity")
    templates = _artifact("contamination_sensitivity.json")["template_control"]
    cells = templates["cells"]
    assert templates["n_seeds"] >= 5
    assert len({c["length"] for c in cells.values()}) >= 4
    assert len({c["slot_density"] for c in cells.values()}) >= 4
    assert len({c["values_per_slot"] for c in cells.values()}) >= 2
    assert len(cells) == (
        len(module.TEMPLATE_LENGTHS) * len(module.TEMPLATE_SLOT_DENSITIES) * len(module.TEMPLATE_POOLS)
    )
    for key, cell in cells.items():
        assert len(cell["seeds"]) == templates["n_seeds"], key
        for name in (BASELINE, S3):
            rates = cell[name]["flag_rate_by_seed"]
            assert len(rates) == templates["n_seeds"], key
            assert cell[name]["mean_flag_rate"] == pytest.approx(sum(rates) / len(rates), abs=1e-4)
    assert max(c[BASELINE]["mean_flag_rate"] for c in cells.values()) > 0.5
    assert "does not settle" in templates["read_this_first"]


def test_real_text_does_not_show_new_false_alarms_from_shorter_shingles():
    """Three sources from two datasets, none of them a templated suite.

    This is what the first decision leaned on. It still holds as stated; it
    never tested the case the template control tests.
    """
    artifact = _artifact("contamination_real_text.json")
    assert artifact["post_hoc"] is True
    for name, row in artifact["sources"].items():
        gained = [d for d in row["disagreements"] if d["flagged_only_by"] == "s3_t0.8"]
        assert row["flagged"]["s3_t0.8"] - row["flagged_by_both"] == len(gained), name
        for d in gained:
            # A pair only the 3-word setting flags must still be a pair the
            # 5-word setting scored as substantially overlapping -- shared
            # text, not shared idiom.
            assert d["estimated_jaccard"]["s5_t0.8"] >= 0.5, (name, d["eval_item"][:60])


# --- natural templated suites: a pilot, regenerated against fixed counts ----

NATURAL_DOC = ROOT / "docs" / "PREDECLARATION-NATURAL-TEMPLATES.md"


def test_the_natural_template_counts_were_fixed_before_the_script_and_were_met():
    """The predeclaration carries the counts; the artifact must equal them.

    If a rerun stops reproducing, `reproduced` goes false and this fails: the
    paragraph in `docs/COVERAGE.md` may only stand on counts that regenerate.
    """
    module = _script("contamination_natural")
    artifact = _artifact("contamination_natural.json")
    assert artifact["post_hoc"] is True and artifact["pilot"] is True
    check = artifact["check"]
    assert check["expected"] == module.EXPECTED
    assert check["observed"] == check["expected"]
    assert check["reproduced"] is True

    doc = NATURAL_DOC.read_text()
    assert module.GSM_REV in doc and module.T2S_REV in doc
    assert module.SHA256["gsm_symbolic_main_test.jsonl"] in doc
    cells = lambda row: [c.strip() for c in row.strip().strip("|").split("|")]  # noqa: E731
    table = {(c[0], c[1]): c[2:] for c in map(cells, doc.splitlines()) if len(c) == 6}
    exp = module.EXPECTED
    g, t = exp["gsm_symbolic"], exp["text2sql"]
    assert table[("GSM-Symbolic", "S")][:3] == ["1,000", str(g["S"]["exact"]), str(g["S"]["near_dup"])]
    assert table[("GSM-Symbolic", "T, each of folds 0–4")] == ["1,000", "0", "0", "no, 0 of 5 folds"]
    for arm in ("Q", "S"):
        row = table[("text2sql, 8 datasets", arm)]
        assert row == [
            f"{t[arm]['n_eval']:,}", str(t[arm]["exact"]), str(t[arm]["near_dup"]),
            f"{t[arm]['neardup_verdicts']} of 8 datasets",
        ]

    import subprocess

    def first_commit(path: str) -> str:
        out = subprocess.run(
            ["git", "log", "--diff-filter=A", "--format=%H", "--", path],
            cwd=ROOT, capture_output=True, text=True, check=True,
        ).stdout.split()
        return out[-1] if out else ""

    # In a shallow clone the grafted root commit "adds" every file, so both
    # paths would report the same first commit and the order cannot be read.
    # CI's doc-gates job checks out full history and runs this.
    shallow = subprocess.run(
        ["git", "rev-parse", "--is-shallow-repository"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    if shallow != "false":
        pytest.skip("shallow clone: the registration order needs full history")
    declared, scripted = first_commit(str(NATURAL_DOC.relative_to(ROOT))), first_commit(
        "scripts/contamination_natural.py"
    )
    assert declared and scripted and declared != scripted
    order = subprocess.run(
        ["git", "merge-base", "--is-ancestor", declared, f"{scripted}^"], cwd=ROOT
    )
    assert order.returncode == 0, "the predeclaration must be committed before the script"
    edits = subprocess.run(
        ["git", "log", "--format=%H", "--", str(NATURAL_DOC.relative_to(ROOT))],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout.split()
    assert edits == [declared], "the predeclaration was edited after it was committed"


def test_the_natural_template_artifact_is_internally_consistent_and_carries_no_item_text():
    artifact = _artifact("contamination_natural.json")
    from assay.probes import contamination

    assert artifact["probe_setting"] == {
        "shingle_size": contamination.SHINGLE_SIZE,
        "num_perm": contamination.NUM_PERM,
        "threshold": contamination.THRESHOLD,
    }
    rows = list(artifact["gsm_symbolic"].values()) + [
        d[arm] for d in artifact["text2sql"].values() for arm in ("Q", "S")
    ]
    for row in rows:
        assert row["near_dup"] == len(row["near_dup_flags"])
        assert row["near_dup_same_template"] == sum(f["same_template"] for f in row["near_dup_flags"])
        assert row["neardup_verdict"] is (row["near_dup"] > 0)
        assert row["exact_verdict"] is (row["exact"] > 0)
        for flag in row["near_dup_flags"]:
            assert flag["estimated_jaccard"] >= contamination.THRESHOLD
            # ids only: GSM-Symbolic is cc-by-nc-nd-4.0
            assert set(flag) == {"eval_item", "reference_item", "estimated_jaccard", "same_template"}
            assert all(part.isdigit() for part in flag["eval_item"].split(":"))
    # The control is a control: no held-out template or query has a sibling in
    # the reference split, so a flag there cannot be a same-template flag.
    absent = [r for k, r in artifact["gsm_symbolic"].items() if k.startswith("T_")] + [
        d["S"] for d in artifact["text2sql"].values()
    ]
    for row in absent:
        assert row["eval_templates_also_in_reference"] == 0
        assert row["near_dup_same_template"] == 0 and row["exact_same_template"] == 0
    summary = artifact["summary"]
    present = [artifact["gsm_symbolic"]["S"]] + [d["Q"] for d in artifact["text2sql"].values()]
    assert summary["sibling_present_suites"] == len(present)
    assert summary["sibling_present_neardup_verdicts"] == sum(r["neardup_verdict"] for r in present)
    assert summary["sibling_absent_arms"] == len(absent)
    assert summary["sibling_absent_neardup_verdicts"] == sum(r["neardup_verdict"] for r in absent)
    # Both readings are priced, so neither can be quoted as "the" cost.
    from assay.costs import all_profiles

    fired, silent = summary["sibling_present_neardup_verdicts"], len(present) - sum(
        r["neardup_verdict"] for r in present
    )
    for name, profile in all_profiles().items():
        price = summary["price_of_sibling_present_neardup_verdicts"][name]
        assert price["if_sibling_is_not_a_defect"] == fired * profile.false_alarm
        assert price["if_sibling_is_the_defect"] == silent * profile.miss[
            contamination.DEFAULT_SEVERITY[contamination.DefectClass.CONTAMINATION_NEARDUP]
        ]


def test_the_natural_template_split_rules_do_what_the_predeclaration_says():
    """The split builders on rows small enough to check by eye, then the probe."""
    module = _script("contamination_natural")
    rows = [
        {"original_id": t, "instance": i, "question": f"template {t} instance {i} " + "w " * 6}
        for t in (30, 10, 20, 50, 40, 60)
        for i in (4, 0, 3, 1, 2)
    ]
    arms = module.gsm_arms(rows)
    train, evals = arms["S"]
    assert {i for i, _, _ in evals} == {f"{t}:4" for t in (10, 20, 30, 40, 50, 60)}
    assert len(train) == 24
    for f in range(5):
        train, evals = arms[f"T_fold{f}"]
        assert not {t for _, t, _ in train} & {t for _, t, _ in evals}
    assert {t for _, t, _ in arms["T_fold0"][1]} == {"10", "60"}

    def entry(qsplit, sentences):
        return {"query-split": qsplit, "sql": [], "variables": [], "sentences": [
            {"text": text, "question-split": s, "variables": v} for text, s, v in sentences
        ]}

    entries = [
        entry("train", [("flights to city0 on city01", "train", {"city0": "boston", "city01": "monday"}),
                        ("to city0 please", "test", {"city0": ""})]),
        entry("test", [("show fares", "dev", {}), ("list fares", "exclude", {})]),
    ]
    built, dropped = module.t2s_arms(entries)
    assert built["Q"][0] == [("0:0", "0", "flights to boston on monday"), ("1:0", "1", "show fares")]
    assert built["Q"][1] == [("0:1", "0", "to city0 please")]
    assert [i for i, _, _ in built["S"][1]] == ["1:0", "1:1"]
    assert dropped == {"Q": 1, "S": 0}
    folds = [entry(str(k), [(f"question number {k}", str((k + 1) % 3), {})]) for k in range(3)]
    built, _ = module.t2s_arms(folds)
    assert [i for i, _, _ in built["S"][1]] == ["0:0"] and [i for i, _, _ in built["Q"][1]] == ["2:0"]
    assert module.t2s_arms([entry("N/A", [("no query split here", "train", {})])]) is None

    base = "the quick brown fox jumps over the lazy dog near the quiet river bank at dawn today"
    scored = module.score((
        [("0:0", "0", base), ("1:0", "1", "an unrelated sentence about something else entirely here")],
        [("0:1", "0", base + " again"), ("0:2", "0", base), ("2:0", "2", "nothing in common with any of it at all")],
    ))
    assert (scored["exact"], scored["near_dup"], scored["near_dup_same_template"]) == (1, 1, 1)
    assert scored["near_dup_flags"][0]["eval_item"] == "0:1"


# --- what the external saving is made of ------------------------------------


def test_the_external_decomposition_recomputes_and_existing_keys_did_not_move():
    """Additive keys only, each recomputed here from the artifacts they cite."""
    splits = _artifact("corpus_splits.json")
    full = _artifact("full_run.json")
    tau2 = _artifact("tau2_recall.json")
    block = splits["external_decomposition"]
    assert block["post_hoc"] is True
    envs = splits["splits"]["external-envs"]["environments"]
    saved = block["saved_vs_flag_everything_by_environment"]
    assert sorted(saved) == envs

    rows = splits["splits"]["external-envs"]["profiles"]["research-run"]
    pooled = rows["flag_everything"]["expected_loss"] - rows["assay"]["expected_loss"]
    assert block["saved_vs_flag_everything_total"] == sum(saved.values()) == pooled
    paired = splits["splits"]["external-envs"]["paired_vs_flag_everything"]["assay"]["loss_saved_vs"]
    assert paired["flag_everything"]["point"] == pooled
    assert paired["flag_everything"]["separated"] is False

    ident = block["flag_everything_identity"]
    classes = {c for e in envs for c in full["arm_detections"]["flag_everything"][e]}
    assert ident["n_defect_classes"] == len(classes)
    assert ident["n_planted"] == sum(len(full["per_env"][e]["planted"]) for e in envs)
    assert ident["loss"] == rows["flag_everything"]["expected_loss"]
    assert ident["loss"] == ident["false_alarm"] * (ident["n_defect_classes"] * len(envs) - ident["n_planted"])
    # The loophole, stated as a number: a clean environment Assay is silent on
    # is worth one false alarm per class, with no detection involved.
    assert ident["saving_added_by_one_clean_environment_on_which_assay_is_silent"] == len(classes)
    all_rows = splits["splits"]["all"]
    assert all_rows["profiles"]["research-run"]["flag_everything"]["expected_loss"] == (
        len(classes) * all_rows["n_environments"] - all_rows["n_planted"]
    )

    values = list(saved.values())
    hits = sum(
        abs(sum(v if mask >> i & 1 else -v for i, v in enumerate(values))) >= abs(sum(values))
        for mask in range(2 ** len(values))
    )
    assert block["sign_flip"] == {
        "n": len(values), "assignments": 2 ** len(values), "as_or_more_extreme": hits,
        "p_two_sided": round(hits / 2 ** len(values), 4),
    }
    # Held so it cannot be rounded into a win: not below 0.05.
    assert block["sign_flip"]["p_two_sided"] > 0.05
    assert block["n_negative"] >= 1

    derived = block["externally_derived_labels"]
    per_env = full["per_env"]
    planted = sum(len(per_env[e]["planted"]) for e in derived["environments"])
    found = sum(len(set(per_env[e]["planted"]) & set(per_env[e]["assay_detected"])) for e in derived["environments"])
    assert derived["class_level"] == {
        "n_planted": planted, "n_detected": found, "recall": round(found / planted, 4)
    }
    task = derived["task_level_tau2"]
    assert task["recall"] == tau2["combined"]["rates"]["recall"]
    assert task["p_one_sided"] == tau2["combined"]["significance"]["p_one_sided"]
    # Both levels in one place: full credit at class level, chance at task level.
    assert derived["class_level"]["recall"] > task["recall"]
    assert task["beats_random_at_0.05"] is False
    for e in envs:
        assert block["spurious_by_environment"][e] == len(per_env[e]["spurious"])

    # And `docs/RESULTS.md` says these numbers and no others about the block.
    results = " ".join((ROOT / "docs" / "RESULTS.md").read_text().split())
    task = derived["task_level_tau2"]
    gains = sorted(v for v in values if v > 0)
    (loser,) = [e for e, v in saved.items() if v < 0]
    for sentence in (
        f"The {pooled} is seven environments where Assay saves between {gains[0]} and {gains[-1]} and one, "
        f"`{loser}`, where it loses {-saved[loser]}",
        f"over the {len(values)} paired differences gives p = {block['sign_flip']['p_two_sided']}, two-sided "
        f"({hits} of {2 ** len(values)} assignments)",
        f"`{len(classes)} × {len(envs)} − {ident['n_planted']} = {ident['loss']}`",
        f"would add {float(len(classes))} to the saving",
        f"Assay names {found} of {planted} planted defect classes",
        f"on the {task['n_positives']} τ² tasks an independent team labelled it flags {task['n_detected']}, "
        f"a recall of {task['recall']} against {task['random_recall_at_same_flag_rate']} for random flagging "
        f"at the same rate (p = {task['p_one_sided']})",
    ):
        assert sentence in results, f"docs/RESULTS.md does not say: {sentence}"
    assert len(gains) == 7 and block["n_positive"] == 7


def test_every_number_in_the_natural_template_section_comes_from_an_artifact():
    """`docs/COVERAGE.md` may not carry a figure the artifacts do not produce.

    The section is the only reviewer-facing account of this pilot. Each number
    in it is rebuilt here from `results/` and the section is searched for the
    sentence that carries it; then every remaining digit string in the section
    must be one of those rebuilt values, so a figure added by hand fails.
    """
    import re

    text = (ROOT / "docs" / "COVERAGE.md").read_text()
    start = text.index("### Same-template items on natural suites (post hoc, pilot)")
    end = text.find("\n## ", start)
    section = " ".join(text[start : end if end != -1 else len(text)].split())

    natural = _artifact("contamination_natural.json")
    gsm, t2s, summary = natural["gsm_symbolic"], natural["text2sql"], natural["summary"]
    folds = [gsm[k] for k in sorted(gsm) if k.startswith("T_fold")]
    q = [d["Q"] for d in t2s.values()]
    s = [d["S"] for d in t2s.values()]

    def total(rows, key):
        return sum(r[key] for r in rows)

    templates = gsm["S"]["eval_templates_also_in_reference"]
    siblings_each = gsm["S"]["n_reference"] // templates
    prices = summary["price_of_sibling_present_neardup_verdicts"]
    order = ("research-run", "production-training", "benchmark-publication", "flat")
    no = [prices[p]["if_sibling_is_not_a_defect"] for p in order]
    yes = [prices[p]["if_sibling_is_the_defect"] for p in order]
    silent = summary["sibling_present_suites"] - summary["sibling_present_neardup_verdicts"]
    on_sibling = summary["sibling_present_neardup_verdicts_with_a_same_template_flag"]
    grid = _artifact("contamination_sensitivity.json")["template_control"]
    grid_max = max(c[BASELINE]["mean_flag_rate"] for c in grid["cells"].values())
    real = _artifact("contamination_real_text.json")["sources"]
    (real_train,) = {r["n_train_sampled"] for r in real.values()}
    (real_eval,) = {r["n_eval_sampled_after_exact_dedup"] for r in real.values()}

    assert {f["n_eval"] for f in folds} == {gsm["S"]["n_eval"]}
    assert total(folds, "exact") == total(folds, "near_dup") == 0
    sentences = [
        f"| GSM-Symbolic, {templates} templates | siblings present | {gsm['S']['n_eval']:,} "
        f"| {gsm['S']['exact']} | {gsm['S']['near_dup']} | yes |",
        f"templates held out, {len(folds)} folds | {folds[0]['n_eval']:,} per fold | 0 | 0 "
        f"| {sum(f['neardup_verdict'] for f in folds)} of {len(folds)} folds |",
        f"| text2sql, {len(t2s)} datasets | question split, siblings present | {total(q, 'n_eval'):,} "
        f"| {total(q, 'exact')} | {total(q, 'near_dup')} "
        f"| {sum(r['neardup_verdict'] for r in q)} of {len(t2s)} datasets |",
        f"| text2sql, {len(t2s)} datasets | query split, queries held out | {total(s, 'n_eval'):,} "
        f"| {total(s, 'exact')} | {total(s, 'near_dup')} "
        f"| {sum(r['neardup_verdict'] for r in s)} of {len(t2s)} datasets |",
        f"flags {100 * gsm['S']['near_dup'] / gsm['S']['n_eval']:.1f}% of GSM-Symbolic eval items and "
        f"{100 * total(q, 'near_dup') / total(q, 'n_eval'):.2f}% of text2sql eval items",
        f"fires on {summary['sibling_present_neardup_verdicts']} of {summary['sibling_present_suites']} suites",
        f"fires on {summary['sibling_absent_neardup_verdicts']} of {summary['sibling_absent_arms']} splits",
        f"Every one of the {gsm['S']['n_eval']:,} GSM-Symbolic eval items has {siblings_each} same-template items",
        f"The probe flags {gsm['S']['near_dup_same_template']}.",
        f"Of the {summary['sibling_present_neardup_verdicts']} verdicts, {on_sibling} include a flag",
        f"The other {summary['sibling_present_neardup_verdicts'] - on_sibling} rest only on",
        f"Of the {total(q, 'near_dup')} text2sql flags, {total(q, 'near_dup_same_template')} are same-query "
        f"and {total(q, 'near_dup') - total(q, 'near_dup_same_template')} are not",
        f"{total(s, 'near_dup')} questions are still flagged and {total(s, 'exact')} more are exact copies",
        f"{total(q, 'exact')} of {total(q, 'n_eval'):,} question-split items are exact copies of a reference "
        f"question, {total(q, 'exact_same_template')} of them from the same query",
        f"synthetic grid's {grid_max:.3f} is not a rate",
        f"one cell at {grid['n_train']} reference items",
        f"the {summary['sibling_present_neardup_verdicts']} verdicts are {summary['sibling_present_neardup_verdicts']} false alarms: "
        f"{no[0]} under `research-run`, {no[1]} under `production-training`, {no[2]} under "
        f"`benchmark-publication`, {no[3]} under `flat`",
        f"the {silent} silent suites are {silent} HIGH misses: {yes[0]}, {yes[1]}, {yes[2]} and {yes[3]}",
        f"the {summary['sibling_present_neardup_verdicts'] - on_sibling} verdicts that rest on a different query",
        f"scores {real_eval} held-out items against a sample of {real_train:,} reference items",
    ]
    # Every same-template GSM eval item has the same number of reference siblings.
    assert gsm["S"]["n_reference"] == templates * siblings_each
    assert gsm["S"]["near_dup_same_template"] == gsm["S"]["near_dup"]
    assert total(s, "exact_same_template") == total(s, "near_dup_same_template") == 0
    for sentence in sentences:
        assert sentence in section, f"docs/COVERAGE.md does not say: {sentence}"

    stated = set(re.findall(r"\d[\d,]*(?:\.\d+)?", section))
    accounted = set(re.findall(r"\d[\d,]*(?:\.\d+)?", " ".join(sentences)))
    list_markers = {"1", "2", "3"}
    assert stated <= accounted | list_markers, sorted(stated - accounted - list_markers)
