"""Artifact-consistency gates for the integrated SWE-bench reset evidence.

The measurement is not rerun here. These tests check the committed terminal
artifacts byte-for-byte, recompute their finite-frame arithmetic, and keep the
public prose inside the narrow claim cap the independent validation accepted.
"""

from __future__ import annotations

import hashlib
import json
import re
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "swebench_reset"
SCORE = OUT / "score.json"
PREDICTIONS = OUT / "predictions.jsonl"

EXPECTED_SHA256 = {
    "score.json": "1fce981695a6393015d1d56ac96440ab84f639be3ecefcefa438031a1a781bc6",
    "predictions.jsonl": "65fcab6cb9e94b391cbb7efd95906170062ceee375a89e4f83d4a6b484b2a25c",
    "frozen/design.md": "ada2821ea598d45f4be06956fa700aee4e457760cfc25a26123196562d203299",
    "frozen/freeze.json": "f3cfe7e31408f1f329a0ab1a84c5403a392d12d125b4e4998e8d333144ea28c0",
    "frozen/freeze-witness.json": "9bd67576dcbec86c7e80368b71eaf74377fde468c56f18375442eb0547213ad6",
    "frozen/freeze-anchor.json": "1ae700ac051fc8a3203e9b1ffb46c0d7343261cdc8e8aa98af02bb02f8acb217",
    "validation/observer.txt": "49caedcb7531e8a94a155e988ba1324fd89793cdcdaecd9e316f6d3971095135",
    "validation/measurement-report.md": "265383945c502c39917d5dd629dd0c5049ef3d4e95e59bacc06827c211027050",
    "validation/postmeasure-validation.md": "868156c86ac2d7df47fd058aebd7eeac9d24e24901e52ded6f2780217cea199c",
    "validation/prefreeze-redteam-round3.md": "13b273f662509897cf933fb9489c0e272146e16ae39e48811401b5577d2b0432",
    "validation/prefreeze-witness-report.md": "c97a1bc90b34e6a8a699285ca9a83984c27a15a911e8fa704360eb4b5103fafe",
    "validation/anchor-verification-report.md": "46b4103e60529bd284576b9b4c2d860da418f7e1f422e4889dc60f8e99448733",
}

ASSAY = "assay_assert_traceability"
COMPARATOR = "static_coarse_testname_overlap"
ROW_KEYS = {"arm", "finding_count", "input_sha256", "instance_id", "prediction", "probe_status"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def canonical_bytes(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def prediction_rows():
    return [json.loads(line) for line in PREDICTIONS.read_text(encoding="utf-8").splitlines()]


def exact_balanced_loss(arm: dict) -> Fraction:
    sensitivity = Fraction(arm["tp"], arm["tp"] + arm["fn"])
    specificity = Fraction(arm["tn"], arm["tn"] + arm["fp"])
    return (1 - sensitivity) + (1 - specificity)


def test_evidence_files_are_the_exact_copied_bytes():
    assert set(EXPECTED_SHA256) == {
        str(p.relative_to(OUT))
        for p in OUT.rglob("*")
        if p.is_file() and p.name not in {"INTEGRATION.md", "integration.json"}
    }
    for rel, expected in EXPECTED_SHA256.items():
        assert (OUT / rel).is_file(), rel
        assert sha256(OUT / rel) == expected, rel


def test_integration_manifest_matches_every_committed_evidence_file_and_excludes_large_inputs():
    manifest_raw = (OUT / "integration.json").read_bytes()
    manifest = json.loads(manifest_raw.decode("utf-8"))
    assert manifest_raw == canonical_bytes(manifest)
    assert manifest["schema_version"] == "assay-swebench-reset-integration/1"
    assert (
        manifest["integration"] == "byte-exact evidence copy only; no measurement rerun and no evidence bytes altered"
    )
    assert set(manifest["files"]) == set(EXPECTED_SHA256)
    for rel, entry in manifest["files"].items():
        blob = (OUT / rel).read_bytes()
        assert entry["sha256"] == hashlib.sha256(blob).hexdigest(), rel
        assert entry["bytes"] == len(blob), rel
        assert entry["sha256"] == EXPECTED_SHA256[rel], rel
    excluded = {x["name"] for x in manifest["excluded_inputs"]}
    assert {
        "assay-src.tar",
        "swe-bench-annotation-results.zip",
        "test-00000-of-00001.parquet",
        "assay_reset.py",
        "requirements-lock.txt",
    } == excluded
    assert not list(OUT.rglob("*.tar"))
    assert not list(OUT.rglob("*.zip"))
    assert not list(OUT.rglob("*.parquet"))


def test_score_json_is_canonical_and_has_the_terminal_shape():
    raw = SCORE.read_bytes()
    score = json.loads(raw.decode("utf-8"))
    assert raw == canonical_bytes(score)
    assert not raw.endswith(b"\n")
    assert score["schema_version"] == "assay-swebench-reset/1"
    assert score["terminal_status"] == "COMPLETE"
    assert score["verdict"] == "FIXED_FRAME_ADVANTAGE"
    assert set(score) == {
        "schema_version",
        "terminal_status",
        "verdict",
        "implementation",
        "assay",
        "assets",
        "frame",
        "primary_endpoint",
        "negative_control",
        "resource_usage",
        "environment",
    }


def test_public_asset_references_are_exact_but_assets_are_not_committed():
    assets = load_json(SCORE)["assets"]
    assert assets == [
        {
            "bytes": 2397074,
            "name": "swe-bench-annotation-results.zip",
            "sha256": "b9297c31f6c2ef712218b5bb2830bd47a7f600dedf6b927191d0170177266ab9",
            "url": "https://cdn.openai.com/introducing-swe-bench-verified/swe-bench-annotation-results.zip",
        },
        {
            "bytes": 12097227,
            "name": "test-00000-of-00001.parquet",
            "sha256": "db4f70ef735b3162c74801ddcdf8d7bae8d704193788c6d844f898c20b571cbb",
            "url": "https://huggingface.co/datasets/princeton-nlp/SWE-bench/resolve/main/data/test-00000-of-00001.parquet",
        },
    ]
    assert not (OUT / "swe-bench-annotation-results.zip").exists()
    assert not (OUT / "test-00000-of-00001.parquet").exists()


def test_frame_cardinalities_are_internally_exact():
    frame = load_json(SCORE)["frame"]
    assert frame == {
        "annotation_rows": 1699,
        "census_instances": 1699,
        "decisive_instances": 1236,
        "negative": 197,
        "parquet_rows": 2294,
        "positive": 1039,
        "primary_excluded": 463,
        "repository_clusters": 12,
    }
    assert frame["positive"] + frame["negative"] + frame["primary_excluded"] == frame["census_instances"]
    assert frame["positive"] + frame["negative"] == frame["decisive_instances"]
    assert frame["census_instances"] == frame["annotation_rows"]


def test_predictions_are_canonical_rows_in_the_frozen_grid_order():
    raw_lines = PREDICTIONS.read_bytes().splitlines(keepends=True)
    assert len(raw_lines) == 3398
    assert all(line.endswith(b"\n") for line in raw_lines)
    rows = []
    for line in raw_lines:
        row = json.loads(line.decode("utf-8"))
        assert line == canonical_bytes(row) + b"\n"
        rows.append(row)

    assert len(rows) == 3398
    assert all(set(row) == ROW_KEYS for row in rows)
    forbidden_keys = {
        "problem_statement",
        "test_patch",
        "patch",
        "annotation",
        "annotation_note",
        "label",
        "labels",
        "y_true",
        "text",
        "benchmark_text",
        "fail_to_pass",
        "FAIL_TO_PASS",
    }
    assert not any(set(row) & forbidden_keys for row in rows)

    pairs = list(zip(rows[0::2], rows[1::2], strict=True))
    assert len(pairs) == 1699
    assert all(a["arm"] == ASSAY and b["arm"] == COMPARATOR for a, b in pairs)
    assert all(a["instance_id"] == b["instance_id"] for a, b in pairs)
    ids = [a["instance_id"] for a, _ in pairs]
    assert len(set(ids)) == 1699
    assert all(a < b for a, b in zip(ids, ids[1:], strict=False)), "instance order is not strict ascending order"

    instance_re = re.compile(r"^[a-z0-9][a-z0-9_.-]*__[a-z0-9][a-z0-9_.-]*$")
    hash_re = re.compile(r"^[0-9a-f]{64}$")
    assert sum(row["arm"] == ASSAY for row in rows) == 1699
    assert sum(row["arm"] == COMPARATOR for row in rows) == 1699
    assert {row["arm"] for row in rows} == {ASSAY, COMPARATOR}
    for row in rows:
        assert instance_re.fullmatch(row["instance_id"])
        assert hash_re.fullmatch(row["input_sha256"])
        assert type(row["prediction"]) is bool
        assert type(row["finding_count"]) is int and row["finding_count"] >= 0
        if row["arm"] == ASSAY:
            assert row["probe_status"] in {"PASS", "DEFECT"}
        else:
            assert row["probe_status"] == "COMPUTED"
            assert row["finding_count"] == 0


def test_endpoint_confusion_rates_saving_controls_and_verdict_recompute_exactly():
    score = load_json(SCORE)
    endpoint = score["primary_endpoint"]
    assert endpoint["endpoint"] == "balanced_loss_saving_comparator_minus_assay"
    assert set(endpoint["arms"]) == {ASSAY, COMPARATOR}

    exact_losses = {}
    for arm in (ASSAY, COMPARATOR):
        row = endpoint["arms"][arm]
        tp, fp, tn, fn = row["tp"], row["fp"], row["tn"], row["fn"]
        assert (tp, fp, tn, fn) == ((848, 147, 50, 191) if arm == ASSAY else (593, 110, 87, 446))
        assert tp + fp + tn + fn == 1236
        sensitivity = Fraction(tp, tp + fn)
        specificity = Fraction(tn, tn + fp)
        precision = Fraction(tp, tp + fp)
        balanced_loss = (1 - sensitivity) + (1 - specificity)
        youden_j = sensitivity + specificity - 1
        exact_losses[arm] = balanced_loss
        assert float(sensitivity) == row["sensitivity"]
        assert float(specificity) == row["specificity"]
        assert float(precision) == row["precision"]
        assert float(balanced_loss) == row["balanced_loss"]
        assert float(youden_j) == row["youden_j"]

    saving = exact_losses[COMPARATOR] - exact_losses[ASSAY]
    assert saving == Fraction(11792, 204683)
    assert float(saving) == endpoint["balanced_loss_saving"] == 0.05761103755563481
    assert exact_losses[ASSAY] < 1
    assert score["verdict"] == "FIXED_FRAME_ADVANTAGE"

    control = score["negative_control"]
    assert control["count"] == 197
    assert control["definition"] == "strict all-zero human labels"
    for arm, key in ((ASSAY, "assay_false_positive_rate"), (COMPARATOR, "comparator_false_positive_rate")):
        row = endpoint["arms"][arm]
        assert float(Fraction(row["fp"], row["fp"] + row["tn"])) == control[key]
    assert control["assay_false_positive_rate"] == 0.7461928934010152
    assert control["comparator_false_positive_rate"] == 0.5583756345177665


def test_governance_hashes_cross_check_the_committed_evidence():
    score = load_json(SCORE)
    freeze = load_json(OUT / "frozen" / "freeze.json")
    witness = load_json(OUT / "frozen" / "freeze-witness.json")
    anchor = load_json(OUT / "frozen" / "freeze-anchor.json")

    design_hash = sha256(OUT / "frozen" / "design.md")
    freeze_hash = sha256(OUT / "frozen" / "freeze.json")
    witness_hash = sha256(OUT / "frozen" / "freeze-witness.json")
    anchor_hash = sha256(OUT / "frozen" / "freeze-anchor.json")

    assert (
        score["implementation"]["design_sha256"] == freeze["design_sha256"] == witness["design_sha256"] == design_hash
    )
    assert (
        score["implementation"]["freeze_sha256"] == witness["freeze_sha256"] == anchor["freeze_sha256"] == freeze_hash
    )
    assert score["implementation"]["witness_sha256"] == anchor["witness_sha256"] == witness_hash
    assert score["implementation"]["anchor_sha256"] == anchor_hash
    assert score["implementation"]["source_sha256"] == freeze["source_sha256"] == witness["source_sha256"]
    assert score["assay"]["archive_sha256"] == freeze["assay_archive_sha256"] == witness["assay_archive_sha256"]
    assert freeze["requirements_sha256"] == witness["requirements_sha256"]
    assert freeze["before_outcome_inspection"] is True
    assert witness["verdict"] == "accepted"
    assert witness["no_real_row_execution"] is True
    assert witness["no_real_row_exposure"] is True
    assert witness["synthetic_selftest_passed"] is True
    assert re.fullmatch(r"[0-9a-f]{40}", anchor["commit_sha1"])
    assert anchor["repository"] == "caiotheodoro/assay"
    assert anchor["branch"] == "assay-swebench-reset-freeze"
    assert anchor["freeze_path"] == "freeze.json"
    assert anchor["witness_path"] == "freeze-witness.json"

    for rel in ("frozen/freeze.json", "frozen/freeze-witness.json", "frozen/freeze-anchor.json"):
        raw = (OUT / rel).read_bytes()
        assert raw == canonical_bytes(json.loads(raw.decode("utf-8")))
        assert not raw.endswith(b"\n")


def test_observer_resource_evidence_is_parseable_and_consistent():
    text = (OUT / "validation" / "observer.txt").read_text(encoding="utf-8")

    def one(label):
        matches = re.findall(rf"^\s*{re.escape(label)}: (.+)$", text, flags=re.M)
        assert len(matches) == 1, label
        return matches[0]

    user = float(one("User time (seconds)"))
    system = float(one("System time (seconds)"))
    elapsed = one("Elapsed (wall clock) time (h:mm:ss or m:ss)")
    minutes, seconds = elapsed.split(":")
    wall = int(minutes) * 60 + float(seconds)
    rss_kib = int(one("Maximum resident set size (kbytes)"))
    assert int(one("Exit status")) == 0
    assert user + system <= 1800
    assert wall <= 1800
    assert rss_kib * 1024 <= 1073741824

    usage = load_json(SCORE)["resource_usage"]
    assert usage["peak_rss_bytes"] == rss_kib * 1024
    assert usage["wall_seconds"] <= wall
    assert usage["cpu_seconds"] <= user + system + 0.2
    assert usage["bytes_downloaded"] == 2397074 + 12097227
    assert usage["bytes_written"] == 749235 + 2397074 + 12097227


def test_validation_reports_accept_only_the_narrow_claim_cap():
    validation = (OUT / "validation" / "postmeasure-validation.md").read_text(encoding="utf-8")
    report = (OUT / "validation" / "measurement-report.md").read_text(encoding="utf-8")
    for required in (
        "ACCEPT for publication only under the narrow fixed-frame claim cap",
        "Measurement discrepancies found: none",
        'all_checks_passed": true',
    ):
        assert required in validation
    for required in (
        "retrospective fixed-frame concordance evidence",
        "Spectrum bias",
        "Rubric shadow",
        "Retrospective contamination",
        "Unit dependence",
        "Comparator bundling",
        "false-positive rate is high in absolute terms",
    ):
        assert required in report


def _swebench_passages(text: str) -> list[str]:
    passages = []
    for match in re.finditer(r"swebench_reset|SWE-bench public annotations", text):
        start = text.rfind("\n\n", 0, match.start()) + 2
        end = text.find("\n\n", match.end())
        passages.append(text[start : len(text) if end == -1 else end])
    return passages


def test_public_prose_cannot_inflate_the_swebench_result():
    exact_literals = ("0.05761103755563481", "0.8161693936477382", "0.25380710659898476", "0.7461928934010152")
    saving = "0.0576"
    sensitivity = "0.816"
    specificity = "0.254"
    fpr = "0.746"
    docs = [
        ROOT / "README.md",
        ROOT / "docs" / "RESULTS.md",
        ROOT / "docs" / "REPRODUCTION.md",
        ROOT / "docs" / "changelog" / "142-swebench-reset-integration.md",
        OUT / "INTEGRATION.md",
    ]
    for path in docs:
        text = path.read_text(encoding="utf-8")
        for literal in exact_literals:
            for match in re.finditer(re.escape(literal), text):
                start = max(0, text.rfind("\n\n", 0, match.start()))
                end = text.find("\n\n", match.end())
                paragraph = text[start : len(text) if end == -1 else end]
                assert "retrospective fixed-frame concordance" in paragraph, (path, literal, paragraph)
                assert "not assay-wide validation" in paragraph or "no assay-wide validation" in paragraph, (
                    path,
                    literal,
                    paragraph,
                )
        joined_passages = "\n".join(_swebench_passages(text))
        if joined_passages:
            lowered = joined_passages.lower()
            for phrase in (
                "validated on swe-bench",
                "validation of assay on swe-bench",
                "validated assay",
                "assay is validated",
                "production-ready",
                "deployment-ready",
                "deployment performance",
                "economic value",
                "statistically significant",
                "statistical generalization is established",
                "proves assay",
                "rescues the probe",
            ):
                assert phrase not in lowered, (path, phrase)

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert saving in readme and sensitivity in readme and specificity in readme and fpr in readme
    for literal in exact_literals:
        assert literal not in readme
    assert "spectrum bias" in readme.lower()
    assert "rubric shadow" in readme.lower()
    assert "contamination" in readme.lower()
    assert "cluster" in readme.lower()
    assert "comparator bundling" in readme.lower()
