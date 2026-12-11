"""Every number surviving in the README is canonical, artifact-bound, or explicitly non-measurement.

The canonical template gate protects the decision-measurement surface.  This gate is
deliberately broader and dumber: after code, URLs, badge markup, canonical template
instances, and canonical tables are removed, even a count or census number may not
remain unless an exact allowlisted passage carries an artifact binding or a reason
the number is not a measurement.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from canonical_measurement_templates import _norm, build_inventory

ROOT = Path(__file__).resolve().parents[1]
ALLOWLIST = ROOT / "tests" / "readme_number_allowlist.json"

# ISO dates, comma-grouped integers, decimal chains (including versions), scientific
# notation, and bare decimals.  Alphanumeric strings are not split into spurious numbers.
NUMBER = re.compile(
    r"(?<![\w])(?:\d{4}-\d{2}-\d{2}|\d{1,3}(?:,\d{3})+(?:\.\d+)?|"
    r"\d+(?:\.\d+)*(?:[eE][+-]?\d+)?|\.\d+)(?![\w])"
)


def _flexible(fragment: str) -> re.Pattern[str]:
    """Match a whitespace-normalized fragment against source Markdown."""

    return re.compile(r"(?<!\S)" + re.escape(fragment).replace(r"\ ", r"\s+") + r"(?!\S)")


def _prepare_readme(text: str) -> str:
    # Fenced code is executable/example material, not prose. Inline code remains in
    # scope because versions and measured values are often written in backticks.
    text = re.sub(r"```[^\n]*\n.*?\n```", " ", text, flags=re.S)
    # Shield badges carry repository-status numbers and machinery, not measurements.
    text = re.sub(r"<img\b[^>]*shields\.io[^>]*>", " ", text)
    # Non-badge image alt text is reader-facing prose and remains in scope; the tag
    # machinery around it does not.
    text = re.sub(r'<img\b[^>]*?alt="([^"]*)"[^>]*>', r" \1 ", text)
    text = re.sub(r"<img\b[^>]*>", " ", text)
    text = re.sub(r"</?[A-Za-z][^>\n]*>", " ", text)
    # Link text stays; URL destinations (including DOI, arXiv and issue numbers in
    # the address itself) do not.
    text = re.sub(r"\]\((?:https?://|mailto:)[^)\s]+\)", "]()", text)
    text = re.sub(r"https?://\S+", " ", text)
    return text


def _without_canonical(text: str) -> str:
    inventory = build_inventory(ROOT)
    # Tables must go first: their rows are also standalone canonical instances, and
    # removing the row instances first would leave an unrecognizable header behind.
    for table in sorted(inventory.tables, key=lambda item: len(item.text), reverse=True):
        text = _flexible(_norm(table.text)).sub(" ", text)
    for instance in sorted(inventory.exact_texts(), key=len, reverse=True):
        text = _flexible(instance).sub(" ", text)
    return text


def _walk(value: Any, token: str) -> Any:
    if isinstance(value, list):
        if token.isdigit():
            return value[int(token)]
        return [_walk(item, token) for item in value]
    if isinstance(value, dict):
        if token not in value:
            raise KeyError(token)
        return value[token]
    raise KeyError(token)


def _flatten(value: Any) -> list[Any]:
    if isinstance(value, list):
        out: list[Any] = []
        for item in value:
            out.extend(_flatten(item))
        return out
    return [value]


def resolve_field(data: Any, field: str) -> Any:
    """Resolve a dotted artifact field, with explicit len/sum aggregation.

    Lists are mapped transparently when the next token names an object field, so
    ``sum(domains.recall.n_detected)`` can bind an aggregate that is deliberately
    not duplicated as a derived scalar in the artifact.  No other expression syntax
    is admitted.
    """

    aggregate: str | None = None
    path = field
    for name in ("len", "sum"):
        prefix = f"{name}("
        if path.startswith(prefix) and path.endswith(")"):
            aggregate = name
            path = path[len(prefix) : -1]
            break
    value = data
    for token in path.split("."):
        if not token:
            raise KeyError(field)
        value = _walk(value, token)
    values = _flatten(value)
    if aggregate == "len":
        if not isinstance(value, (list, dict)):
            raise TypeError(f"len() target is not a collection: {field}")
        return len(value)
    if aggregate == "sum":
        if not all(isinstance(item, (int, float)) and not isinstance(item, bool) for item in values):
            raise TypeError(f"sum() target is not numeric: {field}")
        return sum(values)
    if len(values) == 1:
        return values[0]
    return values


def rendered(value: Any) -> str:
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        return str(value)
    return str(value)


def test_readme_number_allowlist_schema_and_artifact_bindings() -> None:
    entries = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    assert isinstance(entries, list) and entries
    seen = set()
    for entry in entries:
        assert isinstance(entry.get("sentence"), str) and entry["sentence"].strip()
        assert isinstance(entry.get("value"), str) and entry["value"]
        assert entry["value"] in entry["sentence"], "allowlist value must be visible in its exact passage"
        key = (entry["sentence"], entry["value"])
        assert key not in seen, f"duplicate allowlist binding: {key}"
        seen.add(key)
        has_artifact = "artifact" in entry or "field" in entry
        has_reason = "reason" in entry
        assert has_artifact != has_reason, entry
        if has_reason:
            assert isinstance(entry["reason"], str) and len(entry["reason"]) >= 12
            continue
        artifact = entry.get("artifact")
        field = entry.get("field")
        assert isinstance(artifact, str) and artifact.startswith("results/")
        assert isinstance(field, str) and field
        path = ROOT / artifact
        assert path.exists(), artifact
        data = json.loads(path.read_text(encoding="utf-8"))
        try:
            value = resolve_field(data, field)
        except (KeyError, TypeError, IndexError) as exc:
            raise AssertionError(f"bad binding {artifact}:{field}: {exc}") from exc
        shown = rendered(value)
        displayed = entry["value"].replace(",", "")
        if isinstance(value, (int, float)) and not isinstance(value, bool) and re.fullmatch(r"-?\d+", displayed):
            # Integral counts are exact.  A prefix test here would let 2 pass against 23.
            matched = float(value).is_integer() and str(int(value)) == displayed
        else:
            matched = shown.startswith(displayed)
        numeric = isinstance(value, (int, float)) and not isinstance(value, bool)
        if not matched and numeric and re.fullmatch(r"-?\d+\.\d+", displayed):
            # Reader-facing prose often rounds an exact artifact scalar to a fixed
            # number of decimal places.  This admits only that rounding: the bound
            # artifact value must render to exactly the displayed decimal at the
            # displayed precision.
            places = len(displayed.partition(".")[2])
            matched = f"{float(value):.{places}f}" == displayed
        assert matched, f"{artifact}:{field} renders {shown!r}, not {entry['value']!r}"


def test_every_readme_number_is_bound() -> None:
    readme = _prepare_readme((ROOT / "README.md").read_text(encoding="utf-8"))
    covered = _norm(_without_canonical(readme))
    entries = json.loads(ALLOWLIST.read_text(encoding="utf-8"))

    normalized = [_norm(entry["sentence"]) for entry in entries]
    missing = [sentence for sentence in normalized if sentence not in covered]
    assert not missing, "stale allowlist passages: " + json.dumps(missing[:5], indent=2)
    for sentence in normalized:
        covered = covered.replace(sentence, " ")

    stray = []
    for match in NUMBER.finditer(covered):
        context = covered[max(0, match.start() - 90) : min(len(covered), match.end() + 110)]
        stray.append(f"{match.group(0)} in …{context}…")
    assert not stray, "unbound numbers in README:\n" + "\n".join(stray[:30])


def test_scanner_would_catch_an_unbound_number() -> None:
    # Control for a vacuous gate: the scanner must see a number in prose left after
    # canonical and allowlist removal.
    assert NUMBER.search("an unbound number, 173, remains")
