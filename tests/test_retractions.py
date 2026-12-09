"""Retracted wording may survive in the record, not in live docs."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORDS = {"docs/RETRACTIONS.md", "docs/RED-TEAM.md", "docs/changelog"}
LIVE = [
    "README.md",
    "AGENTS.md",
    "llms.txt",
    "docs/RESULTS.md",
    "docs/FOR_AGENTS.md",
    "docs/COVERAGE.md",
    "docs/LINEAGE.md",
    "docs/METHOD.md",
    "docs/ARCHITECTURE.md",
    "docs/REPRODUCTION.md",
]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).casefold()


def test_every_retraction_entry_has_a_live_document_gate():
    rows = json.loads((ROOT / "docs/retracted_phrases.json").read_text())["phrases"]
    represented = {int(row["id"][1:3]) for row in rows if row["id"].startswith("R") and row["id"][1].isdigit()}
    assert represented == set(range(1, 29))
    assert any(row["id"] == "RT08" for row in rows)
    text = (ROOT / "docs/RETRACTIONS.md").read_text()
    numbered = len(re.findall(r"^##+ \d+\.", text, flags=re.M))
    assert numbered == 28
    rt8 = "The Environment Card is not signed" in (ROOT / "docs/RED-TEAM.md").read_text()
    assert rt8

    failures = []
    for path in LIVE:
        raw = (ROOT / path).read_text()
        paragraphs = re.split(r"\n\s*\n", raw)
        for row in rows:
            if path in row.get("allow", []):
                continue
            for paragraph in paragraphs:
                compact = norm(paragraph)
                if norm(row["phrase"]) not in compact:
                    continue
                allowed = row.get("allowed_context")
                if allowed and re.search(allowed, paragraph, flags=re.I):
                    continue
                failures.append(f"{path}: retracted phrase {row['id']}: {row['phrase']}")
    assert not failures, "\n".join(failures)


def test_historical_records_are_verbatim_not_deleted():
    assert (ROOT / "docs/RETRACTIONS.md").exists()
    assert "Every claim this repository published and then had to take back, kept verbatim." in (
        ROOT / "docs/RETRACTIONS.md"
    ).read_text()
    assert "The Environment Card is not signed" in (ROOT / "docs/RED-TEAM.md").read_text()
