"""Local Markdown links in evidence-bearing reader surfaces resolve."""

from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[[^\]]*\]\((<[^>]+>|[^)\s]+)")


def local_markdown_targets(path: Path) -> list[tuple[str, int]]:
    text = path.read_text(encoding="utf-8")
    out: list[tuple[str, int]] = []
    for match in LINK.finditer(text):
        raw = match.group(1)
        target = raw[1:-1] if raw.startswith("<") and raw.endswith(">") else raw
        if not target or target.startswith("#"):
            continue
        parsed = urlparse(target)
        if parsed.scheme or parsed.netloc or target.startswith("mailto:"):
            continue
        local = unquote(parsed.path)
        if not local:
            continue
        line = text.count("\n", 0, match.start()) + 1
        out.append((local, line))
    return out


def test_readme_and_results_local_links_resolve() -> None:
    broken: list[str] = []
    for rel in ("README.md", "docs/RESULTS.md"):
        path = ROOT / rel
        for target, line in local_markdown_targets(path):
            if not (path.parent / target).exists():
                broken.append(f"{rel}:{line}: {target}")
    assert not broken, "broken local Markdown links:\n" + "\n".join(broken)


def test_link_scanner_sees_local_links() -> None:
    targets = local_markdown_targets(ROOT / "docs" / "RESULTS.md")
    assert targets, "vacuous local-link gate: docs/RESULTS.md has no local links"
