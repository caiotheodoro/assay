"""Every number surviving in the README is canonical, artifact-bound, or explicitly non-measurement.

The canonical template gate protects the decision-measurement surface.  This gate is
deliberately broader and dumber: after code, URLs, badge markup, canonical template
instances, and canonical tables are removed, even a count or census number may not
remain unless an exact allowlisted passage carries an artifact binding or a reason
the number is not a measurement.  Passage presence is not enough: every scanner-
visible numeric token inside the passage must intersect at least one token-level
binding or explicit non-measurement reason.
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


def resolve_path(data: Any, path: str) -> Any:
    value = data
    for token in path.split("."):
        if not token:
            raise KeyError(path)
        value = _walk(value, token)
    return value


def _numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def resolve_field(data: Any, field: str) -> Any:
    """Resolve a dotted artifact field, with explicit small aggregations.

    Lists are mapped transparently when the next token names an object field, so
    ``sum(domains.recall.n_detected)`` can bind an aggregate that is deliberately
    not duplicated as a derived scalar in the artifact.  ``sumlen(a,b,...)``
    sums collection lengths across explicitly named paths, and
    ``percent(part,whole)`` binds a percentage without hiding the arithmetic in
    prose.  No other expression syntax is admitted.
    """

    if field.startswith("sumlen(") and field.endswith(")"):
        paths = [part.strip() for part in field[len("sumlen(") : -1].split(",")]
        if len(paths) < 2 or not all(paths):
            raise TypeError(f"sumlen() needs at least two explicit paths: {field}")
        total = 0
        for path in paths:
            value = resolve_path(data, path)
            if not isinstance(value, (list, dict)):
                raise TypeError(f"sumlen() target is not a collection: {path}")
            total += len(value)
        return total
    if field.startswith("percent(") and field.endswith(")"):
        paths = [part.strip() for part in field[len("percent(") : -1].split(",")]
        if len(paths) != 2 or not all(paths):
            raise TypeError(f"percent() needs exactly two explicit paths: {field}")
        part = resolve_path(data, paths[0])
        whole = resolve_path(data, paths[1])
        if not (_numeric(part) and _numeric(whole)):
            raise TypeError(f"percent() targets are not numeric: {field}")
        if whole == 0:
            raise TypeError(f"percent() denominator is zero: {field}")
        return 100.0 * float(part) / float(whole)

    aggregate: str | None = None
    path = field
    for name in ("len", "sum"):
        prefix = f"{name}("
        if path.startswith(prefix) and path.endswith(")"):
            aggregate = name
            path = path[len(prefix) : -1]
            break
    value = resolve_path(data, path)
    values = _flatten(value)
    if aggregate == "len":
        if not isinstance(value, (list, dict)):
            raise TypeError(f"len() target is not a collection: {field}")
        return len(value)
    if aggregate == "sum":
        if not all(_numeric(item) for item in values):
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


def matches_display(value: Any, displayed_raw: str, *, rounded: bool = False) -> bool:
    """Whether an artifact value exactly supports its reader-facing rendering.

    Integral counts are exact.  Decimals may be exact strings or correct fixed-
    precision roundings; a mere prefix is never enough, because truncation is not
    rounding.  Integral rounded ratios (not counts) must opt in with
    ``\"rounded\": true`` so `56%` can bind 55.8 while `2` still cannot bind 2.4
    silently.
    """

    shown = rendered(value)
    displayed = displayed_raw.replace(",", "")
    if shown == displayed:
        return True
    if not _numeric(value):
        return False
    if re.fullmatch(r"-?\d+", displayed):
        if float(value).is_integer() and str(int(value)) == displayed:
            return True
        return bool(rounded) and f"{float(value):.0f}" == displayed
    if re.fullmatch(r"-?\d+\.\d+", displayed):
        places = len(displayed.partition(".")[2])
        return f"{float(value):.{places}f}" == displayed
    return False


def test_fixed_precision_rounding_is_not_prefix_truncation() -> None:
    assert not matches_display(0.7571, "0.75")
    assert matches_display(0.7571, "0.76")
    assert matches_display(0.7571, "0.7571")
    assert not matches_display(2.4, "2")
    assert matches_display(55.8, "56", rounded=True)


def test_readme_number_allowlist_schema_and_artifact_bindings() -> None:
    entries = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    assert isinstance(entries, list) and entries
    seen = set()
    for entry in entries:
        assert set(entry) <= {"sentence", "value", "artifact", "field", "reason", "rounded", "match", "contains"}, entry
        assert isinstance(entry.get("sentence"), str) and entry["sentence"].strip()
        assert isinstance(entry.get("value"), str) and entry["value"]
        assert entry["value"] in entry["sentence"], "allowlist value must be visible in its exact passage"
        key = (entry["sentence"], entry["value"], entry.get("artifact"), entry.get("field"), entry.get("reason"))
        assert key not in seen, f"duplicate allowlist binding: {key}"
        seen.add(key)
        has_artifact = "artifact" in entry or "field" in entry
        has_reason = "reason" in entry
        assert has_artifact != has_reason, entry
        if "rounded" in entry:
            assert entry["rounded"] is True and has_artifact, entry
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
        except (KeyError, TypeError, IndexError, ZeroDivisionError) as exc:
            raise AssertionError(f"bad binding {artifact}:{field}: {exc}") from exc
        rounded = entry.get("rounded") is True
        if "match" in entry:
            # A small number of independently verified outcomes exist only as a
            # textual exhibit in a frozen artifact.  This mode is explicit and
            # requires the exact evidence fragment; it is not a numeric prefix
            # or rounding rule.
            assert entry["match"] == "contains", entry
            assert isinstance(value, str), entry
            needle = entry.get("contains")
            assert isinstance(needle, str) and entry["value"] in needle and needle in value, entry
            continue
        assert "contains" not in entry, entry
        assert matches_display(value, entry["value"], rounded=rounded), (
            f"{artifact}:{field} renders {rendered(value)!r}, not {entry['value']!r}"
        )


def _value_spans(sentence: str, value: str) -> list[tuple[int, int]]:
    """Spans of numeric tokens a binding can cover inside one exact passage.

    A simple numeric binding covers only numeric tokens exactly equal to it, so
    `1` does not cover the leading digit of `10,000`.  Composite renderings such
    as `29/936` are not one scanner token; their literal span covers both numeric
    components without splitting the rational expression into unrelated integers.
    """

    if NUMBER.fullmatch(value):
        return [match.span() for match in NUMBER.finditer(sentence) if match.group(0) == value]
    spans: list[tuple[int, int]] = []
    start = 0
    while True:
        index = sentence.find(value, start)
        if index < 0:
            return spans
        spans.append((index, index + len(value)))
        start = index + len(value)


def test_value_spans_do_not_turn_a_digit_into_a_prefix_of_a_larger_number() -> None:
    sentence = "small 1 large 10,000 ratio 29/936"
    large_span = next(match.span() for match in NUMBER.finditer(sentence) if match.group(0) == "10,000")
    assert large_span not in _value_spans(sentence, "1")
    ratio_spans = _value_spans(sentence, "29/936")
    numerator = next(match.span() for match in NUMBER.finditer(sentence) if match.group(0) == "29")
    denominator = next(match.span() for match in NUMBER.finditer(sentence) if match.group(0) == "936")
    assert any(start <= numerator[0] and numerator[1] <= end for start, end in ratio_spans)
    assert any(start <= denominator[0] and denominator[1] <= end for start, end in ratio_spans)


def test_repeated_tokens_with_distinct_measurement_roles_have_distinct_bindings() -> None:
    entries = json.loads(ALLOWLIST.read_text(encoding="utf-8"))

    def fields(passage_prefix: str, value: str) -> set[str]:
        return {
            entry.get("field", "")
            for entry in entries
            if entry["sentence"].startswith(passage_prefix) and entry["value"] == value and "artifact" in entry
        }

    assert {
        "all.policies.defect.blocked_healthy.k",
        "external-envs.policies.defect.blocked_defective.n",
    } <= fields("**The exit code needs a policy to be a gate.**", "5")
    assert {
        "arm_detail.coverage.NOT_APPLICABLE",
        "their_report.summary.total_gold_issues",
    } <= fields("**ScienceAgentBench, 0 of 12,", "12")
    assert {
        "profiles.research-run.components.notice_h.value.low",
        "profiles.research-run.components.diagnose_fix_h.value.low",
    } <= fields("- The corpus is mostly self-authored.", "8")


def test_every_numeric_token_in_allowlisted_passage_is_bound() -> None:
    entries = json.loads(ALLOWLIST.read_text(encoding="utf-8"))
    by_sentence: dict[str, list[dict[str, Any]]] = {}
    for entry in entries:
        by_sentence.setdefault(_norm(entry["sentence"]), []).append(entry)

    uncovered: list[str] = []
    for sentence, sentence_entries in by_sentence.items():
        spans: list[tuple[int, int]] = []
        for entry in sentence_entries:
            spans.extend(_value_spans(sentence, entry["value"]))
        for match in NUMBER.finditer(sentence):
            if not any(match.start() < end and start < match.end() for start, end in spans):
                context = sentence[max(0, match.start() - 70) : min(len(sentence), match.end() + 90)]
                uncovered.append(f"{match.group(0)} in …{context}…")
    assert not uncovered, "numeric tokens inside allowlisted passages without any binding or reason:\n" + "\n".join(
        uncovered[:40]
    )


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
