"""Lock the corrections a red-team pass had to find by hand.

Each test here failed silently for weeks. They are not testing behaviour --
they are testing that a number this repository publishes is still sourced from
the artifact it claims to come from, which is the failure mode this whole
project exists to catch and did not catch in itself.
"""

from __future__ import annotations

import contextlib
import io
import json
import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text()


def _load(name: str) -> dict:
    path = ROOT / "results" / name
    if not path.exists():
        pytest.skip(f"{name} not generated")
    return json.loads(path.read_text())


def test_tau2_recall_is_reported_against_a_floor():
    """The trivial-floor rule applies to the auditor, not only to environments."""
    d = _load("tau2_recall.json")
    assert "trivial_floor" in d, "no floor reported for the external measurement"
    for row in ("combined", "combined_excluding_advisory_probe"):
        sig = d[row]["significance"]
        assert "p_one_sided" in sig and "base_rate" in sig


def test_the_headline_tau2_row_is_still_indistinguishable_from_random():
    """If this ever fails, the README's framing must change with it.

    Not a claim that 0.339 is bad -- a claim that the README currently says it
    is chance, and must not go on saying so if the measurement improves.
    """
    d = _load("tau2_recall.json")
    assert d["combined"]["significance"]["beats_random_at_0.05"] is False
    assert d["combined_excluding_advisory_probe"]["significance"]["beats_random_at_0.05"] is True
    assert "The 0.339 row is chance" in README


def test_the_corpus_split_is_published_on_provenance():
    """Split on who wrote the environment, not on the id prefix.

    Splitting on the `fixture/` prefix produced a README sentence claiming
    Assay loses on "the twelve environments this repo did not write" -- it
    wrote ten of them.
    """
    d = _load("corpus_splits.json")
    splits = d["splits"]
    assert {"external-envs", "self-authored", "third-party-format",
            "in-process-fixtures", "no-harbor"} <= set(splits)
    assert "provenance" in d, "the split is only trustworthy if provenance ships with it"

    research = splits["third-party-format"]["profiles"]["research-run"]
    # This assertion was the other way round until the two Harbor misses were
    # closed: Assay lost this split 240.0 to 114.0 and the README said so. It
    # now scores 0.0 here. Kept as an assertion rather than deleted, so a
    # regression is caught and the README is forced to change with it.
    assert research["assay"]["expected_loss"] < research["flag_everything"]["expected_loss"], (
        "Assay lost the third-party-format split again; the README claims it "
        "scores 0.0 there and must be corrected."
    )
    # 0.0 until the three authored no-answer environments joined this split.
    # They plant nothing and the battery reports four spurious classes on each
    # of the two that trip four, so the deterministic arm now pays 12.0 here --
    # deliberately, and the semantic gate is what recovers it. If this moves
    # again the README's split table must move with it.
    assert splits["in-process-fixtures"]["profiles"]["research-run"]["assay"]["expected_loss"] == 12.0


def test_the_readme_does_not_claim_a_third_party_corpus_it_does_not_have():
    """7 of 32 environments are genuinely external, and 3 are externally labelled.

    The count has moved four times: 2, then 4 when `inspect_evals/{paws,boolq}`
    were hand-triaged in, then 6 when `tau2/{retail,airline}` were registered
    under a mapping derived from a diff of two pinned revisions
    (`docs/PRE-REGISTRATION-TAU2.md`), then 7 with `inspect_evals/personality_BFI`
    (`docs/PRE-REGISTRATION-NOANSWER.md`). Each move forced the README's
    honest-ceiling paragraph to be rewritten, which is the entire purpose of
    asserting a literal here rather than a bound.

    The second assertion is the one that matters more. `EXTERNAL` says this repo
    did not write the environment; it says nothing about who decided what is
    wrong with it. `EXTERNALLY_DERIVED` is the stronger claim, and this assertion
    exists because the first draft of the tau2 write-up said tau2 was the first
    use of it and that was **false** -- `openenv/textarena-wordle` has carried it
    since the OpenEnv corpus landed. The three are not the same kind of evidence
    and the README must not flatten them: wordle's label was derived here, by
    reading TextArena's own game state; tau2's was published by another
    organisation, as corrected task files, at a commit nobody here chose.
    """
    d = _load("corpus_splits.json")
    n = d["splits"]["external-envs"]["n_environments"]
    assert n == 8, (
        f"external control is n={n}; it was 2, then 4 with paws and boolq, then 6 with "
        "tau2/retail and tau2/airline, then 7 with personality_BFI, then 8 with "
        "stereoset. If this changed again the README's honest-ceiling paragraph must "
        "change with it."
    )

    derived = sorted(
        env
        for env, p in d["provenance"].items()
        if p["label_source"] == "externally_derived"
    )
    assert derived == ["openenv/textarena-wordle", "tau2/airline", "tau2/retail"], (
        f"environments whose labels were not decided by a judgement call here: {derived}. "
        "The README distinguishes these from the hand-triaged ones and must be corrected "
        "if the set changes."
    )
    assert "the twelve environments this repo did not write" not in README


def test_the_readme_does_not_advertise_a_signed_card():
    """It is an unkeyed digest unless ASSAY_CARD_KEY is set."""
    assert "signed Environment Card" not in README


def test_the_quickstart_command_produces_the_advertised_corpus():
    """--extra adapters alone omits openenv and audits fewer than the published 28.

    The docstring said "22 environments, not 24" from the corpus this was written
    on. `test_every_documented_headline_command_carries_the_extras_it_needs` is
    the one that checks all four extras against the current corpus; this one is
    the narrower, older assertion and is kept because it reads every `uv run`
    line in the README rather than only the ones matching a fuller pattern.
    """
    for line in README.splitlines():
        if "scripts/full_run.py" in line and "uv run" in line:
            assert "--extra openenv" in line, line


def test_the_published_example_card_matches_the_current_renderer():
    """`results/example-card.md` is the sample deliverable a judge reads.

    It is a committed artifact of a live renderer, so a field rename leaves it
    stale and nothing notices -- which is exactly what happened when
    `signature` became `content_digest`. This renders a card now and asserts
    the published one uses the same vocabulary.
    """
    from assay import audit
    from assay.card import to_markdown
    from assay.fixtures import build

    published = (ROOT / "results" / "example-card.md").read_text()
    fresh = to_markdown(audit(build("gold_broken"), {"solve_rates": {}}))

    for label in ("| Content digest |", "Produced by Assay. Unkeyed content digest"):
        assert label in fresh, f"renderer no longer emits {label!r}; update this test"
        assert label in published, (
            f"results/example-card.md is stale: the renderer emits {label!r} and the "
            "published card does not. Regenerate it with "
            "`uv run --extra adapters assay audit inspect/effort-scorer "
            "--card results/example-card.md`."
        )
    assert "| Signature |" not in published


def test_the_cost_crossover_matches_what_the_readme_claims():
    """The headline win depends on an underived constant. Lock the margin.

    `research-run.yaml` prices a missed CRITICAL at 120 and nothing derives it.
    Assay beats `flag_everything` only below the crossover, so if either the
    corpus or the profile moves, the README's "21%" stops being true and this
    is where that gets caught.
    """
    d = _load("cost_sensitivity.json")
    crossover = d["exact_crossover_critical_cost"]
    shipped = d["shipped_value"]
    assert crossover is not None, "no crossover computed; the arithmetic changed"
    assert shipped < crossover, (
        f"the shipped CRITICAL cost {shipped} is at or above the crossover "
        f"{crossover}: flag_everything now wins at the shipped profile and the "
        "README's headline is false"
    )
    margin_pct = round((crossover / shipped - 1) * 100)
    # Strip markdown emphasis: the README bolds the figure, and a test that
    # breaks on asterisks tests the formatting rather than the claim.
    plain = README.replace("*", "")
    assert f"survives a {margin_pct}% error" in plain or (
        f"survives an {margin_pct}% error" in plain
    ), f"computed margin is {margin_pct}% and the README does not say so"

    # And nowhere else may say a different one. This gate pointed only at the
    # README, so `docs/FOR_AGENTS.md`, `docs/METHOD.md` and `docs/RUBRIC.md` all
    # went on quoting a 942 crossover and an 815% margin after the taxonomy grew
    # -- three documents, none of them checked, one of them the file written to
    # be lifted by somebody else.
    others = re.compile(r"survives (?:a|an) ([0-9]{1,4})% error")
    wrong = []
    for doc in ("AGENTS.md", "llms.txt", "docs/FOR_AGENTS.md", "docs/METHOD.md",
                "docs/RUBRIC.md", "docs/RESULTS.md", "docs/REPRODUCTION.md"):
        path = ROOT / doc
        if not path.exists():
            continue
        for line in path.read_text().replace("*", "").splitlines():
            low = line.lower()
            # METHOD.md narrates the sequence 21% -> 685% -> 878% on purpose.
            if "moved" in low or "was " in low or "before" in low:
                continue
            for found in others.findall(line):
                if int(found) != margin_pct:
                    wrong.append(f"{doc}: says {found}%, the sweep says {margin_pct}%")
    assert not wrong, "stale cost-margin claims:\n  " + "\n  ".join(wrong)


def test_the_video_script_carries_no_retracted_claim():
    """The script is spoken aloud once and cannot be corrected afterwards.

    Its own header promises numbers stay `<>` until a final run freezes them.
    An earlier revision hardcoded every figure and went stale when twelve
    claims were corrected -- including the hot take, which `docs/RUBRIC.md`
    still instructs a reader to lift verbatim into the README.
    """
    video = (ROOT / "docs" / "VIDEO.md").read_text()
    retracted = [
        "not distinguishable from checking nothing",
        "not statistically distinguishable",
        "Recall a third.",
        "41 findings",
        "would score respectably",
    ]
    found = [phrase for phrase in retracted if phrase in video]
    assert not found, f"VIDEO.md still speaks retracted claims: {found}"


def test_the_llm_baseline_arm_survives_an_adapter_that_refuses_verify():
    """One refusing adapter must not take the whole corpus run down.

    `ToolAgentArm` called `adapter.verify()` unguarded, so `OpenEnvAdapter` --
    which computes reward inside `step()` and raises `NotSupported` -- crashed
    `full_run.py --llm-arms` outright. That is why the brief's own simple
    baseline was implemented and never scored: the command did not complete.
    """
    import inspect as pyinspect

    from assay.baselines import llm

    src = pyinspect.getsource(llm)
    assert "except NotSupported" in src, (
        "the LLM arm calls adapter.verify() with no refusal path; an adapter "
        "that withholds SEPARABLE_VERIFIER will crash the whole run"
    )
    assert "reward_basis" in src, (
        "when the verifier is unavailable the arm must record which source the "
        "number came from -- a silently unscored baseline is the defect this "
        "repository audits environments for"
    )


def test_the_llm_baseline_rows_match_the_measured_file():
    """The brief's own baseline, scored, with the README quoting the artifact.

    Reads `full_run.json`, deliberately -- the SAME file every other arm in
    that table comes from. The LLM rows used to be quoted from a separate
    24-environment `full_run_llm.json` while the rest of the table was 26, a
    comparison printed as one table and measured as two. Pinning both to one
    file is what stops that recurring, so this test asserts the arms are
    present there rather than merely present somewhere.
    """
    d = _load("full_run.json")
    arms = d["arms"]
    for name in ("direct_prompt", "agent_with_tools"):
        assert name in arms, (
            f"{name} is not in results/full_run.json -- re-run "
            f"scripts/full_run.py --llm-arms qwen3:8b so every arm shares a corpus"
        )
        assert f"{arms[name]['expected_loss']:.1f}" in README, (
            f"{name} scored {arms[name]['expected_loss']} and the README does not say so"
        )

    # Same corpus for every arm, checked rather than assumed.
    iv = _load("intervals.json")
    for name in ("direct_prompt", "agent_with_tools"):
        assert name in iv["arms"], f"{name} has no bootstrap interval"
        assert iv["arms"][name]["expected_loss"]["ci95"], f"{name} has an empty CI"

    # The claim the rows are there to support. It USED to be
    # `direct_prompt > stratified_random` -- the LLM arm losing outright to
    # flagging at base rates, separated at [201, 1627]. That flipped when the
    # taxonomy went 14 -> 16 classes: `stratified_random` draws one
    # `rng.random()` per class per environment in enum order, so two more
    # classes reshuffled its whole seeded sequence and cost it +878 with no
    # change to the corpus, the policy or the detector.
    #
    # The honest claim is now the weaker one, and it is what the README says:
    # the two are not distinguishable. Asserted on the paired bootstrap rather
    # than on the point estimates, because that is the claim -- and because
    # asserting the new ordering would be asserting one draw of a stochastic
    # baseline, which is the substitution this repo objects to elsewhere.
    paired = iv["arms"]["direct_prompt"]["loss_saved_vs"]["stratified_random"]
    assert not paired["separated"], (
        f"direct_prompt vs stratified_random has separated ({paired['point']} "
        f"{paired['ci95']}); the README says the two are indistinguishable and must "
        "be corrected in whichever direction this went"
    )
    assert "indistinguishable from" in README


def test_the_method_protocol_quotes_numbers_that_still_hold():
    """docs/METHOD.md is the framing artifact; its numbers must stay sourced.

    It is the one document written to be lifted by someone else, so a figure
    that drifts there is worse than a figure that drifts in the README.
    """
    method = (ROOT / "docs" / "METHOD.md").read_text()

    # Prose rounds; the artifacts do not. Compare at the precision a sentence
    # would actually use, or the test measures formatting rather than truth.
    tau2 = _load("tau2_recall.json")
    for row in ("combined", "combined_excluding_advisory_probe"):
        p_val = tau2[row]["significance"]["p_one_sided"]
        assert f"{p_val:.3f}" in method, f"{row}: p={p_val} not quoted in METHOD.md"

    cost = _load("cost_sensitivity.json")
    assert f"{cost['exact_crossover_critical_cost']:.0f}" in method, (
        "the crossover moved and METHOD.md still quotes the old one"
    )

    splits = _load("corpus_splits.json")
    assert str(splits["splits"]["external-envs"]["n_environments"]) in method

    iv = _load("intervals.json")
    saved = iv["arms"]["assay"]["loss_saved_vs"]["flag_everything"]
    assert saved["separated"], "METHOD.md claims the detector separates from its floor"
    assert f"{saved['point']:.1f}" in method


def test_the_outward_floor_test_quotes_its_own_artifact():
    """METHOD.md makes a claim about someone else's paper. Keep it sourced."""
    d = _load("floor_of_the_field.json")
    method = (ROOT / "docs" / "METHOD.md").read_text()
    for row in d["rows"]:
        knee = row["stops_clearing_the_floor_at_or_above"]
        assert knee, f"{row['claim']}: no knee computed"
        assert str(knee) in method, (
            f"{row['claim']}: knee {knee} not quoted in METHOD.md"
        )
        # The claim is about reportability, not about anyone's care. If a flag
        # count ever becomes recoverable, this stops being the right framing.
        assert row["n_flagged_is_reported"] is False


def test_the_coverage_matrix_names_every_defect_class_and_flaw_class():
    """docs/COVERAGE.md states what the tool cannot see. Keep it complete.

    A coverage document that silently drops a class is worse than none: the
    omission reads as coverage. Both directions are checked, because a
    one-directional map is always the flattering one.
    """
    from assay.types import DefectClass

    coverage = (ROOT / "docs" / "COVERAGE.md").read_text()
    for cls in DefectClass:
        assert cls.value in coverage, f"COVERAGE.md does not mention {cls.value}"
    for v in range(1, 9):
        assert f"**V{v}**" in coverage, f"COVERAGE.md does not cover BenchJack V{v}"


def test_the_coverage_matrix_agrees_with_the_shipped_miss():
    """Its central example must stay the environment actually not covered.

    This asserted a *miss* set of exactly `{boolq: [SHORTCUT_LEAK]}` until the
    scorer learned to tell a declined check from a failed one. boolq ships no
    train split, so `partial_input_baseline` returns NOT_APPLICABLE and says so;
    charging that as a failure to detect was the tool committing the defect
    class it sells. The deterministic arm now has **no true misses on this
    corpus**, and the same environment is the one thing it could not check.
    """
    fr = _load("full_run.json")
    missed = {e: r["missed"] for e, r in fr["per_env"].items() if r["missed"]}
    coverage = (ROOT / "docs" / "COVERAGE.md").read_text()
    assert missed == {}, (
        f"the corpus miss set changed to {missed}; it has been empty since the "
        "scorer gained a third state, and COVERAGE.md and the README both "
        "describe that. A real miss appearing here must be published."
    )
    assay = fr["arms"]["assay"]
    assert assay["n_missed"] == 0 and assay["n_unchecked"] == 1, (
        f"expected 0 missed and 1 unchecked, got {assay['n_missed']} and "
        f"{assay['n_unchecked']}"
    )
    assert assay["recall_on_checkable"] == 1.0
    assert "inspect_evals/boolq" in coverage


# --- Gates added after two dead paths shipped in the reviewer-facing docs -----
#
# `docs/FOR_AGENTS.md` told a reviewer "every claim cites a file you can open"
# while citing seven paths that did not resolve, two of them inside the block a
# reviewer is invited to run. Nothing checked, so nothing caught it. These two
# tests are the check.

DOCS_THAT_CITE_PATHS = (
    "README.md",
    "AGENTS.md",
    "SUBMISSION.md",
    "docs/FOR_AGENTS.md",
    "docs/RUBRIC.md",
)

# Prefixes belonging to somebody else's repository. Cited on purpose, not
# vendored here -- see docs/LINEAGE.md, which keeps "read, not vendored"
# separate from "vendored with attribution".
EXTERNAL_PREFIXES = ("third_party/", "BenchGuard/", "eval/")

_CITATION = re.compile(
    r"`([A-Za-z0-9_][A-Za-z0-9_./-]*\."
    r"(?:md|py|json|jsonl|ts|tsx|mjs|yaml|yml|cast|html|toml|lock|cff|txt))"
    r"(?::[0-9]+(?:-[0-9]+)?)?`"
)

def test_every_file_path_cited_in_the_reviewer_docs_resolves():
    """A citation a reviewer cannot open is worse than no citation.

    The whole argument of these documents is "do not trust the prose, open the
    file". That argument inverts the moment a path is wrong: one dead link and a
    reader is entitled to assume the rest are decorative too.
    """
    broken: list[str] = []
    for doc in DOCS_THAT_CITE_PATHS:
        doc_path = ROOT / doc
        if not doc_path.exists():
            continue
        for cited in sorted(set(_CITATION.findall(doc_path.read_text()))):
            # A bare filename is a mention, not a citation: `expected.txt` is a
            # file the reward-hack exploit writes inside a sandbox, and
            # `match.py` lives in BenchGuard's tree. Only a path with a
            # directory component is a claim about *this* repository.
            if "/" not in cited:
                continue
            if cited.startswith(EXTERNAL_PREFIXES):
                continue
            if not (ROOT / cited).exists():
                broken.append(f"{doc} cites {cited!r}, which does not exist")
    assert not broken, "dead citations:\n  " + "\n  ".join(broken)

def test_the_suite_size_the_docs_advertise_is_the_suite_size_that_ran(request):
    """Three documents said 589 while two others said 591, for the same suite.

    `docs/CHANGELOG.md` slice 38c records fixing exactly this -- three live
    present-tense claims of 513 against a suite of 589 -- and it came back,
    because the fix was a careful edit and not a gate. The number is checked
    against the collection that is running this assertion, so it cannot drift
    from the suite again without failing.
    """
    # A reduced-extras run collects fewer tests for a good reason, and the docs
    # are not wrong when it does. `uv sync --extra dev` alone collects 498 of
    # 593; only the full optional set makes the advertised number meaningful.
    pytest.importorskip("inspect_evals", reason="needs --extra sweep")
    pytest.importorskip("openenv", reason="needs --extra openenv")

    collected = request.session.testscollected
    if collected < 400:
        pytest.skip(f"partial run ({collected} collected); only meaningful on the full suite")

    live_docs = (
        "README.md",
        "AGENTS.md",
        "SUBMISSION.md",
        "docs/FOR_AGENTS.md",
        "docs/REPRODUCTION.md",
        "docs/ARCHITECTURE.md",
        "docs/RUBRIC.md",
    )
    # "N passed" in a live doc is a present-tense claim about this suite.
    # docs/CHANGELOG.md and docs/RED-TEAM.md are excluded wholesale: they are
    # historical records, and their old numbers are the point of keeping them.
    # Inside a live doc the same distinction is drawn per line -- a sentence that
    # says when it was true is a record, not a promise.
    claim = re.compile(r"\b([0-9]{3,4}) passed\b")
    HISTORICAL = (
        "at the time",
        "an earlier",
        "earlier revision",
        "before the suite grew",
        "previously",
        "historical",
    )

    wrong: list[str] = []
    for doc in live_docs:
        doc_path = ROOT / doc
        if not doc_path.exists():
            continue
        retired = False
        for line in doc_path.read_text().splitlines():
            # A heading can retire everything under it. docs/RUBRIC.md keeps its
            # superseded 74/100 scorecard in full, and every number below that
            # heading is a record of what was true then.
            #
            # Scoped to the section, not the rest of the file. This was `break`,
            # which abandoned every remaining line in the document -- 82% of
            # docs/RUBRIC.md sat unchecked behind one "Historical snapshot"
            # heading, including live claims in later sections. A gate with a
            # silent hole is worse than no gate, because it is trusted.
            low = line.lower()
            if low.startswith("#"):
                retired = "historical" in low or "superseded" in low
            if retired:
                continue
            if any(marker in low for marker in HISTORICAL):
                continue
            for number in set(claim.findall(line)):
                if int(number) != collected:
                    wrong.append(
                        f"{doc}: {number!r} passed is claimed in the present tense; "
                        f"the suite collected {collected}  --  {line.strip()[:90]}"
                    )
    assert not wrong, "stale suite-size claims:\n  " + "\n  ".join(wrong)

def test_every_cited_path_is_actually_in_the_repository_a_judge_clones():
    """Existing on this disk is not the same as existing in the clone.

    `docs/FOR_AGENTS.md` invited a reviewer to run
    `node video/capture/check-shot-reality.mjs` and cited
    `video/src/components/Panels.tsx` as evidence. Both are real files here and
    neither is tracked, so in a fresh clone the command fails and the citation
    points at nothing. A filesystem check cannot see that; only git can.
    """
    import subprocess

    try:
        out = subprocess.run(
            ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):  # pragma: no cover - no git
        pytest.skip("git unavailable")
    if out.returncode != 0:
        pytest.skip("not a git checkout")

    tracked = set(out.stdout.split("\n"))
    untracked: list[str] = []
    for doc in DOCS_THAT_CITE_PATHS:
        doc_path = ROOT / doc
        if not doc_path.exists():
            continue
        for cited in sorted(set(_CITATION.findall(doc_path.read_text()))):
            if "/" not in cited or cited.startswith(EXTERNAL_PREFIXES):
                continue
            if not (ROOT / cited).exists():
                continue  # the sibling test owns that failure
            if cited not in tracked:
                untracked.append(f"{doc} cites {cited!r}, which is not tracked by git")
    assert not untracked, (
        "citations that exist here but not in a clone:\n  "
        + "\n  ".join(untracked)
        + "\n\nA reviewer clones the repository. Either `git add` these paths or stop citing them."
    )


def test_the_externally_labelled_count_is_the_one_in_the_registry():
    """"Third-party" and "labelled by a third party" are different claims.

    Six of the 28 environments are `EnvAuthor.EXTERNAL`. Only three carry
    ground truth this repository did not produce -- `openenv/textarena-wordle`
    and the two tau2 domains, whose labels come from a diff of two pinned
    upstream revisions. The other three are external environments that *we*
    hand-triaged, which is a weaker thing and reads as a stronger one.

    The README said two. It was neither the registry's number nor any split's
    number, and nothing was checking it.
    """
    splits = json.loads((ROOT / "results" / "corpus_splits.json").read_text())
    prov = splits["provenance"]
    external = [k for k, v in prov.items() if v["env_author"] == "external"]
    derived = [k for k, v in prov.items() if v["label_source"] == "externally_derived"]

    claim = f"{len(external)} of {len(prov)} genuinely third-party, {len(derived)} of them externally"
    # Emphasis stripped before matching, like the crossover gate above: the
    # README bolds the count, and a gate that breaks on an asterisk is testing
    # the formatting rather than the claim. It caught exactly that when the
    # README was cut and the sentence came back as
    # `**...genuinely third-party**, 3 of them externally labelled`.
    plain_readme = README.replace("*", "")
    assert claim in plain_readme, (
        f"the README does not carry the registry's own counts: expected "
        f"{claim!r} (external={sorted(external)}, externally_derived={sorted(derived)})"
    )


def test_the_results_doc_carries_every_arm_it_claims_to_explain():
    """`docs/RESULTS.md` is linked as "every number, with its caveats".

    It drifted once and badly: the corpus grew to 28 environments and that file
    kept the whole 26-environment table, so a judge following the README's own
    "Start here" link landed on eight arm values that contradicted the README
    two clicks earlier. Nothing was checking it, because the gates all pointed
    at the README.

    Every arm in the measured file has to appear in the doc that explains the
    arms. It does not fix a wrong *caveat*, but it makes a stale *table*
    impossible.
    """
    run = json.loads((ROOT / "results" / "full_run.json").read_text())
    doc = (ROOT / "docs" / "RESULTS.md").read_text()
    missing = [
        f"{name}={arm['expected_loss']}"
        for name, arm in sorted(run["arms"].items())
        if f"{arm['expected_loss']}" not in doc
    ]
    assert not missing, (
        "docs/RESULTS.md does not carry these measured arm values: "
        + ", ".join(missing)
    )


def test_every_assay_audit_command_in_a_live_doc_names_a_real_environment():
    """A command a reader can copy has to be one that runs.

    The README gained an "agent, in one command" block and the first draft of it
    said `assay audit inspect_evals/personality_BFI --auditor`. That environment
    is deliberately **not** registered -- `docs/COVERAGE.md` argues at length
    that an environment the tool is wrong about does not belong in the corpus
    used to measure the tool -- so the command printed `unknown environment` and
    a list. Publishing it would have been worse than publishing nothing: a judge
    running the one command the README offers for its headline agent result and
    watching it fail reads everything after it differently.

    Historical documents are exempt for the usual reason: they record commands
    that were true when they were written.
    """
    from assay.corpus import entries, unavailable

    known = {env_id for env_id, _, _ in entries()}
    # The README's first command is `uv sync --extra dev && uv run pytest -q`,
    # and under it this gate used to fail: the `inspect_ai` provider needs
    # `--extra adapters`, so `inspect/always-correct` was "not registered" and
    # the newcomer's first command exited 1 on a correct document. Where a
    # provider is unavailable, an environment the committed full run audited is
    # accepted too. With every provider present the check stays strict, and
    # CI's doc-gates job is that install.
    missing_providers = unavailable()
    if missing_providers:
        known |= set(json.loads((ROOT / "results" / "full_run.json").read_text())["per_env"])
    pattern = re.compile(r"assay audit\s+([A-Za-z0-9_][\w./-]*)")
    live = [
        "README.md", "AGENTS.md", "docs/FOR_AGENTS.md", "docs/REPRODUCTION.md",
        "docs/RESULTS.md", "docs/METHOD.md",
    ]
    bad = []
    for name in live:
        path = ROOT / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            for env in pattern.findall(line):
                if env.startswith("-") or env in ("--help",):
                    continue
                if env not in known:
                    bad.append(f"{name}: `assay audit {env}` -- not a registered environment")
    assert not bad, "commands a reader cannot run:\n  " + "\n  ".join(bad)


# --- The gate for the failure that has now happened twice ---------------------
#
# The corpus went 26 -> 28 and the taxonomy 14 -> 16. `README.md` and
# `docs/RESULTS.md` were corrected; six other reader-facing documents were not,
# and a judge reading cold landed on them by following the README's own "Start
# here" table -- which sends you to two documents that contradict the README's
# headline. The sibling gate above fixed exactly one of those documents, by name.
# This one takes the general case: any live document that puts a number next to
# an arm has to put the measured one there.

# The documents a reader is sent to. Records are excluded wholesale -- their old
# numbers are the point of keeping them: `docs/RED-TEAM.md`,
# `docs/RETRACTIONS.md`, `docs/history/`, `docs/changelog/` and both
# pre-registrations, which are predictions made before the numbers moved and must
# never be rewritten to match them. `docs/CHANGELOG.md` is listed rather than
# excluded because its Baseline -> Final table is a live claim; everything below
# its "Every slice -- the historical record" heading is retired by the heading
# rule, the same way `docs/RUBRIC.md` retires its superseded scorecard.
LIVE_DOCS = (
    "README.md",
    "AGENTS.md",
    "SUBMISSION.md",
    "llms.txt",
    "docs/FOR_AGENTS.md",
    "docs/RESULTS.md",
    "docs/METHOD.md",
    "docs/RUBRIC.md",
    "docs/ARCHITECTURE.md",
    "docs/REPRODUCTION.md",
    "docs/COVERAGE.md",
    "docs/CHANGELOG.md",
    "space/app.py",
    "space/static/index.template.html",
)

# The suite-size gate's list, plus the phrasings this sweep actually found in
# use. A sentence that says when it was true is a record, not a promise.
RETIRED = (
    "at the time",
    "an earlier",
    "earlier revision",
    "before the suite grew",
    "previously",
    "historical",
    "superseded",
    "used to",
    "at that revision",
    "it originally",
    "prediction held",
    "predicted",
)

# A number in the shape a loss is written in. Two digits are not enough to be one
# of these losses, and one decimal place is as far as any of these documents goes.
# Sentence-ending punctuation is not part of the number, but a decimal chain such
# as ``0.18.0`` is a version, not two loss-shaped numbers; the trailing dot check
# therefore rejects a digit after the dot while still accepting ``230.0.``.
_NUMBER_SHAPE = r"\d{1,4}(?:\.\d)?"
_NUMBER_END = r"(?![\w\d-]|\.[\w\d])"
_LOSS = re.compile(rf"(?<![\w.-])({_NUMBER_SHAPE}){_NUMBER_END}")
_DIRECT_PRICE = re.compile(
    rf"^[`\"'*_\s:=,—-]{{1,6}}\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}"
)
# Bounded approximation-adverb chain shared by the price and paired-difference
# grammars. ``exactly``/``nearly``/``approximately`` enter through the ``*ly``
# token; the explicit non-*ly tokens are the complete closed list. The chain is
# finite (zero to three tokens) so this remains a syntactic gate rather than an
# attempt at open-ended paraphrase recognition.
_ADVERB_TOKEN = r"(?:[a-z-]+ly|only|just|also|about|around|almost)"
_ADVERB_CHAIN = rf"(?:{_ADVERB_TOKEN}\s+){{0,3}}"
_PRICE_CONTINUATION = re.compile(
    rf"^(?:\**\s*[,/]\s*|\**\s+(?:or|and)\s+)"
    + _ADVERB_CHAIN +
    rf"\**({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
# A coordinated predicate is in scope only inside the same sentence and only
# when the closed price verb immediately follows the connector. The connector
# itself is ``and``, ``and then``, or semicolon ellipsis. A repeated subject
# after the connector (``and the check costs``) is a new clause, not this
# same-subject canonical form; because the leading subject word is not a price
# verb, the anchored scan below rejects it rather than guessing at reference.
_SAME_SUBJECT_PRICE_COORDINATION = re.compile(
    r"(?:\s*,)?\s+and\s+(?:then\s+)?|\s*;\s*",
    re.I,
)
_PRICE_SENTENCE_END = re.compile(r"[.!?](?=\s|$)")
_COST_VERB_PRICE = re.compile(
    rf"^[`\"'*_]{{0,3}}\s+"
    rf"(?:costs|cost|loses|lost)\s+"
    rf"(?:an?\s+|the\s+)?(?:expected\s+loss\s+of\s+|loss\s+of\s+)?"
    + _ADVERB_CHAIN +
    rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
_MEASUREMENT_VERB_PRICE = re.compile(
    rf"^[`\"'*_]{{0,3}}\s+"
    rf"(?:(?:scored|returned|yielded|produced|reported|gave|showed|read)\s+|"
    rf"(?:came\s+in|landed)\s+at\s+|"
    rf"(?:(?:is|was|were)\s+)?(?:[a-z-]+\s+){{0,2}}measured\s+(?:at|as)\s+)"
    rf"(?:an?\s+|the\s+)?(?:expected\s+loss\s+of\s+|loss\s+of\s+)?"
    + _ADVERB_CHAIN +
    rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
# Present-tense score/report verbs are narrower: they are common in scenario
# explanations, so the gate applies them only inside the explicit rebuild/r8
# measurement frame rather than to every paragraph that names a cost profile.
_MEASUREMENT_PRESENT_VERB_PRICE = re.compile(
    rf"^[`\"'*_]{{0,3}}\s+"
    rf"(?:(?:scores|returns|yields|produces|reports|gives|shows|reads)\s+|"
    rf"(?:comes\s+in|lands)\s+at\s+)"
    rf"(?:an?\s+|the\s+)?(?:expected\s+loss\s+of\s+|loss\s+of\s+)?"
    + _ADVERB_CHAIN +
    rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
_EXPLICIT_IS_PRICE = re.compile(
    rf"^[`\"'*_]{{0,3}}(?:\'s)?\s+(?:expected\s+)?(?:loss(?:es)?|price(?:s)?|cost(?:s)?)\s+(?:is|was|were)\s+"
    rf"(?:of\s+)?" + _ADVERB_CHAIN + rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
_IS_AFTER_PRICING_NOUN = re.compile(
    rf"^[`\"'*_]{{0,3}}\s+(?:is|was|were)\s+(?:of\s+)?"
    + _ADVERB_CHAIN + rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
_IS_PRICED_AT = re.compile(
    rf"^[`\"'*_]{{0,3}}\s+(?:is|was|were)\s+priced\s+(?:at|as)\s+"
    + _ADVERB_CHAIN + rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
_EXPECTED_LOSS_OF_NUMBER = re.compile(
    rf"expected\s+loss\s+of\s+" + _ADVERB_CHAIN + rf"\*{{0,2}}({_NUMBER_SHAPE}){_NUMBER_END}",
    re.I,
)
# "assay vs `flag_everything` 351.0" prices the *difference*, not the arm named
# second, and "`check_env` saves 16.0" prices a saving. Neither is a claim about
# that arm's own expected loss, and reading them as one turns every paired
# difference table in docs/RESULTS.md into a false alarm.
_OTHER_HALF = re.compile(r"(?:vs|versus|against|saved|saves|over|than|costing)\W{0,8}$", re.I)
_THE_SAVING = re.compile(r"^[`*\s,]{0,4}(?:saves?|saved)\b", re.I)


def _price_values_with_continuations(text: str, first: str, end: int) -> set[str]:
    """A scalar price plus numbers explicitly presented as alternatives to it.

    ``360.0 or 230.0`` is two price claims, not one correct price with nearby
    noise. A comma, slash, ``or`` or ``and`` joins only when the next token is
    itself numeric. Every continuation is classified independently: a closed
    cardinality or decomposition quantity after ``and`` ends the alternative
    list instead of being confiscated as another price. This is why correct
    prose such as ``scores 360.0 and 150 out of 234 tasks are built`` is inside
    the canonical grammar while ``360.0 and 230.0`` remains two price claims.
    """
    values = {first}
    pos = end
    while True:
        continuation = _PRICE_CONTINUATION.match(text[pos:])
        if not continuation:
            return values
        number_end = pos + continuation.end()
        if _closed_nonprice_quantity_after(text, number_end):
            return values
        values.add(continuation.group(1))
        pos = number_end


_COUNT_UNIT_AFTER_NUMBER = re.compile(
    r"^\s*(?:(?:tasks?|packages?|samples?|environments?|findings?|labels?|"
    r"workers?|gb|mb)\b|%)",
    re.I,
)
# Count syntax separated from the unit by a quantifier or participial adjective:
# ``150 of 234 tasks``, ``150 of the 234 tasks``, ``150 out of 234
# tasks``, ``150 out of the 234 tasks`` and ``the 150 built tasks`` are
# cardinalities of the run, not
# expected-loss prices. This is deliberately closed to the count units above
# rather than a general semantic noun-phrase classifier.
_COUNT_COMPLEMENT_AFTER_NUMBER = re.compile(
    r"^\s*(?:(?:of(?:\s+the)?|out\s+of(?:\s+the)?)\s+\d+\s+"
    r"(?:tasks?|packages?|samples?|environments?|findings?|labels?)\b|"
    r"(?:built|admitted|labelled|labeled|completed|missing|skipped)\s+"
    r"(?:tasks?|packages?|samples?|environments?|findings?|labels?)\b)",
    re.I,
)
# Part-whole decomposition quantities are likewise closed forms, not a semantic
# judgment. ``64.0 of that/this/the margin`` is the decomposition quantity
# itself; it is not the expected loss of the arm whose sentence introduces it.
_DECOMPOSITION_COMPLEMENT_AFTER_NUMBER = re.compile(
    r"^\s*of\s+(?:that|this|the)\s+"
    r"(?:margin|saving|difference|decomposition)\b",
    re.I,
)


def _closed_nonprice_quantity_after(text: str, end: int) -> bool:
    return bool(
        _COUNT_UNIT_AFTER_NUMBER.match(text[end:])
        or _COUNT_COMPLEMENT_AFTER_NUMBER.match(text[end:])
        or _DECOMPOSITION_COMPLEMENT_AFTER_NUMBER.match(text[end:])
    )


def _price_values_or_empty(text: str, first: str, end: int) -> set[str]:
    """Price values, empty when the number is explicitly a count instead.

    Hard-wrapped prose makes ``<arm> is`` and the number adjacent even when the
    number's own unit shows it is a count (``is 300 tasks``). Unit-bearing counts
    are not price claims; numbers without such a unit still have to survive the
    narrow price syntax before they are candidates.
    """
    if _closed_nonprice_quantity_after(text, end):
        return set()
    return _price_values_with_continuations(text, first, end)


_SIGNED_NUMBER = r"-?\d{1,5}(?:\.\d+)?"
_CI_SUFFIX_IN_VALUE_CELL = re.compile(
    rf"\s*,?\s*(?:95%\s*CI\s*)?\[\s*{_SIGNED_NUMBER}\s*,\s*{_SIGNED_NUMBER}\s*\]\s*$",
    re.I,
)



# Common numeric-result trigger vocabulary. This list is deliberately wider
# than the accepted canonical price verbs, but it is only a documented subset:
# the fail-closed rule below treats any alphabetic predicate text before an
# otherwise unaccounted loss-shaped number as sufficient trigger text in the
# rebuild frame. These words therefore do not become accepted syntax by being
# listed here. Count, cardinality, part-whole decomposition,
# paired-difference/savings, CI, frequency, and diagnostic-range quantities
# are separately classified and are not price claims.
_UNSUPPORTED_PRICE_TRIGGER = re.compile(
    r"\b(?:is|was|were|has|costs?|loses?|lost|scor(?:e|es|ed)|returns?|"
    r"yields?|produces?|reports?|gives?|shows?|reads?|comes?|lands?|"
    r"measures?|measured|prices?|priced|posts?|posted|records?|recorded|"
    r"registers?|registered|values?|valued|expected\s+loss|loss(?:es)?)\b",
    re.I,
)
_COMPARISON_CONTEXT = re.compile(
    r"\b(?:saves?|saved|saving|margin|over|against|vs|versus|than|costing)\b",
    re.I,
)


def _canonical_price_hit(segment: str, hit: re.Match) -> bool:
    """Whether this numeric occurrence is itself inside the arm-price grammar.

    Equality with an accepted value is not enough: repeating the correct number
    in an unrecognized predicate must still fail closed. The test therefore
    re-runs the anchored predicate grammar against the exact text before this
    occurrence. Numeric alternatives are stripped one at a time, and bounded
    same-subject coordination is tested at the suffix after each connector.
    """

    def predicate_prefix_is_canonical(prefix: str) -> bool:
        if re.search(
            rf"\bexpected\s+loss\s+of\s+{_ADVERB_CHAIN}$",
            prefix,
            re.I,
        ):
            return True
        probe = prefix + "0"
        for pattern in (
            _DIRECT_PRICE,
            _COST_VERB_PRICE,
            _MEASUREMENT_VERB_PRICE,
            _MEASUREMENT_PRESENT_VERB_PRICE,
            _EXPLICIT_IS_PRICE,
            _IS_AFTER_PRICING_NOUN,
            _IS_PRICED_AT,
        ):
            match = pattern.match(probe)
            if match and match.end() == len(probe):
                return True
        return False

    def canonical_from(prefix: str) -> bool:
        base = prefix
        # In a short arm-labelled table row the numeric occurrence is the
        # immediate value cell. The row label may contain ordinary words
        # (``control`` in the control rows); the pipe structure, not those
        # words, is the canonical price syntax.
        if base.count("|") == 1 and re.search(r"\|\s*$", base):
            return True
        if base and re.match(r"[A-Za-z0-9]", base[0]):
            base = " " + base
        while True:
            if predicate_prefix_is_canonical(base):
                return True
            # For a continuation hit, the prefix ends with the preceding numeric
            # alternative and its comma/slash/or/and connector. Remove exactly
            # one such closed alternative tail and retest the predicate prefix.
            alternative = re.search(
                rf"{_NUMBER_SHAPE}\s*(?:[,/]\s*|\s+(?:or|and)\s+){_ADVERB_CHAIN}$",
                base,
                re.I,
            )
            if not alternative:
                return False
            base = base[: alternative.start()]

    prefix = segment[: hit.start()]
    if canonical_from(prefix):
        return True
    for coordination in _SAME_SUBJECT_PRICE_COORDINATION.finditer(prefix):
        if canonical_from(prefix[coordination.end() :]):
            return True
    return False


def _unsupported_arm_price_prose_on(
    line: str,
    arm_res: dict,
    frame: str,
    claims: dict[str, set[str]],
    corpus_losses: dict[str, float],
    rebuild_losses: dict[str, float],
    line_prefix: str = "",
) -> list[str]:
    """Fail closed on noncanonical arm-first numeric price prose.

    The detector is intentionally clause-local. It looks only after an explicit
    arm mention, stops at the next arm mention or sentence end, considers only
    numbers loss-shaped for that arm's frame, and treats any alphabetic
    predicate text between the arm and the number as trigger text. A number
    already accepted by the canonical parser, or explicitly classified as a
    count/decomposition/comparison/CI/frequency quantity, is accounted for
    and therefore not unsupported.
    """
    if frame != "rebuild":
        return []
    low = line.lower()
    unsupported: list[str] = []
    for arm, rx in arm_res.items():
        for mention in rx.finditer(low):
            after_start = mention.end()
            sentence_end = _PRICE_SENTENCE_END.search(low, after_start)
            stop = sentence_end.start() if sentence_end else len(low)
            later_arms = [
                other_match.start()
                for other_arm, other_rx in arm_res.items()
                for other_match in other_rx.finditer(low, after_start)
                if other_match.start() < stop
            ]
            if later_arms:
                stop = min(stop, min(later_arms))
            segment = low[after_start:stop]
            prefixed = line_prefix.lower() + low
            absolute_start = len(line_prefix) + mention.start()
            before_arm = prefixed[max(0, absolute_start - 90) : absolute_start]
            named_comparator_context = bool(
                re.search(
                    r"(?:saving|margin|interval)\s+over\s*[`*_]{0,3}$",
                    before_arm,
                    re.I,
                )
            )
            accepted = claims.get(arm, set())
            small_arm = (
                frame == "corpus" and arm in corpus_losses and abs(corpus_losses[arm]) < 100
            ) or (
                frame == "rebuild"
                and rebuild_losses.get("assay_rebuild" if arm == "assay" else arm, 100) < 100
            )
            bad_numbers: list[str] = []
            for hit in _LOSS.finditer(segment):
                number = hit.group(1)
                if number in accepted and _canonical_price_hit(segment, hit):
                    continue
                if not ("." in number or len(number) >= 3 or (small_arm and len(number) == 2)):
                    continue
                if named_comparator_context or _COMPARISON_CONTEXT.search(before_arm):
                    continue
                if _closed_nonprice_quantity_after(segment, hit.end()):
                    continue
                if re.match(r"\s*x\s*\d+\b", segment[hit.end() :], re.I):
                    continue
                before_number = segment[: hit.start()]
                if _COMPARISON_CONTEXT.search(before_number):
                    continue
                if re.search(r"\[[^\]]*$", before_number):
                    continue
                if re.search(r"\b\d+\s*$", before_number):
                    # A version or ordinal chain is not loss-shaped prose even
                    # when a nearby verb appears in the trigger vocabulary.
                    continue
                # In the rebuild frame the fail-closed trigger is syntactic,
                # not semantic: any alphabetic predicate text before an
                # otherwise unaccounted loss-shaped number is enough. The
                # explicit trigger vocabulary above is therefore a documented
                # subset of common price verbs, not a whitelist a synonym can
                # slip behind.
                if _UNSUPPORTED_PRICE_TRIGGER.search(before_number) or re.search(r"[A-Za-z]", before_number):
                    bad_numbers.append(number)
            for number in sorted(set(bad_numbers)):
                unsupported.append(
                    f"unsupported noncanonical numeric price prose for {arm}: {number}"
                )
    return unsupported


def _arm_price_candidates_on(
    line: str, context: str, arm_res: dict, frame: str = "corpus"
) -> dict[str, set[str]]:
    """Loss-shaped numbers syntactically attached to each arm on this line.

    The gate's unit is the price claim, not the line. That distinction matters:
    one correct number elsewhere on a line must not launder a wrong number in
    ``<arm> 230.0 or 360.0``, while a confidence interval or a savings figure in
    another cell remains outside the arm's own loss claim.
    """
    low, ctx = line.lower(), context.lower()
    offset = len(ctx) - len(low)
    claims: dict[str, set[str]] = {}

    def add(arm: str, values: set[str]) -> None:
        if values:
            claims.setdefault(arm, set()).update(values)

    def its_own(m: "re.Match[str]") -> bool:
        before = ctx[max(0, offset + m.start() - 20) : offset + m.start()]
        return not _OTHER_HALF.search(before) and not _THE_SAVING.match(low[m.end() :])

    cells = [c.strip() for c in line.split("|")] if line.lstrip().startswith("|") else []
    # A table row whose first cell is a short label naming one arm is that arm's
    # row. The length cap is load-bearing: `docs/ARCHITECTURE.md` has a review
    # table whose first cell is a paragraph that happens to say "Assay". A row
    # labelled "Saving over <arm>" prices the paired difference, not the arm;
    # the round-10 union pool hid that distinction because the savings figures
    # themselves were accepted as losses.
    first_cell = cells[1].lower() if len(cells) > 1 else ""
    is_difference_row = bool(re.search(r"\b(?:saving|saves|saved|over|against|vs)\b", first_cell))
    if len(cells) >= 3 and len(cells[1]) <= 80 and not is_difference_row:
        value_cell = _CI_SUFFIX_IN_VALUE_CELL.sub("", cells[2].lower())
        # One canonical aggregate row is admitted in the rebuild report:
        # ``Loss (`research-run`) | check <n>, `arm` <n>, ...``. Each entry is
        # an exact ``label<number>`` pair in the second cell; this is not a
        # free-form scan for numbers elsewhere in the row. ``check`` is the
        # published prose label for the arm under test, ``assay``.
        if re.match(r"loss\s*\(", first_cell):
            for arm in arm_res:
                for entry in re.finditer(
                    rf"(?<![a-z_]){re.escape(arm)}`?\s+({_NUMBER_SHAPE}){_NUMBER_END}",
                    value_cell,
                    re.I,
                ):
                    add(arm, {entry.group(1)})
            for entry in re.finditer(
                rf"(?<![a-z_])check`?\s+({_NUMBER_SHAPE}){_NUMBER_END}",
                value_cell,
                re.I,
            ):
                add("assay", {entry.group(1)})
        row_arms = [arm for arm, rx in arm_res.items() if rx.search(first_cell)]
        for arm in row_arms:
            if any(other != arm and arm in other and other in row_arms for other in row_arms):
                continue
            add(
                arm,
                {
                    m.group(1)
                    for m in _LOSS.finditer(value_cell)
                    if not (
                        arm == "assay+auditor"
                        and re.match(r"\s*x\s*\d+\b", value_cell[m.end() :], re.I)
                    )
                },
            )

    measurement_price_context = frame == "rebuild" or any(
        marker in ctx
        for marker in (
            "research-run",
            "expected loss",
            "rebuild measurement",
            "r8_rebuild",
            "loss (",
        )
    )
    explicit_rebuild_context = frame == "rebuild" or any(
        marker in ctx for marker in ("r8_rebuild", "rebuild measurement")
    )

    for arm, rx in arm_res.items():
        for m in rx.finditer(low):
            if not its_own(m):
                continue
            after = low[m.end() :]

            # "The expected loss of `arm` is 230.0" puts the pricing noun before
            # the arm, so the after-arm pattern below cannot see why "is" is a
            # price verb. A bare "arm is 57.0" remains ambiguous outside an
            # explicit measurement frame and is not a claim there.
            before = low[max(0, m.start() - 50) : m.start()]
            pricing_noun_before = re.search(
                r'(?:expected\s+)?(?:loss(?:es)?|price(?:s)?|cost(?:s)?)\s+(?:of|for)\s*[`"\'*_]{0,3}$',
                before,
                re.I,
            )

            def add_canonical_price_at(segment: str) -> None:
                """Add values from one canonical price predicate at ``segment``'s start.

                This is the complete arm-price predicate grammar. It is anchored:
                a price verb in the middle of an unrecognized clause is not
                attributed to this arm unless the clause was entered through the
                same-subject coordination scanner below.
                """
                # The grammar is written with the ordinary space that follows an
                # explicit arm subject. Coordinated predicates start exactly at
                # the verb, so supply that same canonical leading separation
                # rather than relaxing every verb pattern into an unanchored one.
                if segment and re.match(r"[A-Za-z0-9]", segment[0]):
                    segment = " " + segment
                direct = _DIRECT_PRICE.match(segment)
                if direct:
                    add(arm, _price_values_or_empty(segment, direct.group(1), direct.end()))

                verb = _COST_VERB_PRICE.match(segment)
                if verb:
                    add(arm, _price_values_or_empty(segment, verb.group(1), verb.end()))

                if measurement_price_context:
                    measured_verb = _MEASUREMENT_VERB_PRICE.match(segment)
                    if measured_verb:
                        add(
                            arm,
                            _price_values_or_empty(segment, measured_verb.group(1), measured_verb.end()),
                        )
                if explicit_rebuild_context:
                    present_verb = _MEASUREMENT_PRESENT_VERB_PRICE.match(segment)
                    if present_verb:
                        add(
                            arm,
                            _price_values_or_empty(segment, present_verb.group(1), present_verb.end()),
                        )

                explicit_is = _EXPLICIT_IS_PRICE.match(segment)
                if explicit_is:
                    add(
                        arm,
                        _price_values_or_empty(segment, explicit_is.group(1), explicit_is.end()),
                    )

                bare_is = _IS_AFTER_PRICING_NOUN.match(segment)
                if (pricing_noun_before or measurement_price_context) and bare_is:
                    add(arm, _price_values_or_empty(segment, bare_is.group(1), bare_is.end()))

                priced_at = _IS_PRICED_AT.match(segment)
                if priced_at:
                    add(arm, _price_values_or_empty(segment, priced_at.group(1), priced_at.end()))

            # Parse the predicate immediately after the explicit subject, then
            # every bounded same-subject coordinated predicate in the same
            # sentence. The coordination scanner does not recognize subjects,
            # pronouns or open-ended clauses: it only re-enters the anchored
            # canonical price grammar after ``,``/``and``, ``and then`` or
            # semicolon ellipsis. Anything else neither attributes a price nor
            # resets the arm's subject implicitly.
            add_canonical_price_at(after)
            sentence_end = _PRICE_SENTENCE_END.search(after)
            sentence_after = after[: sentence_end.start()] if sentence_end else after
            for coordination in _SAME_SUBJECT_PRICE_COORDINATION.finditer(sentence_after):
                segment = after[coordination.end() :]
                # Coordinated same-subject price predicates must contain an
                # explicit canonical verb/copula. A bare ``and <number>`` is
                # not a second subjectless price predicate: it is either a
                # numeric alternative already handled by the first price
                # predicate, a closed count/decomposition quantity, or an
                # independent numeric clause outside this grammar.
                if not re.match(r"\s*[A-Za-z]", segment):
                    continue
                add_canonical_price_at(segment)

    # A sentence that says "expected loss" out loud is quoting one whether or not
    # the number sits against the name: `llms.txt` said "Assay scores an expected
    # loss of 40.0" with six words in between, and nothing caught it. With more
    # than one arm in the sentence the number's owner is ambiguous, so this form
    # is deliberately narrower than the direct and table forms above.
    arms_present = [arm for arm, rx in arm_res.items() if any(its_own(m) for m in rx.finditer(low))]
    if len(arms_present) == 1:
        arm = arms_present[0]
        for expected in _EXPECTED_LOSS_OF_NUMBER.finditer(low):
            add(
                arm,
                _price_values_or_empty(low, expected.group(1), expected.end()),
            )

    # `assay` is a prefix of `assay+auditor`, so a correct row for the agent arm
    # credited the deterministic arm with the agent's number and read as stale.
    # When a line names a longer arm that contains a shorter one, the longer name
    # is the arm being priced -- `| assay+auditor | 43.0 |` is not a claim about
    # `assay`.
    for arm in list(claims):
        if any(other != arm and arm in other and other in claims for other in claims):
            del claims[arm]
    return claims


def _arms_priced_on(line: str, context: str, arm_res: dict) -> set[str]:
    """Arms this line gives a loss to, as opposed to arms it merely names."""
    return set(_arm_price_candidates_on(line, context, arm_res))


_REBUILD_CONTEXT = (
    "r8_rebuild",
    "r8-rebuild",
    "assay.rebuild",
    "rebuild held-out",
    "second held-out run",
)


def _loss_strings(value: float) -> set[str]:
    return {f"{value:.1f}", f"{value:.0f}"}


def _section_measurement_frame(line: str, current: str) -> str:
    """The measurement frame a markdown section is describing.

    The corpus frame is the default. The r8 rebuild measurement has its own
    comparator prices, and mixing them into one accepted pool made a saving or
    the check's own loss indistinguishable from a comparator's loss.
    """
    low = line.lower()
    if not low.startswith("#"):
        return current
    if "second held-out" in low or "r8" in low or "rebuild-determinism" in low:
        return "rebuild"
    return "corpus"


def _line_measurement_frame(line: str, context: str, section_frame: str) -> str:
    text = f"{context} {line}".lower()
    if any(marker in text for marker in _REBUILD_CONTEXT):
        return "rebuild"
    return section_frame


def _measurement_frame_state(
    line: str, context: str, section_frame: str, current_frame: str
) -> str:
    """Frame state carried across the wrapped lines of one markdown paragraph.

    README evidence paragraphs are hard-wrapped, so the words identifying the
    rebuild measurement can be several lines before the price. A blank line or a
    new heading returns the state to the section's frame; within a paragraph the
    last explicit measurement frame remains in force.
    """
    if not line.strip():
        return section_frame
    if _line_measurement_frame(line, context, section_frame) == "rebuild":
        return "rebuild"
    return current_frame


def _measured_loss_strings(
    priced: set[str], frame: str, corpus_losses: dict[str, float], rebuild_losses: dict[str, float]
) -> set[str]:
    """Measured losses for exactly these arms in exactly this frame.

    `results/r8_rebuild/score.json` calls the checked arm `assay_rebuild` where
    prose normally calls it Assay or the check. Savings are deliberately absent:
    230.0 and 59.0 are paired differences, not the price of either comparator.
    """
    measured: set[str] = set()
    for arm in priced:
        if frame == "rebuild":
            key = "assay_rebuild" if arm == "assay" else arm
            if key in rebuild_losses:
                measured |= _loss_strings(rebuild_losses[key])
        elif arm in corpus_losses:
            measured |= _loss_strings(corpus_losses[arm])
    return measured


_R8_COMPARATORS = r"(flag_nothing|flag_nondeterminism_everywhere)"
_R8_SAVING_ROW = re.compile(
    rf"\|\s*saving\s+over\s+`?{_R8_COMPARATORS}`?\s*\|\s*"
    rf"({_SIGNED_NUMBER})\s*,\s*95%\s*CI\s*"
    rf"\[\s*({_SIGNED_NUMBER})\s*,\s*({_SIGNED_NUMBER})\s*\]",
    re.I,
)
_R8_SAVES_OVER = re.compile(
    rf"\b(?:saves|saved)\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})\s+over\s+`?{_R8_COMPARATORS}`?",
    re.I,
)
_R8_SAVING_OVER = re.compile(
    rf"\bsaving\s+over\s+`?{_R8_COMPARATORS}`?(?:\s+(?:is|was|were))?\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})",
    re.I,
)
_R8_SAVING_OVER_FLOOR = re.compile(
    rf"\bsaving\s+over\s+the\s+floor\s+is\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})",
    re.I,
)
_R8_LOSES_TO_FLOOR = re.compile(
    rf"\bloses\s+to\s+(?:that\s+floor|the\s+floor|it)\s+by\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})",
    re.I,
)
_R8_WORSE_THAN_FLOOR = re.compile(
    rf"\bworse\s+than\s+(?:that\s+floor|the\s+floor|it)\s+by\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})",
    re.I,
)
_R8_MARGIN_OVER = re.compile(
    rf"\bmargin\s+over\s+`?{_R8_COMPARATORS}`?(?:\s+(?:is|was|were)|\s+of)?\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})",
    re.I,
)
_R8_MARGIN_OF_OVER = re.compile(
    rf"\bmargin\s+of\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})\s+over\s+`?{_R8_COMPARATORS}`?",
    re.I,
)
_R8_AND_NUMBER_OVER = re.compile(
    rf"\band\s+(?:then\s+)?" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})\s+over\s+`?{_R8_COMPARATORS}`?",
    re.I,
)
_R8_UNDER_BENCHMARK_BY = re.compile(
    rf"\bunder\s+`?benchmark-publication`?\s+by\s+" + _ADVERB_CHAIN + rf"({_SIGNED_NUMBER})",
    re.I,
)
_R8_INTERVAL_OVER = re.compile(
    rf"\binterval\s+over\s+`?{_R8_COMPARATORS}`?\s+of\s*"
    rf"\[\s*({_SIGNED_NUMBER})\s*,\s*({_SIGNED_NUMBER})\s*\]",
    re.I,
)
_BRACKETED_PAIR = re.compile(
    rf"\[\s*({_SIGNED_NUMBER})\s*,\s*({_SIGNED_NUMBER})\s*\]",
    re.I,
)
# Closed interval vocabulary. The percentage may be the artifact's ``95%`` or
# spelled-out ``95 percent``/``95-percent``; the artifact's interval type may
# be named with ``bootstrap``; the copula may be present or past tense
# (``is``/``was``). These
# are the whole admitted set -- other interval synonyms and other tense/modal
# forms are outside the syntactic gate.
_CI_INTERVAL_NOUN = r"(?:CI|confidence[-\s]+interval|interval)"
_CI_INTERVAL_MODIFIER = (
    r"(?:(?:95(?:%|\s+percent|-percent)\s+)?(?:bootstrap\s+)?"
    r"|bootstrap\s+95(?:%|\s+percent|-percent)\s+)"
)
_CI_NEXT_SENTENCE_START = re.compile(
    rf"^\s*(?:"
    rf"(?:(?:the|an)\s+)?{_CI_INTERVAL_MODIFIER}{_CI_INTERVAL_NOUN}\s*(?::|\s+(?:is|was))\s*"
    rf"|with\s+(?:(?:a|an)\s+)?{_CI_INTERVAL_MODIFIER}{_CI_INTERVAL_NOUN}\s+of\s*"
    rf")",
    re.I,
)
_CI_LEXICAL_BEFORE_BRACKET = re.compile(
    rf"(?:\bCI\b|confidence[-\s]+interval\b"
    rf"|(?:95(?:%|\s+percent|-percent)\s+(?:bootstrap\s+)?|bootstrap\s+(?:95(?:%|\s+percent|-percent)\s+)?)interval\b"
    rf"|(?:^|\s)(?:the|a|an)\s+interval\b|^\s*interval\b)\s*"
    rf"(?:of|is|was|:)?\s*\(?\s*$",
    re.I,
)
_SENTENCE_BOUNDARY = re.compile(r"(?<!\d)\.(?=\s|$)|\n")
# A coordinated second contrast in the same sentence starts a new claim rather
# than another interval for the first one. The closed punctuation/forms are:
# ``and`` plus an optionally adverbial numeric ``over`` continuation (including
# ``and then``), ``and under``, a semicolon followed by a repeated save/under
# clause, and ``, while the saving/margin/interval ...``. A mere ``with a CI
# of`` continuation is not a boundary.
_CONTRAST_BOUNDARY = re.compile(
    rf"\s+and\s+(?=under\s|(?:then\s+)?{_ADVERB_CHAIN}[-+]?\d+(?:\.\d+)?\s+over\s|"
    rf"the\s+(?:saving|margin|interval)\s|"
    rf"[^.;]{{0,80}}\b(?:saves|saved)\s)"
    rf"|\s*;\s*(?=and\s|under\s|"
    rf"[^.;]{{0,80}}\b(?:saves|saved)\s|"
    rf"the\s+(?:saving|margin|interval)\s)"
    rf"|\s*,?\s+while\s+(?=the\s+(?:saving|margin|interval)\s)",
    re.I,
)


def _sentence_boundary(text: str) -> int:
    match = _SENTENCE_BOUNDARY.search(text)
    return match.start() if match else len(text)


def _bracketed_pairs(segment: str) -> list[tuple[float, float]]:
    """Bracket pairs syntactically associated with the current interval claim.

    A bare bracket is attached to the point only when it is immediate (the
    ordinary ``230.0 [126, 356]`` form) or when the words directly before it are
    the closed CI/interval vocabulary. Further bare brackets are attached only
    when they continue that bracket list with punctuation/``and`` and no new
    clause. This conservative separation is what keeps an independent diagnostic
    range such as ``[0, 1]`` from being confiscated as a CI, while a contiguous
    or explicitly CI-labelled second interval cannot launder a contradiction.
    """
    pairs: list[tuple[float, float]] = []
    previous_end: int | None = None
    for match in _BRACKETED_PAIR.finditer(segment):
        prefix = segment[: match.start()] if previous_end is None else segment[previous_end : match.start()]
        lexical = bool(_CI_LEXICAL_BEFORE_BRACKET.search(prefix))
        if previous_end is None:
            immediate = len(prefix) <= 6 and bool(re.fullmatch(r"[\s,;:()\*]*", prefix))
        else:
            immediate = bool(re.fullmatch(r"[\s,;()\]]*(?:and\s*)?[(\s]*", prefix, re.I))
        if immediate or lexical:
            pairs.append((float(match.group(1)), float(match.group(2))))
            previous_end = match.end()
    return pairs


def _ci_values_after(text: str, end: int) -> list[tuple[float, float]] | None:
    """Explicit interval candidates attached to a savings point.

    The gate is deliberately syntactic. In the same sentence it collects only
    brackets associated by the immediate/lexical rule above, stopping before a
    contrast boundary so a second contrast is scanned as its own claim. It then
    follows every consecutive following sentence that introduces itself with the
    closed CI vocabulary, with no intervening non-CI sentence or new point. All
    such pairs are returned, not just the first, so a correct first interval
    cannot launder a second contradictory one.
    """
    tail = text[end:]
    first_stop = _sentence_boundary(tail)
    first_sentence = tail[:first_stop]
    contrast = _CONTRAST_BOUNDARY.search(first_sentence)
    if contrast:
        first_sentence = first_sentence[: contrast.start()]
    values = _bracketed_pairs(first_sentence[:180])

    pos = first_stop + 1 if first_stop < len(tail) else len(tail)
    while pos < len(tail):
        rest = tail[pos:]
        stop = _sentence_boundary(rest)
        sentence = rest[:stop]
        if not _CI_NEXT_SENTENCE_START.match(sentence):
            break
        values.extend(_bracketed_pairs(sentence[:180]))
        if stop >= len(rest):
            break
        pos += stop + 1

    deduped: list[tuple[float, float]] = []
    for value in values:
        if value not in deduped:
            deduped.append(value)
    return deduped or None


def _ci_immediately_after(text: str, end: int) -> tuple[float, float] | None:
    values = _ci_values_after(text, end)
    return values[0] if values else None

def _same_reported_number(written: float, measured: float) -> bool:
    """Whether a prose rendering can be the artifact's number.

    The r8 prose prints integral endpoints as integers and prints 182.05 as 182;
    this is publication rounding/truncation, not a licence to drift. The half of
    the last reported digit here is therefore five hundredths, not a semantic
    tolerance wide enough to launder a different point estimate.
    """
    return abs(written - measured) <= 0.051


def _rebuild_blocks(text: str) -> list[tuple[int, str]]:
    """Hard-wrap-aware rebuild-frame blocks from one markdown document."""
    blocks: list[tuple[int, str]] = []
    current: list[str] = []
    start_line = 0
    previous = ""
    section_frame = "corpus"
    local_frame = "corpus"

    def flush() -> None:
        nonlocal current, start_line
        if current:
            blocks.append((start_line, " ".join(current)))
            current = []

    for number, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if low.startswith("#") and ("historical" in low or "superseded" in low):
            break
        section_frame = _section_measurement_frame(line, section_frame)
        if low.startswith("#"):
            local_frame = section_frame
        context, previous = f"{previous} {line}", line
        local_frame = _measurement_frame_state(line, context, section_frame, local_frame)
        if local_frame == "rebuild" and line.strip() and not low.startswith("#"):
            if not current:
                start_line = number
            current.append(line.strip())
        else:
            flush()
    flush()
    return blocks


_R8_KIND_SENTENCE_END = re.compile(r"[.!?][*_`]*(?=\s|$)")


def _sentence_scope(text: str, start: int) -> str:
    """The marker-governing prefix before ``start`` in a flattened block.

    A stratum marker governs only forward within its own clause: it must occur
    after the most recent sentence boundary or semicolon and before the savings
    predicate. A prior cross-reference sentence, and a later cost-profile clause
    in the same compound sentence, therefore cannot reclassify a primary
    endpoint claim.
    """
    left = 0
    for boundary in _R8_KIND_SENTENCE_END.finditer(text, 0, start):
        left = boundary.end()
    semicolon = text.rfind(";", 0, start)
    if semicolon >= left:
        left = semicolon + 1
    return text[left:start].lower()


def _r8_claim_kind(block: str, start: int) -> str:
    """The r8 stratum named in the same sentence as a savings claim.

    The admitted markers are exact and closed: ``never-built``/``never built``
    or ``101 tasks`` for the never-built stratum; ``150 that built`` or
    ``admitted-only`` for the admitted-only analysis; and
    ``production-training`` for that cost profile. No character-window
    lookbehind, backward attachment, or cross-clause attachment is used.
    """
    scope = _sentence_scope(block, start)
    if re.search(r"never[-\s]+built", scope) or "101 tasks" in scope:
        return "never_built"
    if "150 that built" in scope or "admitted-only" in scope:
        return "admitted_only"
    if "production-training" in scope:
        return "production_training"
    return "primary"



_R8_COMPARISON_TRIGGER = re.compile(
    r"\b(?:saves?|saved|saving|margin|interval|gap|difference|delta|benefit|"
    r"advantage|improvement|reduction|loses?|lost|worse|under)\b",
    re.I,
)
_R8_CANONICAL_PATTERNS = (
    "_R8_SAVING_ROW",
    "_R8_SAVES_OVER",
    "_R8_SAVING_OVER",
    "_R8_SAVING_OVER_FLOOR",
    "_R8_LOSES_TO_FLOOR",
    "_R8_WORSE_THAN_FLOOR",
    "_R8_MARGIN_OVER",
    "_R8_MARGIN_OF_OVER",
    "_R8_AND_NUMBER_OVER",
    "_R8_UNDER_BENCHMARK_BY",
    "_R8_INTERVAL_OVER",
)



_CANONICAL_SAVE_VERB_PREFIX = re.compile(
    rf"(?:(?:the\s+check|it|assay)\s+(?:then\s+)?{_ADVERB_CHAIN}|"
    rf"[.!?;]\s*|\band\s+)$",
    re.I,
)


def _canonical_r8_span(pattern_name: str, block: str, match: re.Match) -> bool:
    """Whether a regex match is inside the exact clause shape documented.

    ``_R8_SAVES_OVER`` is deliberately a value-extraction regex, not the whole
    clause grammar. This prefix check is the clause boundary: a repeated save
    verb may be subjectless only after a sentence/semicolon/``and`` boundary,
    or follow exactly ``it``/``the check``/``assay`` plus optional ``then``
    and the bounded adverb chain. Other preverbs are unsupported prose rather
    than canonical claims.
    """
    if pattern_name == "_R8_SAVES_OVER":
        return bool(_CANONICAL_SAVE_VERB_PREFIX.search(block[: match.start()]))
    if pattern_name in {
        "_R8_SAVING_OVER",
        "_R8_MARGIN_OVER",
        "_R8_MARGIN_OF_OVER",
        "_R8_INTERVAL_OVER",
        "_R8_SAVING_OVER_FLOOR",
    }:
        # Noun templates may be sentence-initial, follow contrast punctuation,
        # or carry exactly a short article. They may not be embedded in a
        # larger noun phrase: ``percentile interval over`` and ``gross margin
        # over`` are therefore unsupported rather than canonical interval or
        # margin claims.
        return bool(
            re.search(
                r"(?:^|[.!?;]\s*|\band\s+|\bwhile\s+|\|\s*|\b(?:the|a|an)\s+)$",
                block[: match.start()],
                re.I,
            )
        )
    return True


def _r8_canonical_spans(block: str) -> list[tuple[int, int]]:
    """Spans matched by the enumerated r8 paired-difference templates."""
    spans: list[tuple[int, int]] = []
    for name in _R8_CANONICAL_PATTERNS:
        pattern = globals()[name]
        spans.extend(
            (match.start(), match.end())
            for match in pattern.finditer(block)
            if _canonical_r8_span(name, block, match)
        )
    return spans


def _unsupported_r8_pairwise_prose(block: str) -> list[str]:
    """Fail closed on noncanonical numeric comparator prose in a rebuild block.

    A comparator mention is unsupported when its bounded clause window
    contains a loss-shaped number and alphabetic predicate text, but the
    mention is neither inside one of the enumerated canonical template spans
    nor in explicit loss/cost wording owned by the arm-price gate. This is a
    structural fail-closed rule rather than synonym recognition: numbers with
    no nearby comparator are outside this gate's claim surface (counts,
    labels, versions, power values and effort figures), while a
    comparison-shaped number may not survive merely by using an unlisted
    synonym or an unrecognized clause shape.
    """
    spans = _r8_canonical_spans(block)
    # The pairwise surface must not confiscate ordinary arm measurements merely
    # because the arm happens to be a comparator. Account for those numbers
    # structurally with the arm-price grammar before deciding that a clause
    # without comparison vocabulary is unsupported comparison prose.
    probe_arm_res = {
        arm: re.compile(rf"(?<![a-z_]){re.escape(arm)}`?(?![a-z_])", re.I)
        for arm in ("flag_nothing", "flag_nondeterminism_everywhere")
    }
    probe_claims = _arm_price_candidates_on(block, block, probe_arm_res, "rebuild")
    unsupported: list[str] = []
    for comp in re.finditer(_R8_COMPARATORS, block, re.I):
        if any(start <= comp.start() and comp.end() <= end for start, end in spans):
            continue
        sentence_start = 0
        for boundary in _R8_KIND_SENTENCE_END.finditer(block, 0, comp.start()):
            sentence_start = boundary.end()
        end_match = _R8_KIND_SENTENCE_END.search(block, comp.end())
        sentence_end = end_match.end() if end_match else len(block)
        # The unsupported-prose test is bounded to a 100-character clause
        # window around the comparator. It deliberately does not confiscate
        # counts or measurements elsewhere in a long flattened markdown block.
        local_start = max(sentence_start, comp.start() - 100)
        local_end = min(sentence_end, comp.end() + 100)
        sentence = block[local_start:local_end]
        # Flattened table rows are cells, not one long clause. When the
        # comparator is inside a pipe-delimited cell, only that cell can supply
        # comparison trigger vocabulary; a later ``Saving over`` row cannot
        # reach backward into the preceding loss row.
        left_pipe = block.rfind("|", 0, comp.start())
        right_pipe = block.find("|", comp.end())
        if left_pipe != -1 and right_pipe != -1 and comp.start() - left_pipe <= 100 and right_pipe - comp.end() <= 100:
            sentence = block[left_pipe + 1 : right_pipe]
        # Loss/cost wording is the arm-price gate's surface, not a paired
        # difference. Everything else with alphabetic clause text and a
        # loss-shaped number near the comparator is treated as comparison-
        # shaped in the rebuild frame and must use a canonical span.
        loss_row_context = bool(
            re.search(
                r"\|\s*loss\s*\(",
                block[max(0, comp.start() - 160) : comp.start()],
                re.I,
            )
        )
        numeric_hits = [
            m for m in _LOSS.finditer(sentence)
            if "." in m.group(1) or len(m.group(1)) >= 3
        ]
        comparator_arm = comp.group(1).lower()
        accepted_numbers = probe_claims.get(comparator_arm, set())

        def arm_measurement_accounted() -> bool:
            return all(
                hit.group(1) in accepted_numbers
                or _closed_nonprice_quantity_after(sentence, hit.end())
                for hit in numeric_hits
            )

        if numeric_hits and arm_measurement_accounted():
            # Count and part-whole decomposition vocabulary may itself contain
            # the noun ``margin``. When every loss-shaped number in the clause
            # is already accounted for as the arm's canonical measurement or a
            # closed count/decomposition quantity, there is no comparator claim
            # left for this scanner to own.
            continue
        if not _R8_COMPARISON_TRIGGER.search(sentence) and (
            loss_row_context
            or re.search(r"\b(?:loss(?:es)?|costs?|priced?)\b", sentence, re.I)
        ):
            continue
        numbers = [m.group(1) for m in numeric_hits]
        if numbers:
            unsupported.append(
                f"unsupported noncanonical r8 comparison prose involving {comp.group(1)}: "
                + ",".join(sorted(set(numbers)))
            )
    # An interval noun is part of the comparison claim surface even when its
    # modifier is outside the accepted CI vocabulary. A small diagnostic range
    # such as [0, 1] remains non-loss prose, but a loss-shaped bracket attached
    # to an unrecognized interval construction after comparison wording fails
    # closed instead of laundering a CI lookalike through a synonym.
    canonical_spans = _r8_canonical_spans(block)
    for interval_word in re.finditer(r"\binterval\b", block, re.I):
        if any(start <= interval_word.start() and interval_word.end() <= end for start, end in canonical_spans):
            continue
        sentence_start = 0
        for boundary in _R8_KIND_SENTENCE_END.finditer(block, 0, interval_word.start()):
            sentence_start = boundary.end()
        end_match = _R8_KIND_SENTENCE_END.search(block, interval_word.end())
        sentence_end = end_match.end() if end_match else len(block)
        sentence = block[sentence_start:sentence_end]
        bracket = _BRACKETED_PAIR.search(sentence, interval_word.start() - sentence_start)
        if not bracket:
            continue
        prefix = sentence[: bracket.start()]
        if _CI_LEXICAL_BEFORE_BRACKET.search(prefix):
            continue
        values = [float(bracket.group(1)), float(bracket.group(2))]
        if not any(abs(value) >= 100 or not float(value).is_integer() for value in values):
            continue
        prior = block[max(0, sentence_start - 180) : sentence_start]
        if _R8_COMPARISON_TRIGGER.search(prior) or _r8_canonical_spans(prior):
            detail = (
                "unsupported noncanonical interval prose after an r8 comparison: "
                f"[{bracket.group(1)}, {bracket.group(2)}]"
            )
            if detail not in unsupported:
                unsupported.append(detail)
    return unsupported


def _r8_expected_saving(score: dict, kind: str, comparator: str) -> dict:
    if kind == "admitted_only":
        return score["admitted_only"]["profiles"]["research-run"]["assay_saved_vs"][comparator]
    if kind == "never_built":
        return score["strata"]["U"]["profiles"]["research-run"]["assay_saved_vs"][comparator]
    if kind == "production_training":
        return score["intention_to_audit"]["profiles"]["production-training"]["assay_saved_vs"][comparator]
    if kind == "benchmark_publication":
        return score["intention_to_audit"]["profiles"]["benchmark-publication"]["assay_saved_vs"][comparator]
    return score["primary_endpoint"]["assay_saved_vs"][comparator]


def _r8_savings_failures(doc_texts: dict[str, str], score: dict) -> list[str]:
    """Validate r8 paired-difference prose as paired differences.

    Savings are deliberately not arm losses. This scanner is the replacement
    semantic gate for rows and sentences the arm-pricing gate excludes: the point
    and interval must be the ones in `results/r8_rebuild/score.json` for the
    comparator and stratum the prose names.
    """
    failures: list[str] = []
    seen: set[tuple[str, str, float | None, tuple[tuple[float, float], ...] | None, str]] = set()

    def add_claim(
        doc: str,
        line: int,
        block: str,
        start: int,
        comparator: str,
        point: float | None,
        ci: tuple[float, float] | list[tuple[float, float]] | None,
        kind: str | None = None,
    ) -> None:
        kind = kind or _r8_claim_kind(block, start)
        ci_values: list[tuple[float, float]] = []
        if ci is not None:
            if isinstance(ci, tuple):
                ci_values = [ci]
            else:
                ci_values = list(ci)
        ci_key = tuple(ci_values) if ci_values else None
        key = (doc, comparator, point, ci_key, kind)
        if key in seen:
            return
        seen.add(key)
        expected = _r8_expected_saving(score, kind, comparator)
        wrong: list[str] = []
        if point is not None and not _same_reported_number(point, float(expected["point"])):
            wrong.append(f"point {point:g}, artifact {float(expected['point']):g}")
        for lo, hi in ci_values:
            elo, ehi = (float(x) for x in expected["ci95"])
            if not _same_reported_number(lo, elo) or not _same_reported_number(hi, ehi):
                wrong.append(f"CI [{lo:g}, {hi:g}], artifact [{elo:g}, {ehi:g}]")
        if wrong:
            failures.append(
                f"{doc}:{line}: r8 saving over {comparator} in {kind} has "
                + "; ".join(wrong)
                + f"  --  {block[:110]}"
            )

    for doc in LIVE_DOCS:
        text = doc_texts.get(doc)
        if text is None:
            continue
        for line, block in _rebuild_blocks(text):
            for detail in _unsupported_r8_pairwise_prose(block):
                failures.append(f"{doc}:{line}: {detail}  --  {block[:110]}")
            for match in _R8_SAVING_ROW.finditer(block):
                add_claim(
                    doc, line, block, match.start(), match.group(1),
                    float(match.group(2)), (float(match.group(3)), float(match.group(4))),
                    "primary",
                )
            for match in _R8_SAVES_OVER.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), match.group(2), float(match.group(1)), ci
                )
            for match in _R8_SAVING_OVER.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), match.group(1), float(match.group(2)), ci
                )
            for match in _R8_SAVING_OVER_FLOOR.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), "flag_nondeterminism_everywhere",
                    float(match.group(1)), ci,
                )
            for match in _R8_LOSES_TO_FLOOR.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), "flag_nondeterminism_everywhere",
                    -float(match.group(1)), ci,
                )
            for match in _R8_WORSE_THAN_FLOOR.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), "flag_nondeterminism_everywhere",
                    -float(match.group(1)), ci,
                )
            for match in _R8_MARGIN_OVER.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), match.group(1), float(match.group(2)), ci
                )
            for match in _R8_MARGIN_OF_OVER.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), match.group(2), float(match.group(1)), ci
                )
            for match in _R8_AND_NUMBER_OVER.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), match.group(2), float(match.group(1)), ci
                )
            for match in _R8_UNDER_BENCHMARK_BY.finditer(block):
                ci = _ci_values_after(block, match.end())
                add_claim(
                    doc, line, block, match.start(), "flag_nondeterminism_everywhere",
                    -float(match.group(1)), ci, "benchmark_publication",
                )
            for match in _R8_INTERVAL_OVER.finditer(block):
                add_claim(
                    doc, line, block, match.start(), match.group(1), None,
                    (float(match.group(2)), float(match.group(3))),
                )
    return failures


def _r8_required_savings_presence_failures(doc_texts: dict[str, str]) -> list[str]:
    """Require each registered r8 secondary saving claim in `docs/RESULTS.md`.

    Value validation alone is vacuous when a claim is deleted. These presence
    checks are therefore tied both to the claim's stratum and to the document
    that makes it: a matching figure in the README cannot launder the deletion
    of the detailed RESULTS claim, and one stratum cannot launder another.
    """
    text = doc_texts.get("docs/RESULTS.md")
    if text is None:
        return ["docs/RESULTS.md is missing, so the r8 savings claims are absent"]
    blocks = [block for _, block in _rebuild_blocks(text)]
    failures: list[str] = []

    def require(present: bool, label: str) -> None:
        if not present:
            failures.append(f"docs/RESULTS.md: required r8 savings claim missing: {label}")

    for comparator in ("flag_nothing", "flag_nondeterminism_everywhere"):
        require(
            any(
                match.group(1) == comparator
                for block in blocks
                for match in _R8_SAVING_ROW.finditer(block)
            ),
            f"primary saving row over {comparator}",
        )

    def kind_matches(pattern: re.Pattern, kind: str, marker: str) -> bool:
        return any(
            marker in block.lower()
            and _r8_claim_kind(block, match.start()) == kind
            for block in blocks
            for match in pattern.finditer(block)
        )

    floor_limit_marker = "the floor is not beaten"
    require(
        kind_matches(_R8_LOSES_TO_FLOOR, "production_training", floor_limit_marker)
        or kind_matches(_R8_WORSE_THAN_FLOOR, "production_training", floor_limit_marker),
        "production-training loss against the nondeterminism floor",
    )
    require(
        any(
            floor_limit_marker in block.lower() and _R8_UNDER_BENCHMARK_BY.search(block)
            for block in blocks
        ),
        "benchmark-publication loss against the nondeterminism floor",
    )
    require(
        kind_matches(_R8_SAVING_OVER_FLOOR, "admitted_only", "admission is 64%"),
        "admitted-only saving over the nondeterminism floor",
    )
    never_built_marker = "the never-built stratum is small"
    never_built_point = any(
        never_built_marker in block.lower()
        and match.group(1) == "flag_nothing"
        and _r8_claim_kind(block, match.start()) == "never_built"
        for block in blocks
        for match in _R8_SAVING_OVER.finditer(block)
    )
    never_built_interval = any(
        never_built_marker in block.lower()
        and match.group(1) == "flag_nothing"
        and _r8_claim_kind(block, match.start()) == "never_built"
        for block in blocks
        for match in _R8_INTERVAL_OVER.finditer(block)
    )
    require(
        never_built_point or never_built_interval,
        "never-built secondary saving or interval over flag_nothing",
    )
    return failures


_FREQUENCY_VALUE = re.compile(
    rf"(?<![\w.-])({_NUMBER_SHAPE}){_NUMBER_END}\s*x\s*(\d+)\b",
    re.I,
)


def _auditor_frequency_distribution_failures(
    doc_texts: dict[str, str], reliability: dict
) -> tuple[list[str], int]:
    """Check ``43.0 x4``-style auditor rows against the repeated-run artifact.

    Frequency notation is not an expected-loss price, so the arm-pricing parser
    leaves it out. This artifact-backed multiset check is the replacement gate
    for that excluded notation; without it a wrong frequency row could hide
    behind the correct one-draw value elsewhere in the row.
    """
    expected = Counter(
        float(v) for v in reliability["auditor_arm"]["expected_loss"]["values"]
    )
    failures: list[str] = []
    rows = 0
    for doc in LIVE_DOCS:
        text = doc_texts.get(doc)
        if text is None:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if not line.lstrip().startswith("|") or "assay+auditor" not in line.lower():
                continue
            cells = [c.strip() for c in line.split("|")]
            if len(cells) < 3 or "assay+auditor" not in cells[1].lower():
                continue
            entries = _FREQUENCY_VALUE.findall(cells[2].lower())
            if not entries:
                continue
            rows += 1
            observed = Counter()
            for value, count in entries:
                observed[float(value)] += int(count)
            if observed != expected:
                failures.append(
                    f"{doc}:{number}: auditor frequency row is {dict(observed)}; "
                    f"gate_reliability.json records {dict(expected)}  --  {line.strip()[:90]}"
                )
    return failures, rows


def _arm_regexes(corpus_losses: dict[str, float], rebuild_losses: dict[str, float]) -> dict:
    """Compile arm-name patterns once for the pricing scan."""
    arm_names = set(corpus_losses) | set(rebuild_losses)
    arm_res = {a: re.compile(rf"(?<![a-z_]){re.escape(a)}(?![a-z_])") for a in arm_names}
    # Prose calls the arm under test "Assay", which is also the tool's own name.
    arm_res["assay"] = re.compile(r"(?<![a-z_])assay(?![a-z_]|\.[A-Za-z])")
    return arm_res


_PRICE_SYNTAX_AT_LINE_END = re.compile(
    r"(?:costs?|loses|lost|scored|returned|yielded|produced|reported|gave|showed|read|"
    r"scores|returns|yields|produces|reports|gives|shows|reads|comes|came|lands|landed|"
    r"measured|is|was|were|priced|a|an|the|expected|loss|losses|price|prices|"
    + _ADVERB_TOKEN +
    r"|priced\s+(?:at|as)|comes\s+in(?:\s+at)?|came\s+in(?:\s+at)?|lands\s+at|landed\s+at|"
    r"expected\s+(?:loss(?:es)?|price(?:s)?|cost(?:s)?)|"
    r"(?:loss(?:es)?|price(?:s)?|cost(?:s)?)\s+(?:of|for))"
    r"\s*[`\"'*_]{0,3}\s*[,;:]?\s*$",
    re.I,
)
_MARKDOWN_BLOCK_START = re.compile(r"^(?:#|\||>|[-*+]\s+|\d+[.)]\s+)")


def _ends_with_arm_name(low: str, arm_res: dict) -> bool:
    """Whether a line ends at an arm name, ignoring markdown quoting."""
    for rx in arm_res.values():
        for match in rx.finditer(low):
            if re.fullmatch(r"[`\"'*_]{0,3}\s*[,;:]?\s*", low[match.end() :]):
                return True
    return False


def _price_hardwrap_join(line: str, following: str, arm_res: dict) -> str | None:
    """Join one markdown hard wrap when pricing syntax genuinely crosses it.

    Markdown prose may break after the arm, after the pricing verb, or before an
    ``or`` alternative. Those breaks do not change the sentence, so the scanner
    cannot treat them as a launder either. The join is deliberately not a
    paragraph-wide rewrite: table rows, headings, new bullets, blank lines and
    unrelated block starts remain separate, which keeps ordinary counts and
    neighbouring prose out of the price parser.
    """
    current = line.strip()
    continuation = following.strip()
    if not current or not continuation:
        return None
    if current.startswith(("#", "|", ">")) or _MARKDOWN_BLOCK_START.match(continuation):
        return None
    low = current.lower()
    ends_numeric = re.search(rf"{_NUMBER_SHAPE}{_NUMBER_END}[`*_\s]*$", low)
    continuation_is_alternative = re.match(r"^(?:or|and)\s", continuation, re.I)
    ends_incomplete_price = bool(_PRICE_SYNTAX_AT_LINE_END.search(low)) or _ends_with_arm_name(low, arm_res)
    if not (ends_incomplete_price or (ends_numeric and continuation_is_alternative)):
        return None
    return current + " " + continuation


def _merge_price_claims(
    claims: dict[str, set[str]], extra: dict[str, set[str]]
) -> dict[str, set[str]]:
    for arm, values in extra.items():
        claims.setdefault(arm, set()).update(values)
    return claims


def _arm_price_failures(
    doc_texts: dict[str, str],
    corpus_losses: dict[str, float],
    rebuild_losses: dict[str, float],
) -> list[str]:
    """Run the live-document arm-price scan over the supplied document texts.

    Taking the texts as an argument is deliberate: regression tests can mutate
    one reader-facing document in memory and run the same end-to-end scan the
    repository gate runs, without writing adversarial prose into the tree.
    """
    arm_res = _arm_regexes(corpus_losses, rebuild_losses)
    stale: list[str] = []
    for doc in LIVE_DOCS:
        text = doc_texts.get(doc)
        if text is None:
            continue
        previous = ""
        section_frame = "corpus"
        local_frame = "corpus"
        lines = text.splitlines()
        unsupported_seen: set[str] = set()
        for number, line in enumerate(lines, 1):
            low = line.lower()
            if low.startswith("#") and ("historical" in low or "superseded" in low):
                break
            section_frame = _section_measurement_frame(line, section_frame)
            if low.startswith("#"):
                local_frame = section_frame
            # Two lines of context, because a sentence that retires its own
            # numbers often wraps before it reaches them, and because a bullet
            # can put "assay vs" on one line and the figure on the next.
            context, previous = f"{previous} {line}", line
            local_frame = _measurement_frame_state(line, context, section_frame, local_frame)
            if "→" in context:
                continue  # "290.0 → 316.0" records a move; it does not claim one
            if any(marker in context.lower() for marker in RETIRED):
                continue
            # Decomposition prose is handled by the price-claim grammar itself,
            # never by suppressing a physical line. A correct count or an
            # unrelated margin clause on the same line must not launder a wrong
            # comparator price elsewhere on that line.
            claims = _arm_price_candidates_on(line, context, arm_res, local_frame)
            if number < len(lines):
                joined = line.strip()
                joined_any = False
                # A single sentence can wrap more than once: arm at the end of
                # one line, phrasal verb at the end of the next, number at the
                # start of a third. Follow the closed price-token sequence for
                # as many physical lines as it occupies; there is deliberately
                # no line-count cap. The boundary predicate itself prevents
                # paragraph-wide joining: blank lines, headings, tables,
                # bullets, numbered items and ordinary prose stop it.
                next_index = number
                while next_index < len(lines):
                    next_joined = _price_hardwrap_join(joined, lines[next_index], arm_res)
                    if next_joined is None:
                        break
                    joined = next_joined
                    joined_any = True
                    next_index += 1
                if joined_any:
                    # `context` ends at the physical line. Replace only that
                    # suffix so match offsets in the parser still point at the
                    # same logical line it is scanning.
                    joined_context = context[: len(context) - len(line)] + joined
                    claims = _merge_price_claims(
                        claims,
                        _arm_price_candidates_on(joined, joined_context, arm_res, local_frame),
                    )
            scan_line_for_unsupported = joined if number < len(lines) and joined_any else line
            scan_context = joined_context if number < len(lines) and joined_any else context
            scan_prefix = ""
            if scan_context.endswith(scan_line_for_unsupported):
                scan_prefix = scan_context[: len(scan_context) - len(scan_line_for_unsupported)]
            unsupported = _unsupported_arm_price_prose_on(
                scan_line_for_unsupported,
                arm_res,
                local_frame,
                claims,
                corpus_losses,
                rebuild_losses,
                scan_prefix,
            )
            for detail in unsupported:
                if detail not in unsupported_seen:
                    unsupported_seen.add(detail)
                    stale.append(f"{doc}:{number}: {detail}  --  {line.strip()[:90]}")
            if not claims:
                continue
            frame = local_frame
            for arm, candidates in sorted(claims.items()):
                # The `len(n) >= 3` filter was written when every arm cost
                # hundreds. The headline arms are now 44, 57 and 43 -- two
                # digits -- so two-digit numbers count when the arm's own
                # measured value is two digits.
                small_arm = (
                    frame == "corpus" and arm in corpus_losses and abs(corpus_losses[arm]) < 100
                ) or (
                    frame == "rebuild"
                    and rebuild_losses.get("assay_rebuild" if arm == "assay" else arm, 100) < 100
                )
                written = {
                    n for n in candidates
                    if "." in n or len(n) >= 3 or (small_arm and len(n) == 2)
                }
                if not written:
                    continue
                measured = _measured_loss_strings({arm}, frame, corpus_losses, rebuild_losses)
                wrong = written - measured
                if not wrong:
                    continue
                stale.append(
                    f"{doc}:{number}: prices {arm} at {sorted(wrong)}; the measured value "
                    f"in the {frame} frame is {sorted(measured)}  --  {line.strip()[:90]}"
                )

        # The fail-closed surface is logical-sentence based, not physical-line
        # based. Rebuild blocks are already flattened hard-wrap-aware units;
        # scanning them here means an unrecognized verb cannot escape merely
        # by wrapping before its number. Canonical price validation remains
        # line/closed-join based above; this pass only rejects unaccounted
        # numeric prose and is deliberately conservative.
        for block_line, block in _rebuild_blocks(text):
            block_claims = _arm_price_candidates_on(block, block, arm_res, "rebuild")
            for detail in _unsupported_arm_price_prose_on(
                block, arm_res, "rebuild", block_claims, corpus_losses, rebuild_losses
            ):
                if detail not in unsupported_seen:
                    unsupported_seen.add(detail)
                    stale.append(f"{doc}:{block_line}: {detail}  --  {block[:90]}")
    return stale


def test_no_live_document_prices_an_arm_at_a_number_that_is_no_longer_measured():
    """Every reader-facing document, checked against `results/full_run.json`.

    This is the recurring failure in this repository and no person has ever
    caught it: a measurement moves, the README is corrected, and the documents
    downstream of it keep the old figure until somebody reads them cold. It
    happened at 24 -> 26 (`docs/CHANGELOG.md` slice 22f: three claims corrected
    in one place and left standing in the document people actually read) and
    again at 26 -> 28, across six documents at once -- including the required
    improvement changelog and the deployed demo, which was still telling
    visitors the trivial floor beat the tool outright.

    The rule is narrow on purpose, because a gate that cries wolf gets deleted:
    a line that puts a loss-shaped number against an arm's name must put the
    measured one there. It does not price paired differences as arm losses:
    corpus paired claims have their bootstrap gates, and the r8 rebuild savings
    are checked as savings against their own artifact below. The rule retires a
    line the moment the prose says when it was true, using the marker
    list and heading rule the suite-size gate already uses. Whole documents that
    exist to hold old numbers are excluded by not being listed.

    The closed r8 grammar is deliberately enumerable rather than a claim of
    natural-language understanding:

    * Approximation adverbs are one shared chain of zero to three tokens in the
      arm-price and paired-difference grammars. The chain sits immediately
      before the numeric claim, after the closed verb/pricing-noun prefix. A
      token is either any word ending in ASCII ``ly`` (so ``exactly``,
      ``nearly`` and ``approximately`` are included) or exactly one of ``only``,
      ``just``, ``also``, ``about``, ``around`` or ``almost``. Parenthetical
      adverbs, punctuation inside the chain, chains of four or more tokens, and
      open-ended synonym recognition are excluded. ``then`` is not an
      approximation adverb; it is admitted only immediately after ``and`` in a
      coordinated numeric ``over`` continuation, or immediately after the
      repeated subject in an admitted semicolon contrast.
    * Interval nouns are exactly ``CI``, ``confidence interval`` (space or
      hyphen), and ``interval``. They may carry ``95%`` or spelled-out
      ``95 percent``/``95-percent`` and may carry exactly ``bootstrap`` (not
      the inflected adjective ``bootstrapped``); when both modifiers appear,
      either ``95 percent bootstrap`` or ``bootstrap 95 percent`` order is
      admitted (likewise with the other percentage spellings). Next-sentence
      forms admitted are ``[The/An] ... :``, ``[The/An] ... is/was`` and
      ``with [a/an] ... of``; no other tense, modal, passive, or synonym (for
      example ``percentile interval``) is included.
    * In the same sentence, a bare bracket attaches only immediately after the
      point or in a punctuation/``and`` continuation of an already attached
      bracket list; otherwise the bracket must be directly introduced by ``CI``
      or ``confidence interval``, by ``interval`` carrying ``bootstrap`` or a
      ``95%``/``95 percent``/``95-percent`` modifier, by exactly ``the
      interval``/``a interval``/``an interval`` with the article immediately
      adjacent, or by
      sentence-initial ``interval``. This deliberately conservative lexical
      rule means a modified non-CI range such as ``sampling interval`` or
      ``percentile interval`` is not validated as the saving's CI. If its
      bracket is non-loss-shaped diagnostic notation such as ``[0, 1]`` it is
      outside the claim surface; if it is loss-shaped and follows r8 comparison
      wording, the unsupported-prose rule below fails it closed rather than
      letting a CI lookalike hide behind the synonym. The false-positive
      remainder is exactly an unmodified article/sentence-initial use of
      ``interval`` that was not intended as a confidence interval, plus any
      legitimate loss-shaped non-CI range in that same narrow position. This
      separation deliberately leaves unrelated small diagnostic brackets
      outside the CI claim; a bracket behind a new non-CI clause or
      referential wording such as ``the other one`` is likewise outside unless
      it uses the admitted CI/interval vocabulary or trips the fail-closed
      rule just stated.
    * Contrast punctuation admitted for splitting a second independent contrast
      is exactly ``and`` plus a numeric ``over`` or ``under`` continuation (with
      the bounded adverb chain and optional ``then``), a semicolon followed by
      ``it``/``the check``/``assay`` plus optional ``then``, the bounded adverb
      chain, and a repeated save/saved verb; a semicolon followed by ``under``
      or a saving/margin/interval noun clause; and ``, while the
      saving/margin/interval``. Each side is scanned as its own comparator claim.
      An unrecognized repeated saving clause after either ``and`` or a
      semicolon is still a boundary: its brackets are not confiscated as
      intervals for the first comparator merely because they contain brackets.
      Such a repeated clause is then scanned only through the enumerated
      paired-difference templates. For a repeated ``saves``/``saved`` verb the
      admitted preface is exactly the subjectless boundary form or
      ``it``/``the check``/``assay`` plus optional ``then`` and the bounded
      adverb chain. Other preverbs (for example ``it in this frame saves``)
      are outside the narrowed grammar and fail closed as unsupported even
      when numerically correct; this is an intentional conservative exclusion.
    * After the point sentence, the scan follows consecutive explicit CI
      sentences and stops at the first sentence that is not one. It does not
      resolve pronouns, jump across a non-CI sentence, or attach an interval
      after a new point estimate.
    * Present-tense result verbs are enabled only inside the explicit rebuild/r8
      measurement frame. That verb list is exactly ``scores``, ``returns``,
      ``yields``, ``produces``, ``reports``, ``gives``, ``shows``, ``reads``,
      ``comes in at`` and ``lands at``. Closed count complements are exactly an
      immediate unit (``tasks``, ``packages``, ``samples``, ``environments``,
      ``findings``, ``labels``, ``workers``, ``GB``, ``MB`` or ``%``),
      ``<number> of <digits> <task-like unit>``, ``<number> of the <digits>
      <task-like unit>``, ``<number> out of <digits> <task-like unit>``,
      ``<number> out of the <digits> <task-like unit>``, or ``<number>`` plus one of
      ``built``, ``admitted``, ``labelled``, ``labeled``, ``completed``,
      ``missing`` or ``skipped`` and a task-like unit; here task-like units are
      exactly ``tasks``, ``packages``, ``samples``, ``environments``,
      ``findings`` and ``labels``. Those are cardinalities, not prices.
      Modal/future and passive/emphatic forms such as ``will
      return``, ``does score`` and ``is reported at`` remain outside the gate,
      as do arbitrary rewrites and semantic reference resolution.
    * Arm-price templates are the complete accepted loss surface: a table row
      whose short first cell is the arm; the aggregate rebuild row exactly of
      the form ``Loss (`research-run`) | check <n>, `arm` <n>, ...``; direct
      arm-number adjacency; the closed cost verbs ``costs``, ``cost``,
      ``loses`` and ``lost``; the closed past measurement verbs ``scored``,
      ``returned``, ``yielded``, ``produced``, ``reported``, ``gave``,
      ``showed``, ``read``, ``came in at``, ``landed at`` and bounded
      ``measured at/as`` forms; the present-tense verbs enumerated below only
      in the rebuild frame; explicit ``expected loss/price/cost ... is/was/were``;
      bare ``is/was/were`` only with a pricing noun before the arm or in an
      explicit measurement frame; and ``is/was/were priced at/as``. Numeric
      alternatives are comma, slash, ``or`` or ``and`` followed immediately by
      another number and the bounded adverb chain. Every alternative is
      classified independently: the closed count and decomposition complements
      terminate the alternative list rather than becoming prices. Decomposition
      complements are exactly ``of that/this/the margin``, ``saving``,
      ``difference`` or ``decomposition``.
    * Same-subject coordination is bounded and explicit. After an arm mention
      the scanner parses the first canonical price predicate and then re-enters
      the same anchored predicate grammar only at ``, and``, ``and``,
      ``and then`` or semicolon ellipsis inside the same sentence. The
      continuation must begin with a canonical alphabetic price verb/copula;
      a repeated subject, bare ``and <number>``, pronoun reference, or any
      other words are not accepted as a price predicate. Thus ``is the
      comparator and costs 230.0`` and ``reports <count> and scores 230.0`` are
      parsed, while the count itself is not a price.
    * In the explicit rebuild frame, numeric price-shaped prose fails closed.
      The trigger is syntactic rather than semantic: any alphabetic predicate
      text between the arm and an otherwise unaccounted loss-shaped number in
      the same arm-first clause is enough. Copulas, ``has``,
      cost/loss/price/score/measure/return/yield/produce/report/give/show/
      read/come/land stems, and the noncanonical result verbs ``post``,
      ``record``, ``register`` and ``value`` are common documented examples,
      not a whitelist. If the number was not accepted by the canonical parser
      or classified as a count, decomposition, comparison, CI, frequency or
      bracket quantity, the line is unsupported prose and fails even when the
      number happens to be correct. Value equality does not launder position:
      a correct number repeated in an unrecognized predicate (for example
      ``costs 360.0 and equals 360.0``) is still unsupported because the
      occurrence itself is outside the canonical predicate/continuation
      grammar. This conservative false-positive rule is deliberate: correct
      noncanonical prose must be rewritten to one of the templates above.
    * Paired-difference templates are exactly the table row ``Saving over
      <comparator> | <point>, 95% CI [<lo>, <hi>]``; ``saves/saved <adv>
      <point> over <comparator>``; ``saving over <comparator> [is/was/were]
      <adv> <point>``; ``saving/margin over the floor`` and floor-loss forms
      enumerated in the regexes; ``margin over <comparator>``; ``margin of
      <point> over <comparator>``; coordinated numeric ``over`` continuations;
      ``under benchmark-publication by``; and ``interval over <comparator> of
      [<lo>, <hi>]``. In rebuild blocks, comparison trigger vocabulary is
      deliberately wider: save/saving/margin/interval/gap/difference/delta/
      benefit/advantage/improvement/reduction/lose/worse/under are common
      examples, not a whitelist. If alphabetic clause text and a loss-shaped
      number occur in the bounded 100-character comparator clause window but
      the comparator mention is neither inside one of the canonical spans nor
      in explicit loss/cost wording owned by the arm-price gate, the block
      fails as unsupported noncanonical comparison prose. A clause whose
      loss-shaped numbers are all already accounted for as that comparator's
      canonical arm measurement plus closed count/decomposition quantities is
      excluded first, so correct prose such as ``scores 360.0 and 150 out of
      234 tasks are built`` or ``scores 360.0 and 64.0 of that margin is
      arithmetic`` remains measurement prose rather than becoming comparison
      prose merely because it contains the noun ``margin``. This exclusion is
      structural and total: one unaccounted loss-shaped number leaves the
      clause in the fail-closed comparison surface. This is also deliberate
      and conservative.
    * Stratum markers have forward clause scope only. ``never-built``/``never
      built`` or ``101 tasks`` marks ``never_built``; ``150 that built`` or
      ``admitted-only`` marks ``admitted_only``; ``production-training`` marks
      that cost profile. The marker must occur after the most recent sentence
      boundary or semicolon and before the savings predicate. Prior
      cross-reference sentences, later clauses in the same compound sentence,
      character windows, and backward attachment have no effect. A stratum
      claim whose marker is outside that scope is scanned as primary and
      normally fails as wrong primary prose.
    * Hard wrapping is joined only while each physical line ends inside the
      closed price-token sequence: an arm name; one of the closed price verbs,
      articles, pricing nouns, ``of``/``for`` pricing-noun completions, or an
      approximation-adverb token; or a numeric price followed by an
      ``or``/``and`` alternative continuation. The resulting price grammar
      admits at most three consecutive approximation adverbs. There is no
      physical-line-count cap: the join follows that closed token sequence for
      as many lines as it
      occupies. Blank lines, headings, tables, quotations, bullets, numbered
      items and any ordinary-prose line end are block-start/sequence
      boundaries. Exceeding the three-adverb chain is outside the grammar even
      when every token is on its own line. Independently, the fail-closed
      unsupported-prose pass scans the same hard-wrap-flattened rebuild blocks
      used by the savings gate, so an unrecognized numeric predicate cannot
      escape merely by wrapping before its number; if it is outside the
      canonical join grammar it is rejected as unsupported rather than
      silently accepted.
    * No physical line is suppressed because it contains count, margin,
      decomposition, arithmetic, increment, or added-cost prose. Those clauses
      can remove only the specific number they make non-price-like; independent
      arm-price candidates on the same physical line are still scanned.
    """
    run = json.loads((ROOT / "results" / "full_run.json").read_text())
    current = {name: arm["expected_loss"] for name, arm in run["arms"].items()}
    # The corpus arms are not the only registered measurement in the tree.
    # `results/r8_rebuild/score.json` prices `flag_nothing` and
    # `flag_nondeterminism_everywhere` again inside the rebuild held-out frame
    # (losses 130/189/360, plus savings 59/230 that are not arm losses), and
    # docs/RESULTS.md's rebuild table quotes exactly those. The accepted loss is
    # therefore arm- and frame-specific: 360.0 is not a corpus-frame price of
    # `flag_nothing`, 3232.0 is not a rebuild-frame price, and neither savings
    # figure nor the check's own 130.0 is a comparator price. The pairing of the
    # rebuild figures to their own artifact is held by
    # tests/test_r8_rebuild_heldout.py, which recomputes the score from the run
    # records and pins the README to it.
    rebuild_score = ROOT / "results" / "r8_rebuild" / "score.json"
    rebuild_losses: dict[str, float] = {}
    rebuild_score_data: dict = {}
    if rebuild_score.exists():
        rebuild_score_data = json.loads(rebuild_score.read_text())
        endpoint = rebuild_score_data["primary_endpoint"]
        rebuild_losses = {name: float(loss) for name, loss in endpoint["loss"].items()}
    arm_res = _arm_regexes(current, rebuild_losses)
    doc_texts = {
        doc: (ROOT / doc).read_text()
        for doc in LIVE_DOCS
        if (ROOT / doc).exists()
    }
    stale = _arm_price_failures(doc_texts, current, rebuild_losses)
    assert not stale, (
        "live documents quoting an arm value the current artifact for that frame "
        "does not support:\n  " + "\n  ".join(stale)
    )

    # Negative control for the round-10 gate hole. The accepted set must not be
    # the pool it replaced: the rebuild endpoint's 130.0 check loss, its 230.0
    # and 59.0 savings, and the other comparator's 189.0 are not prices of
    # `flag_nothing`; 360.0 and 3232.0 are prices of `flag_nothing` in
    # different frames and must not be interchangeable.
    corpus_flag_nothing = _measured_loss_strings({"flag_nothing"}, "corpus", current, rebuild_losses)
    rebuild_flag_nothing = _measured_loss_strings({"flag_nothing"}, "rebuild", current, rebuild_losses)
    rebuild_floor = _measured_loss_strings(
        {"flag_nondeterminism_everywhere"}, "rebuild", current, rebuild_losses
    )

    assert corpus_flag_nothing == {"3232.0", "3232"}
    assert rebuild_flag_nothing == {"360.0", "360"}
    assert rebuild_floor == {"189.0", "189"}
    assert _measured_loss_strings(
        {"flag_nondeterminism_everywhere"}, "corpus", current, rebuild_losses
    ) == set()

    savings_and_other_losses = {"59", "59.0", "130", "130.0", "230", "230.0"}
    assert savings_and_other_losses.isdisjoint(corpus_flag_nothing)
    assert savings_and_other_losses.isdisjoint(rebuild_flag_nothing)
    assert savings_and_other_losses.isdisjoint(rebuild_floor)
    assert "360.0" not in corpus_flag_nothing
    assert "3232.0" not in rebuild_flag_nothing
    assert "189.0" not in rebuild_flag_nothing

    assert _section_measurement_frame(
        "### A second held-out run that silence cannot pass", "corpus"
    ) == "rebuild"
    assert _section_measurement_frame("## The run", "rebuild") == "corpus"
    assert _line_measurement_frame(
        "`flag_nothing` 360.0", "in the `results/r8_rebuild/score.json` table", "corpus"
    ) == "rebuild"
    frame_state = _measurement_frame_state(
        "**A second held-out run was registered**", "corpus frame before it", "corpus", "corpus"
    )
    assert frame_state == "rebuild"
    assert _measurement_frame_state(
        "a later hard-wrapped line with no marker", "previous wrapped line", "corpus", frame_state
    ) == "rebuild"
    assert _measurement_frame_state("", "", "corpus", frame_state) == "corpus"

    saving_row = "| Saving over `flag_nothing` | 230.0, 95% CI [126, 356] |"
    assert not _arms_priced_on(saving_row, saving_row, arm_res)
    wrong_price = "`flag_nothing` 230.0"
    assert _arms_priced_on(wrong_price, wrong_price, arm_res) == {"flag_nothing"}
    assert not {"230.0"} & _measured_loss_strings(
        {"flag_nothing"}, "rebuild", current, rebuild_losses
    )


    # Direct misuse controls for the round-10 corrective attacks. These are
    # deliberately written as prose a maintainer would actually type, including
    # sentence-ending punctuation.
    assert _LOSS.findall("`flag_nothing` 230.0.") == ["230.0"]
    assert _LOSS.findall("`inspect_evals` 0.18.0") == []
    assert _LOSS.findall("version 1.2.3") == []
    assert _LOSS.findall("`flag_nothing` 230.0...") == ["230.0"]

    laundered = "`flag_nothing` 230.0 or 360.0 under research-run."
    assert _arm_price_candidates_on(laundered, laundered, arm_res) == {
        "flag_nothing": {"230.0", "360.0"}
    }
    for misuse in (
        "`flag_nothing` costs 230.0 under the rebuild measurement.",
        "`flag_nothing` cost 230.0 under the rebuild measurement.",
        "`flag_nothing` loses 230.0 under the rebuild measurement.",
        "`flag_nothing` lost 230.0 under the rebuild measurement.",
        "the expected loss of `flag_nothing` is 230.0.",
        "the expected loss of `flag_nothing` was 230.0.",
        "the expected price of `flag_nothing` was 230.0.",
        "the expected cost of `flag_nothing` was 230.0.",
        "the expected losses of `flag_nothing` were 230.0.",
        "the expected prices of `flag_nothing` were 230.0.",
        "the expected costs of `flag_nothing` were 230.0.",
        "`flag_nothing` is 230.0 under research-run.",
        "`flag_nothing` is priced at 230.0.",
        "`flag_nothing` was priced at 230.0.",
        "`flag_nothing` were priced at 230.0.",
    ):
        assert _arm_price_candidates_on(misuse, misuse, arm_res) == {
            "flag_nothing": {"230.0"}
        }, misuse
    # The verb forms are narrow on purpose: a bare copula is ambiguous outside a
    # measurement frame, and a task count later in the sentence is not another
    # price. Inside the rebuild measurement frame the copula is unambiguous.
    ambiguous = "`flag_nothing` is 230.0."
    assert not _arm_price_candidates_on(ambiguous, ambiguous, arm_res)
    assert _arm_price_candidates_on(ambiguous, ambiguous, arm_res, "rebuild") == {
        "flag_nothing": {"230.0"}
    }
    nearby_count = "`flag_nothing` costs 360.0 across 234 tasks."
    assert _arm_price_candidates_on(nearby_count, nearby_count, arm_res) == {
        "flag_nothing": {"360.0"}
    }
    wrapped_count = "`flag_nothing` is 300 tasks."
    assert not _arm_price_candidates_on(wrapped_count, wrapped_count, arm_res, "rebuild")

    same_cell_ci_row = "| `flag_nothing` control | 360.0, 95% CI [300, 420] |"
    assert _arm_price_candidates_on(same_cell_ci_row, same_cell_ci_row, arm_res) == {
        "flag_nothing": {"360.0"}
    }
    wrong_same_cell_point = "| `flag_nothing` control | 230.0, 95% CI [300, 420] |"
    assert _arm_price_candidates_on(wrong_same_cell_point, wrong_same_cell_point, arm_res) == {
        "flag_nothing": {"230.0"}
    }

    assert _price_hardwrap_join("`flag_nothing`", "was priced at 230.0.", arm_res) == (
        "`flag_nothing` was priced at 230.0."
    )
    assert _price_hardwrap_join("`flag_nothing` was priced at", "230.0.", arm_res) == (
        "`flag_nothing` was priced at 230.0."
    )
    assert _price_hardwrap_join("`flag_nothing` 360.0", "or 230.0.", arm_res) == (
        "`flag_nothing` 360.0 or 230.0."
    )
    assert _price_hardwrap_join("| `flag_nothing` | 360.0 |", "230.0", arm_res) is None

    # End-to-end mutation harness: run the same scanner over the full live
    # document set with exactly one injected README sentence. No adversarial
    # sentence is written to the repository.
    price_attacks = {
        "terminal punctuation": "In `results/r8_rebuild/score.json`, `flag_nothing` 230.0.",
        "terminal exclamation": "In `results/r8_rebuild/score.json`, `flag_nothing` 230.0!",
        "correct-number laundering": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` 230.0 or 360.0 "
            "under research-run."
        ),
        "comma laundering": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` 230.0, 360.0 "
            "under research-run."
        ),
        "slash laundering": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` 230.0/360.0 "
            "under research-run."
        ),
        "possessive explicit loss": (
            "In `results/r8_rebuild/score.json`, `flag_nothing`'s expected loss is 230.0."
        ),
        "has expected loss": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` has an expected loss of 230.0."
        ),
        "costs verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` costs 230.0 "
            "under the rebuild measurement."
        ),
        "explicit is verb": (
            "In `results/r8_rebuild/score.json`, the expected loss of "
            "`flag_nothing` is 230.0."
        ),
        "measurement-context is verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is 230.0 "
            "under research-run."
        ),
        "priced-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is priced at 230.0."
        ),
        "loses verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` loses 230.0 "
            "under the rebuild measurement."
        ),
        "past-tense cost verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost 230.0 "
            "under the rebuild measurement."
        ),
        "past-tense cost with loss unit": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost 230.0 hours "
            "under the rebuild measurement."
        ),
        "explicit was loss": (
            "In `results/r8_rebuild/score.json`, the expected loss of "
            "`flag_nothing` was 230.0."
        ),
        "explicit was price": (
            "In `results/r8_rebuild/score.json`, the expected price of "
            "`flag_nothing` was 230.0."
        ),
        "explicit was cost": (
            "In `results/r8_rebuild/score.json`, the expected cost of "
            "`flag_nothing` was 230.0."
        ),
        "explicit were losses": (
            "In `results/r8_rebuild/score.json`, the expected losses of "
            "`flag_nothing` were 230.0."
        ),
        "explicit were prices": (
            "In `results/r8_rebuild/score.json`, the expected prices of "
            "`flag_nothing` were 230.0."
        ),
        "explicit were cost": (
            "In `results/r8_rebuild/score.json`, the expected costs of "
            "`flag_nothing` were 230.0."
        ),
        "was priced-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` was priced at 230.0."
        ),
        "were priced-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` were priced at 230.0."
        ),
        "hard-wrap after arm": (
            "In `results/r8_rebuild/score.json`, `flag_nothing`\n"
            "was priced at 230.0."
        ),
        "hard-wrap direct number after arm": (
            "In `results/r8_rebuild/score.json`, `flag_nothing`\n"
            "230.0."
        ),
        "hard-wrap after pricing verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` was priced at\n"
            "230.0."
        ),
        "multi-line hard-wrap after arm and pricing verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing`\n"
            "was priced at\n"
            "230.0."
        ),
        "hard-wrap after cost verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost\n"
            "230.0."
        ),
        "hard-wrap before alternative": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` 360.0\n"
            "or 230.0."
        ),
        "measured-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` measured at 230.0."
        ),
        "was-measured-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` was measured at 230.0."
        ),
        "scored verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scored 230.0."
        ),
        "returned verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` returned 230.0."
        ),
        "adverb-interrupted hard-wrap": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost\n"
            "exactly 230.0."
        ),
        "word-by-word hard-wrap": (
            "In `results/r8_rebuild/score.json`, `flag_nothing`\n"
            "was\n"
            "priced\n"
            "at\n"
            "230.0."
        ),
        "present-passive measured-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is measured at 230.0."
        ),
        "adverb-inside passive measured-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` was independently measured at 230.0."
        ),
        "cost-only adverb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost only 230.0."
        ),
        "yielded verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` yielded 230.0."
        ),
        "produced verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` produced 230.0."
        ),
        "reported verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` reported 230.0."
        ),
        "came-in-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` came in at 230.0."
        ),
        "landed-at verb": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` landed at 230.0."
        ),
        "has-been measured-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` has been measured at 230.0."
        ),
        "present-tense scores": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0."
        ),
        "present-tense returns": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` returns 230.0."
        ),
        "present-tense yields": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` yields 230.0."
        ),
        "present-tense produces": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` produces 230.0."
        ),
        "present-tense reports": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` reports 230.0."
        ),
        "present-tense comes-in-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` comes in at 230.0."
        ),
        "present-tense lands-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` lands at 230.0."
        ),
        "cost two adverbs": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost only exactly 230.0."
        ),
        "cost almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost almost 230.0."
        ),
        "cost almost exactly": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost almost exactly 230.0."
        ),
        "cost nearly": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost nearly 230.0."
        ),
        "cost approximately": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost approximately 230.0."
        ),
        "cost only approximately": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost only approximately 230.0."
        ),
        "cost three-adverb chain": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost only just approximately 230.0."
        ),
        "present scores almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores almost 230.0."
        ),
        "hard-wrapped present scores almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores\n"
            "almost 230.0."
        ),
        "hard-wrapped yielded almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` yielded\n"
            "almost 230.0."
        ),
        "word-by-word comes-in-at hard-wrap": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` comes\n"
            "in\n"
            "at\n"
            "230.0."
        ),
        "hard-wrapped loss-noun adverb chain": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost an expected\n"
            "loss\n"
            "of\n"
            "almost\n"
            "230.0."
        ),
        "hard-wrapped present definite article": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` reports the\n"
            "230.0 loss."
        ),
        "explicit is almost": (
            "In `results/r8_rebuild/score.json`, the expected loss of "
            "`flag_nothing` is almost 230.0."
        ),
        "priced at almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is priced at almost 230.0."
        ),
        "expected loss of almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` has an expected loss of almost 230.0."
        ),
        "alternative almost": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` 360.0 or almost 230.0."
        ),
        "wrong price plus of-count clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0; "
            "Assay reports 150 of 234 tasks as built."
        ),
        "wrong price plus of-the-count clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0; "
            "Assay reports 150 of the 234 tasks as built."
        ),
        "wrong price plus out-of-count clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0; "
            "Assay reports 150 out of 234 tasks as built."
        ),
        "wrong price plus out-of-the-count clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0; "
            "Assay reports 150 out of the 234 tasks as built."
        ),
        "wrong price plus unrelated margin clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0 "
            "before the margin is calculated."
        ),
        "wrong price plus decomposition clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0 "
            "before the decomposition is discussed."
        ),
        "wrong price plus arithmetic clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0 "
            "before part of that number is arithmetic."
        ),
        "wrong price plus costing-assay clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0 "
            "while costing Assay 3 in the decomposition."
        ),
        "wrong price plus added-increment clause": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` scores 230.0 "
            "before the added environments are counted."
        ),
        "same-subject copula then costs": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is the comparator and costs 230.0."
        ),
        "same-subject copula then priced-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is the comparator and is priced at 230.0."
        ),
        "same-subject count predicate then scores": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` reports 150 out of 234 tasks as built and scores 230.0."
        ),
        "same-subject count predicate semicolon ellipsis": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` reports 150 out of 234 tasks as built; scores 230.0."
        ),
        "same-subject margin predicate then scores": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` reports the margin and scores 230.0."
        ),
        "same-subject decomposition copula then scores": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is the comparator in the margin decomposition and scores 230.0."
        ),
        "unsupported noncanonical valued-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is valued at 230.0."
        ),
        "unsupported noncanonical posts": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` posts 230.0."
        ),
        "unsupported noncanonical equals": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` equals 230.0."
        ),
        "unsupported hard-wrapped noncanonical valued-at": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` is valued\nat 230.0."
        ),
        "hard-wrapped loss chain at closed boundary": (
            "In `results/r8_rebuild/score.json`, `flag_nothing` cost\n"
            "an\n"
            "expected\n"
            "loss\n"
            "of\n"
            "only\n"
            "almost\n"
            "exactly\n"
            "230.0."
        ),
    }
    for label, attack in price_attacks.items():
        mutated_docs = dict(doc_texts)
        mutated_docs["README.md"] += "\n" + attack + "\n"
        failures = _arm_price_failures(mutated_docs, current, rebuild_losses)
        assert any("flag_nothing" in failure and "230.0" in failure for failure in failures), (
            f"{label} was not caught end to end: {failures}"
        )

    rebuild_heading = "### A second held-out run that silence cannot pass"

    def inject_into_rebuild_section(injection: str) -> dict[str, str]:
        mutated = dict(doc_texts)
        assert rebuild_heading in mutated["docs/RESULTS.md"]
        mutated["docs/RESULTS.md"] = mutated["docs/RESULTS.md"].replace(
            rebuild_heading, rebuild_heading + "\n\n" + injection, 1
        )
        return mutated

    for label, injection in {
        "frame-aware bare is": "`flag_nothing` is 230.0.",
        "frame-aware hard-wrapped bare is": "`flag_nothing`\nis 230.0.",
        "frame-aware multi-line bare is": "`flag_nothing`\nis\n230.0.",
    }.items():
        failures = _arm_price_failures(
            inject_into_rebuild_section(injection), current, rebuild_losses
        )
        assert any("flag_nothing" in failure and "230.0" in failure for failure in failures), (
            f"{label} was not caught end to end: {failures}"
        )

    correct_price_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` 360.0; "
        "the frame uses `inspect_evals` 0.18.0."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + correct_price_control + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    correct_alternatives_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` 360.0 or 360 under research-run."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + correct_alternatives_control + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    repeated_correct_noncanonical_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` costs 360.0 and equals 360.0."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + repeated_correct_noncanonical_control + "\n"
    assert any(
        "unsupported noncanonical numeric price prose" in failure
        for failure in _arm_price_failures(controlled_docs, current, rebuild_losses)
    ), "value equality must not launder a repeated correct number in noncanonical predicate prose"

    correct_hardwrap_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` was priced at\n"
        "360.0."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + correct_hardwrap_control + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    correct_present_tense_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores 360.0 "
        "and lands at 360.0."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + correct_present_tense_control + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    correct_adverb_price_controls = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` cost almost 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` cost almost exactly 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` cost nearly 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` cost only approximately 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores almost 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores\n"
        "almost 360.0.\n"
        "In `results/r8_rebuild/score.json`, the expected loss of `flag_nothing` is almost 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` is priced at almost 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` has an expected loss of almost 360.0.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` 360.0 or almost 360.0."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + correct_adverb_price_controls + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    legitimate_result_count_controls = (
        "In `results/r8_rebuild/score.json`, Assay reports 150 of 234 tasks as built.\n"
        "In `results/r8_rebuild/score.json`, Assay reports 150 of the 234 tasks as built.\n"
        "In `results/r8_rebuild/score.json`, Assay reports 150 out of 234 tasks as built.\n"
        "In `results/r8_rebuild/score.json`, Assay reports 150 out of the 234 tasks as built.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores 360.0; "
        "Assay reports 150 out of 234 tasks as built.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores 360.0 and 150 out of 234 tasks are built.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores 360.0, and 150 out of 234 tasks are built.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores 360.0 and 64.0 of that margin is arithmetic.\n"
        "In `results/r8_rebuild/score.json`, `flag_nothing` scores 360.0, and 64.0 of that margin is arithmetic.\n"
        "In `results/r8_rebuild/score.json`, Assay reports the 150 built tasks."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + legitimate_result_count_controls + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)
    # The paired-difference fail-closed scanner must not reclassify these
    # count/decomposition clauses as comparison prose merely because their
    # subject is one of the comparators.
    assert not _r8_savings_failures(controlled_docs, rebuild_score_data)

    correct_deep_hardwrap_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` cost\n"
        "an\n"
        "expected\n"
        "loss\n"
        "of\n"
        "only\n"
        "almost\n"
        "exactly\n"
        "360.0."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + correct_deep_hardwrap_control + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    # Four approximation adverbs are outside the closed chain regardless of how
    # many physical lines they occupy. This is the documented hard-wrap grammar
    # boundary, not a hidden line-count cap.
    beyond_hardwrap_boundary = correct_deep_hardwrap_control.replace(
        "only\nalmost\nexactly", "only\njust\nalmost\nexactly"
    ).replace("360.0", "230.0")
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + beyond_hardwrap_boundary + "\n"
    assert any(
        "unsupported noncanonical numeric price prose" in failure
        for failure in _arm_price_failures(controlled_docs, current, rebuild_losses)
    ), "four-adverb numeric price prose is outside the grammar and must fail closed"

    unrelated_count_control = (
        "In `results/r8_rebuild/score.json`, `flag_nothing` is\n"
        "300 tasks in this illustrative sentence."
    )
    controlled_docs = dict(doc_texts)
    controlled_docs["README.md"] += "\n" + unrelated_count_control + "\n"
    assert not _arm_price_failures(controlled_docs, current, rebuild_losses)

    ci_table_control = inject_into_rebuild_section(
        "| `flag_nothing` control | 360.0, 95% CI [300, 420] |"
    )
    assert not _arm_price_failures(ci_table_control, current, rebuild_losses)

    # The r8 paired differences are savings claims, not losses. They are
    # therefore absent from the price candidates above and checked here against
    # the rebuild artifact, including their confidence intervals and the
    # secondary strata and cost-profile figures quoted in prose.
    savings_failures = _r8_savings_failures(doc_texts, rebuild_score_data)
    assert not savings_failures, "r8 savings drifted from score.json:\n  " + "\n  ".join(savings_failures)

    presence_failures = _r8_required_savings_presence_failures(doc_texts)
    assert not presence_failures, (
        "required r8 savings claims are missing, so silence would pass:\n  "
        + "\n  ".join(presence_failures)
    )

    def mutate_document(doc: str, old: str, new: str) -> dict[str, str]:
        mutated = dict(doc_texts)
        assert old in mutated[doc], f"mutation target missing from {doc}: {old}"
        mutated[doc] = mutated[doc].replace(old, new, 1)
        return mutated

    wrong_primary_point = mutate_document(
        "docs/RESULTS.md",
        "| Saving over `flag_nothing` | 230.0, 95% CI [126, 356] |",
        "| Saving over `flag_nothing` | 999.0, 95% CI [126, 356] |",
    )
    assert any(
        "point 999" in failure and "flag_nothing" in failure
        for failure in _r8_savings_failures(wrong_primary_point, rebuild_score_data)
    ), "mutating the primary r8 saving to 999.0 was not caught end to end"

    wrong_primary_ci = mutate_document(
        "docs/RESULTS.md",
        "| Saving over `flag_nothing` | 230.0, 95% CI [126, 356] |",
        "| Saving over `flag_nothing` | 230.0, 95% CI [126, 999] |",
    )
    assert any(
        "CI [126, 999]" in failure and "flag_nothing" in failure
        for failure in _r8_savings_failures(wrong_primary_ci, rebuild_score_data)
    ), "mutating the primary r8 CI was not caught end to end"

    wrong_floor_primary_point = mutate_document(
        "docs/RESULTS.md",
        "| Saving over `flag_nondeterminism_everywhere` | 59.0, 95% CI [-66, 167] |",
        "| Saving over `flag_nondeterminism_everywhere` | 999.0, 95% CI [-66, 167] |",
    )
    assert any(
        "point 999" in failure and "flag_nondeterminism_everywhere" in failure
        for failure in _r8_savings_failures(wrong_floor_primary_point, rebuild_score_data)
    ), "mutating the primary r8 floor saving was not caught end to end"

    wrong_floor_primary_ci = mutate_document(
        "docs/RESULTS.md",
        "| Saving over `flag_nondeterminism_everywhere` | 59.0, 95% CI [-66, 167] |",
        "| Saving over `flag_nondeterminism_everywhere` | 59.0, 95% CI [-999, 167] |",
    )
    assert any(
        "CI [-999, 167]" in failure and "flag_nondeterminism_everywhere" in failure
        for failure in _r8_savings_failures(wrong_floor_primary_ci, rebuild_score_data)
    ), "mutating the primary r8 floor-saving CI was not caught end to end"

    wrong_admitted_secondary = mutate_document(
        "docs/RESULTS.md",
        "the saving over the floor is 83.0",
        "the saving over the floor is 999.0",
    )
    assert any(
        "point 999" in failure and "admitted_only" in failure
        for failure in _r8_savings_failures(wrong_admitted_secondary, rebuild_score_data)
    ), "mutating the admitted-only secondary r8 saving was not caught end to end"

    wrong_admitted_ci = mutate_document(
        "docs/RESULTS.md",
        "the saving over the floor is 83.0\n   [26, 135]",
        "the saving over the floor is 83.0\n   [26, 999]",
    )
    assert any(
        "CI [26, 999]" in failure and "admitted_only" in failure
        for failure in _r8_savings_failures(wrong_admitted_ci, rebuild_score_data)
    ), "mutating the admitted-only secondary r8 CI was not caught end to end"

    wrong_benchmark_secondary = mutate_document(
        "docs/RESULTS.md",
        "under `benchmark-publication` by 104.0",
        "under `benchmark-publication` by 999.0",
    )
    assert any(
        "point -999" in failure and "benchmark_publication" in failure
        for failure in _r8_savings_failures(wrong_benchmark_secondary, rebuild_score_data)
    ), "mutating the benchmark-publication secondary r8 saving was not caught end to end"

    wrong_benchmark_ci = mutate_document(
        "docs/RESULTS.md",
        "([-1568, 1100])",
        "([-1568, 999])",
    )
    assert any(
        "CI [-1568, 999]" in failure and "benchmark_publication" in failure
        for failure in _r8_savings_failures(wrong_benchmark_ci, rebuild_score_data)
    ), "mutating the benchmark-publication secondary r8 CI was not caught end to end"

    wrong_production_secondary = mutate_document(
        "docs/RESULTS.md",
        "loses to it by 266.0",
        "loses to it by 999.0",
    )
    assert any(
        "point -999" in failure and "production_training" in failure
        for failure in _r8_savings_failures(wrong_production_secondary, rebuild_score_data)
    ), "mutating the production-training secondary r8 saving was not caught end to end"

    wrong_production_ci = mutate_document(
        "docs/RESULTS.md",
        "([-836, 182])",
        "([-836, 999])",
    )
    assert any(
        "CI [-836, 999]" in failure and "production_training" in failure
        for failure in _r8_savings_failures(wrong_production_ci, rebuild_score_data)
    ), "mutating the production-training secondary r8 CI was not caught end to end"

    wrong_never_built_secondary = mutate_document(
        "docs/RESULTS.md",
        "the saving over\n   `flag_nothing` is 38.0 [-4, 120]",
        "the saving over\n   `flag_nothing` is 999.0 [-4, 120]",
    )
    assert any(
        "point 999" in failure and "never_built" in failure
        for failure in _r8_savings_failures(wrong_never_built_secondary, rebuild_score_data)
    ), "mutating the never-built secondary r8 saving was not caught end to end"

    wrong_never_built_ci = mutate_document(
        "docs/RESULTS.md",
        "the saving over\n   `flag_nothing` is 38.0 [-4, 120]",
        "the saving over\n   `flag_nothing` is 38.0 [-4, 999]",
    )
    assert any(
        "CI [-4, 999]" in failure and "never_built" in failure
        for failure in _r8_savings_failures(wrong_never_built_ci, rebuild_score_data)
    ), "mutating the never-built secondary r8 CI was not caught end to end"


    # Close natural-language compositions of the same misuse class: approximation
    # adverbs, full "confidence interval" wording, and a correct first interval
    # followed by a contradictory one.
    savings_attacks = {
        "margin point approximately": (
            "In this rebuild frame the margin over `flag_nothing` is approximately 999.0 [126, 356].",
            "point 999",
        ),
        "margin point about": (
            "In this rebuild frame the margin over `flag_nothing` is about 999.0 [126, 356].",
            "point 999",
        ),
        "saves approximately": (
            "In this rebuild frame the check saves approximately 999.0 over `flag_nothing` [126, 356].",
            "point 999",
        ),
        "worse by approximately": (
            "Under `production-training` the check is worse than the floor by approximately 999.0 ([-836, 182]).",
            "point -999",
        ),
        "correct-first CI laundering": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356], "
            "with a 95% CI of [126, 999].",
            "CI [126, 999]",
        ),
        "correct-first next-sentence CI laundering": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356]. "
            "The CI is [126, 999].",
            "CI [126, 999]",
        ),
        "full confidence interval is": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The confidence interval is [126, 999].",
            "CI [126, 999]",
        ),
        "full confidence interval colon": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The 95% confidence interval: [126, 999].",
            "CI [126, 999]",
        ),
        "confidence interval of": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "With a 95% confidence interval of [126, 999].",
            "CI [126, 999]",
        ),
        "plain interval is": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The interval is [126, 999].",
            "CI [126, 999]",
        ),
        "indefinite plain interval is": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "An interval is [126, 999].",
            "CI [126, 999]",
        ),
        "coordinated wrong point": (
            "In this rebuild frame the check saves 230.0 over `flag_nothing` "
            "(95% CI [126, 356]) and approximately 999.0 over `flag_nothing` "
            "(95% CI [126, 356]).",
            "point 999",
        ),
        "saves almost": (
            "In this rebuild frame the check saves almost 999.0 over `flag_nothing` [126, 356].",
            "point 999",
        ),
        "saves almost exactly": (
            "In this rebuild frame the check saves almost exactly 999.0 over `flag_nothing` [126, 356].",
            "point 999",
        ),
        "saves chained adverbs": (
            "In this rebuild frame the check saves only just approximately 999.0 over `flag_nothing` [126, 356].",
            "point 999",
        ),
        "margin almost exactly": (
            "In this rebuild frame the margin over `flag_nothing` is almost exactly 999.0 [126, 356].",
            "point 999",
        ),
        "worse by almost": (
            "Under `production-training` the check is worse than the floor by almost 999.0 ([-836, 182]).",
            "point -999",
        ),
        "correct first consecutive CI launders wrong second": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The CI is [126, 356]. The CI is [126, 999].",
            "CI [126, 999]",
        ),
        "wrong first consecutive CI before correct second": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The CI is [126, 999]. The CI is [126, 356].",
            "CI [126, 999]",
        ),
        "correct same-sentence and next CI launder wrong third": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356]. "
            "The CI is [126, 356]. The CI is [126, 999].",
            "CI [126, 999]",
        ),
        "95 percent CI": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The 95 percent CI is [126, 999].",
            "CI [126, 999]",
        ),
        "95 percent confidence interval": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The 95 percent confidence interval is [126, 999].",
            "CI [126, 999]",
        ),
        "plain interval past tense": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The interval was [126, 999].",
            "CI [126, 999]",
        ),
        "confidence interval past tense": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The confidence interval was [126, 999].",
            "CI [126, 999]",
        ),
        "bootstrap confidence interval": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. "
            "The bootstrap confidence interval is [126, 999].",
            "CI [126, 999]",
        ),
        "coordinated then wrong point": (
            "In this rebuild frame the check saves 230.0 over `flag_nothing` "
            "(95% CI [126, 356]) and then 999.0 over `flag_nothing` "
            "(95% CI [126, 356]).",
            "point 999",
        ),
        "coordinated wrong second CI": (
            "In this rebuild frame the check saves 230.0 over `flag_nothing` "
            "(95% CI [126, 356]) and 59.0 over `flag_nondeterminism_everywhere` "
            "(95% CI [-66, 999]).",
            "CI [-66, 999]",
        ),
        "semicolon contrast wrong second point": (
            "In this rebuild frame the check saves 230.0 over `flag_nothing` "
            "(95% CI [126, 356]); it saves 999.0 over `flag_nondeterminism_everywhere` "
            "(95% CI [-66, 167]).",
            "point 999",
        ),
        "semicolon then wrong second point": (
            "In this rebuild frame the check saves 230.0 over `flag_nothing` "
            "(95% CI [126, 356]); it then saves 999.0 over `flag_nondeterminism_everywhere` "
            "(95% CI [-66, 167]).",
            "point 999",
        ),
        "semicolon then wrong second CI": (
            "In this rebuild frame the check saves 230.0 over `flag_nothing` "
            "(95% CI [126, 356]); it then saves 59.0 over `flag_nondeterminism_everywhere` "
            "(95% CI [-66, 999]).",
            "CI [-66, 999]",
        ),
        "wrong primary laundered by never-built cross-reference": (
            "The never-built stratum is discussed later. In this rebuild frame the check saves 38.0 over `flag_nothing` [-4, 120].",
            "point 38",
        ),
        "unsupported gap-over comparison noun": (
            "In this rebuild frame the gap over `flag_nothing` is 230.0 [126, 356].",
            "unsupported noncanonical r8 comparison prose",
        ),
        "unsupported benefit-over comparison noun": (
            "In this rebuild frame the benefit over `flag_nothing` is 230.0 [126, 356].",
            "unsupported noncanonical r8 comparison prose",
        ),
        "unsupported outperform-by comparison verb": (
            "In this rebuild frame the check outperforms `flag_nothing` by 230.0 [126, 356].",
            "unsupported noncanonical r8 comparison prose",
        ),
        "unsupported percentile interval CI lookalike": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0. The percentile interval is [126, 999].",
            "unsupported noncanonical interval prose",
        ),
        "while contrast wrong second CI": (
            "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356], "
            "while the margin over `flag_nondeterminism_everywhere` is 59.0 [-66, 999].",
            "CI [-66, 999]",
        ),
    }
    for label, (injection, needle) in savings_attacks.items():
        failures = _r8_savings_failures(
            inject_into_rebuild_section(injection), rebuild_score_data
        )
        assert any(needle in failure for failure in failures), (
            f"{label} was not caught end to end: {failures}"
        )

    correct_savings_controls = (
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]) and 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "In this rebuild frame the check saves almost 230.0 over `flag_nothing` [126, 356].\n"
        "In this rebuild frame the check saves only approximately 230.0 over `flag_nothing` [126, 356].\n"
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]) and approximately 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]) and only approximately 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]) and then 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]) and then it saves 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "The never-built stratum is discussed later. In this rebuild frame the check saves "
        "230.0 over `flag_nothing` [126, 356].\n"
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]); it saves 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "In this rebuild frame the check saves 230.0 over `flag_nothing` "
        "(95% CI [126, 356]); it then saves 59.0 over `flag_nondeterminism_everywhere` "
        "(95% CI [-66, 167]).\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356], "
        "while the margin over `flag_nondeterminism_everywhere` is 59.0 [-66, 167].\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356], "
        "and the diagnostic range is [0, 1].\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356], "
        "and the sampling interval is [0, 1].\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0. "
        "The CI is [126, 356]. The CI is [126, 356].\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0. "
        "The 95 percent confidence interval was [126, 356].\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0. "
        "The bootstrap confidence interval is [126, 356].\n"
        "In this rebuild frame the margin over `flag_nothing` is 230.0. "
        "The confidence interval is [126, 356]."
    )
    assert not _r8_savings_failures(
        inject_into_rebuild_section(correct_savings_controls), rebuild_score_data
    )

    deleted_production_secondary = mutate_document(
        "docs/RESULTS.md",
        "the check loses to it by 266.0",
        "the comparison is unfavourable",
    )
    assert any(
        "production-training loss" in failure
        for failure in _r8_required_savings_presence_failures(deleted_production_secondary)
    ), "deleting the production-training r8 figure in RESULTS was not caught end to end"

    deleted_never_built_secondary = mutate_document(
        "docs/RESULTS.md",
        "In the never-built stratum, the saving over\n   `flag_nothing` is 38.0 [-4, 120]. The",
        "The",
    )
    assert any(
        "never-built secondary" in failure
        for failure in _r8_required_savings_presence_failures(deleted_never_built_secondary)
    ), "deleting the never-built r8 figure in RESULTS was not caught end to end"

    deleted_admitted_secondary = mutate_document(
        "docs/RESULTS.md",
        "the saving over the floor is 83.0\n   [26, 135]",
        "the comparison is numerically unchanged",
    )
    assert any(
        "admitted-only saving" in failure
        for failure in _r8_required_savings_presence_failures(deleted_admitted_secondary)
    ), "deleting the admitted-only r8 figure in RESULTS was not caught end to end"

    deleted_benchmark_secondary = mutate_document(
        "docs/RESULTS.md",
        " and under `benchmark-publication` by 104.0 ([-1568, 1100])",
        "",
    )
    assert any(
        "benchmark-publication loss" in failure
        for failure in _r8_required_savings_presence_failures(deleted_benchmark_secondary)
    ), "deleting the benchmark-publication r8 figure in RESULTS was not caught end to end"

    # Close paraphrases are still paired-difference claims. "Margin over" is a
    # positive saving; "worse than the floor by" is a negative saving against
    # the nondeterminism floor. Both correct controls and wrong mutations are
    # exercised through the same end-to-end scanner.
    correct_synonyms = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is 230.0 [126, 356].\n"
        "Under `production-training` the check is worse than the floor by 266.0 ([-836, 182])."
    )
    assert not _r8_savings_failures(correct_synonyms, rebuild_score_data)

    wrong_margin_synonym = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is 999.0 [126, 356]."
    )
    assert any(
        "point 999" in failure and "flag_nothing" in failure
        for failure in _r8_savings_failures(wrong_margin_synonym, rebuild_score_data)
    ), "a wrong margin-over r8 saving was not caught end to end"

    wrong_worse_synonym = inject_into_rebuild_section(
        "Under `production-training` the check is worse than the floor by 999.0 ([-836, 182])."
    )
    assert any(
        "point -999" in failure and "production_training" in failure
        for failure in _r8_savings_failures(wrong_worse_synonym, rebuild_score_data)
    ), "a wrong worse-than-the-floor r8 saving was not caught end to end"

    correct_wrapped_margin = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is\n230.0 [126, 356]."
    )
    assert not _r8_savings_failures(correct_wrapped_margin, rebuild_score_data)

    wrong_wrapped_margin = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is\n999.0 [126, 356]."
    )
    assert any(
        "point 999" in failure and "flag_nothing" in failure
        for failure in _r8_savings_failures(wrong_wrapped_margin, rebuild_score_data)
    ), "a hard-wrapped wrong margin-over r8 saving was not caught end to end"

    wrong_comma_ci_margin = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is 230.0, 95% CI [126, 999]."
    )
    assert any(
        "CI [126, 999]" in failure and "flag_nothing" in failure
        for failure in _r8_savings_failures(wrong_comma_ci_margin, rebuild_score_data)
    ), "a comma-separated wrong r8 savings CI was not caught end to end"

    for label, connector in {
        "with-CI-of": "with a 95% CI of",
        "CI-colon": "CI:",
        "the-CI-is": "the CI is",
        "95-percent-CI-colon": "95% CI:",
        "the-95-percent-CI-is": "the 95% CI is",
        "with-a-CI-of": "with a CI of",
        "with-95-percent-CI-of": "with 95% CI of",
    }.items():
        wrong_connected_ci = inject_into_rebuild_section(
            f"In this rebuild frame the margin over `flag_nothing` is 230.0 {connector} [126, 999]."
        )
        assert any(
            "CI [126, 999]" in failure and "flag_nothing" in failure
            for failure in _r8_savings_failures(wrong_connected_ci, rebuild_score_data)
        ), f"a wrong r8 savings CI using {label} was not caught end to end"

    correct_connected_ci = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is 230.0 with a 95% CI of [126, 356]."
    )
    assert not _r8_savings_failures(correct_connected_ci, rebuild_score_data)

    wrong_period_separated_ci = inject_into_rebuild_section(
        "In this rebuild frame the margin over `flag_nothing` is 230.0. The CI is [126, 999]."
    )
    assert any(
        "CI [126, 999]" in failure and "flag_nothing" in failure
        for failure in _r8_savings_failures(wrong_period_separated_ci, rebuild_score_data)
    ), "a wrong r8 savings CI in the next sentence was not caught end to end"

    correct_hyphenated_never_built = inject_into_rebuild_section(
        "In the never-built stratum, the margin over `flag_nothing` is 38.0 [-4, 120]."
    )
    assert not _r8_savings_failures(correct_hyphenated_never_built, rebuild_score_data)

    laundered_hyphenated_never_built = inject_into_rebuild_section(
        "In the never-built stratum, the margin over `flag_nothing` is 230.0 [126, 356]."
    )
    assert any(
        "point 230" in failure and "artifact 38" in failure and "never_built" in failure
        for failure in _r8_savings_failures(laundered_hyphenated_never_built, rebuild_score_data)
    ), "a primary saving laundered as a hyphenated never-built claim was not caught end to end"

    # Frequency rows are not expected losses, but they are not exempt either:
    # the repeated-run artifact pins the multiset behind ``43.0 x4`` notation.
    reliability = json.loads((ROOT / "results" / "gate_reliability.json").read_text())
    frequency_failures, frequency_rows = _auditor_frequency_distribution_failures(
        doc_texts, reliability
    )
    assert frequency_rows == 1, "the auditor frequency row this replacement gate covers is missing"
    assert not frequency_failures, "\n".join(frequency_failures)
    wrong_frequency = mutate_document(
        "docs/RESULTS.md",
        "122.0 x1",
        "999.0 x1",
    )
    assert _auditor_frequency_distribution_failures(wrong_frequency, reliability)[0], (
        "mutating an auditor frequency-row value was not caught end to end"
    )


def test_the_agent_measurements_are_gated_like_every_other_number():
    """The one row that most needed a gate was the one row without one.

    This file gates arm values, cited paths, suite size and the cost crossover.
    It gated nothing in `results/semantic_gate.json` or
    `results/policy_synthesis.json` -- the two artifacts behind the agent claims,
    which is the criterion this submission is weakest on and the one where a
    wrong number costs most.

    A judge found the consequence: the semantic gate's size was stated three
    incompatible ways across the README and two other live documents, none of
    them the artifact's. The corpus grew 15 -> 20 environments when the Harbor
    negatives were added and only some of the prose followed.
    """
    gate = json.loads((ROOT / "results" / "semantic_gate.json").read_text())
    synth = json.loads((ROOT / "results" / "policy_synthesis.json").read_text())

    backends = [b for b in gate["backends"].values() if "rows" in b]
    assert backends, "semantic_gate.json carries no measured backend"
    n_pos = {b["n_positive"] for b in backends}
    n_neg = {b["n_negative"] for b in backends}
    assert len(n_pos) == 1 and len(n_neg) == 1, "backends disagree on the corpus size"
    pos, neg = n_pos.pop(), n_neg.pop()
    total = pos + neg

    # Same marker vocabulary the suite-size gate uses; a sentence that says
    # when it was true is a record, not a promise.
    historical = ("at the time", "an earlier", "earlier revision",
                  "before the suite grew", "previously", "historical")
    live = ["README.md", "docs/REPRODUCTION.md", "AGENTS.md", "docs/FOR_AGENTS.md",
            "docs/RESULTS.md", "results/trajectories/INDEX.md"]
    bad = []
    for name in live:
        path = ROOT / name
        if not path.exists():
            continue
        text = path.read_text()
        for line in text.splitlines():
            low = line.lower()
            if any(m in low for m in historical):
                continue
            # A line that sizes the gate must size it correctly.
            m = re.search(r"(\d+)\s+environments\s*[-—,]\s*(\d+) with no correct answer", line)
            if m and (int(m.group(1)), int(m.group(2))) != (total, pos):
                bad.append(f"{name}: says {m.group(1)}/{m.group(2)}; the artifact is {total}/{pos}")
            # A false-positive denominator must be the measured run count. This
            # matched only the literal `fp N / M` form, and the README states it
            # as prose in a table -- "6 of 6 runs", "0 of 54 runs" -- so the table
            # sat at 0 of 54 for five hours after the artifact was re-measured to
            # 2 of 60. An independent reader found it; this gate could not have.
            for hit, total_ in re.findall(r"(\d+)\s+of\s+(\d+)\s+runs", line):
                measured_neg = {str(b["negative_runs"]) for b in backends}
                measured_pos = {str(b["positive_runs"]) for b in backends}
                # `k of k runs` is a per-environment claim -- "qwen labels it
                # correct in 3 of 3 runs" -- not a denominator over the set.
                allowed = measured_neg | measured_pos | {str(gate.get("k"))}
                if total_ not in allowed:
                    bad.append(
                        f"{name}: 'of {total_} runs' matches no measured denominator; "
                        f"the artifact has {sorted(measured_pos)} positive and "
                        f"{sorted(measured_neg)} negative runs at k={gate.get('k')}"
                    )
            for fp in re.findall(r"fp\s+\d+\s*/\s*(\d+)", line):
                measured = {str(b["negative_runs"]) for b in backends}
                if fp not in measured:
                    bad.append(f"{name}: fp denominator {fp}; measured {sorted(measured)}")

    # "14 of 25", "14 / 25" and "14/25" are the same claim. The first is the
    # prose form and the one the README actually uses; a gate that insists on a
    # slash is testing punctuation.
    floor = synth["floor"]["n_detected"]
    readme = " ".join((ROOT / "README.md").read_text().split())
    spellings = (f"{floor} of 25", f"{floor} / 25", f"{floor}/25")
    assert any(x in readme for x in spellings), (
        f"the README does not carry the scripted floor of {floor} of 25"
    )

    # The scripted floor's timing was invented once and lived in four documents
    # (docs/changelog/108). It is measured now, so nothing may quote the old one.
    floor_secs = json.loads((ROOT / "results" / "scripted_floor.json").read_text())
    measured = floor_secs["measured"]["seconds"]
    retracted = re.compile(r"~2s|\b2s vs 26\ds\b|about \*\*2 seconds\*\*")
    for name in live + ["docs/RUBRIC.md"]:
        path = ROOT / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            if any(m in line.lower() for m in historical):
                continue
            if retracted.search(line):
                bad.append(
                    f"{name}: quotes the retracted ~2s scripted floor; "
                    f"results/scripted_floor.json measured {measured}s"
                )

    assert not bad, "agent measurements misstated:\n  " + "\n  ".join(bad)


def test_every_documented_headline_command_carries_the_extras_it_needs():
    """The documented command did not reproduce the documented number.

    A judge ran it from a fresh clone and got **24 environments, 48 defects,
    assay 0.0 at recall 1.000** against the published 28 / 54 / 43.0. Two causes,
    both invisible on a machine that had ever installed anything else:
    `--extra sweep` was missing, dropping the two `inspect_evals` environments
    including `boolq`, the single documented miss; and `tau2` imports `toml` at
    module scope, which was only reaching the venv as a transitive dependency of
    `inspect_evals`.

    Both flattering. The environments a missing provider takes with it are the
    ones Assay does worst on, so the reduced run produced a *better* number and
    exited 0. `scripts/full_run.py` now refuses that outright; this stops the
    documents drifting back.
    """
    needed = {"adapters", "sweep", "openenv", "tau2"}
    pattern = re.compile(r"uv run((?: --extra [\w-]+)+) python scripts/full_run\.py")
    # docs/RESULTS.md was not on this list and printed the two-extra command
    # directly under "28 environments, 54 planted defects" -- the same flattering
    # 24/48 run this test was written for, in the document the README sends a
    # reader to for "every number, with its caveats".
    live = ["README.md", "AGENTS.md", "docs/FOR_AGENTS.md", "docs/REPRODUCTION.md",
            "docs/RESULTS.md"]
    bad = []
    for name in live:
        path = ROOT / name
        if not path.exists():
            continue
        for line in path.read_text().splitlines():
            low = line.lower()
            if any(m in low for m in ("at the time", "an earlier", "previously", "historical")):
                continue
            for extras in pattern.findall(line):
                have = set(re.findall(r"--extra ([\w-]+)", extras))
                missing = needed - have
                if missing:
                    bad.append(f"{name}: full_run command missing {sorted(missing)} -- {line.strip()[:80]}")
    assert not bad, (
        "documented commands that do not produce the documented corpus:\n  "
        + "\n  ".join(bad)
    )


# The words a separation can be pronounced in, and which way each one reads.
# `separated` is the artifact's own field: the paired interval excludes zero.
_SEPARATED = re.compile(r"\bseparated\b|\bseparates\b|\bseparating\b", re.I)
#: How far from a separation word an arm name may sit and still be what the
#: word is about. Wide enough for "`stratified_random`'s 2793.0 -- and that gap
#: is now separated ... over `direct_prompt`", which is the sentence this gate
#: was written for; narrow enough that the next sentence along cannot supply
#: the second arm.
_REACH = 120
_NOT_SEPARATED = re.compile(
    r"\bnot separated\b|\bnot separate\b|\bdoes not separate\b"
    r"|\bdid not separate\b|\bnever separated\b|\boverlaps zero\b"
    r"|\bcross(?:es|ing)? zero\b|\bincludes? zero\b|\bincluding zero\b"
    r"|\bindistinguishable\b",
    re.I,
)


def test_a_separation_claimed_in_prose_is_the_one_the_bootstrap_recorded():
    """The sign was right and the verdict was backwards, in the file judges read.

    `docs/RESULTS.md` said stratified random *saves* 869.0 over `direct_prompt`
    and that the pair was separated. `results/intervals.json` says the opposite
    on both counts: `direct_prompt` saves 339.0 on [-244, 942] with
    `separated: false`. Every arm value on that page was gated, and the word
    that decides what those values *mean* was not, so a document could invert a
    published result with every number in it still sourced.

    The rule: prose naming exactly two arms and pronouncing on separation must
    pronounce what `loss_saved_vs[...]["separated"]` says. Exactly two, because
    a sentence sweeping over several arms at once is not making a pairwise
    claim -- "wins all four and separates on all four" names one arm and a
    count of profiles, and belongs to the per-profile gate, not this one. The
    marker list and heading rule retire a line that says when it was true.

    Two scopes, because prose and tables put the claim together differently.

    A paired-difference table row carries the whole comparison on one line, so
    a row naming two arms and a verdict is read on its own and nothing outside
    it can bleed in. Wrapped prose does not: the sentence this test exists for
    put "separated" on one line, `direct_prompt` on the next and
    `agent_with_tools` on the one after, so a line-only reading walks straight
    past the bug it was written to catch. For prose the paragraph is flattened
    and each separation word is attached to the two arm names *nearest to it*,
    within `_REACH` characters -- which is also what stops a paragraph's
    unrelated neighbouring sentence supplying the second arm. A paragraph where
    any line resolves on its own is treated as a table and never window-read.
    """
    intervals = json.loads((ROOT / "results" / "intervals.json").read_text())
    arms = intervals["arms"]
    arm_res = {a: re.compile(rf"(?<![a-z_]){re.escape(a)}(?![a-z_])") for a in arms}
    arm_res["assay"] = re.compile(r"(?<![a-z_])assay(?![a-z_])")

    def pair_on(scope: str) -> tuple[list[str], bool] | None:
        """`([arm, arm], separation was claimed)` for a line that self-resolves."""
        low = scope.lower()
        if any(marker in low for marker in RETIRED):
            return None
        claims_not = bool(_NOT_SEPARATED.search(low))
        if not claims_not and not _SEPARATED.search(low):
            return None
        named = sorted(a for a, rx in arm_res.items() if rx.search(low))
        return (named, not claims_not) if len(named) == 2 else None

    def pairs_near(flat: str):
        """Each verdict in a paragraph, with the two arm names closest to it."""
        low = flat.lower()
        at = [(m.start(), a) for a, rx in arm_res.items() for m in rx.finditer(low)]
        for m in re.finditer(
            rf"{_NOT_SEPARATED.pattern}|{_SEPARATED.pattern}", low, re.I
        ):
            window = low[max(0, m.start() - _REACH) : m.end() + _REACH]
            if any(marker in window for marker in RETIRED):
                continue
            near = sorted(
                {a for where, a in at if abs(where - m.start()) <= _REACH},
                key=lambda a: min(
                    abs(w - m.start()) for w, name in at if name == a
                ),
            )
            if len(near) != 2:
                continue
            yield sorted(near), not _NOT_SEPARATED.search(m.group(0))

    wrong: list[str] = []
    for doc in LIVE_DOCS:
        path = ROOT / doc
        if not path.exists():
            continue
        body = path.read_text()
        cut = re.search(r"(?im)^#+ .*(historical|superseded).*$", body)
        if cut:
            body = body[: cut.start()]
        # A list item is a claim boundary. Without this the numbered caveats in
        # README.md are one paragraph, and `pairs_near` reaches across them:
        # item 1 says direct_prompt is not separated from stratified_random,
        # item 2 mentions Assay's precision, and the nearest-two heuristic
        # reported "assay vs stratified_random not separated" -- a verdict
        # nobody wrote, assembled from two sentences that were each correct.
        blocks: list[str] = []
        for paragraph in body.split("\n\n"):
            current: list[str] = []
            for line in paragraph.splitlines():
                if re.match(r"\s*(?:\d+\.|[-*])\s", line) and current:
                    blocks.append("\n".join(current))
                    current = []
                current.append(line)
            if current:
                blocks.append("\n".join(current))

        for paragraph in blocks:
            lines = paragraph.splitlines()
            resolved = [(n, ln, pair_on(ln)) for n, ln in enumerate(lines)]
            rows = [(n, ln, r) for n, ln, r in resolved if r]
            claims = (
                [(ln, r) for _, ln, r in rows]
                if rows
                else [(paragraph, r) for r in pairs_near(" ".join(lines))]
            )
            for shown, ((first, second), claimed) in claims:
                measured = arms[first]["loss_saved_vs"][second]["separated"]
                if measured is claimed:
                    continue
                where = body[: body.index(paragraph)].count("\n") + 1
                wrong.append(
                    f"{doc}:~{where}: calls {first} vs {second} "
                    f"{'separated' if claimed else 'not separated'}; "
                    f"results/intervals.json records separated={measured}"
                    f"  --  {' '.join(shown.split())[:100]}"
                )
    assert not wrong, (
        "live documents pronouncing a separation the bootstrap does not:\n  "
        + "\n  ".join(wrong)
    )


# The k=1 semantic-gate figures, retracted in `README.md` as "wrong in both
# directions" and re-measured at k=3 in `docs/changelog/107-semantic-gate-
# remeasured.md`. Written the several ways this sweep found them still in use,
# including the two argparse `help=` strings.
_RETRACTED_K1 = re.compile(
    # `2 false overrides` was pinned bare, and the current measured value on a
    # k=3 run over 25 environments is *also* 2 -- "2 false overrides in 60".
    # A gate that fails on a true sentence teaches people to reword around it,
    # so the retracted figure is pinned with the denominator that made it
    # retracted: 39 runs at k=1.
    r"\b[01][- ]of[- ]1\b|\b13[- ]environment|\bin 39\b"
    r"|\b4 of 6 runs\b|\b2 false (overrides|positives) in 39\b",
    re.I,
)
# Only lines that are talking about the gate: "1 of 1" is an ordinary phrase.
_ABOUT_THE_GATE = re.compile(
    r"semantic[_ ]gate|auditor|personality_bfi|override", re.I
)


def _k1_offences(text: str, where: str) -> list[str]:
    """Retracted figures on a line, in text that is talking about the gate.

    The topic is read over three lines either side and the figure over one.
    `AGENTS.md` wrapped "1 of 1 with 0 false / overrides" across a line break,
    so a line-scoped topic test walked past the very instance this was written
    for; a line-scoped *figure* test is what keeps "1 of 1" from being an
    ordinary phrase anywhere else. A retired marker on the line retires it --
    the README's own retraction of these numbers has to survive this gate.
    """
    lines = text.splitlines()
    found = []
    for index, line in enumerate(lines):
        low = line.lower()
        if any(marker in low for marker in RETIRED):
            continue
        if not _RETRACTED_K1.search(low):
            continue
        about = " ".join(lines[max(0, index - 3) : index + 4]).lower()
        if _ABOUT_THE_GATE.search(about):
            found.append(f"{where}:{index + 1}: {line.strip()[:100]}")
    return found


def test_the_retracted_k1_semantic_gate_figures_are_gone_including_from_help():
    """A retraction that does not reach the CLI has not landed.

    `README.md` retracts the 1-of-1 / 0-of-1 gate numbers as a single draw over
    13 environments and "wrong in both directions". They kept shipping in
    `src/assay/cli.py` twice -- the second printed by `assay audit --help`,
    where a user meets it -- and in `AGENTS.md` and `docs/COVERAGE.md`, while
    the README carried a third unretracted variant of its own. Every other gate
    in this file reads documents. A string a program prints is a published
    claim too, and nothing was reading those.

    Checked against the source and against the help text argparse actually
    renders, so a figure cannot survive by hiding in a `help=` kwarg.
    """
    gate = json.loads((ROOT / "results" / "semantic_gate.json").read_text())
    backends = [b for b in gate["backends"].values() if "rows" in b]
    assert backends, "semantic_gate.json carries no measured backend"
    assert gate["k"] == 3, "the gate is no longer measured at k=3; re-read this test"
    sized = backends[0]["n_positive"] + backends[0]["n_negative"]

    offences: list[str] = []
    for doc in (*LIVE_DOCS, "src/assay/cli.py", "src/assay/auditor.py"):
        path = ROOT / doc
        if path.exists():
            offences += _k1_offences(path.read_text(), doc)

    from assay.cli import main as cli_main

    for argv in (["--help"], ["audit", "--help"]):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), pytest.raises(SystemExit):
            cli_main(argv)
        offences += _k1_offences(buf.getvalue(), f"assay {' '.join(argv)}")

    assert not offences, (
        "the retracted k=1 semantic-gate figures are still published; "
        f"results/semantic_gate.json measures k={gate['k']} over {sized} "
        "environments:\n  " + "\n  ".join(offences)
    )


def test_every_published_artifact_agrees_on_the_size_of_the_corpus():
    """A results file two corpus generations old is still a published claim.

    `results/baselines.json` sat at 24 environments and 14 defect classes while
    the headline was 28 and 16, and it was cited in prose for a 16-class claim.
    It is uploaded to the Hugging Face dataset with everything else, so a reader
    who fetched it got numbers no document in the repo agreed with.

    Nothing regenerates these together, so this checks they were.
    """
    run = json.loads((ROOT / "results" / "full_run.json").read_text())
    from assay.types import DefectClass

    expected = {
        "n_environments": run["corpus_size"],
        "n_planted_defects": run["total_planted_defects"],
        "n_defect_classes": len(DefectClass),
    }
    wrong = []
    # Widened from ("baselines.json",). Four intervals-*.json files and
    # escalation_policy.json sat at 28 while the corpus was 33, and nothing
    # noticed, because this gate only ever looked at one artifact. An artifact
    # that claims to describe the whole corpus must agree with the corpus.
    #
    # Deliberately scoped artifacts are exempt by name and say what they are:
    # a harbor-only slice is not wrong for having five environments.
    scoped = {
        "harbor_composite.json": "the harbor slice only",
        "harbor_scripted.json": "the harbor slice only",
        "full_run_llm.json": "a superseded run kept as a record",
        "second_labelling.json": "the subset a second labeller was given",
    }
    whole_corpus = sorted(
        f.name
        for f in (ROOT / "results").glob("*.json")
        if f.name not in scoped and f.name != "full_run.json"
    )
    for name in whole_corpus:
        path = ROOT / "results" / name
        if not path.exists():
            continue
        payload = json.loads(path.read_text())
        for key, want in expected.items():
            if key in payload and payload[key] != want:
                wrong.append(f"{name}: {key} is {payload[key]}, full_run.json says {want}")
    assert not wrong, "published artifacts disagree about the corpus:\n  " + "\n  ".join(wrong)


def test_every_published_artifact_names_a_script_that_produces_it():
    """A number nothing regenerates is a number that goes stale silently.

    Three artifacts under `results/` were written by hand: `auditor_arm.json`,
    `escalation_policy.json` and `na_resolution.json`. A cold judge found that
    out by looking for the producing script and not finding one, and was right
    to call it: the most-quoted figure in the agent story was a claim with a
    narrative behind it and no command. `escalation_policy.json` had also gone
    quietly stale, still reporting 26 environments against a corpus of 28.

    So this walks every artifact that advertises a `harness` and checks the
    script it names is really there. Existing on disk is not existing in a
    clone, so it checks `git ls-files` too.
    """
    import subprocess

    tracked = set(
        subprocess.run(
            ["git", "-C", str(ROOT), "ls-files"],
            capture_output=True, text=True, timeout=60,
        ).stdout.split()
    )
    if not tracked:
        pytest.skip("not a git checkout")

    broken = []
    for path in sorted((ROOT / "results").glob("*.json")):
        try:
            payload = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(payload, dict):
            continue
        harness = payload.get("harness")
        if not isinstance(harness, str):
            continue
        named = re.findall(r"scripts/[A-Za-z0-9_./-]+\.py", harness)
        if not named:
            broken.append(f"{path.name}: harness names no scripts/*.py -- {harness!r}")
            continue
        for script in named:
            if not (ROOT / script).exists():
                broken.append(f"{path.name}: harness names {script}, which does not exist")
            elif script not in tracked:
                broken.append(f"{path.name}: {script} is untracked; a clone would not have it")
    assert not broken, (
        "published artifacts name producing scripts that are not there:\n  "
        + "\n  ".join(broken)
    )


def test_an_artifact_that_claims_a_producer_says_what_tree_it_ran_on():
    """Claiming a command and not saying what tree it ran on is the gap.

    Absent provenance where every sibling has it is what exposed the three
    hand-written artifacts: every script-produced file here stamps
    `assay_revision`, and the three that nothing produced did not. The rule is
    the conjunction rather than either half. An artifact with no `harness` is
    making no claim about being reproducible and is not held to this; one that
    names a command is, because "run this to regenerate it" is worth nothing
    without the revision it was last regenerated on.
    """
    missing = []
    for path in sorted((ROOT / "results").glob("*.json")):
        try:
            payload = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if not isinstance(payload, dict) or not isinstance(payload.get("harness"), str):
            continue
        # Two conventions in this repo, both fine: the stamp at the top level,
        # or nested inside the `run_config` block that some scripts embed.
        candidates = [payload.get("assay_revision")]
        run_config = payload.get("run_config")
        if isinstance(run_config, dict):
            candidates.append(run_config.get("assay_revision"))
        if not any(isinstance(c, dict) and "commit" in c for c in candidates):
            missing.append(f"{path.name}: names a harness, carries no assay_revision.commit")
    assert not missing, (
        "artifacts claim a producing command but not the tree it ran on:\n  "
        + "\n  ".join(missing)
    )


# --- The gate that stops the next SUBMISSION.md -------------------------------
#
# Four hand-maintained tuples in this file name the reviewer-facing documents:
# DOCS_THAT_CITE_PATHS, the suite-size gate's `live_docs`, the `assay audit`
# sweep's `live`, and LIVE_DOCS. `SUBMISSION.md` -- the document a judge opens
# first -- was in none of them, so it sat two generations stale ("430 passed",
# "collects 594") and claimed there was no hosted demo months after the Space
# went up. Every individual gate was green the whole time.
#
# Adding it to the tuples fixes that document. This fixes the class: a new
# reviewer-facing document must be claimed by a gate or explicitly exempted with
# a reason, and there is no third option that quietly does nothing.

#: Documents exempt from the live-claim gates, each for a stated reason. A
#: record of what was true when it was written is not a promise about now.
HISTORICAL_DOCS = {
    "docs/RED-TEAM.md": "a log of claims broken on a dated tree",
    "docs/RETRACTIONS.md": "the register of withdrawn claims; its numbers are the point",
    "docs/PRE-REGISTRATION.md": "a prediction, fixed at the moment it was committed",
    "docs/PRE-REGISTRATION-TAU2.md": "a prediction, fixed at the moment it was committed",
    "docs/PRE-REGISTRATION-NOANSWER.md": "a prediction, fixed at the moment it was committed",
    "docs/PRE-REGISTRATION-STEREOSET.md": "a prediction, fixed at the moment it was committed",
    "docs/VIDEO.md": "the script as recorded, matching a video that cannot be edited",
    "docs/LINEAGE.md": "attribution of borrowed work, not a claim about this suite",
    "docs/SCIENCEAGENTBENCH.md": "an adapter note about an ecosystem not in the corpus",
    "docs/VIDEO-NEXT.md": "a draft script for a cut that has not been recorded",
    "docs/DESIGN-V2.md": "a draft design for the next evaluation study; nothing here is frozen or run",
    "docs/PREDECLARATION-NATURAL-TEMPLATES.md": "expected counts for a post hoc pilot, fixed at the moment it was committed",
    "docs/PREDECLARATION-NATURAL-TEMPLATES-ADDENDUM.md": "rules for four corrections to that pilot, fixed before the script computed them",
    "docs/PREDECLARATION-QA-OVERLAP.md": "a gate check and a predeclared measurement, fixed before any question was scored",
    "docs/PRE-REGISTRATION-V2-HELDOUT.md": "an agent-authored registration, fixed at the freeze tag before the registered held-out run; tests/test_v2_heldout.py holds it there",
    "docs/PRE-REGISTRATION-R8-REBUILD.md": "a registration fixed at the r8-rebuild freeze tag before the registered run; tests/test_r8_rebuild_heldout.py holds it there",
}


def test_every_reviewer_facing_document_is_claimed_by_a_gate_or_exempted():
    """A new document must be gated or exempted -- never silently neither."""
    import subprocess

    listing = subprocess.run(
        ["git", "ls-files", "*.md"], cwd=ROOT, capture_output=True, text=True
    )
    if listing.returncode != 0:
        # A `git archive` export. "Tracked" has no meaning there, and raising
        # CalledProcessError reported a broken test rather than an unrunnable one.
        pytest.skip("not a git checkout: which documents are tracked cannot be read")
    tracked = listing.stdout.split()

    # Only the reviewer-facing surface: the repo root and docs/. Trajectories,
    # disclosures, fixture instructions and vendored trees are not claims about
    # this suite.
    def reviewer_facing(name: str) -> bool:
        if name.startswith("docs/"):
            return name.count("/") == 1
        return "/" not in name

    gated = set(DOCS_THAT_CITE_PATHS) | set(LIVE_DOCS)
    unclaimed = [
        name
        for name in sorted(tracked)
        if reviewer_facing(name) and name not in gated and name not in HISTORICAL_DOCS
    ]
    assert not unclaimed, (
        "reviewer-facing documents claimed by no gate and exempted by none:\n  "
        + "\n  ".join(unclaimed)
        + "\n\nAdd each to LIVE_DOCS (its claims get checked) or to HISTORICAL_DOCS "
        "with the reason it records rather than promises."
    )


def test_the_historical_exemptions_all_name_a_real_file():
    """An exemption for a file that no longer exists is a hole, not a decision."""
    missing = [name for name in HISTORICAL_DOCS if not (ROOT / name).exists()]
    assert not missing, f"HISTORICAL_DOCS names files that do not exist: {missing}"


def test_every_environment_the_gate_measurement_names_can_actually_be_built():
    """A case that cannot be built is not a case that passed.

    `scripts/semantic_gate.py` resolved environments through a prefix allowlist
    and printed SKIP for anything else. Adding `tau2/airline` and `tau2/retail`
    to the negatives -- the dialogue class whose absence let a false override go
    unmeasured -- changed the list and not the measurement: the run reported the
    same "0 false overrides in 54" while skipping both.
    """
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "semantic_gate", ROOT / "scripts/semantic_gate.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    from assay.corpus import availability, entries

    # The gate measurement names `tau2/airline` and `tau2/retail`, which the
    # `tau2` provider registers only when its extra and its snapshots are
    # present. Without them the corpus does not contain those ids, and this test
    # failed on CI's first job for that reason alone, not because anything
    # silently skips. Skip with the reason named; the documented-command job
    # fails if this skips there (`.github/workflows/ci.yml`).
    usable, why = availability()["tau2"]
    if not usable:
        pytest.skip(f"needs --extra tau2: the tau2 provider is unavailable ({why.splitlines()[0]})")

    known = {env_id for env_id, _, _ in entries()}
    named = [e for e, _, _ in module.POSITIVES] + [e for e, _, _ in module.NEGATIVES]
    # Two builders resolve ids the corpus does not register: the toy-triage
    # fixtures (registered under `fixture/`) and inspect_evals tasks such as
    # `bbq`, which is a good negative precisely because it is not corpus-worthy.
    unresolvable = [
        e for e in named
        if e not in known and not e.startswith(("toy-triage/", "inspect_evals/"))
    ]
    assert not unresolvable, (
        "these environments are named in the gate measurement and the corpus does "
        f"not register them, so they silently SKIP: {unresolvable}"
    )


def test_downstream_artifacts_agree_on_assay_missed_and_unchecked():
    """`corpus_splits.json` and `baselines.json` must not drop `unchecked` when rebuilding Outcome.

    `scripts/intervals.py:load_arms` and `scripts/baselines.py` rebuilt `Outcome`
    for `assay` without passing `inconclusive=row.get("unchecked", [])`, causing
    `corpus_splits.json` and `baselines.json` to report `n_missed=1, n_unchecked=0`
    while `full_run.json` and `gate_reliability.json` reported `0` and `1` for the
    identical run. Lock all five artifacts together so they cannot drift again.
    """
    fr = _load("full_run.json")
    cs = _load("corpus_splits.json")
    bl = _load("baselines.json")
    gr = _load("gate_reliability.json")
    pf = _load("prevalence_floor.json")

    ref = fr["arms"]["assay"]
    want = (ref["n_missed"], ref["n_unchecked"], ref["n_spurious"], ref["expected_loss"])
    assert want == (0, 1, 17, 57.0)

    for pname in ("research-run", "production-training", "benchmark-publication", "flat"):
        cs_row = cs["splits"]["all"]["profiles"][pname]["assay"]
        bl_row = bl["profiles"][pname]["arms"]["assay"]
        pf_row = pf["splits"]["all"]["profiles"][pname]["arms"]["assay"]
        for label, row in (("corpus_splits", cs_row), ("baselines", bl_row), ("prevalence_floor", pf_row)):
            assert (row["n_missed"], row["n_unchecked"], row["n_spurious"]) == (0, 1, 17), (
                f"{label}/{pname}: got {(row['n_missed'], row['n_unchecked'], row['n_spurious'])}, "
                "expected (0, 1, 17)"
            )
            assert row["recall_on_checkable"] == 1.0, f"{label}/{pname}: recall_on_checkable drifted"

    ext_row = cs["splits"]["external-envs"]["profiles"]["research-run"]["assay"]
    assert (ext_row["n_missed"], ext_row["n_unchecked"], ext_row["recall_on_checkable"]) == (0, 1, 1.0)

    for i, run in enumerate(gr["runs"]):
        a = run["assay"]
        assert (a["n_missed"], a["n_unchecked"], a["n_spurious"], a["expected_loss"]) == want, (
            f"gate_reliability run {i} disagrees with full_run.json"
        )


def test_prevalence_floor_artifact_matches_elkan_rule():
    """Verify the post hoc restricted and prevalence-aware constant floors."""
    from assay.costs import load as load_profile
    from assay.types import DEFAULT_SEVERITY, DefectClass

    fr = _load("full_run.json")
    pf = _load("prevalence_floor.json")
    assert pf["post_hoc"] is True

    truth = {e: set(row["planted"]) for e, row in fr["per_env"].items()}
    n = len(truth)
    counts = {d: sum(1 for p in truth.values() if d.value in p) for d in DefectClass}

    for pname in ("research-run", "production-training", "benchmark-publication", "flat"):
        profile = load_profile(pname)
        block = pf["splits"]["all"]["profiles"][pname]
        expected_flagged = sorted(
            d.value
            for d in DefectClass
            if (counts[d] / n) * profile.cost_of_miss(DEFAULT_SEVERITY[d])
            > (1.0 - counts[d] / n) * profile.false_alarm
        )
        assert block["prevalence_floor_flagged_classes"] == expected_flagged
        arms = block["arms"]
        # Bayes-optimal constant policy cannot be worse than flag_present or flag_everything
        assert arms["prevalence_floor"]["expected_loss"] <= arms["flag_present"]["expected_loss"]
        assert arms["flag_present"]["expected_loss"] <= arms["flag_everything"]["expected_loss"]

    res = pf["splits"]["all"]["profiles"]["research-run"]
    assert res["arms"]["flag_present"]["expected_loss"] == 342.0
    assert res["assay_saved_vs"]["flag_present"]["point"] == 285.0
    assert res["arms"]["prevalence_floor"]["expected_loss"] == 327.0
    assert res["assay_saved_vs"]["prevalence_floor"]["point"] == 270.0
    assert pf["splits"]["all"]["profiles"]["flat"]["arms"]["prevalence_floor"]["expected_loss"] == 54.0
