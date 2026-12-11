"""Small documentation facts drift; test the ones that used to be hard-coded."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


COUNT = re.compile(r"`?([\w./-]+\.md)`?[^.\n]{0,40}?\b~?(\d{2,4}) lines\b")


def test_stated_line_counts_are_true():
    bad = []
    for doc in ("README.md", "AGENTS.md", "docs/FOR_AGENTS.md", "llms.txt"):
        for name, n in COUNT.findall((ROOT / doc).read_text()):
            path = ROOT / name if (ROOT / name).exists() else ROOT / "docs" / name
            if path.exists():
                real = len(path.read_text().splitlines())
                if abs(real - int(n)) > max(10, real // 20):
                    bad.append(f"{doc}: {name} said {n}, is {real}")
    assert not bad, bad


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


def test_readme_stays_under_four_hundred_lines():
    assert len((ROOT / "README.md").read_text().splitlines()) < 400


def test_agents_points_to_decision_and_retraction_records():
    text = (ROOT / "AGENTS.md").read_text()
    assert "docs/DECISIONS.md" in text
    assert "docs/RETRACTIONS.md" in text
