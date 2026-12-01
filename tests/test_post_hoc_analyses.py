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
