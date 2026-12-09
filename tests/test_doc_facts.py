"""Small documentation facts drift; test the ones that used to be hard-coded."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_no_hardcoded_readme_or_agents_line_counts():
    banned = [
        r"README\.md`? is ~?\d+ lines",
        r"README of [`'\"]?~?\d+ lines",
        r"Orientation, \d+ lines",
        r"\b~?580 lines\b",
        r"\b~?400 lines\b",
    ]
    for rel in ("README.md", "AGENTS.md", "docs/FOR_AGENTS.md", "docs/RESULTS.md", "docs/REPRODUCTION.md", "llms.txt"):
        text = (ROOT / rel).read_text()
        for pattern in banned:
            assert not re.search(pattern, text), (rel, pattern)


def test_readme_orientation_has_no_line_count():
    text = (ROOT / "README.md").read_text()
    assert "| Orientation for agents and reviewers | [`AGENTS.md`](AGENTS.md) |" in text


def test_agents_points_to_decision_and_retraction_records():
    text = (ROOT / "AGENTS.md").read_text()
    assert "docs/DECISIONS.md" in text
    assert "docs/RETRACTIONS.md" in text
