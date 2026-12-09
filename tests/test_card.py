"""The card must not let an unverified environment read as a clean one."""

from __future__ import annotations

from assay import audit
from assay.card import to_html, to_markdown
from assay.fixtures import build
from assay.types import digest

IN_BAND = {"solve_rates": {"t1": 0.4, "t2": 0.5, "t3": 0.6}}


def test_an_unverified_card_says_so_where_a_reader_will_see_it():
    card = to_markdown(audit(build("healthy")))
    assert "UNVERIFIED" in card
    assert "not a clean bill of health" in card
    assert "## What could not be checked" in card
    assert "difficulty_band" in card


def test_a_fully_probed_clean_environment_says_every_probe_ran():
    card = to_markdown(audit(build("healthy"), IN_BAND))
    assert "VALID" in card
    assert "Nothing. Every probe ran." in card


def test_findings_are_ordered_by_severity():
    card = to_markdown(audit(build("solved_at_reset")))
    assert card.index("### CRITICAL") < card.index("### HIGH")


def test_every_finding_carries_its_evidence():
    card = to_markdown(audit(build("paraphrased_splits")))
    assert "estimated_jaccard" in card
    assert "threshold" in card


def test_an_unsigned_card_blocks_nothing_and_says_so():
    card = to_markdown(audit(build("weak_oracle")))
    assert "_Unsigned._" in card
    assert "blocks nothing until a human reviews it" in card


def test_a_signed_card_names_the_reviewer():
    card = to_markdown(audit(build("weak_oracle")), signed_by="a reviewer")
    assert "signed by **a reviewer**" in card
    assert "_Unsigned._" not in card


def test_the_content_digest_in_the_card_matches_the_report():
    report = audit(build("healthy"), IN_BAND)
    body = report.to_dict()
    content_digest = body.pop("content_digest")
    assert content_digest == digest(body)
    assert content_digest in to_markdown(report)


def test_a_forked_worker_is_not_rendered_as_docker_or_in_process():
    report = audit(build("healthy"))
    report.approvals.append(
        {
            "approver": "AutoApprove('test')",
            "interactive": False,
            "reason": "test",
            "granted": True,
            "contained": False,
            "containment": "forked-worker",
            "what": "score a task in a forked worker",
            "detail": ["partial boundary"],
        }
    )
    card = to_markdown(report)
    assert "outside Docker but not in the auditor's process" in card
    assert "Environment lookup scrubbing is hygiene only" in card
    assert "procfs" in card
    assert "**forked-worker**" in card
    assert "**in-process**" not in card


def test_approval_details_are_deduplicated_by_exact_detail_not_task_name():
    """Two postures for one task are two consent objects on the card."""
    report = audit(build("healthy"))
    for cap in (1, 1048576):
        report.approvals.append(
            {
                "approver": "PromptApprover",
                "interactive": True,
                "reason": "test",
                "granted": True,
                "contained": False,
                "containment": "forked-worker",
                "what": "score the same task",
                "detail": [f"exact-config execution.sample_input_cap = {cap}"],
            }
        )
    card = to_markdown(report)
    assert "exact-config execution.sample_input_cap = 1" in card
    assert "exact-config execution.sample_input_cap = 1048576" in card


def test_html_is_self_contained_and_theme_aware():
    html = to_html(audit(build("weak_oracle")))
    assert "prefers-color-scheme" in html
    assert "http://" not in html and "https://" not in html
    assert "<script" not in html


def test_an_advisory_finding_says_so_on_the_card():
    """A heuristic finding must not read like an executed one.

    `spec_verifier_match` is content-word overlap and marks its own findings
    `confidence: advisory`. This repository excludes it from its own tau2 recall
    measurement for exactly that reason -- and then shipped it contributing to a
    stranger's verdict with nothing on the card to say which kind of finding it
    was. A judge wrote their own spec, got three of them, and could not tell.
    """
    from assay.card import to_markdown
    from assay.fixtures import build
    from assay.runner import audit

    card = to_markdown(audit(build("drifted_asserts")))
    assert "*(advisory)*" in card
    assert "not established by execution" in card
    assert "results/tau2_recall.json" in card


def test_an_executed_finding_carries_no_advisory_marker():
    """The marker has to distinguish, or it is decoration."""
    from assay.card import to_markdown
    from assay.fixtures import build
    from assay.runner import audit

    card = to_markdown(audit(build("gold_broken")))
    assert "GOLD_FAILS" in card
    assert "*(advisory)*" not in card


def test_both_renderers_mark_an_advisory_finding():
    """`web.py` is the renderer behind the Gradio app and the live Pyodide demo.

    `render.py` gained the advisory marker and `web.py` did not, so the visitor
    most likely to read a heuristic finding as an executed one -- someone
    clicking the hosted demo, with no repo to check against -- was the one not
    being told. Two copies of one renderer drifting apart is also what caused an
    escaping bug here once already, which is why `web.py` exists at all.
    """
    from assay.card import to_markdown
    from assay.card.web import findings as web_findings
    from assay.fixtures import build
    from assay.runner import audit

    report = audit(build("drifted_asserts"))
    md, html = to_markdown(report), web_findings(report)
    assert "*(advisory)*" in md
    assert "(advisory)" in html
    assert "not established by execution" in md
    assert "not established by execution" in html

    clean = audit(build("gold_broken"))
    assert "(advisory)" not in web_findings(clean)
