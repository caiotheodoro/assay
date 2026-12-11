"""Generate `docs/DECISIONS.md` from changelog fragments.

Committed fragment dates come from the committed provenance cache,
`docs/decision_dates.json`, so regeneration does not depend on git history being
present. Each cache entry is bound to the fragment bytes by a digest. The cache
is authoritative after it is committed, so rebasing or exporting the repository
does not rewrite decision history.

A fragment absent from the cache is a provenance error. The one exception is a
new, uncommitted fragment in a real working tree, which may use the current UTC
date while the decision is being written. Once committed it must carry a cache
entry in the same governance commit; there is no current-time fallback in an
archive export, and no current-time fallback for a fragment already in HEAD.

The file is generated and must not be edited by hand.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import UTC, datetime
from datetime import date as date_type
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FRAG = re.compile(r"^(\d+)-[\w-]+\.md$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CACHE_REL = Path("docs/decision_dates.json")
CACHE_SCHEMA = "assay.decision-dates/v1"
DIGEST_FORMAT = "sha256(assay.decision-date/v1 NUL date NUL fragment-bytes)"


class ProvenanceError(RuntimeError):
    """A fragment's decision date cannot be provenance-bound."""


def run_git(root: Path, *args: str) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(["git", *args], cwd=root, text=True, capture_output=True)
    except OSError:
        return None


def real_work_tree(root: Path) -> bool:
    """True only when *root* itself is the top of a git working tree.

    An archive extracted inside some unrelated repository must not inherit that
    repository's `.git`, so discovering a parent work tree is not enough.
    """

    if not (root / ".git").exists():
        return False
    inside = run_git(root, "rev-parse", "--is-inside-work-tree")
    top = run_git(root, "rev-parse", "--show-toplevel")
    if inside is None or top is None or inside.returncode != 0 or top.returncode != 0:
        return False
    if inside.stdout.strip() != "true":
        return False
    try:
        return Path(top.stdout.strip()).resolve() == root.resolve()
    except OSError:
        return False


def path_in_head(root: Path, rel: str) -> bool:
    proc = run_git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", rel)
    if proc is None or proc.returncode != 0:
        raise ProvenanceError(f"cannot inspect HEAD for committed provenance of {rel}")
    return rel in proc.stdout.splitlines()


def provenance_digest(date: str, fragment_bytes: bytes) -> str:
    h = hashlib.sha256()
    h.update(b"assay.decision-date/v1\0")
    h.update(date.encode("ascii"))
    h.update(b"\0")
    h.update(fragment_bytes)
    return h.hexdigest()


def valid_iso_date(value: Any) -> bool:
    if not isinstance(value, str) or not DATE.match(value):
        return False
    try:
        date_type.fromisoformat(value)
    except ValueError:
        return False
    return True


def load_date_cache(root: Path) -> dict[str, dict[str, str]]:
    path = root / CACHE_REL
    if not path.exists():
        raise ProvenanceError(f"missing committed decision-date cache {CACHE_REL.as_posix()}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProvenanceError(f"unreadable decision-date cache {CACHE_REL.as_posix()}: {exc}") from exc
    if not isinstance(raw, dict) or raw.get("schema") != CACHE_SCHEMA:
        raise ProvenanceError(f"decision-date cache schema is not {CACHE_SCHEMA}")
    if raw.get("provenance_digest") != DIGEST_FORMAT:
        raise ProvenanceError("decision-date cache does not declare the expected provenance digest")
    entries = raw.get("fragments")
    if not isinstance(entries, dict):
        raise ProvenanceError("decision-date cache has no fragments object")
    out: dict[str, dict[str, str]] = {}
    for name, entry in entries.items():
        if not isinstance(name, str) or not FRAG.match(name):
            raise ProvenanceError(f"decision-date cache key is not a fragment name: {name!r}")
        if not isinstance(entry, dict) or set(entry) != {"date", "provenance_sha256"}:
            raise ProvenanceError(f"decision-date cache entry for {name} must contain date and provenance_sha256")
        date = entry["date"]
        digest = entry["provenance_sha256"]
        if not valid_iso_date(date):
            raise ProvenanceError(f"decision-date cache entry for {name} has an invalid UTC date")
        if not isinstance(digest, str) or not HEX64.match(digest):
            raise ProvenanceError(f"decision-date cache entry for {name} has an invalid provenance digest")
        out[name] = {"date": date, "provenance_sha256": digest}
    return out


def validate_cached_date(root: Path, path: Path, entry: dict[str, str]) -> str:
    rel = path.relative_to(root).as_posix()
    date = entry["date"]
    try:
        fragment_bytes = path.read_bytes()
    except OSError as exc:
        raise ProvenanceError(f"cannot read fragment {rel}: {exc}") from exc
    actual = provenance_digest(date, fragment_bytes)
    if actual != entry["provenance_sha256"]:
        raise ProvenanceError(f"provenance digest mismatch for {rel}; the fragment or its cached date metadata changed")

    return date


def fragment_date(root: Path, path: Path, cache: dict[str, dict[str, str]], now: datetime | None) -> str:
    entry = cache.get(path.name)
    if entry is not None:
        return validate_cached_date(root, path, entry)

    rel = path.relative_to(root).as_posix()
    if not real_work_tree(root):
        raise ProvenanceError(
            f"no decision-date provenance for {rel}; uncached fragments cannot be dated outside a working tree"
        )
    if path_in_head(root, rel):
        raise ProvenanceError(
            f"committed fragment {rel} is missing from {CACHE_REL.as_posix()}; refusing current-time fallback"
        )
    moment = now if now is not None else datetime.now(UTC)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC).date().isoformat()


def one_line(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().replace("|", "\\|")


def grab_decision(text: str) -> str:
    m = re.search(r"\*\*Decision\.\*\*\s*(.+?)(?:\n\n|$)", text, re.S)
    if m:
        return one_line(m.group(1))
    rows = [
        line
        for line in text.splitlines()
        if line.startswith("|") and not line.startswith("|---") and "Stage" not in line
    ]
    if rows:
        cells = [c.strip() for c in rows[-1].strip().strip("|").split("|")]
        if cells:
            return one_line(re.sub(r"\*\*", "", cells[-1]))
    paragraphs = [p for p in text.strip().split("\n\n") if p.strip() and not p.startswith("#")]
    return one_line(paragraphs[-1] if paragraphs else "")


def row(path: Path, date: str, superseded: dict[str, str]) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    artifacts = sorted(set(re.findall(r"`(results/[^`\s]+)`", text)))
    return {
        "nn": int(FRAG.match(path.name).group(1)),
        "date": date,
        "file": path.name,
        "decision": grab_decision(text),
        "superseded_by": superseded.get(path.name, ""),
        "artifacts": artifacts,
    }


def load_superseded(root: Path) -> dict[str, str]:
    path = root / "docs/decisions_superseded.json"
    if not path.exists():
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    return raw.get("superseded_by", raw)


def artifact_exists_for_reader(root: Path, artifact: str) -> bool:
    """Whether a reader of the committed tree can open the referenced artifact.

    In a git working tree this is exact `HEAD`-tree membership. The index is
    deliberately not evidence: a staged but uncommitted file cannot be cloned by
    a reader yet. The same-commit consequence is conservative and intentional —
    a fragment cannot introduce a reference to a new artifact and have that
    artifact display as present in the same commit, because generation runs
    before the commit exists. Land the evidence in an earlier commit, regenerate
    in a follow-up commit, or accept the `(absent)` marker. Archive exports have no git
    object database, so their filesystem is the available tree. A literal directory
    reference is visible when the tree contains anything beneath it.
    """

    if real_work_tree(root):
        proc = run_git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", artifact)
        if proc is None or proc.returncode != 0:
            raise ProvenanceError(f"cannot inspect HEAD tree for artifact {artifact}")
        return bool(proc.stdout.splitlines())
    return (root / artifact).exists()


def artifact_display(root: Path, artifact: str) -> str:
    """Display an artifact reference, failing open only for non-literal references.

    Glob-like references and indexed lookups are not filesystem paths, so they are
    reproduced unchecked. A literal path that is absent is marked rather than
    being presented as though a reader can open it.
    """

    non_literal = any(mark in artifact for mark in "*?[]{}") or "..." in artifact
    if non_literal or artifact_exists_for_reader(root, artifact):
        return f"`{artifact}`"
    return f"`{artifact}` (absent)"


def render(root: Path, rows: list[dict[str, Any]]) -> str:
    out = [
        "# Decisions",
        "",
        "Generated by `scripts/decisions_index.py` from `docs/changelog/`. Do not edit by hand.",
        "Names are deliberately absent; the record is roles, evidence and outcomes.",
        (
            "Committed dates are bound by `docs/decision_dates.json`; only a new uncommitted fragment "
            "in a real working tree may use the current UTC date."
        ),
        (
            "Literal artifact paths absent from the exact `HEAD` tree are marked `(absent)`; "
            "glob-like and indexed references are reproduced unchecked. A same-commit artifact cannot "
            "display as present when generated before the commit; use an earlier evidence commit, "
            "a follow-up regeneration, or accept `(absent)`."
        ),
        (
            "Rows are generated from historical fragment text. A retracted phrase inside a row is historical "
            "context, not a live claim; `docs/RETRACTIONS.md` is the controlling retraction surface."
        ),
        "",
        "| # | Date (UTC) | Decision | Superseded by | Artifacts |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        arts = ", ".join(artifact_display(root, a) for a in r["artifacts"])
        out.append(
            f"| [{r['nn']}](changelog/{r['file']}) | {r['date']} | {r['decision']} | {r['superseded_by']} | {arts} |"
        )
    return "\n".join(out) + "\n"


def generate(root: Path = ROOT, now: datetime | None = None) -> str:
    root = root.resolve()
    superseded = load_superseded(root)
    cache = load_date_cache(root)
    fragments = sorted(
        (p for p in (root / "docs/changelog").glob("*.md") if FRAG.match(p.name)),
        key=lambda p: int(FRAG.match(p.name).group(1)),
    )
    extra = sorted(set(cache) - {p.name for p in fragments})
    if extra:
        raise ProvenanceError(f"decision-date cache names fragments absent from docs/changelog: {', '.join(extra)}")
    rows = sorted(
        (row(p, fragment_date(root, p, cache, now), superseded) for p in fragments),
        key=lambda r: (r["nn"], r["file"]),
    )
    return render(root, rows)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "docs/DECISIONS.md"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    try:
        text = generate()
    except ProvenanceError as exc:
        print(f"decision provenance error: {exc}", file=sys.stderr)
        return 2
    out = Path(args.out)
    if args.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print("docs/DECISIONS.md is not regenerated output", file=sys.stderr)
            return 1
        print("decision index reproduces")
        return 0
    try:
        out.write_text(text, encoding="utf-8")
    except OSError as exc:
        print(f"cannot write {out}: {exc}", file=sys.stderr)
        return 2
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
