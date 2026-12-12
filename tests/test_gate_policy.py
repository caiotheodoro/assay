"""The exit code is the product a pipeline reads, so it gets its own gates.

Until `--fail-on` existed there was one policy -- exit 0 only for `VALID` -- and
on the shipped corpus it exits nonzero for every environment, the healthy ones
included. These tests pin the policy table, the default (unchanged), the one
thing no policy may relax (a probe error always blocks), and the two analysis
scripts that used to compute a wrong "external" subset on a partial registry.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import assay_provenance
import pytest

from assay.cli import main
from assay.runner import GATE_POLICIES, AuditReport
from assay.types import DefectClass, Finding, ProbeResult, ProbeStatus, Severity

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def _script(name: str):
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location(f"_gate_{name}", SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _report(*results: ProbeResult) -> AuditReport:
    return AuditReport("t/env", "t", "0", list(results))


def _ok() -> ProbeResult:
    return ProbeResult("f", "ok", ProbeStatus.PASS)


def _na() -> ProbeResult:
    return ProbeResult("f", "na", ProbeStatus.NOT_APPLICABLE, reason="no input")


def _err() -> ProbeResult:
    return ProbeResult("f", "err", ProbeStatus.ERROR, reason="raised")


def _defect(severity: Severity) -> ProbeResult:
    finding = Finding(DefectClass.GOLD_FAILS, severity, None)
    return ProbeResult("f", "bad", ProbeStatus.DEFECT, findings=[finding])


#: verdict -> (report, exit code under unverified / defect / critical)
TABLE = {
    "VALID": (_report(_ok()), (0, 0, 0)),
    "UNVERIFIED": (_report(_ok(), _na()), (1, 0, 0)),
    "DEFECTIVE": (_report(_ok(), _defect(Severity.HIGH)), (1, 1, 0)),
    "INVALID": (_report(_ok(), _defect(Severity.CRITICAL)), (1, 1, 1)),
    "INCONCLUSIVE": (_report(_ok(), _err()), (1, 1, 1)),
}


@pytest.mark.parametrize("verdict", sorted(TABLE))
def test_each_verdict_exits_as_the_policy_table_says(verdict):
    report, want = TABLE[verdict]
    assert report.verdict == verdict
    got = tuple(report.exit_code_for(p) for p in ("unverified", "defect", "critical"))
    assert got == want


def test_the_default_exit_code_is_the_strict_one_it_always_was():
    for verdict, (report, want) in TABLE.items():
        assert report.exit_code == want[0] == report.exit_code_for("unverified"), verdict
        assert report.exit_code == (0 if verdict == "VALID" else 1)


def test_no_policy_lets_a_probe_error_through():
    """Fail closed is not a policy choice: a probe that raised is not evidence of health."""
    for policy, blocking in GATE_POLICIES.items():
        assert "INCONCLUSIVE" in blocking, policy
        assert "INVALID" in blocking, policy
        # An error outranks a finding in `verdict`, so it must block even with
        # nothing else wrong.
        assert _report(_err()).exit_code_for(policy) == 1


def test_the_policies_are_nested_so_a_looser_one_never_blocks_more():
    assert GATE_POLICIES["critical"] < GATE_POLICIES["defect"] < GATE_POLICIES["unverified"]


def test_an_unknown_policy_is_refused_rather_than_read_as_permissive():
    with pytest.raises(ValueError, match="unknown gate policy"):
        _report(_ok()).exit_code_for("warn")


def test_the_cli_passes_a_healthy_fixture_under_fail_on_defect_and_only_then(capsys):
    """The advertised use: a gate in front of a training run that a healthy environment clears."""
    assert main(["audit", "fixture/healthy", "--yes"]) == 1
    assert "verdict: UNVERIFIED" in capsys.readouterr().out
    assert main(["audit", "fixture/healthy", "--yes", "--fail-on", "defect"]) == 0
    assert main(["audit", "fixture/healthy", "--yes", "--fail-on", "critical"]) == 0
    assert main(["audit", "fixture/gold_broken", "--yes", "--fail-on", "defect"]) == 1


@pytest.mark.parametrize("verdict", sorted(TABLE))
@pytest.mark.parametrize("policy", sorted(GATE_POLICIES))
@pytest.mark.parametrize("renderer", ["markdown", "html"])
def test_rendered_card_exit_code_matches_the_requested_policy(verdict, policy, renderer):
    """The card is a gate artifact: its exit-code row is the one the caller asked for."""
    from assay.card import to_html, to_markdown

    report, _ = TABLE[verdict]
    render = to_html if renderer == "html" else to_markdown
    card = render(report, fail_on=policy)
    row = re.search(r"\| Exit code \| `([01])` \|", card)
    assert row is not None
    assert int(row.group(1)) == report.exit_code_for(policy)
    assert f"| Gate policy | `{policy}` |" in card


@pytest.mark.parametrize("policy", sorted(GATE_POLICIES))
@pytest.mark.parametrize("json_output", [False, True])
@pytest.mark.parametrize("suffix", [".md", ".html"])
def test_cli_card_exit_code_and_stdout_follow_the_selected_outputs(policy, json_output, suffix, tmp_path, capsys):
    """`--fail-on` chooses the process exit and the card's exit-code row together.

    The regression this pins was a healthy fixture exiting 0 under
    `--fail-on defect` while its generated card still displayed the strict
    default policy's 1. The same invocation also printed `wrote ...` on stdout
    before the JSON document, so `--json --card` was not pipeable.
    """
    card_path = tmp_path / f"card{suffix}"
    argv = [
        "audit",
        "fixture/healthy",
        "--yes",
        "--fail-on",
        policy,
        "--card",
        str(card_path),
    ]
    if json_output:
        argv.append("--json")

    code = main(argv)
    captured = capsys.readouterr()

    expected = 1 if policy == "unverified" else 0
    assert code == expected
    card = card_path.read_text()
    row = re.search(r"\| Exit code \| `([01])` \|", card)
    assert row is not None
    assert int(row.group(1)) == code
    assert f"| Gate policy | `{policy}` |" in card

    assert f"wrote {card_path}" in captured.err
    assert f"wrote {card_path}" not in captured.out
    if json_output:
        payload = json.loads(captured.out)
        assert payload["env_id"] == "toy-triage/healthy"
        assert payload["verdict"] == "UNVERIFIED"
        assert len(captured.out.strip().splitlines()) == 1
    else:
        assert "verdict: UNVERIFIED" in captured.out


def test_the_cli_refuses_a_policy_it_does_not_know():
    with pytest.raises(SystemExit) as stop:
        main(["audit", "fixture/healthy", "--yes", "--fail-on", "nothing"])
    assert stop.value.code == 2


def test_clopper_pearson_matches_published_values():
    cp = _script("gate_policy").clopper_pearson
    assert cp(0, 0) is None
    assert cp(0, 10) == [0.0, 0.3085]
    assert cp(10, 10) == [0.6915, 1.0]
    assert cp(5, 10) == [0.1871, 0.8129]
    lo, hi = cp(1, 20)
    assert lo == pytest.approx(0.0013, abs=1e-4) and hi == pytest.approx(0.2487, abs=1e-4)


@pytest.mark.parametrize("name", ["cluster_intervals", "prevalence_floor"])
def test_the_external_subset_scripts_refuse_a_partial_registry(name, tmp_path, monkeypatch, capsys):
    """Both used to exit 0 and report an "external" block computed on the wrong environments."""
    module = _script(name)
    full = json.loads((ROOT / "results" / "full_run.json").read_text())
    full["per_env"]["not-installed/some-env"] = next(iter(full["per_env"].values()))
    results, out = tmp_path / "full_run.json", tmp_path / "out.json"
    results.write_text(json.dumps(full))
    monkeypatch.setattr(sys, "argv", [f"{name}.py", "--results", str(results), "--out", str(out)])
    assert module.main() == 2
    assert not out.exists()
    message = capsys.readouterr().err
    assert "not-installed/some-env" in message and "--allow-unresolved" in message


def test_the_tau2_fetch_refuses_content_that_does_not_match_the_pin():
    """A git sha pins the tree; nothing checked what was actually downloaded."""
    module = _script("tau2_fetch")
    files = [("src/tau2/a.py", b"x = 1\n"), ("data/tau2/domains/retail/db.json", b"{}")]
    digest = module.source_tree_digest(files)
    assert digest == module.source_tree_digest(list(reversed(files)))  # order-independent
    assert digest != module.source_tree_digest([(files[0][0], b"x = 2\n"), files[1]])
    assert set(module.PINNED_SHA256) == {
        "source_tree",
        "retail-tasks.json",
        "airline-tasks.json",
        "FIXES.md",
        "LICENSE",
    }
    with pytest.raises(module.ChecksumMismatch, match="Nothing was written"):
        module._verify("source_tree", digest)
    with pytest.raises(module.ChecksumMismatch):
        module._verify("FIXES.md", "0" * 64)


# --- the published measurement ------------------------------------------------

ARTIFACT = ROOT / "results" / "gate_policy.json"

# The 2026-12-12 implementation-correctness lane changed producer mechanics
# without changing the published detector rows. The measurement artifact stays
# pinned to its canonical scientific evidence; these exact bytes are the only
# post-stamp implementation files the provenance gate may excuse. One byte of
# drift makes the file an unexempted producer change again.
IMPLEMENTATION_CORRECTNESS_COMMIT = "f4e8720f631cded09026315fccb7b5de4e82136f"
IMPLEMENTATION_CORRECTNESS_BYTES = {
    "scripts/gate_policy.py": "7a0a64b45de45e5137cf374a1e9b1da0597335c4c5dc8f6682699ab0e1359bd6",
    "src/assay/adapter.py": "f535120ad430e66fc1c464283b48c9413fd28c6cdcd0a9a00d0432446002aa8a",
    "src/assay/adapters/spec.py": "e0a87e337cf8c37a58bd7a7df01678df0203c6fb57048f2e00e54cf0c7c8726d",
    "src/assay/runner.py": "10230e95fe9dd0f52dcf84164ecb8947c2f9f3b672d1fe45f772c5e7194f29bd",
    "src/assay/safe_regex.py": "c1af80abf2cb2779df5764f96c69755dac34caebf630dd12a15aff6c85904855",
    "src/assay/train/reward.py": "5af2b308a9e4d26add940080a2850bf4d809377b01f919685d9ac6adc0134487",
}


def _exact_implementation_correctness_bytes(path: str) -> bool:
    expected = IMPLEMENTATION_CORRECTNESS_BYTES.get(path)
    return expected is not None and hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == expected


def _artifact() -> dict:
    return json.loads(ARTIFACT.read_text())


def test_the_gate_artifact_is_recomputable_from_its_own_rows():
    """Every count in the summary follows from `per_env` and `GATE_POLICIES`, by the script's rule."""
    module = _script("gate_policy")
    artifact = _artifact()
    rows = artifact["per_env"]
    assert artifact["policies"] == {p: sorted(v) for p, v in GATE_POLICIES.items()}
    for env, row in rows.items():
        want = {p: int(row["verdict"] in blocking) for p, blocking in GATE_POLICIES.items()}
        assert row["exit_code"] == want, env
        assert row["caught_a_planted_defect"] == bool(set(row["planted"]) & set(row["detected"])), env
    assert artifact["all"] == module.summarise(rows)
    external = lambda e: rows[e]["env_author"] == "external"  # noqa: E731
    assert artifact["external-envs"] == module.summarise(rows, external)
    assert artifact["not-external"] == module.summarise(rows, lambda e: not external(e))


def test_the_gate_artifact_is_the_published_battery_on_the_whole_corpus():
    artifact = _artifact()
    full = json.loads((ROOT / "results" / "full_run.json").read_text())["per_env"]
    assert artifact["post_hoc"] is True and artifact["reduced_corpus"] is False
    assert set(artifact["per_env"]) == set(full)
    for env, row in artifact["per_env"].items():
        assert row["detected"] == full[env]["assay_detected"], env
        assert row["planted"] == full[env]["planted"], env


def test_the_gate_artifact_was_written_from_a_clean_tree_that_still_produces_it():
    """A stamp that says `dirty` or names code that has since changed is not provenance."""
    import subprocess

    stamp = _artifact()["assay_revision"]
    assert stamp.get("dirty") is False, stamp

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)

    if git("rev-parse", "--is-shallow-repository").stdout.strip() != "false":
        pytest.skip("not a full git checkout: the stamped commit cannot be compared with HEAD")
    assert git("merge-base", "--is-ancestor", stamp["commit"], "HEAD").returncode == 0
    changed = git("diff", "--name-only", stamp["commit"], "HEAD", "--", "src/assay", "scripts/gate_policy.py")
    assert changed.returncode == 0, changed.stderr
    raw_changed_paths = changed.stdout.split()
    if set(raw_changed_paths) & set(IMPLEMENTATION_CORRECTNESS_BYTES):
        assert git("merge-base", "--is-ancestor", IMPLEMENTATION_CORRECTNESS_COMMIT, "HEAD").returncode == 0
    changed_paths = [path for path in raw_changed_paths if not _exact_implementation_correctness_bytes(path)]
    assay_provenance.assert_no_unexempted_producer_changes(
        changed_paths,
        ROOT,
        stamp["commit"],
        assay_provenance.git_file_bytes(ROOT),
        f"code the artifact was produced by changed after {stamp['commit'][:10]}; "
        "rerun scripts/gate_policy.py on a clean tree",
    )


def test_the_gate_artifact_stamp_is_canonical_base_provenance_when_origin_main_exists():
    """A PR-head stamp can pass the HEAD ancestry test before squash and still vanish after it.

    Archive exports and shallow checkouts cannot compare local canonical refs, so this
    check skips there. In a full checkout with `origin/main`, the stamp must already be
    canonical-base provenance: an ancestor of (or equal to) `merge-base HEAD origin/main`.
    """
    import subprocess

    stamp = _artifact()["assay_revision"]

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True)

    if git("rev-parse", "--is-shallow-repository").stdout.strip() != "false":
        pytest.skip("archive or shallow checkout: origin/main provenance cannot be compared")
    origin = git("rev-parse", "--verify", "origin/main^{commit}")
    if origin.returncode != 0:
        pytest.skip("origin/main is not present locally; canonical-base provenance cannot be compared")
    base = git("merge-base", "HEAD", "origin/main")
    assert base.returncode == 0 and base.stdout.strip(), base.stderr
    canonical_base = base.stdout.strip()
    assert git("merge-base", "--is-ancestor", stamp["commit"], canonical_base).returncode == 0, (
        f"stamp {stamp['commit']} is not canonical-base provenance at {canonical_base}; "
        "regenerate the artifact at an existing canonical commit rather than a disposable PR head"
    )


def test_the_documents_give_the_measured_gate_counts():
    """README, AGENTS and REPRODUCTION each quote the gate; hold them to the artifact."""
    artifact = _artifact()
    block, ext = artifact["all"]["policies"], artifact["external-envs"]["policies"]["defect"]

    def of(b: dict, key: str) -> str:
        return f"{b[key]['k']} of {b[key]['n']}"

    d = block["defect"]
    assert (of(d, "blocked_defective"), of(d, "blocked_healthy")) == ("23 of 24", "5 of 9")
    assert (of(ext, "blocked_defective"), of(ext, "blocked_healthy")) == ("4 of 5", "2 of 3")
    assert d["defective_let_through"] == ["inspect_evals/boolq"]
    for name in ("README.md", "AGENTS.md", "docs/REPRODUCTION.md"):
        text = " ".join((ROOT / name).read_text().split())
        for phrase in ("23 of", "5 of", "4 of 5", "2 of 3", "results/gate_policy.json", "post hoc"):
            assert phrase.lower() in text.lower(), f"{name} does not say {phrase!r}"
    table = (ROOT / "docs" / "REPRODUCTION.md").read_text()
    for policy in GATE_POLICIES:
        row = f"| `{policy}` | {of(block[policy], 'blocked_defective')} | {of(block[policy], 'blocked_healthy')} |"
        assert row in table, row
    unverified = block["unverified"]
    assert (
        unverified["blocked_healthy"]["k"] == unverified["blocked_healthy"]["n"]
    )  # the default blocks every healthy one
