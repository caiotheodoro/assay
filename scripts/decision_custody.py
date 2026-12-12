"""Validate and append the decision-fragment byte/date consistency cache.

This is deliberately not a decision index. It never reads fragment text as
Markdown, never extracts meaning, never infers time from the clock or Git, and
never updates an existing cache entry. The cache only binds the current bytes
of each fragment to its self-claimed date string; it is not proof of truth,
authority, time, custody, append-only history, or currentness.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date as date_type
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
FRAGMENT_NAME = re.compile(r"^(\d+)-[\w-]+\.md$")
DATE_SHAPE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CACHE_REL = Path("docs/decision_dates.json")
FRAGMENT_REL = Path("docs/changelog")
CACHE_SCHEMA = "assay.decision-dates/v1"
DIGEST_FORMAT = "sha256(assay.decision-date/v1 NUL date NUL fragment-bytes)"
TOP_LEVEL_KEYS = {"schema", "provenance_digest", "fragments"}
ENTRY_KEYS = {"date", "provenance_sha256"}


class CustodyError(RuntimeError):
    """The consistency cache or fragment set failed validation."""


class DuplicateKeyError(ValueError):
    """Strict JSON object parsing rejected a duplicate key."""


def provenance_digest(date: str, fragment_bytes: bytes) -> str:
    digest = hashlib.sha256()
    digest.update(b"assay.decision-date/v1\0")
    digest.update(date.encode("ascii"))
    digest.update(b"\0")
    digest.update(fragment_bytes)
    return digest.hexdigest()


def valid_calendar_date(value: Any) -> bool:
    if not isinstance(value, str) or not DATE_SHAPE.fullmatch(value):
        return False
    try:
        date_type.fromisoformat(value)
    except ValueError:
        return False
    return True


def object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise DuplicateKeyError(f"duplicate JSON object key {key!r}")
        out[key] = value
    return out


def read_strict_json(path: Path) -> tuple[dict[str, Any], str]:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CustodyError(f"cannot read {path}: {exc}") from exc
    try:
        raw = json.loads(text, object_pairs_hook=object_without_duplicate_keys)
    except DuplicateKeyError as exc:
        raise CustodyError(f"{path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise CustodyError(f"{path}: invalid JSON: {exc}") from exc
    if not isinstance(raw, dict):
        raise CustodyError(f"{path}: top level must be a JSON object")
    return raw, text


def load_cache(root: Path) -> tuple[dict[str, Any], str, dict[str, dict[str, str]]]:
    cache_path = root / CACHE_REL
    raw, text = read_strict_json(cache_path)
    if set(raw) != TOP_LEVEL_KEYS:
        raise CustodyError(f"{CACHE_REL}: top-level keys must be exactly {sorted(TOP_LEVEL_KEYS)}")
    if raw["schema"] != CACHE_SCHEMA:
        raise CustodyError(f"{CACHE_REL}: schema is not {CACHE_SCHEMA}")
    if raw["provenance_digest"] != DIGEST_FORMAT:
        raise CustodyError(f"{CACHE_REL}: provenance digest declaration is not exact")
    entries = raw["fragments"]
    if not isinstance(entries, dict):
        raise CustodyError(f"{CACHE_REL}: fragments must be an object")

    validated: dict[str, dict[str, str]] = {}
    for name, entry in entries.items():
        if not isinstance(name, str) or not FRAGMENT_NAME.fullmatch(name):
            raise CustodyError(f"{CACHE_REL}: cache key is not a fragment filename: {name!r}")
        if not isinstance(entry, dict) or set(entry) != ENTRY_KEYS:
            raise CustodyError(f"{CACHE_REL}: entry {name} must have exactly date and provenance_sha256")
        date = entry["date"]
        digest = entry["provenance_sha256"]
        if not valid_calendar_date(date):
            raise CustodyError(f"{CACHE_REL}: entry {name} has an invalid calendar date")
        if not isinstance(digest, str) or not HEX64.fullmatch(digest):
            raise CustodyError(f"{CACHE_REL}: entry {name} has an invalid digest shape")
        validated[name] = {"date": date, "provenance_sha256": digest}
    return raw, text, validated


def fragment_filenames(root: Path) -> set[str]:
    directory = root / FRAGMENT_REL
    try:
        children = list(directory.iterdir())
    except OSError as exc:
        raise CustodyError(f"cannot list {FRAGMENT_REL}: {exc}") from exc
    return {path.name for path in children if path.is_file() and FRAGMENT_NAME.fullmatch(path.name)}


def validate(root: Path, *, allow_uncached: str | None = None) -> dict[str, dict[str, str]]:
    """Validate the narrow cache contract without consulting Git or the clock."""

    _, _, entries = load_cache(root)
    fragments = fragment_filenames(root)
    permitted_uncached = {allow_uncached} if allow_uncached is not None else set()
    expected_cache_keys = fragments - permitted_uncached
    cache_keys = set(entries)
    missing = sorted(expected_cache_keys - cache_keys)
    orphaned = sorted(cache_keys - fragments)
    problems = []
    if missing:
        problems.append("fragment files without cache entries: " + ", ".join(missing))
    if orphaned:
        problems.append("cache entries without fragment files: " + ", ".join(orphaned))
    if problems:
        raise CustodyError("; ".join(problems))

    for name in sorted(entries):
        path = root / FRAGMENT_REL / name
        try:
            fragment_bytes = path.read_bytes()
        except OSError as exc:
            raise CustodyError(f"cannot read fragment {name}: {exc}") from exc
        entry = entries[name]
        actual = provenance_digest(entry["date"], fragment_bytes)
        if actual != entry["provenance_sha256"]:
            raise CustodyError(f"digest mismatch for {name}; stop rather than recomputing over mutated bytes")
    return entries


def add_entry(root: Path, fragment_name: str, date: str) -> None:
    """Append one cache entry for one previously uncached fragment.

    The date is explicit author-supplied metadata. This helper never uses the
    current clock and refuses to update or rewrite an existing entry.
    """

    if not FRAGMENT_NAME.fullmatch(fragment_name):
        raise CustodyError(f"not a fragment filename: {fragment_name!r}")
    if not valid_calendar_date(date):
        raise CustodyError(f"not a valid calendar date: {date!r}")
    fragment_path = root / FRAGMENT_REL / fragment_name
    if not fragment_path.is_file():
        raise CustodyError(f"fragment does not exist: {FRAGMENT_REL / fragment_name}")

    raw, original_text, entries = load_cache(root)
    if fragment_name in entries:
        raise CustodyError(f"cache entry already exists for {fragment_name}; refusing to update it")
    validate(root, allow_uncached=fragment_name)

    cache_path = root / CACHE_REL
    canonical_before = json.dumps(raw, indent=2) + "\n"
    if original_text != canonical_before:
        raise CustodyError(f"{CACHE_REL}: formatting is not canonical; refusing to rewrite existing entries")

    fragment_bytes = fragment_path.read_bytes()
    raw["fragments"][fragment_name] = {
        "date": date,
        "provenance_sha256": provenance_digest(date, fragment_bytes),
    }
    try:
        cache_path.write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise CustodyError(f"cannot write {cache_path}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    check_parser = subparsers.add_parser("check", help="validate the cache strictly")
    check_parser.add_argument("--root", type=Path, default=ROOT)

    add_parser = subparsers.add_parser("add", help="append one entry for a new uncached fragment")
    add_parser.add_argument("fragment", help="fragment filename, not a path")
    add_parser.add_argument("--date", required=True, help="self-claimed fragment date, YYYY-MM-DD")
    add_parser.add_argument("--root", type=Path, default=ROOT)

    args = parser.parse_args(argv)
    root = args.root.resolve()
    try:
        if args.command == "check":
            validate(root)
            print("decision custody cache validates")
        else:
            add_entry(root, args.fragment, args.date)
            print(f"added decision cache entry for {args.fragment}")
    except CustodyError as exc:
        print(f"decision custody error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
