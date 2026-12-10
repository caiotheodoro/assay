"""Retracted wording may survive in the record, not in live docs."""

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIVE = [
    "README.md",
    "AGENTS.md",
    "llms.txt",
    ".zenodo.json",
    *sorted(str(path.relative_to(ROOT)) for path in (ROOT / "docs").rglob("*.md")),
]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).casefold()


def norm_verbatim(s: str) -> str:
    """Whitespace-normalized exact wording; case and markdown are significant."""

    return re.sub(r"\s+", " ", s)


def test_every_retraction_has_phrases():
    rows = json.loads((ROOT / "docs/retracted_phrases.json").read_text())["phrases"]
    for row in rows:
        assert "allow" not in row
        assert isinstance(row.get("allowed_in"), list)
    represented = {int(row["id"][1:3]) for row in rows if row["id"].startswith("R") and row["id"][1].isdigit()}
    assert represented == set(range(1, 30))
    assert any(row["id"] == "RT08" for row in rows)
    text = (ROOT / "docs/RETRACTIONS.md").read_text()
    numbered = len(re.findall(r"^##+ \d+\.", text, flags=re.M))
    assert numbered == 29
    rt8 = "The Environment Card is not signed" in (ROOT / "docs/RED-TEAM.md").read_text()
    assert rt8


def test_no_retracted_phrase_in_a_live_document():
    rows = json.loads((ROOT / "docs/retracted_phrases.json").read_text())["phrases"]
    failures = []
    for path in LIVE:
        raw = (ROOT / path).read_text()
        paragraphs = re.split(r"\n\s*\n", raw)
        for row in rows:
            if any(path.startswith(allowed) for allowed in row.get("allowed_in", [])):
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


def test_retraction_phrases_are_verbatim_in_their_historical_source():
    rows = json.loads((ROOT / "docs/retracted_phrases.json").read_text())["phrases"]
    sources = {
        "docs/RETRACTIONS.md": norm_verbatim((ROOT / "docs/RETRACTIONS.md").read_text()),
        "docs/RED-TEAM.md": norm_verbatim((ROOT / "docs/RED-TEAM.md").read_text()),
    }
    missing = []
    for row in rows:
        source = "docs/RED-TEAM.md" if row["id"].startswith("RT") else "docs/RETRACTIONS.md"
        if norm_verbatim(row["phrase"]) not in sources[source]:
            missing.append(f"{row['id']}: {row['phrase']}")
    assert not missing, "phrases are normalized or paraphrased rather than verbatim: " + "; ".join(missing)


def test_historical_records_are_verbatim_not_deleted():
    assert (ROOT / "docs/RETRACTIONS.md").exists()
    assert (
        "Every claim this repository published and then had to take back, kept verbatim."
        in (ROOT / "docs/RETRACTIONS.md").read_text()
    )
    assert "The Environment Card is not signed" in (ROOT / "docs/RED-TEAM.md").read_text()
