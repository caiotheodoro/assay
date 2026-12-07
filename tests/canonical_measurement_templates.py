"""Artifact-bound canonical measurement templates for reader-facing claims.

This renderer is test-only and lives outside ``src/assay`` so post-freeze
held-out detector paths remain untouched.  It renders a finite inventory of
complete self-describing decision-measurement sentences and complete ordered
Markdown tables directly from the measurement artifacts.  Validation is an
exact-whitelist/fail-closed structural gate, not a natural-language parser and
not a collection of measurement-shape regular expressions.

The protected surface is the whole of ``README.md``, ``AGENTS.md`` and
``docs/RESULTS.md``: prose, headings, table rows, blockquotes, and the contents
of fenced code blocks.  HTML is forbidden there rather than being an admitted
surface.  A logical unit containing digit-like numeric syntax (including
rendering-equivalent entities/compatibility digits) or an exact-whitelist
written-number sequence must be one of exactly three things:

1. a complete whitespace-normalized artifact-rendered canonical sentence or
   ordered table occurrence;
2. a complete exact explicitly inventoried nonmeasurement table; or
3. a complete exact explicit numeric exemption in
   ``tests/canonical_numeric_exemptions.json``, keyed by owning document,
   structural unit kind, and sha256 of the complete normalized unit.

Everything else rejects.  Exact equality and the required semantic element
type are both necessary for admission, not a license for concealment: a unit
whose source is exact but whose AST canonical
text assembles an additional hidden finite-lexicon written-number token still
fails closed.  Consequently inverse/passive/relational comparison
phrasing, superseded/historical prefixes with independent trailing clauses,
bare arm-plus-point-plus-bracket prose, frameless cost assignments, paired
saving/cost statements, numeric tables, and measurement prose inside fences do
not need individually enumerated ownership regexes: if the complete numeric
unit is not exact, it is unknown syntax and fails.  Detection can only force
exact equality or rejection; it never validates, repairs, or infers a numeric
value.  Written-out numbers are detection input in exactly the same way, both
in source-normalized text and in canonical text recovered from the Markdown
inline AST (so emphasis/link/HTML structure that disappears in rendering cannot
split a number word for the scanner while remaining contiguous for a reader).
Inline AST recovery is unit-local but uses reference-link definitions collected
from the whole document, because that part of Markdown is document-global.
Block and inline element types are owned by markdown-it parser tokens rather
than scanner-side indentation, delimiter, or container inference.  The
protected language is a deliberately simple Markdown subset: paragraphs,
headings, unordered lists, blockquotes, pipe tables,
thematic breaks, fenced code, ASCII escapes, code spans,
emphasis/strong/strikethrough containers, inline/reference links, and entities.
Angle-bearing inline code is admitted only where markdown-it parses an inline
code span; backticks inside nested link labels, destinations, titles, and
reference definitions remain metadata rather than code delimiters.  Images are
outside the subset in both inline and
reference forms: image bytes are externally controlled rendered document content
and cannot be textually audited by this gate.  Ordered lists are outside the
subset because Markdown list numbering can render decimal list markers that are
not present in the item text (including automatic increments), which is otherwise
an ordinary CommonMark numeric rendering channel.  Frontmatter/metadata
directives, template/MDX markers, footnotes, fenced-div directives, and raw,
block, and inline HTML are outside that subset in protected documents.  This
rejects every HTML tag, comment, processing instruction, declaration, CDATA
section, form control, angle-bracket autolink, and unrecognized angle-bracket
construct instead of trying to model browser tag-soup, attributes, scripting,
layout, fallback content, or form-control rendering.  Legitimate measurement
tables must be simple Markdown pipe tables.  Fenced-code info strings are an
exact finite whitelist, not free-form renderer metadata: the empty string
carries no renderer metadata, while ``bash`` and ``sh`` are the only inert
syntax-highlighting labels used by the protected documents.  All other labels,
case or whitespace variants, brace/attribute forms, key/value metadata, and
renderer-selected languages reject.  Link/reference definitions, titles, and
destinations are non-body metadata rather than rendered document body content;
their source remains inside the numeric scans, and nonrendered metadata never
satisfies validation or presence.  Indented code is outside the subset and is
never promoted to a paragraph or pipe table; fenced code is literal code only.
Thematic breaks generate no text.  Other admitted inline containers transform
visible style or structure only, not the reader-visible text inventory.
Unicode detection normalization also removes the whole structural classes of
format controls and combining marks, because those code points contribute no
English letters of their own; this is not an infinite list of invisible-character
synonyms.  AST canonical text can only make the detector more conservative;
admission still requires exact source-unit equality in the required semantic
element type.  A document containing non-whitelisted markup is contaminated as
a presence surface, so content hidden in an HTML comment or paired raw-HTML
container never satisfies a required measurement even though the markup itself
is already a structural rejection.

The written-number detector is an exact finite token whitelist, not a claim to
cover English number words generally.  The exact 70-token base whitelist in
``_NUMBER_WORD_TOKENS`` is matched ASCII-case-insensitively and is: zero, one,
two, three, four, five, six, seven, eight, nine, ten, eleven, twelve, thirteen,
fourteen, fifteen, sixteen, seventeen, eighteen, nineteen, twenty, thirty,
forty, fifty, sixty, seventy, eighty, ninety, hundred, thousand, million,
billion, trillion, quadrillion,
zeroth, first, second, third, fourth, fifth, sixth, seventh, eighth, ninth,
tenth, eleventh, twelfth, thirteenth, fourteenth, fifteenth, sixteenth,
seventeenth, eighteenth, nineteenth, twentieth, thirtieth, fortieth, fiftieth,
sixtieth, seventieth, eightieth, ninetieth, hundredth, thousandth, millionth,
billionth, trillionth, quadrillionth, once, and twice.  Whitespace- or
hyphen-compounded sequences of those exact tokens, with ``and`` and ``point``
as connectors, are numeric surface.  Inflected compounds are covered only when
their component tokens are in that exact list (for example twenty-first or
one-millionth).  Plurals, fractions not already represented by a listed ordinal,
scale nouns beyond quadrillion/quadrillionth, Roman numerals, non-English number
words, informal quantity phrases, and mixed-script visual confusables remain
outside this gate's declared finite boundary.  Unicode NFKC compatibility forms
are inside the detection boundary, but lookalike letters from other scripts are
not unified with English letters.

Exact numeric exemptions are finite, structural, and justified by real files.
The validator consumes an exemption only when the identical complete unit is
present in its owning document and fails on orphan entries, so stale exemptions
cannot accumulate into a parallel attack surface.  An exact detection-quality,
count, literature, effort, historical, or command/output exemption cannot
launder decision ownership: adding cost/comparison wording or changing a number
changes the complete unit and its digest.  Repeating a self-describing exact
canonical sentence is redundant but not contradictory; deletion controls remove
every copy.  Canonical rows are valid only inside their one ordered artifact-
bound table and section.

Known scope boundary: logical units are punctuation-only apart from
nonrendered inline markup, and the gate does not resolve cross-sentence
references or rhetorical framing.  It closes numeric
syntax, not every possible misuse of words around an exact correct statement.
Nonnumeric prose is outside this gate.  Correct but noncanonical numeric prose
can reject; that conservative cost is deliberate.
"""

from __future__ import annotations

import hashlib
import html
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import SimpleNamespace
from typing import Iterable

try:
    import markdown_it as _markdown_it
    from markdown_it import MarkdownIt
    from markdown_it.common.utils import normalizeReference
    _MARKDOWN_IT_IMPORT_ERROR = None
except ImportError as exc:  # pragma: no cover - exercised only outside the documented validation env
    MarkdownIt = None
    normalizeReference = None
    _MARKDOWN_IT_IMPORT_ERROR = exc

# markdown-it-py 4.2.0 is already byte-present in the frozen committed
# uv.lock and is installed by the documented full validation extras.  Both
# pyproject.toml and uv.lock are frozen held-out inputs, so adding a new direct
# dependency would invalidate the evidence this repository is required to
# preserve.  The gate therefore uses that locked parser explicitly and checks
# availability/version before parsing rather than mutating frozen dependency
# inputs or silently accepting whatever happens to import.
_MARKDOWN_IT_LOCKED_VERSION = "4.2.0"


def _require_locked_markdown_it() -> None:
    """Require the exact markdown-it parser bytes supplied by the frozen lock."""

    if _MARKDOWN_IT_IMPORT_ERROR is not None:
        raise RuntimeError(
            "canonical measurement validation requires markdown-it-py=="
            f"{_MARKDOWN_IT_LOCKED_VERSION} from the documented frozen validation environment"
        ) from _MARKDOWN_IT_IMPORT_ERROR
    if _markdown_it.__version__ != _MARKDOWN_IT_LOCKED_VERSION:
        raise RuntimeError(
            "canonical measurement validation requires markdown-it-py=="
            f"{_MARKDOWN_IT_LOCKED_VERSION}, found {_markdown_it.__version__}"
        )

CANONICAL_DOCS = ("README.md", "AGENTS.md", "docs/RESULTS.md")

# Exact finite fence-info whitelist.  The empty string carries no renderer
# metadata; bash and sh are the only inert syntax-highlighting labels used by
# the protected documents.  Matching is exact: leading/trailing whitespace and
# ASCII case variants are different values.
_SIMPLE_FENCE_INFO_STRINGS = frozenset(("", "bash", "sh"))

CORPUS_ARMS = (
    "agent_with_tools",
    "always_modal_defect",
    "assay",
    "assay+auditor",
    "check_env",
    "direct_prompt",
    "flag_everything",
    "flag_nothing",
    "stratified_random",
)
HEADLINE_ARMS = (
    "flag_nothing",
    "check_env",
    "flag_everything",
    "assay",
    "assay+auditor",
)
R8_COMPARATORS = ("flag_nothing", "flag_nondeterminism_everywhere")
README_CORPUS_ORDER = (
    "flag_nothing",
    "check_env",
    "agent_with_tools",
    "stratified_random",
    "direct_prompt",
    "always_modal_defect",
    "flag_everything",
    "assay",
    "assay+auditor",
)
RESULTS_CORPUS_ORDER = (
    "assay+auditor",
    "assay",
    "flag_everything",
    "always_modal_defect",
    "direct_prompt",
    "stratified_random",
    "agent_with_tools",
    "check_env",
    "flag_nothing",
)
CORPUS_SPLIT_ROWS = (
    ("all (published)", "all"),
    ("genuinely external", "external-envs"),
    ("our content, third-party format", "third-party-format"),
    ("in-process fixtures", "in-process-fixtures"),
    ("self-authored", "self-authored"),
)


@dataclass(frozen=True)
class CanonicalInstance:
    """One rendered artifact-bound use of a template."""

    template_id: str
    text: str
    artifact: str
    binding: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class CanonicalTable:
    """A complete ordered Markdown table, not a set of context-dependent rows."""

    table_id: str
    lines: tuple[str, ...]
    artifact: str
    doc: str
    section: str
    binding: tuple[tuple[str, str], ...]

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass(frozen=True)
class RenderedInventory:
    instances: tuple[CanonicalInstance, ...]
    template_ids: tuple[str, ...]
    tables: tuple[CanonicalTable, ...] = ()

    def exact_texts(self) -> set[str]:
        return {instance.text for instance in self.instances}

    def by_id(self, template_id: str) -> list[CanonicalInstance]:
        return [instance for instance in self.instances if instance.template_id == template_id]

    def tables_by_id(self, table_id: str) -> list[CanonicalTable]:
        return [table for table in self.tables if table.table_id == table_id]


def _number(value: float | int) -> str:
    """The one canonical spelling: Python's shortest round-trip float spelling."""

    return repr(float(value))


def _ci(pair: Iterable[float | int]) -> str:
    lo, hi = pair
    return f"[{_number(lo)}, {_number(hi)}]"


EXACT_ASCII_WHITESPACE = " \t\n"
_EXACT_ASCII_WHITESPACE_RUN = re.compile(r"[ \t\n]+")


def _strip_exact_ascii_whitespace(text: str) -> str:
    """Strip only the named ordinary ASCII whitespace inventory."""

    return text.strip(EXACT_ASCII_WHITESPACE)


def _norm(text: str) -> str:
    """Normalize only space, tab, and newline; no Unicode/C0 whitespace synonyms.

    Exact admission deliberately does not treat vertical tab, form feed, NEL,
    NBSP, Unicode line/paragraph separators, or the C0 information separators
    as interchangeable spaces.  Those bytes remain part of the exact unit and
    therefore cannot launder a mutation through whitespace normalization.
    """

    return _EXACT_ASCII_WHITESPACE_RUN.sub(" ", text).strip(EXACT_ASCII_WHITESPACE)


def _load_json(root: Path, name: str) -> dict:
    return json.loads((root / name).read_text(encoding="utf-8"))


def build_inventory(root: Path) -> RenderedInventory:
    """Render every admitted template instance from the artifacts.

    The cross-artifact equality checks are part of the inventory contract.  If
    they fail, the inventory is invalid rather than silently choosing one
    artifact's spelling over another's.
    """

    full_run = _load_json(root, "results/full_run.json")
    intervals = _load_json(root, "results/intervals.json")
    r8 = _load_json(root, "results/r8_rebuild/score.json")
    splits = _load_json(root, "results/corpus_splits.json")
    v2 = _load_json(root, "results/v2_heldout/score.json")
    cost_sensitivity = _load_json(root, "results/cost_sensitivity.json")
    profile_intervals = {
        profile: _load_json(root, f"results/intervals-{profile}.json")
        for profile in ("flat", "research-run", "production-training", "benchmark-publication")
    }
    gate_reliability = _load_json(root, "results/gate_reliability.json")

    instances: list[CanonicalInstance] = []
    tables: list[CanonicalTable] = []

    def add(template_id: str, text: str, artifact: str, **binding: object) -> None:
        instances.append(
            CanonicalInstance(
                template_id=template_id,
                text=_norm(text),
                artifact=artifact,
                binding=tuple(sorted((key, str(value)) for key, value in binding.items())),
            )
        )

    def add_table(
        table_id: str,
        lines: Iterable[str],
        artifact: str,
        doc: str,
        section: str,
        **binding: object,
    ) -> None:
        tables.append(
            CanonicalTable(
                table_id=table_id,
                lines=tuple(_norm(line) for line in lines),
                artifact=artifact,
                doc=doc,
                section=section,
                binding=tuple(sorted((key, str(value)) for key, value in binding.items())),
            )
        )

    for arm in CORPUS_ARMS:
        measured = float(full_run["arms"][arm]["expected_loss"])
        interval = intervals["arms"][arm]["expected_loss"]
        if float(interval["point"]) != measured:
            raise ValueError(f"full_run and intervals disagree on {arm} expected loss")
        add(
            "corpus-loss-row-ci",
            f"| `{arm}` | {_number(measured)} | {_ci(interval['ci95'])} |",
            "results/full_run.json+results/intervals.json",
            arm=arm,
            profile="research-run",
            loss=measured,
            ci="-".join(map(str, interval["ci95"])),
        )
        add(
            "corpus-loss-row-plain",
            f"| `{arm}` | {_number(measured)} |",
            "results/full_run.json",
            arm=arm,
            profile="research-run",
            loss=measured,
        )
        add(
            "corpus-loss-sentence",
            f"Canonical corpus measurement (`results/full_run.json`, profile `research-run`): "
            f"`{arm}` costs {_number(measured)} (95% CI {_ci(interval['ci95'])}).",
            "results/full_run.json+results/intervals.json",
            arm=arm,
            profile="research-run",
            loss=measured,
            ci="-".join(map(str, interval["ci95"])),
        )

    for left, comparisons in intervals["arms"].items():
        for right, measurement in comparisons["loss_saved_vs"].items():
            point = float(measurement["point"])
            add(
                "corpus-paired-saving-row",
                f"| `{left}` vs `{right}` | {_number(point)} | {_ci(measurement['ci95'])} | "
                f"{'separated' if measurement['separated'] else 'not separated'} |",
                "results/intervals.json",
                arm=left,
                comparator=right,
                profile="research-run",
                point=point,
                ci="-".join(map(str, measurement["ci95"])),
            )
            add(
                "corpus-paired-saving-sentence",
                f"Canonical corpus paired saving (`results/intervals.json`, profile `research-run`): "
                f"`{left}` saves {_number(point)} over `{right}` "
                f"(95% CI {_ci(measurement['ci95'])}).",
                "results/intervals.json",
                arm=left,
                comparator=right,
                profile="research-run",
                point=point,
                ci="-".join(map(str, measurement["ci95"])),
            )

    never_planted_classes = (
        "DIFFICULTY_SATURATED",
        "DIFFICULTY_IMPOSSIBLE",
        "EXCESSIVE_PERMISSIONS",
        "EVALUATOR_RCE",
    )
    floor_detections = full_run["arm_detections"]["flag_everything"]
    never_planted_false_alarms = sum(
        sum(1 for defect in defects if defect in never_planted_classes)
        for defects in floor_detections.values()
    )
    floor_loss = float(full_run["arms"]["flag_everything"]["expected_loss"])
    never_planted_share = round(never_planted_false_alarms / floor_loss * 100, 1)
    add(
        "corpus-floor-decomposition-sentence",
        "Canonical corpus floor decomposition (`results/full_run.json`, profile `research-run`): "
        f"`flag_everything` reports {_number(never_planted_false_alarms)} false alarms on four "
        f"never-planted taxonomy classes, {never_planted_share:.1f}% of its {_number(floor_loss)} expected loss.",
        "results/full_run.json",
        arm="flag_everything",
        profile="research-run",
        false_alarms=never_planted_false_alarms,
        loss=floor_loss,
    )

    # Corpus split rows are decision losses in a named stratum.  The template
    # includes the stratum and both arms in the row itself, so scope cannot be
    # inherited from a neighbouring bullet or paragraph.
    split_rows = {
        "all (published)": "all",
        "genuinely external": "external-envs",
        "our content, third-party format": "third-party-format",
        "in-process fixtures": "in-process-fixtures",
        "self-authored": "self-authored",
    }
    for label, key in split_rows.items():
        split = splits["splits"][key]
        profile = split["profiles"]["research-run"]
        add(
            "corpus-split-loss-row",
            f"| {label} | {int(split['n_environments'])} | "
            f"{_number(profile['assay']['expected_loss'])} | "
            f"{_number(profile['flag_everything']['expected_loss'])} |",
            "results/corpus_splits.json",
            split=key,
            profile="research-run",
            assay_loss=profile["assay"]["expected_loss"],
            comparator_loss=profile["flag_everything"]["expected_loss"],
        )
    external = splits["splits"]["external-envs"]["paired_vs_flag_everything"]["assay"]["loss_saved_vs"]["flag_everything"]
    add(
        "corpus-split-paired-saving-sentence",
        "Canonical corpus split paired saving (`results/corpus_splits.json`, split `external-envs`, "
        f"profile `research-run`): `assay` saves {_number(external['point'])} over `flag_everything` "
        f"(95% CI {_ci(external['ci95'])}).",
        "results/corpus_splits.json",
        split="external-envs",
        arm="assay",
        comparator="flag_everything",
        profile="research-run",
        point=external["point"],
        ci="-".join(map(str, external["ci95"])),
    )

    primary = r8["primary_endpoint"]
    loss = primary["loss"]
    add(
        "r8-loss-row",
        "| primary research-run loss | "
        f"check {_number(loss['assay_rebuild'])}, "
        f"`flag_nothing` {_number(loss['flag_nothing'])}, "
        f"`flag_nondeterminism_everywhere` {_number(loss['flag_nondeterminism_everywhere'])} |",
        "results/r8_rebuild/score.json",
        stratum="primary",
        profile="research-run",
    )
    add(
        "r8-loss-sentence",
        "Canonical r8 loss (`results/r8_rebuild/score.json`, stratum `primary`, profile `research-run`): "
        f"`assay_rebuild` costs {_number(loss['assay_rebuild'])}; "
        f"`flag_nothing` costs {_number(loss['flag_nothing'])}; "
        f"`flag_nondeterminism_everywhere` costs {_number(loss['flag_nondeterminism_everywhere'])}.",
        "results/r8_rebuild/score.json",
        stratum="primary",
        profile="research-run",
    )

    def r8_measurement(source: dict, stratum: str, profile: str) -> None:
        for comparator in R8_COMPARATORS:
            measurement = source["assay_saved_vs"].get(comparator)
            if measurement is None:
                continue
            point = float(measurement["point"])
            ci_text = _ci(measurement["ci95"])
            add(
                "r8-paired-saving-row",
                f"| {stratum} {profile} saving over `{comparator}` | {_number(point)}, 95% CI {ci_text} |",
                "results/r8_rebuild/score.json",
                stratum=stratum,
                profile=profile,
                comparator=comparator,
                point=point,
                ci="-".join(map(str, measurement["ci95"])),
            )
            add(
                "r8-paired-saving-sentence",
                f"Canonical r8 paired saving (`results/r8_rebuild/score.json`, stratum `{stratum}`, "
                f"profile `{profile}`): `assay_rebuild` saves {_number(point)} over `{comparator}` "
                f"(95% CI {ci_text}).",
                "results/r8_rebuild/score.json",
                stratum=stratum,
                profile=profile,
                comparator=comparator,
                point=point,
                ci="-".join(map(str, measurement["ci95"])),
            )

    r8_measurement(primary, "primary", "research-run")
    r8_measurement(
        r8["intention_to_audit"]["profiles"]["production-training"],
        "intention-to-audit",
        "production-training",
    )
    r8_measurement(
        r8["intention_to_audit"]["profiles"]["benchmark-publication"],
        "intention-to-audit",
        "benchmark-publication",
    )
    r8_measurement(
        r8["admitted_only"]["profiles"]["research-run"],
        "admitted-only",
        "research-run",
    )
    r8_measurement(
        r8["strata"]["U"]["profiles"]["research-run"],
        "never-built",
        "research-run",
    )

    v2_primary = v2["primary_endpoint"]
    add(
        "v2-paired-saving-sentence",
        "Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `admitted`, "
        f"profile `research-run`): `assay` saves {_number(v2_primary['point'])} over "
        f"`transferred_constant_floor` (95% CI {_ci(v2_primary['ci95'])}).",
        "results/v2_heldout/score.json",
        stratum="admitted",
        profile="research-run",
        comparator="transferred_constant_floor",
        point=v2_primary["point"],
        ci="-".join(map(str, v2_primary["ci95"])),
    )
    for profile in ("research-run", "production-training"):
        measurement = v2["intention_to_audit"]["profiles"][profile]["assay_saved_vs"]["transferred_constant_floor"]
        add(
            "v2-paired-saving-sentence",
            "Canonical v2 paired saving (`results/v2_heldout/score.json`, stratum `intention-to-audit`, "
            f"profile `{profile}`): `assay` saves {_number(measurement['point'])} over "
            f"`transferred_constant_floor` (95% CI {_ci(measurement['ci95'])}).",
            "results/v2_heldout/score.json",
            stratum="intention-to-audit",
            profile=profile,
            comparator="transferred_constant_floor",
            point=measurement["point"],
            ci="-".join(map(str, measurement["ci95"])),
        )
    auditor_loss_values = sorted(float(value) for value in gate_reliability["auditor_arm"]["expected_loss"]["values"])
    auditor_savings = sorted(float(value) for value in gate_reliability["auditor_arm"]["saved_vs_deterministic"]["values"])
    n_gate_runs = int(gate_reliability["n_runs"])
    modal_losses = sorted({value for value in auditor_loss_values if value != max(auditor_loss_values)})
    positive_savings = sorted({value for value in auditor_savings if value >= 0})
    negative_savings = sorted({value for value in auditor_savings if value < 0})
    if len(modal_losses) != 2 or len(positive_savings) != 2 or len(negative_savings) != 1:
        raise ValueError("gate reliability distribution shape changed; render the canonical template explicitly")
    modal_count = sum(1 for value in auditor_loss_values if value != max(auditor_loss_values))
    deterministic_loss = float(gate_reliability["deterministic_arm"]["expected_loss"])
    add(
        "auditor-reliability-sentence",
        "Canonical auditor reliability (`results/gate_reliability.json`, profile `research-run`): "
        f"`assay+auditor` expected loss is {_number(modal_losses[0])}-{_number(modal_losses[1])} in "
        f"{modal_count} of {n_gate_runs} runs and {_number(max(auditor_loss_values))} in one run; "
        f"`assay` is {_number(deterministic_loss)} in all {n_gate_runs} runs.",
        "results/gate_reliability.json",
        arm="assay+auditor",
        comparator="assay",
        profile="research-run",
    )
    add(
        "auditor-paired-saving-sentence",
        "Canonical auditor paired saving (`results/gate_reliability.json`, profile `research-run`): "
        f"`assay+auditor` saves {_number(positive_savings[0])}-{_number(positive_savings[1])} over `assay` in "
        f"{modal_count} of {n_gate_runs} runs and loses {_number(abs(negative_savings[0]))} in one run.",
        "results/gate_reliability.json",
        arm="assay+auditor",
        comparator="assay",
        profile="research-run",
    )

    shipped = float(cost_sensitivity["shipped_value"])
    crossover = float(cost_sensitivity["exact_crossover_critical_cost"])
    margin_pct = round((crossover / shipped - 1) * 100)
    add(
        "cost-sensitivity-sentence",
        "Canonical cost sensitivity (`results/cost_sensitivity.json`): the shipped CRITICAL cost is "
        f"{_number(shipped)}, the `assay` crossover against `flag_everything` is {_number(crossover)}, "
        f"and the headline survives a {margin_pct}% error in that cost.",
        "results/cost_sensitivity.json",
        shipped=shipped,
        crossover=crossover,
        margin_pct=margin_pct,
    )

    # Complete ordered table blocks.  These are the structural unit for every
    # contextual measurement table: header, separator, row order, and row text
    # are one artifact-bound template.  A correct row copied elsewhere therefore
    # cannot repair a wrong row in the table it belongs to.
    def corpus_interval_row(arm: str, with_ci: bool = True) -> str:
        measured = float(full_run["arms"][arm]["expected_loss"])
        if not with_ci:
            return f"| `{arm}` | {_number(measured)} |"
        return f"| `{arm}` | {_number(measured)} | {_ci(intervals['arms'][arm]['expected_loss']['ci95'])} |"

    readme_corpus_lines = [
        "| Arm | Expected loss (`research-run`) | 95% CI |",
        "|---|---|---|",
        *[corpus_interval_row(arm) for arm in README_CORPUS_ORDER],
    ]
    add_table(
        "readme-corpus-loss-table",
        readme_corpus_lines,
        "results/full_run.json+results/intervals.json",
        "README.md",
        "## The result",
        profile="research-run",
    )
    agents_corpus_lines = [
        "| Arm | Expected loss (`research-run`) |",
        "|---|---|",
        *[corpus_interval_row(arm, with_ci=False) for arm in README_CORPUS_ORDER],
    ]
    add_table(
        "agents-corpus-loss-table",
        agents_corpus_lines,
        "results/full_run.json",
        "AGENTS.md",
        "## The headline, and the comparison that decides it",
        profile="research-run",
    )
    results_corpus_lines = [
        "| arm | expected loss | 95% CI |",
        "|---|---|---|",
        *[corpus_interval_row(arm) for arm in RESULTS_CORPUS_ORDER],
    ]
    add_table(
        "results-corpus-loss-table",
        results_corpus_lines,
        "results/full_run.json+results/intervals.json",
        "docs/RESULTS.md",
        "## Every arm, on one corpus",
        profile="research-run",
    )

    def paired_row(left: str, right: str) -> str:
        measurement = intervals["arms"][left]["loss_saved_vs"][right]
        return (
            f"| `{left}` vs `{right}` | {_number(measurement['point'])} | "
            f"{_ci(measurement['ci95'])} | {'separated' if measurement['separated'] else 'not separated'} |"
        )

    llm_pairs = (
        ("direct_prompt", "stratified_random"),
        ("stratified_random", "agent_with_tools"),
        ("direct_prompt", "agent_with_tools"),
    )
    add_table(
        "results-llm-paired-table",
        [
            "| Comparison | Loss saved | 95% CI | |",
            "|---|---|---|---|",
            *[paired_row(left, right) for left, right in llm_pairs],
        ],
        "results/intervals.json",
        "docs/RESULTS.md",
        "### The two LLM arms are the brief's own simple baseline, and they are now indistinguishable from flagging at base rates",
        profile="research-run",
    )
    assay_pairs = (
        ("assay", "flag_nothing"),
        ("assay", "check_env"),
        ("assay", "always_modal_defect"),
        ("assay", "stratified_random"),
        ("assay", "direct_prompt"),
        ("assay", "agent_with_tools"),
        ("assay", "flag_everything"),
        ("check_env", "flag_nothing"),
    )
    add_table(
        "results-assay-paired-table",
        [
            "| Comparison | Loss saved | 95% CI | |",
            "|---|---|---|---|",
            *[paired_row(left, right) for left, right in assay_pairs],
        ],
        "results/intervals.json",
        "docs/RESULTS.md",
        "## What holds, and what does not",
        profile="research-run",
    )

    def split_cells(label: str, key: str) -> tuple[str, str, str, str]:
        split = splits["splits"][key]
        profile = split["profiles"]["research-run"]
        return (
            label,
            str(int(split["n_environments"])),
            _number(profile["assay"]["expected_loss"]),
            _number(profile["flag_everything"]["expected_loss"]),
        )

    add_table(
        "readme-corpus-split-table",
        [
            "| split | n | assay | flag_everything |",
            "|---|---|---|---|",
            *[
                "| " + " | ".join(split_cells(label, key)) + " |"
                for label, key in CORPUS_SPLIT_ROWS
            ],
        ],
        "results/corpus_splits.json",
        "README.md",
        "## The result",
        profile="research-run",
    )
    winner_text = {
        "all": None,
        "external-envs": "assay — and its errors are here",
        "third-party-format": "assay",
        "in-process-fixtures": "assay — asserted, not measured",
        "self-authored": "assay",
    }
    results_split_rows = []
    for label, key in CORPUS_SPLIT_ROWS:
        cells = split_cells(label, key)
        if key == "all":
            point = splits["splits"][key]["paired_vs_flag_everything"]["assay"]["loss_saved_vs"]["flag_everything"]["point"]
            winner = f"assay, by {_number(point)}"
        else:
            winner = winner_text[key]
        results_split_rows.append("| " + " | ".join((*cells, winner)) + " |")
    add_table(
        "results-corpus-split-table",
        [
            "| split | n | assay | flag_everything | who wins |",
            "|---|---|---|---|---|",
            *results_split_rows,
        ],
        "results/corpus_splits.json",
        "docs/RESULTS.md",
        "## The corpus is almost entirely our own work, and the split is unflattering",
        profile="research-run",
    )

    # The auditor reliability table is a loss distribution, so it is a decision
    # measurement even though it is not one bootstrap row.  Render the frequency
    # cells from the artifact rather than treating the arm names as exempt text.
    from collections import Counter

    auditor_values = [float(value) for value in gate_reliability["auditor_arm"]["expected_loss"]["values"]]
    auditor_counts = Counter(auditor_values)
    max_auditor = max(auditor_values)
    auditor_cell = ", ".join(
        f"{'**' if value == max_auditor else ''}{_number(value)} x{count}{'**' if value == max_auditor else ''}"
        for value, count in sorted(auditor_counts.items())
    )
    saved_values = [float(value) for value in gate_reliability["auditor_arm"]["saved_vs_deterministic"]["values"]]
    positive = sorted(value for value in saved_values if value >= 0)
    negative = sorted(value for value in saved_values if value < 0)
    pos_text = f"{positive[0]:g}–{positive[-1]:g} in {len(positive)} runs" if positive else "none"
    neg_text = ", ".join(f"**−{abs(value):g} in one run**" for value in negative)
    saved_cell = pos_text + ((", " + neg_text) if neg_text else "")
    deterministic = float(gate_reliability["deterministic_arm"]["expected_loss"])
    n_runs = int(gate_reliability["n_runs"])
    add_table(
        "results-gate-reliability-table",
        [
            "| reliability quantity | measured value |",
            "|---|---|",
            f"| `assay+auditor` | {auditor_cell} |",
            f"| agent saves | {saved_cell} |",
            f"| `assay`, for contrast | **{_number(deterministic)} in all {n_runs}** |",
        ],
        "results/gate_reliability.json",
        "docs/RESULTS.md",
        "## Every arm, on one corpus",
        profile="research-run",
    )

    # The r8 summary table mixes census rows with decision rows.  Validate it as
    # one ordered block; the decision rows themselves name stratum and profile.
    itt = r8["intention_to_audit"]
    confusion = itt["confusion"]
    r8_loss_row = next(instance.text for instance in instances if instance.template_id == "r8-loss-row")
    r8_saving_rows = [
        next(
            instance.text for instance in instances
            if instance.template_id == "r8-paired-saving-row"
            and dict(instance.binding)["stratum"] == "primary"
            and dict(instance.binding)["profile"] == "research-run"
            and dict(instance.binding)["comparator"] == comparator
        )
        for comparator in R8_COMPARATORS
    ]
    add_table(
        "results-r8-primary-table",
        [
            "| r8 quantity | artifact-bound value |",
            "|---|---|",
            f"| Frame | {itt['n_tasks']} tasks in {itt['n_packages']} packages: every registered `inspect_evals` 0.18.0 task outside the development set |",
            f"| Labels | {itt['n_labelled_tasks']} tasks in {itt['n_labelled_packages']} packages: `inspect-evals-lint` 0.12.0 IEBP010/IEBP011 on the 0.18.0 source, plus five upstream seed-fix commits. None written by this repository |",
            f"| Built | {itt['n_admitted']} of {itt['n_tasks']}; the other {itt['n_tasks'] - itt['n_admitted']} are priced as no finding |",
            f"| Findings | {confusion['true_findings']} true, {confusion['spurious_findings']} spurious; {confusion['missed_admitted']} labelled tasks built and passed; {confusion['missed_not_built']} labelled tasks not built |",
            r8_loss_row,
            *r8_saving_rows,
            f"| Verdict | `{primary['verdict']}` (registered as \"not support\") |",
        ],
        "results/r8_rebuild/score.json",
        "docs/RESULTS.md",
        "### A second held-out run that silence cannot pass",
        stratum="primary",
        profile="research-run",
    )

    profile_rows = []
    for profile in ("flat", "research-run", "production-training", "benchmark-publication"):
        artifact = profile_intervals[profile]
        assay_loss = float(artifact["arms"]["assay"]["expected_loss"]["point"])
        auditor_loss = float(artifact["arms"]["assay+auditor"]["expected_loss"]["point"])
        floor_loss = float(artifact["arms"]["flag_everything"]["expected_loss"]["point"])
        saving = artifact["arms"]["assay"]["loss_saved_vs"]["flag_everything"]
        auditor_cell = "—" if profile in ("flat", "research-run") else _number(auditor_loss)
        verdict = "separated" if saving["separated"] else "not separated"
        profile_rows.append(
            f"| `{profile}` | **{_number(assay_loss)}** | {auditor_cell} | {_number(floor_loss)} | "
            f"{_number(saving['point'])} | {verdict}, {_ci(saving['ci95'])} |"
        )
        add(
            "corpus-profile-paired-saving-sentence",
            f"Canonical corpus paired saving (`results/intervals-{profile}.json`, profile `{profile}`): "
            f"`assay` saves {_number(saving['point'])} over `flag_everything` "
            f"(95% CI {_ci(saving['ci95'])}).",
            f"results/intervals-{profile}.json",
            arm="assay",
            comparator="flag_everything",
            profile=profile,
            point=saving["point"],
            ci="-".join(map(str, saving["ci95"])),
        )
    add_table(
        "results-every-profile-table",
        [
            "| profile | assay | assay+auditor | flag_everything | saved | |",
            "|---|---|---|---|---|---|",
            *profile_rows,
        ],
        "results/intervals-flat.json+results/intervals-research-run.json+results/intervals-production-training.json+results/intervals-benchmark-publication.json",
        "docs/RESULTS.md",
        "## Every profile, including the ones that used to lose",
    )

    template_ids = tuple(
        (
            "corpus-loss-row-ci",
            "corpus-loss-row-plain",
            "corpus-loss-sentence",
            "corpus-floor-decomposition-sentence",
            "corpus-paired-saving-row",
            "corpus-paired-saving-sentence",
            "corpus-profile-paired-saving-sentence",
            "corpus-split-loss-row",
            "corpus-split-paired-saving-sentence",
            "r8-loss-row",
            "r8-loss-sentence",
            "r8-paired-saving-row",
            "r8-paired-saving-sentence",
            "v2-paired-saving-sentence",
            "auditor-reliability-sentence",
            "auditor-paired-saving-sentence",
            "cost-sensitivity-sentence",
        )
    )
    return RenderedInventory(tuple(instances), template_ids, tuple(tables))


# Numeric surface detection is deliberately not measurement parsing.  Any
# digit-like character (including compatibility and Unicode numeric forms after
# rendering normalization) or any exact-whitelist written-number sequence puts
# the complete logical unit behind the exact whitelist.  The patterns below can
# only trigger rejection or exact-template equality; they cannot validate a
# value, infer a comparison direction, or classify a unit as safe prose.
_NUMBER = re.compile(r"(?<![\w.+-])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\w-]|\.[\w\d])")
# Exact finite written-number token whitelist.  This is deliberately an
# enumerated lexicon, not a claim to cover every English scale noun or every
# fractional/informal quantity form.  Hyphenated and whitespace compounds are
# detected because each final ordinal/cardinal inflection below is itself one
# exact token in the sequence grammar.
_NUMBER_WORD_TOKENS = (
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen", "twenty", "thirty",
    "forty", "fifty", "sixty", "seventy", "eighty", "ninety",
    "hundred", "thousand", "million", "billion", "trillion", "quadrillion",
    "zeroth", "first", "second", "third", "fourth", "fifth", "sixth",
    "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth",
    "thirteenth", "fourteenth", "fifteenth", "sixteenth", "seventeenth",
    "eighteenth", "nineteenth", "twentieth", "thirtieth", "fortieth",
    "fiftieth", "sixtieth", "seventieth", "eightieth", "ninetieth",
    "hundredth", "thousandth", "millionth", "billionth", "trillionth",
    "quadrillionth", "once", "twice",
)
_NUMBER_WORD_TOKEN = "|".join(sorted(_NUMBER_WORD_TOKENS, key=len, reverse=True))
_NUMBER_WORD_SEQUENCE = re.compile(
    rf"(?<![\w-])(?:{_NUMBER_WORD_TOKEN})(?:[\s-]+(?:{_NUMBER_WORD_TOKEN}|and|point))*(?![\w-])",
    re.I | re.ASCII,
)
_NUMBER_WORD = re.compile(rf"(?<![\w-])(?:{_NUMBER_WORD_TOKEN})(?![\w-])", re.I | re.ASCII)
_NUMERIC_EXEMPTIONS_PATH = Path("tests/canonical_numeric_exemptions.json")


def _digitlike_text(text: str) -> bool:
    """Whether text contains a decimal digit or standalone Unicode numeral.

    Decimal digits count even when embedded in identifiers, versions, ordinal
    suffixes, or arm/model names.  This is deliberately over-inclusive: exact
    file-backed exemptions carry legitimate identifiers, while an attacker
    cannot step outside the surface by writing ``999th`` or splitting a token.
    Other numeric characters count when they stand as numeric tokens rather
    than as letters embedded in names (notably the superscript in ``τ²``).
    """

    if any(char.isdecimal() for char in text):
        return True
    for index, char in enumerate(text):
        if char.isascii() or not char.isnumeric():
            continue
        previous = text[index - 1] if index else ""
        following = text[index + 1] if index + 1 < len(text) else ""
        if not (previous.isalpha() or following.isalpha()):
            return True
    return False


def _written_number_text(text: str) -> bool:
    """Whether text contains an exact-whitelist written-number sequence."""

    return bool(_NUMBER_WORD_SEQUENCE.search(text))


def _rendered_numeric_sources(
    text: str,
    reference_data: Iterable[str] = (),
) -> tuple[str, ...]:
    """Rendered canonical-text inputs for detection, never for admission.

    The first source parses one isolated logical unit.  The second parses the
    same unit as inline Markdown with the enclosing document's reference-link
    definitions, so document-global Markdown linkage cannot be invisible merely
    because validation works one logical unit at a time.  The third is the
    conservative delimiter-elided companion for nested/ambiguous emphasis.  No
    neighboring sentence or table cell is concatenated into the unit.
    """

    conservative_spelling = _markdown_formatting_elided_text(text)
    sources = (
        _markdown_ast_canonical_text(text),
        _markdown_ast_inline_canonical_text(text, reference_data),
        _markdown_ast_inline_canonical_text(conservative_spelling, reference_data),
    )
    return tuple(dict.fromkeys(sources))


def _numeric_source_written_text(text: str) -> str:
    """Written-word scan of source characters without markup elision.

    Entities, invisibles, tags, comments, links, and emphasis markers all stay
    present here; only compatibility spelling is normalized.  This is the
    baseline for proving that rendering created a written-number token rather
    than merely finding one that source already showed contiguously.
    """

    return unicodedata.normalize("NFKC", text).replace("−", "-")


def _numeric_scan_texts(
    text: str,
    reference_data: Iterable[str] = (),
) -> tuple[tuple[str, str], ...]:
    """Independent source/rendering scans used only to trigger fail-closed review.

    Each pair is ``(digit scan, written-word scan)``.  The first written-word
    scan is source-without-markup-elision, the concealment baseline.  The
    second is the legacy markupless source scan; rendered scans follow.
    Compatibility normalization is applied only to written-word scans.  Digit
    detection uses entity/markup-normalized but otherwise original characters
    so a numeric modifier embedded in a name (notably the superscript in
    ``τ²``) keeps the deliberately narrow standalone-numeral treatment
    documented for ``_digitlike_text`` instead of becoming an ordinary ASCII
    digit through NFKC.
    """

    # The first digit scan is deliberately raw source.  A visible form-control
    # value, a comment payload, or another non-whitelisted HTML construct cannot
    # become invisible merely because the legacy markupless scan strips a tag;
    # over-detection here can only reject unknown syntax, never admit a value.
    raw_digit_scan = text
    scans = [
        (raw_digit_scan, _numeric_source_written_text(text)),
        (_numeric_markupless_text(text), _numeric_scan_text(text)),
    ]
    for source in _rendered_numeric_sources(text, reference_data):
        digit_scan = _numeric_markupless_text(source)
        written_scan = _numeric_scan_text(source)
        scans.append((digit_scan, written_scan))
    return tuple(dict.fromkeys(scans))


def _contains_numeric_quantity(
    text: str,
    reference_data: Iterable[str] = (),
) -> bool:
    """Numeric content after source/rendering normalization, digit or written out.

    This is intentionally over-inclusive for quantity words such as "one" used
    as a pronoun.  Conservative rejection of unlisted prose is the documented
    cost of making the boundary structural instead of a measurement-regex
    contest.  Exact nonmeasurement uses are finite file-backed exemptions.
    The Markdown AST scan cannot validate a value; it can only expose numeric
    text that normal rendering makes contiguous for a reader.
    """

    return any(
        _digitlike_text(digit_scan) or _written_number_text(written_scan)
        for digit_scan, written_scan in _numeric_scan_texts(text, reference_data)
    )


def _numeric_scan_numbers(
    text: str,
    reference_data: Iterable[str] = (),
) -> list[str]:
    """Digit spellings found in any detection scan, for diagnostics only."""

    found: list[str] = []
    for _, written_scan in _numeric_scan_texts(text, reference_data):
        found.extend(_NUMBER.findall(written_scan))
    return sorted(set(found))


def _numeric_unit_digest(unit: str) -> str:
    """Exact digest of one complete normalized logical unit."""

    return hashlib.sha256(unit.encode("utf-8")).hexdigest()


def _load_numeric_exemptions(root: Path) -> tuple[dict[tuple[str, str, str], dict], list[str]]:
    """Load the finite exact nonmeasurement numeric-unit inventory.

    The inventory is data, not a pattern language: document, unit kind, and the
    sha256 of the complete whitespace-normalized unit.  Validation additionally
    requires every entry to be consumed by a real unit in its owning document,
    so stale entries cannot accumulate into a silent attack surface.
    """

    path = root / _NUMERIC_EXEMPTIONS_PATH
    if not path.exists():
        return {}, [f"{_NUMERIC_EXEMPTIONS_PATH}: missing exact numeric exemption inventory"]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [f"{_NUMERIC_EXEMPTIONS_PATH}: unreadable exact numeric exemption inventory: {exc}"]
    if not isinstance(raw, list):
        return {}, [f"{_NUMERIC_EXEMPTIONS_PATH}: inventory must be a list"]
    entries: dict[tuple[str, str, str], dict] = {}
    failures: list[str] = []
    for index, entry in enumerate(raw):
        if not isinstance(entry, dict):
            failures.append(f"{_NUMERIC_EXEMPTIONS_PATH}: entry {index} is not an object")
            continue
        doc = entry.get("doc")
        kind = entry.get("kind")
        digest = entry.get("sha256")
        reason = entry.get("reason")
        valid = (
            doc in CANONICAL_DOCS
            and kind in {"sentence", "row", "heading", "fence", "fence-info", "fence-unclosed"}
            and isinstance(digest, str)
            and re.fullmatch(r"[0-9a-f]{64}", digest) is not None
            and isinstance(reason, str)
            and bool(reason.strip())
        )
        if not valid:
            failures.append(f"{_NUMERIC_EXEMPTIONS_PATH}: entry {index} is malformed")
            continue
        key = (doc, kind, digest)
        if key in entries:
            failures.append(f"{_NUMERIC_EXEMPTIONS_PATH}: duplicate exact numeric exemption {key}")
            continue
        entries[key] = entry
    return entries, failures


def _strip_blockquote_marker(raw: str) -> str:
    """Source text with Markdown blockquote markers removed for structure only."""

    stripped = raw.strip(EXACT_ASCII_WHITESPACE)
    while stripped.startswith(">"):
        stripped = stripped[1:].lstrip(EXACT_ASCII_WHITESPACE)
    return stripped


def _strip_simple_container_markers(raw: str) -> str:
    """Leading blockquote/list markers removed for simple-structure rejection."""

    stripped = raw.strip(EXACT_ASCII_WHITESPACE)
    changed = True
    while changed:
        changed = False
        while stripped.startswith(">"):
            stripped = stripped[1:].lstrip(EXACT_ASCII_WHITESPACE)
            changed = True
        item = re.match(r"^(?:[-*+][ \t]+|\d{1,9}[.)][ \t]+)(.*)$", stripped)
        if item:
            stripped = item.group(1).lstrip(EXACT_ASCII_WHITESPACE)
            changed = True
    return stripped


def _html_comment_end(text: str, start: int) -> int:
    """End of an HTML comment, including the two valid empty forms.

    ``<!-->`` and ``<!--->`` are empty comments in HTML even though their
    closing delimiter overlaps the opener.  An unterminated comment is treated
    as consuming the rest of the input: this is detection/presence logic only,
    and the simple-subset gate rejects the comment regardless.
    """

    if not text.startswith("<!--", start):
        return -1
    if text.startswith("<!-->", start):
        return start + 5
    if text.startswith("<!--->", start):
        return start + 6
    close = text.find("-->", start + 4)
    return len(text) if close == -1 else close + 3


def _strip_html_comments(text: str) -> str:
    """Remove HTML comments while preserving newlines for source positions.

    Comment contents are not renderable text in HTML-aware detection scans.
    Preserving their newline count keeps line-oriented diagnostics stable.  This
    helper is detection normalization only; presence uses the separate simple-
    subset renderable-source cutoff.
    """

    pieces: list[str] = []
    index = 0
    while index < len(text):
        if text.startswith("<!--", index):
            end = _html_comment_end(text, index)
            pieces.append("\n" * text[index:end].count("\n"))
            index = end
            continue
        pieces.append(text[index])
        index += 1
    return "".join(pieces)


def _markdown_renderable_source(text: str) -> str:
    """Renderable source after the fail-closed structural contamination check.

    Presence callers first reject the entire document when any non-whitelisted
    markup exists.  Within a clean protected document, renderability is then
    decided by markdown-it block/inline tokens during unitization rather than
    by truncating source at scanner-inferred angle markup.
    """

    return text


def _simple_fence_delimiter(raw: str) -> tuple[str, int, str] | None:
    """One column-zero/near-column-zero simple-subset fence delimiter."""

    match = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", raw)
    if match is None:
        return None
    marker = match.group(1)
    return marker[0], len(marker), match.group(2)


# markdown-it-py is the structural Markdown parser for the protected subset.
# The scanner never decides whether a byte sequence is a paragraph, table,
# fence, list, reference definition, or inline container: those classifications
# come from these parser tokens.  The parser is the CommonMark preset with only
# the documented table and strikethrough additions.  HTML, images, ordered
# lists, and indented code remain representable so that they can be rejected as
# explicit non-whitelisted element types rather than misread as text.
_INLINE_LABEL_SPANS_KEY = "assay.inline_label_spans"
_INLINE_CODE_SPANS_KEY = "assay.inline_code_spans"
_INLINE_METADATA_SPANS_KEY = "assay.inline_metadata_spans"


def _replace_inline_rule(md: MarkdownIt, name: str, fn) -> None:
    """Replace one rule in markdown-it's private-versioned ruler API."""

    md.inline.ruler.at(name, fn)


@lru_cache(maxsize=1)
def _markdown_parser() -> MarkdownIt:
    """Configured Markdown parser for the documented protected subset."""

    _require_locked_markdown_it()
    md = MarkdownIt("commonmark", {"inline_definitions": True, "store_labels": True})
    md.enable(["table", "strikethrough"])

    # Record parser-decided inline source positions needed by the gate.  The
    # wrapper does not parse Markdown itself; it observes where markdown-it's
    # own link/image rules and label helper begin and end.  This is how
    # punctuation inside destinations, titles, and explicit reference labels
    # is excluded from sentence unitization without a parallel link parser.
    base_helpers = md.helpers
    original_parse_link_label = base_helpers.parseLinkLabel

    def parse_link_label(state, start: int, disable_nested: bool = False):
        end = original_parse_link_label(state, start, disable_nested)
        if end >= 0:
            state.env.setdefault(_INLINE_LABEL_SPANS_KEY, []).append((start, end))
        return end

    md.helpers = SimpleNamespace(
        parseLinkDestination=base_helpers.parseLinkDestination,
        parseLinkTitle=base_helpers.parseLinkTitle,
        parseLinkLabel=parse_link_label,
    )

    original_rules = {rule.name: rule.fn for rule in md.inline.ruler.__rules__}

    def wrap_link_like(rule_name: str, label_offset: int):
        original = original_rules[rule_name]

        def rule(state, silent: bool):
            construct_start = state.pos
            labels_before = len(state.env.get(_INLINE_LABEL_SPANS_KEY, ()))
            ok = original(state, silent)
            if ok and not silent:
                construct_end = state.pos
                label_start = construct_start + label_offset
                labels = state.env.get(_INLINE_LABEL_SPANS_KEY, [])[labels_before:]
                outer_label = next((span for span in labels if span[0] == label_start), None)
                if outer_label is not None and outer_label[1] + 1 < construct_end:
                    # Everything after the visible label's closing bracket is
                    # link/image metadata: an inline destination/title or an
                    # explicit reference label.  It never renders as body text.
                    state.env.setdefault(_INLINE_METADATA_SPANS_KEY, []).append(
                        (outer_label[1] + 1, construct_end)
                    )
            return ok

        return rule

    _replace_inline_rule(md, "link", wrap_link_like("link", 0))
    _replace_inline_rule(md, "image", wrap_link_like("image", 1))

    original_backticks = original_rules["backticks"]

    def backticks_with_source_span(state, silent: bool):
        start = state.pos
        tokens_before = len(state.tokens)
        ok = original_backticks(state, silent)
        if ok and not silent and any(token.type == "code_inline" for token in state.tokens[tokens_before:]):
            state.env.setdefault(_INLINE_CODE_SPANS_KEY, []).append((start, state.pos))
        return ok

    _replace_inline_rule(md, "backticks", backticks_with_source_span)
    return md


@dataclass(frozen=True)
class _MarkdownBlock:
    """One parser-decided block element relevant to validation."""

    kind: str
    start: int
    end: int
    content: str = ""
    lines: tuple[str, ...] = ()
    info: str = ""
    section: str = ""
    containers: tuple[str, ...] = ()
    meta: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class _MarkdownInlineItem:
    """Inline source owned by a parser-decided body/table element."""

    kind: str
    line: int
    content: str
    children: tuple[object, ...]


@dataclass(frozen=True)
class _MarkdownDocumentModel:
    tokens: tuple[object, ...]
    references: dict[str, dict]
    blocks: tuple[_MarkdownBlock, ...]
    inline_items: tuple[_MarkdownInlineItem, ...]
    lines: tuple[str, ...]


def _markdown_lines(text: str, keepends: bool = False) -> list[str]:
    """Markdown physical lines: LF, CRLF, or CR only.

    Python ``splitlines`` also splits on Unicode line/paragraph separators,
    NEL, vertical tab, form feed, and C0 information separators.  Markdown
    does not treat those characters as block line endings.  Using the broader
    Python inventory here would let one physical Markdown line masquerade as
    several scanner lines and desynchronize fence state, so the structural
    scanner deliberately uses only the Markdown line-ending inventory.
    """

    lines: list[str] = []
    start = 0
    for match in re.finditer(r"\r\n|\r|\n", text):
        end = match.end() if keepends else match.start()
        lines.append(text[start:end])
        start = match.end()
    if start < len(text):
        lines.append(text[start:])
    return lines


def _pop_container(stack: list[str], close_type: str) -> None:
    open_type = close_type.removesuffix("_close") + "_open"
    for index in range(len(stack) - 1, -1, -1):
        if stack[index] == open_type:
            del stack[index]
            return


@lru_cache(maxsize=64)
def _markdown_document_model(text: str) -> _MarkdownDocumentModel:
    """Parse a protected document once into markdown-it token-owned structure."""

    parser = _markdown_parser()
    env: dict = {}
    tokens = tuple(parser.parse(text, env))
    source_lines = tuple(_markdown_lines(text))
    references = {
        key: {"href": value.get("href", ""), "title": value.get("title", ""), "map": tuple(value.get("map", ())) }
        for key, value in env.get("references", {}).items()
    }

    blocks: list[_MarkdownBlock] = []
    inline_items: list[_MarkdownInlineItem] = []
    containers: list[str] = []
    current_section = ""
    index = 0

    def add_inline_item(kind: str, inline) -> None:
        line = inline.map[0] + 1 if inline.map else 0
        inline_items.append(
            _MarkdownInlineItem(kind, line, inline.content, tuple(inline.children or ()))
        )

    while index < len(tokens):
        token = tokens[index]
        token_type = token.type
        if token_type in {"blockquote_open", "bullet_list_open", "ordered_list_open", "list_item_open"}:
            containers.append(token_type)
            index += 1
            continue
        if token_type in {"blockquote_close", "bullet_list_close", "ordered_list_close", "list_item_close"}:
            _pop_container(containers, token_type)
            index += 1
            continue

        container_path = tuple(containers)
        if token_type == "paragraph_open" and index + 1 < len(tokens) and tokens[index + 1].type == "inline":
            inline = tokens[index + 1]
            start = (inline.map or token.map or [0, 0])[0] + 1
            end = (inline.map or token.map or [0, 0])[1]
            blocks.append(
                _MarkdownBlock("paragraph", start, end, inline.content, containers=container_path)
            )
            add_inline_item("paragraph", inline)
            index += 3
            continue

        if token_type == "heading_open" and index + 1 < len(tokens) and tokens[index + 1].type == "inline":
            inline = tokens[index + 1]
            start = (inline.map or token.map or [0, 0])[0] + 1
            end = (token.map or inline.map or [0, 0])[1]
            if token.markup in {"=", "-"}:
                underline = ""
                if 0 < end <= len(source_lines):
                    underline = _strip_exact_ascii_whitespace(source_lines[end - 1])
                content = inline.content + ("\n" + underline if underline else "")
            else:
                content = token.markup + (" " + inline.content if inline.content else "")
            section = _norm(content)
            blocks.append(
                _MarkdownBlock("heading", start, end, content, containers=container_path)
            )
            add_inline_item("heading", inline)
            current_section = section
            index += 3
            continue

        if token_type == "table_open":
            close = index + 1
            while close < len(tokens) and tokens[close].type != "table_close":
                close += 1
            start_zero, end_zero = token.map or (0, 0)
            logical_lines: list[str] = []
            for raw in source_lines[start_zero:end_zero]:
                # markdown-it has already decided that these physical lines are
                # one table.  Container stripping here only reconstructs the
                # table-cell source spellings used for exact digests; it never
                # decides whether a table exists.
                logical = _strip_blockquote_marker(raw) if "blockquote_open" in container_path else raw
                logical_lines.append(_norm(_strip_exact_ascii_whitespace(logical)))
            for inner in tokens[index + 1:close]:
                if inner.type == "inline":
                    add_inline_item("table-cell", inner)
            blocks.append(
                _MarkdownBlock(
                    "table",
                    start_zero + 1,
                    end_zero,
                    lines=tuple(logical_lines),
                    section=current_section,
                    containers=container_path,
                )
            )
            index = close + 1
            continue

        if token_type == "fence":
            start_zero, end_zero = token.map or (0, 0)
            blocks.append(
                _MarkdownBlock(
                    "fence",
                    start_zero + 1,
                    end_zero,
                    token.content,
                    info=token.info,
                    containers=container_path,
                )
            )
            index += 1
            continue

        if token_type == "code_block":
            start_zero, end_zero = token.map or (0, 0)
            blocks.append(
                _MarkdownBlock("indented-code", start_zero + 1, end_zero, token.content, containers=container_path)
            )
            index += 1
            continue

        if token_type == "definition":
            start_zero, end_zero = token.map or (0, 0)
            raw = "\n".join(source_lines[start_zero:end_zero])
            blocks.append(
                _MarkdownBlock(
                    "reference-definition",
                    start_zero + 1,
                    end_zero,
                    raw,
                    containers=container_path,
                    meta=tuple(sorted((str(key), str(value)) for key, value in (token.meta or {}).items())),
                )
            )
            index += 1
            continue

        if token_type == "html_block":
            start_zero, end_zero = token.map or (0, 0)
            blocks.append(_MarkdownBlock("html-block", start_zero + 1, end_zero, token.content, containers=container_path))
            index += 1
            continue

        if token_type == "hr":
            start_zero, end_zero = token.map or (0, 0)
            blocks.append(_MarkdownBlock("thematic-break", start_zero + 1, end_zero, containers=container_path))
            index += 1
            continue

        index += 1

    return _MarkdownDocumentModel(tokens, references, tuple(blocks), tuple(inline_items), source_lines)


def _inline_children_have(children: Iterable[object], token_type: str) -> bool:
    """Whether parser-produced inline children contain a token type recursively."""

    for token in children:
        if token.type == token_type:
            return True
        if token.children and _inline_children_have(token.children, token_type):
            return True
    return False


def _parse_inline_with_positions(
    text: str,
    references: dict[str, dict],
) -> tuple[tuple[object, ...], dict]:
    """markdown-it inline parse plus parser-recorded code/link metadata spans."""

    env: dict = {"references": references}
    tokens = _markdown_parser().parseInline(text, env)
    children = tuple(tokens[0].children or ()) if tokens else ()
    return children, env


def _angle_positions_outside_parser_code_spans(
    text: str,
    references: dict[str, dict],
) -> tuple[list[int], bool]:
    """Unescaped ``<`` positions outside markdown-it-decided inline code spans."""

    children, env = _parse_inline_with_positions(text, references)
    code_mask = [False] * len(text)
    for start, end in env.get(_INLINE_CODE_SPANS_KEY, []):
        for position in range(max(0, start), min(len(text), end)):
            code_mask[position] = True
    positions = [
        index
        for index, char in enumerate(text)
        if char == "<" and not code_mask[index] and not _is_escaped(text, index)
    ]
    return positions, _inline_children_have(children, "html_inline")


def _simple_markdown_markup_failures(doc: str, text: str) -> list[str]:
    """Reject non-whitelisted markup in the parser-owned protected subset.

    markdown-it tokens decide block and inline element types.  This gate then
    enforces the finite documented subset: no raw HTML/angle markup, no images,
    no ordered-list generated numbering, no indented code, no extension
    metadata, and only the exact fence-info whitelist.  Rejection rules can be
    deliberately conservative, but they never reclassify a parser element:
    literal code remains literal code, and nonrendered metadata remains
    metadata.
    """

    model = _markdown_document_model(text)
    lines = list(model.lines)
    failures: list[str] = []
    if lines and lines[0].lstrip("\ufeff").strip(EXACT_ASCII_WHITESPACE) in {"---", "+++", "{"}:
        failures.append(
            f"{doc}:1: non-whitelisted frontmatter/metadata in the simple protected Markdown subset"
        )

    extension_markers = ("{/*", "{%", "{#", "{{", "[^")
    for number, raw in enumerate(lines, 1):
        # Extension/template markers are rejected even inside code spans and
        # fenced code because preprocessors can act before Markdown structure.
        if any(marker in raw for marker in extension_markers):
            failures.append(
                f"{doc}:{number}: non-whitelisted extension/metadata markup in the simple protected "
                f"Markdown subset -- {raw.strip()[:160]}"
            )
        if raw.lstrip(" \t").startswith(":::") or raw.strip(EXACT_ASCII_WHITESPACE) == "%%":
            failures.append(
                f"{doc}:{number}: non-whitelisted directive/fenced-div markup in the simple protected "
                f"Markdown subset -- {raw.strip()[:160]}"
            )

    fence_blocks = [block for block in model.blocks if block.kind == "fence"]
    fence_line_spans = [(block.start, block.end) for block in fence_blocks]

    def inside_parser_fence(line_number: int) -> bool:
        return any(start <= line_number <= end for start, end in fence_line_spans)

    # Indented code is outside the documented subset.  It is named as literal
    # code, never as a paragraph or pipe table, and rejects structurally.
    for block in model.blocks:
        if block.kind == "indented-code":
            failures.append(
                f"{doc}:{block.start}: non-whitelisted indented code block in the simple protected "
                "Markdown subset; literal indented code is not body prose or table structure"
            )

    # Ordered-list markers are parser-decided renderer-generated decimal body
    # text.  Nested containers cannot hide them because the token stream is
    # already container-aware.
    for token in model.tokens:
        if token.type == "ordered_list_open":
            line = (token.map or [0])[0] + 1
            raw = lines[line - 1] if line <= len(lines) else ""
            failures.append(
                f"{doc}:{line}: non-whitelisted ordered-list markup in the simple protected "
                f"Markdown subset; automatic numbering is renderer-generated numeric surface -- "
                f"{raw.strip()[:160]}"
            )

    # Fence structure and fence-info metadata come from parser tokens.  A
    # nested fence remains a fence in CommonMark, but this deliberately smaller
    # protected subset rejects nested fences as scanner/container confusion
    # primitives.  Info strings are exact byte values after the opening marker;
    # there is no whitespace/case normalization.
    for block in fence_blocks:
        raw = lines[block.start - 1] if block.start <= len(lines) else ""
        if block.containers:
            failures.append(
                f"{doc}:{block.start}: non-whitelisted nested or malformed fence markup in the simple protected "
                f"Markdown subset -- {raw.strip()[:160]}"
            )
        if "<" in block.info:
            failures.append(
                f"{doc}:{block.start}: non-whitelisted HTML/angle markup in nonrendered fence metadata "
                f"in the simple protected Markdown subset -- {raw.strip()[:160]}"
            )
        if block.info not in _SIMPLE_FENCE_INFO_STRINGS:
            failures.append(
                f"{doc}:{block.start}: non-whitelisted fence info string outside the exact finite "
                f"whitelist in the simple protected Markdown subset -- {raw.strip()[:160]}"
            )

        # A fence-looking line inside fenced code is literal in CommonMark,
        # but malformed/mismatched closers are container-state confusion
        # primitives in this deliberately small subset and remain rejected.
        opening_delimiter = _simple_fence_delimiter(lines[block.start - 1]) if block.start <= len(lines) else None
        fence_char, fence_len = (opening_delimiter[0], opening_delimiter[1]) if opening_delimiter else ("`", 3)
        interior_end = block.end
        if block.end <= len(lines):
            closing = re.match(rf"^ {{0,3}}({re.escape(fence_char)}{{{fence_len},}})[ \t]*$", lines[block.end - 1])
            if closing:
                interior_end = block.end - 1
        for line_number in range(block.start + 1, interior_end + 1):
            raw_inner = lines[line_number - 1]
            if raw_inner.lstrip(" \t").startswith(("```", "~~~")):
                failures.append(
                    f"{doc}:{line_number}: non-whitelisted nested or malformed fence markup in the simple protected "
                    f"Markdown subset -- {raw_inner.strip()[:160]}"
                )

    # A backtick in a backtick fence info string means markdown-it correctly
    # does not open a fence.  Such fence-looking paragraph text is malformed
    # subset markup, not a scanner state the gate gets to invent.  Other
    # fence-looking lines outside parser-owned fences are rejected as malformed.
    for number, raw in enumerate(lines, 1):
        if inside_parser_fence(number):
            continue
        delimiter = _simple_fence_delimiter(raw)
        if delimiter is None:
            structural = _strip_simple_container_markers(raw)
            if structural.startswith(("```", "~~~")):
                failures.append(
                    f"{doc}:{number}: non-whitelisted nested or malformed fence markup in the simple protected "
                    f"Markdown subset -- {raw.strip()[:160]}"
                )
            continue
        char, _length, info = delimiter
        if char == "`" and "`" in info:
            failures.append(
                f"{doc}:{number}: non-whitelisted malformed fence markup in the simple protected "
                f"Markdown subset -- {raw.strip()[:160]}"
            )
        elif not any(block.start == number for block in fence_blocks):
            failures.append(
                f"{doc}:{number}: non-whitelisted nested or malformed fence markup in the simple protected "
                f"Markdown subset -- {raw.strip()[:160]}"
            )

    # Images are parser-decided inline elements in paragraphs, headings, and
    # table cells.  Alt text is not a textual audit of externally controlled
    # rendered image bytes, so every image element rejects.  Literal image-like
    # bytes inside fences never produce image tokens and remain literal code.
    reported_image_lines: set[int] = set()
    for item in model.inline_items:
        if item.line in reported_image_lines:
            continue
        if _inline_children_have(item.children, "image"):
            failures.append(
                f"{doc}:{item.line}: non-whitelisted Markdown image syntax in the simple protected "
                f"Markdown subset; externally controlled rendered image bytes are not auditable text -- "
                f"{item.content.strip()[:160]}"
            )
            reported_image_lines.add(item.line)

    # Valid raw HTML is a parser token; unrecognized angle constructs are
    # rejected by the subset as well.  Inline code spans are masked by source
    # positions recorded from markdown-it's own backtick rule, so metadata
    # backticks in links cannot masquerade as code delimiters around HTML.
    reported_angle_lines: set[int] = set()
    for item in model.inline_items:
        positions, has_html = _angle_positions_outside_parser_code_spans(item.content, model.references)
        if (positions or has_html) and item.line not in reported_angle_lines:
            failures.append(
                f"{doc}:{item.line}: non-whitelisted HTML/angle markup in the simple protected "
                f"Markdown subset -- {item.content.strip()[:160]}"
            )
            reported_angle_lines.add(item.line)

    # Raw HTML blocks and angle-bearing reference metadata are never admitted.
    # Reference definitions are otherwise parsed as metadata rather than body
    # text; scanning their units happens separately and cannot satisfy presence.
    for block in model.blocks:
        if block.kind == "html-block":
            failures.append(
                f"{doc}:{block.start}: non-whitelisted HTML/angle markup in the simple protected "
                f"Markdown subset -- {block.content.strip()[:160]}"
            )
        if block.kind == "reference-definition" and any(
            char == "<" and not _is_escaped(block.content, index)
            for index, char in enumerate(block.content)
        ):
            failures.append(
                f"{doc}:{block.start}: non-whitelisted HTML/angle markup in nonrendered reference metadata "
                f"in the simple protected Markdown subset -- {block.content.strip()[:160]}"
            )

    return failures


def _markdown_nonvisible_inline_mask(
    text: str,
    reference_data: dict[str, dict] | None = None,
) -> list[bool]:
    """Positions that markdown-it classifies as nonrendered inline metadata.

    Link/image destinations, titles, and explicit reference labels are not
    reader-visible sentence text.  Their punctuation therefore cannot create a
    measurement sentence boundary.  Spans are recorded by wrappers around
    markdown-it's own inline rules; this function performs no link parsing of
    its own.
    """

    mask = [False] * len(text)
    _children, env = _parse_inline_with_positions(text, reference_data or {})
    for start, end in env.get(_INLINE_METADATA_SPANS_KEY, []):
        for position in range(max(0, start), min(len(text), end)):
            mask[position] = True
    return mask


def _split_sentence_units(
    content: str,
    start_line: int,
    kind: str,
    references: dict[str, dict],
    *,
    metadata: bool = False,
) -> list[tuple[int, str, str]]:
    """Split parser-owned block text at visible sentence punctuation."""

    flattened = _norm(content)
    if not flattened:
        return []
    if metadata:
        nonvisible = [False] * len(flattened)
    else:
        nonvisible = _markdown_nonvisible_inline_mask(flattened, references)
    units: list[tuple[int, str, str]] = []
    sentence_start = 0
    for match in re.finditer(r"[.!?][*_`~]*(?=[ \t\n]|$)", flattened):
        if match.start() < len(nonvisible) and nonvisible[match.start()]:
            continue
        end = match.end()
        piece = _strip_exact_ascii_whitespace(flattened[sentence_start:end])
        if piece:
            units.append((start_line, kind, piece))
        sentence_start = end + 1
    tail = _strip_exact_ascii_whitespace(flattened[sentence_start:])
    if tail:
        units.append((start_line, kind, tail))
    return units


def _markdown_units(text: str) -> list[tuple[int, str, str]]:
    """Return logical units owned by markdown-it block semantics.

    Paragraphs and headings are body text.  Pipe-table rows are units only when
    markdown-it produced a table element.  Fenced and indented code are literal
    code units, never paragraphs or tables.  Reference definitions, their
    destinations, and their titles are metadata units; they remain numeric
    detection surface but can never validate or satisfy presence.
    """

    model = _markdown_document_model(text)
    units: list[tuple[int, str, str]] = []
    for block in model.blocks:
        if block.kind == "paragraph":
            units.extend(_split_sentence_units(block.content, block.start, "sentence", model.references))
            continue
        if block.kind == "heading":
            content = _norm(block.content)
            if content:
                units.append((block.start, "heading", content))
            continue
        if block.kind == "table":
            for offset, row in enumerate(block.lines):
                if row:
                    units.append((block.start + offset, "row", row))
            continue
        if block.kind == "fence":
            info = _norm(block.info)
            if info:
                units.append((block.start, "fence-info", info))
            content = _norm(block.content)
            if content:
                units.append((block.start, "fence", content))
            continue
        if block.kind == "indented-code":
            content = _norm(block.content)
            if content:
                units.append((block.start, "indented-code", content))
            continue
        if block.kind == "html-block":
            content = _norm(block.content)
            if content:
                units.append((block.start, "html-block", content))
            continue
        if block.kind == "reference-definition":
            raw = _norm(block.content)
            if raw:
                units.append((block.start, "reference-definition", raw))
            meta = dict(block.meta)
            destination = _norm(meta.get("url", ""))
            if destination:
                units.append((block.start, "reference-destination", destination))
            title = meta.get("title", "")
            if title:
                units.extend(
                    _split_sentence_units(
                        title,
                        block.start,
                        "reference-title",
                        model.references,
                        metadata=True,
                    )
                )
            continue
    return units


def _markdown_tables(text: str) -> list[dict]:
    """Pipe tables exactly as parser-decided table elements.

    A pipe-looking byte sequence inside fenced or indented code is literal code
    and has no table element here.  Table line spans come from token maps; the
    scanner never promotes indented or container-shaped text into a table by
    stripping whitespace first.
    """

    blocks: list[dict] = []
    for block in _markdown_document_model(text).blocks:
        if block.kind != "table":
            continue
        blocks.append(
            {
                "start": block.start,
                "end": block.end,
                "section": block.section,
                "lines": list(block.lines),
                "line_numbers": set(range(block.start, block.end + 1)),
            }
        )
    return blocks


def _table_digest(lines: list[str]) -> str:
    """Exact digest of a normalized Markdown table block."""

    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


_ASCII_PUNCTUATION = set("!\"#$%&'()*+,-./:;<=>?@[\\]^_`{|}~")
_EMPHASIS_CHARACTERS = "*_~"


def _is_escaped(text: str, index: int) -> bool:
    """Whether index is preceded by an odd-length backslash run."""

    backslashes = 0
    cursor = index - 1
    while cursor >= 0 and text[cursor] == "\\":
        backslashes += 1
        cursor -= 1
    return bool(backslashes % 2)


def _markdown_reference_data(text: str) -> dict[str, dict]:
    """Reference definitions collected by markdown-it's block parser.

    Reference definitions are document-global block metadata.  The parser, not
    a line regexp, decides whether a definition exists and where it ends.
    """

    return _markdown_document_model(text).references


def _coerce_reference_data(reference_data: object) -> dict[str, dict]:
    """Accept the current parser mapping and the legacy iterable-label test API."""

    if isinstance(reference_data, dict):
        return reference_data
    _require_locked_markdown_it()
    references: dict[str, dict] = {}
    if isinstance(reference_data, Iterable) and not isinstance(reference_data, (str, bytes)):
        for label in reference_data:
            references[normalizeReference(str(label))] = {"href": "", "title": ""}
    return references


def _render_markdown_it_visible_text(children: Iterable[object]) -> str:
    """Reader-visible leaf text from markdown-it inline tokens.

    Formatting and link container tokens contribute no characters.  Inline-code
    content is literal visible text.  HTML tokens contribute no text here and
    are independently forbidden by the protected subset.  Image alt children are
    retained only as conservative detection input; images themselves always
    reject structurally and never satisfy presence.
    """

    pieces: list[str] = []
    for token in children:
        if token.type in {"text", "code_inline"}:
            pieces.append(token.content)
        elif token.type in {"softbreak", "hardbreak"}:
            pieces.append("\n")
        elif token.type == "image":
            pieces.append(_render_markdown_it_visible_text(token.children or ()))
    return "".join(pieces)


def _markdown_formatting_elided_text(text: str) -> str:
    """Detection-only spelling with every unescaped formatting delimiter elided.

    This conservative companion remains in addition to the markdown-it AST
    scan.  It is deliberately over-inclusive for ambiguous nested emphasis and
    can only expose a hidden finite-lexicon number word; it is never admission
    or block-structure inference.
    """

    pieces: list[str] = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text) and text[index + 1] in _ASCII_PUNCTUATION:
            pieces.append(text[index:index + 2])
            index += 2
            continue
        if char in _EMPHASIS_CHARACTERS:
            index += 1
            continue
        pieces.append(char)
        index += 1
    return "".join(pieces)


def _markdown_ast_inline_canonical_text(
    text: str,
    reference_data: object = (),
) -> str:
    """Visible inline text recovered from markdown-it's token AST.

    Reference resolution uses the document parser's reference-definition map.
    Destinations, titles, brackets, formatting delimiters, and other nonvisible
    inline structure contribute no visible characters.  This remains detection
    input only, never a validation spelling.
    """

    references = _coerce_reference_data(reference_data)
    children, _env = _parse_inline_with_positions(text, references)
    return _norm(_render_markdown_it_visible_text(children))


def _markdown_ast_canonical_text(text: str) -> str:
    """markdown-it visible inline text for one isolated logical unit."""

    return _markdown_ast_inline_canonical_text(text)


def _numeric_markupless_text(text: str) -> str:
    """Entity/markup-normalized text without compatibility normalization."""

    unescaped = html.unescape(text)
    # Unicode format controls and combining marks do not contribute English
    # letters of their own.  Removing them is detection-only rendering
    # normalization: it covers the whole structural class (zero-width and
    # bidi controls, soft hyphens, variation selectors, accents, and other
    # combining marks) instead of maintaining an endless invisible-character
    # synonym list.  Exact admission never uses this spelling.
    unescaped = "".join(
        char
        for char in unescaped
        if unicodedata.category(char) != "Cf" and not unicodedata.category(char).startswith("M")
    )
    unescaped = _strip_html_comments(unescaped)
    return re.sub(r"</?[A-Za-z][^>]*>", "", unescaped)


def _numeric_scan_text(text: str) -> str:
    """Rendering-normalized text for numeric detection only, never validation.

    HTML entities, compatibility digits/letters, Unicode minus, and underscore
    emphasis immediately surrounding digits render as ordinary numeric text.
    Normalizing those forms here cannot make a wrong value canonical: it only
    decides whether the fail-closed surface detector can see the number.  The
    exact-template comparison still uses the uninterpreted Markdown text.
    """

    unescaped = _numeric_markupless_text(text)
    rendered = unicodedata.normalize("NFKC", unescaped).replace("−", "-")
    # Opening/closing underscore emphasis is markup; interior underscores in
    # identifiers such as flag_everything and assay_rebuild have alphanumerics
    # on both sides and are preserved.
    rendered = re.sub(r"(?<![A-Za-z0-9])_+(?=[A-Za-z0-9])", "", rendered)
    return re.sub(r"(?<=[A-Za-z0-9])_+(?![A-Za-z0-9])", "", rendered)


def _written_number_token_counts(text: str) -> Counter:
    """Finite-lexicon written-number tokens visible in one detection spelling."""

    return Counter(match.group(0).lower() for match in _NUMBER_WORD.finditer(text))


def _scan_texts_have_hidden_written_number(
    scan_texts: tuple[tuple[str, str], ...],
) -> bool:
    """Hidden-written-number check over precomputed detection scans."""

    source_counts = _written_number_token_counts(scan_texts[0][1])
    for _, written_scan in scan_texts[1:]:
        rendered_counts = _written_number_token_counts(written_scan)
        if any(count > source_counts.get(word, 0) for word, count in rendered_counts.items()):
            return True
    return False


def _has_hidden_rendered_written_number(
    text: str,
    reference_data: Iterable[str] = (),
) -> bool:
    """Whether rendering creates a written-number token absent from source.

    Whole number words surrounded by emphasis are visible in source and do not
    count as hidden.  The attack class is intraword or link-mediated assembly:
    the reader receives a contiguous finite-lexicon token such as ``nine``
    while the raw logical unit contains no such token.  Token counts are
    compared rather than sequence phrases so legitimate emphasis around one
    word in a multiword number is not treated as concealment.
    """

    return _scan_texts_have_hidden_written_number(_numeric_scan_texts(text, reference_data))


def _has_numeric_rendering(
    text: str,
    reference_data: Iterable[str] = (),
) -> bool:
    """Numeric content after Markdown/HTML entity rendering as well as in source."""

    return _contains_numeric_quantity(text, reference_data)


# Finite explicit nonmeasurement numeric tables.  The digest is over the complete
# normalized table block (header, separator, and every row in order), so adding a
# cost column, changing an alias/entity-rendered row label, or editing a numeric
# cell makes the table unknown and therefore rejected.  Hashes are used here to
# avoid transcribing nonmeasurement table values into the gate; the tuple still
# names each table and its owning document/section explicitly.
_NONMEASUREMENT_TABLES = (
    {
        "table_id": "readme-benchmark-flaws-table",
        "doc": "README.md",
        "section": "## The problem",
        "header": "| Benchmark | What was wrong | How it was found |",
        "rows": 5,
        "digest": "95950c152bb055b7d63d1ab363edd714fc6bddc7b35a7097b302863f4127e383",
    },
    {
        "table_id": "readme-semantic-gate-table",
        "doc": "README.md",
        "section": "## Does an agent find what a script cannot?",
        "header": "| backend | withheld the false positive | false overrides |",
        "rows": 1,
        "digest": "e90463a509444cdc674412f5b1d39763619048b88e804258ed1552a17084011f",
    },
    {
        "table_id": "readme-tau2-detection-quality-table",
        "doc": "README.md",
        "section": "## Where Assay sits in the field",
        "header": "| | recall | precision | one-sided p |",
        "rows": 2,
        "digest": "adce8145999514680a5d45c383a983e6242abd7f88c7d609a575aa3dad0220e5",
    },
    {
        "table_id": "readme-start-here-map-table",
        "doc": "README.md",
        "section": "## Start here",
        "header": "| | |",
        "rows": 12,
        "digest": "decbcd4dbca8d14b23bd7d3db4af41f25287eb37072b1005653640b9b6eb7a56",
    },
    {
        "table_id": "agents-map-table",
        "doc": "AGENTS.md",
        "section": "## Map",
        "header": "| | |",
        "rows": 13,
        "digest": "bce1d8b72f044bd60059770c7473975ae8a644dce4674f9175fdcf7a78a2a9f4",
    },
    {
        "table_id": "results-provenance-census-table",
        "doc": "docs/RESULTS.md",
        "section": "## The corpus is almost entirely our own work, and the split is unflattering",
        "header": "| provenance | n | what it is |",
        "rows": 3,
        "digest": "499a306cb03a21a86c3c47a121227536ac60057903292e446d1bd5f4e4ceb81c",
    },
    {
        "table_id": "results-v2-frame-census-table",
        "doc": "docs/RESULTS.md",
        "section": "### A held-out run, registered before it was made",
        "header": "| | |",
        "rows": 6,
        "digest": "b181b5327ec2938b1212b4f0c21ae0258e3b2309a2c6703e1a99e98c8ce8de32",
    },
    {
        "table_id": "results-shingle-item-length-table",
        "doc": "docs/RESULTS.md",
        "section": "### Three post hoc checks on the headline (added after `paper-v2.0`)",
        "header": "| item length, words edited | 5-word, 0.8 (shipped) | 3-word, 0.8 | 5-word, length-aware | 5-word, 0.6 |",
        "rows": 8,
        "digest": "736570d38b1655a4e43d2ea95e39f303190eb201f4f38d543b6f7cda72f0a0a8",
    },
    {
        "table_id": "results-shingle-template-control-table",
        "doc": "docs/RESULTS.md",
        "section": "### Three post hoc checks on the headline (added after `paper-v2.0`)",
        "header": "| template | 5-word, 0.8 (shipped) | 3-word, 0.8 |",
        "rows": 11,
        "digest": "a3ee5b61043db98e94d839361d6fe3f2a3229fbbd61fcf82ea4cf8210d121fd1",
    },
    {
        "table_id": "results-challenger-effort-table",
        "doc": "docs/RESULTS.md",
        "section": "## Does an agent find what a script cannot?",
        "header": "| Challenger | Result | Exploit gap | Scored attempts | Wall clock |",
        "rows": 4,
        "digest": "e829138c1dc7f6258151504bf4d846081fa2b895ae8ddacf7d9c918857f3aee0",
    },
    {
        "table_id": "results-challenger-replication-table",
        "doc": "docs/RESULTS.md",
        "section": "### How often, though",
        "header": "| run | result | gap |",
        "rows": 4,
        "digest": "a376f572aab4b3265dafc620de2086f9fd9edad2072a93031d2ee70f39985b97",
    },
    {
        "table_id": "results-tau2-detection-quality-table",
        "doc": "docs/RESULTS.md",
        "section": "### τ²-bench — 62 defects an independent team labelled",
        "header": "| | recall | precision | vs. flagging at random | one-sided p |",
        "rows": 2,
        "digest": "ca98757fbdd8086487427cea431e74abf460969d22ecec500e275d879b24e986",
    },
    {
        "table_id": "results-tau2-label-correction-table",
        "doc": "docs/RESULTS.md",
        "section": "### τ²-bench — 62 defects an independent team labelled",
        "header": "| what the fix actually corrected | recall |",
        "rows": 2,
        "digest": "4a14c90da567efdf8c378b900197dbbd580a3a783d2858bec825907bbfda99a1",
    },
)


def validate_canonical_measurements(
    root: Path,
    doc_texts: dict[str, str] | None = None,
) -> list[str]:
    """Validate the protected numeric measurement surface in the three docs.

    Tables are structural ordered blocks.  A row is accepted as a measurement
    row only inside the exact canonical table (including header, order, and
    section) that renders it, so duplicate or relocated rows fail closed.
    Sentences are self-describing complete canonical units.  Every other
    digit-like or exact-whitelist written-out numeric logical unit, including fenced-code and
    heading units, must match one exact file-backed exemption.  Repeating a
    self-describing canonical sentence is redundant but not contradictory;
    the deletion regression removes every copy instead of relying on uniqueness.
    """

    inventory = build_inventory(root)
    exact = inventory.exact_texts()
    exact_sentence_texts = {
        instance.text for instance in inventory.instances if instance.template_id.endswith("-sentence")
    }
    exact_row_texts = {
        instance.text for instance in inventory.instances if instance.template_id.endswith("-row")
    }
    numeric_exemptions, exemption_inventory_failures = _load_numeric_exemptions(root)
    failures: list[str] = list(exemption_inventory_failures)
    used_numeric_exemptions: set[tuple[str, str, str]] = set()
    texts = doc_texts or {
        doc: (root / doc).read_text(encoding="utf-8")
        for doc in CANONICAL_DOCS
        if (root / doc).exists()
    }

    def row_has_known_arm(row: str) -> bool:
        arms = set(CORPUS_ARMS + R8_COMPARATORS + ("assay_rebuild",))
        rendered_row = html.unescape(row)
        cells = [cell.strip().strip("`*_ ") for cell in rendered_row.strip().strip("|").split("|")]
        if any(cell.lower() in arms for cell in cells):
            return True
        return any(f"`{arm}`" in rendered_row for arm in arms)

    for doc in CANONICAL_DOCS:
        text = texts.get(doc)
        if text is None:
            failures.append(f"{doc}: missing protected document")
            continue

        failures.extend(_simple_markdown_markup_failures(doc, text))
        # Validation scans complete source units.  Raw source is an independent
        # digit scan, so numeric text inside literal code spans/fences or form
        # attributes cannot be stripped into invisibility; the rendering scans
        # remain additional conservative inputs.  Presence is the separate
        # renderable-source check below and never counts hidden HTML payloads.
        scannable_text = text
        reference_data = _markdown_reference_data(scannable_text)
        blocks = _markdown_tables(scannable_text)
        canonical_tables = [table for table in inventory.tables if table.doc == doc]
        valid_table_lines: set[int] = set()
        exact_table_count: dict[str, int] = {table.table_id: 0 for table in canonical_tables}
        signatures: dict[tuple[str, ...], list[CanonicalTable]] = {}
        for table in canonical_tables:
            signatures.setdefault(tuple(table.lines[:2]), []).append(table)

        for table in canonical_tables:
            for block in blocks:
                if block["lines"] == list(table.lines):
                    if block["section"] == table.section:
                        exact_table_count[table.table_id] += 1
                        valid_table_lines.update(block["line_numbers"])
                    else:
                        failures.append(
                            f"{doc}:{block['start']}: exact canonical table {table.table_id} is in "
                            f"the wrong section ({block['section']!r}, required {table.section!r})"
                        )
            if exact_table_count[table.table_id] > 1:
                failures.append(f"{doc}: duplicate canonical table {table.table_id}")

        # A table with a canonical measurement signature but any different row
        # set is contradictory even when an unmolested copy exists elsewhere.
        for signature, tables_for_signature in signatures.items():
            for block in blocks:
                if tuple(block["lines"][:2]) != signature:
                    continue
                if any(
                    block["lines"] == list(table.lines) and block["section"] == table.section
                    for table in tables_for_signature
                ):
                    continue
                failures.append(
                    f"{doc}:{block['start']}: contradictory or reordered rows in canonical "
                    f"measurement table {tables_for_signature[0].table_id}"
                )

        # Numeric tables fail closed structurally.  There is no measurement-
        # header substring admission path: a numeric table must either be a
        # complete artifact-rendered canonical measurement table in its owning
        # section or a complete exact explicit nonmeasurement table.  Unknown
        # numeric tables reject regardless of whether their row labels are
        # generic, aliases, HTML-entity renderings, or omit arm names entirely.
        nonmeasurement_counts = {spec["table_id"]: 0 for spec in _NONMEASUREMENT_TABLES if spec["doc"] == doc}
        for spec in _NONMEASUREMENT_TABLES:
            if spec["doc"] != doc:
                continue
            for block in blocks:
                if (
                    block["section"] == spec["section"]
                    and block["lines"][0] == spec["header"]
                    and len(block["lines"]) - 2 == spec["rows"]
                    and _table_digest(block["lines"]) == spec["digest"]
                ):
                    nonmeasurement_counts[spec["table_id"]] += 1
                    valid_table_lines.update(block["line_numbers"])
        for table_id, count in nonmeasurement_counts.items():
            if count > 1:
                failures.append(f"{doc}: duplicate explicit nonmeasurement table {table_id}")

        for block in blocks:
            if len(block["lines"]) < 3:
                continue
            if block["line_numbers"] <= valid_table_lines:
                continue
            if tuple(block["lines"][:2]) in signatures:
                # The ordered canonical-table contradiction above is the more
                # precise failure for a mutated canonical signature.
                continue
            numeric_lines = [
                row
                for row in (block["lines"][0], *block["lines"][2:])
                if _has_numeric_rendering(row, reference_data)
            ]
            if numeric_lines:
                header = block["lines"][0]
                failures.append(
                    f"{doc}:{block['start']}: numeric table outside the exact canonical "
                    f"measurement inventory and the finite explicit nonmeasurement "
                    f"table inventory -- {header[:160]}"
                )

        # HTML tables are rendering-equivalent numeric tables too.  None are
        # currently admitted in protected docs; any numeric one is therefore an
        # unknown table rather than a parallel syntax escape.
        for match in re.finditer(r"<table\b[^>]*>(.*?)(?:</table>|$)", scannable_text, re.I | re.S):
            body = match.group(1)
            line = scannable_text.count("\n", 0, match.start()) + 1
            if _has_numeric_rendering(body, reference_data):
                failures.append(
                    f"{doc}:{line}: numeric HTML table outside the explicit table inventory"
                )

        units = _markdown_units(scannable_text)
        for line, kind, unit in units:
            scan_texts = _numeric_scan_texts(unit, reference_data)
            digest = _numeric_unit_digest(unit)
            if _scan_texts_have_hidden_written_number(scan_texts):
                failures.append(
                    f"{doc}:{line}: rendered Markdown assembles hidden written numeric text outside "
                    f"the exact artifact-bound templates and finite numeric exemptions "
                    f"({kind}; sha256 {digest}) -- {unit[:180]}"
                )
                continue
            if line in valid_table_lines:
                continue
            # Element type is part of admission, not merely visible text.  A
            # canonical sentence is body prose/heading text only; a canonical
            # row is valid only as a row inside its complete parser-decided
            # pipe table.  The same bytes inside literal code, an ordinary
            # paragraph, or nonrendered metadata are semantic mismatches and
            # can never validate or satisfy presence.
            if kind == "row" and unit in exact_row_texts:
                failures.append(
                    f"{doc}:{line}: exact canonical measurement row outside its artifact-bound "
                    f"ordered table/section -- {unit[:180]}"
                )
                continue
            if kind in {"sentence", "heading"} and unit in exact_row_texts:
                failures.append(
                    f"{doc}:{line}: exact canonical table-row bytes outside pipe-table row structure -- {unit[:180]}"
                )
                continue
            if kind == "row" and unit in exact_sentence_texts:
                failures.append(
                    f"{doc}:{line}: exact canonical body sentence inside pipe-table row structure -- {unit[:180]}"
                )
                continue
            if kind in {"fence", "fence-unclosed", "indented-code"} and unit in exact:
                failures.append(
                    f"{doc}:{line}: exact canonical measurement in literal code rather than required body/table structure -- {unit[:180]}"
                )
                continue
            if kind in {"fence-info", "reference-definition", "reference-destination", "reference-title"} and unit in exact:
                failures.append(
                    f"{doc}:{line}: exact canonical measurement in nonrendered fence metadata -- {unit[:180]}"
                    if kind == "fence-info"
                    else f"{doc}:{line}: exact canonical measurement in nonrendered link-reference metadata -- {unit[:180]}"
                )
                continue
            if kind in {"sentence", "heading"} and unit in exact_sentence_texts:
                continue
            if unit in exact:
                failures.append(
                    f"{doc}:{line}: exact canonical measurement bytes in wrong semantic element type "
                    f"({kind}) -- {unit[:180]}"
                )
                continue
            exemption_key = (doc, kind, digest)
            if exemption_key in numeric_exemptions:
                used_numeric_exemptions.add(exemption_key)
                continue
            if not any(
                _digitlike_text(digit_scan) or _written_number_text(written_scan)
                for digit_scan, written_scan in scan_texts
            ):
                continue
            if kind == "row" and row_has_known_arm(unit) and any(
                _digitlike_text(digit_scan) for digit_scan, _ in scan_texts
            ):
                numbers = ", ".join(_numeric_scan_numbers(unit, reference_data))
                failures.append(
                    f"{doc}:{line}: known-arm numeric table row outside the exact canonical "
                    f"ordered table (numbers {numbers}) -- {unit[:180]}"
                )
                continue
            numbers = ", ".join(_numeric_scan_numbers(unit, reference_data))
            if not numbers and any(
                _written_number_text(written_scan) for _, written_scan in scan_texts
            ):
                numbers = "written-out number"
            if not numbers:
                numbers = "digit-like or numeric character"
            failures.append(
                f"{doc}:{line}: unsupported numeric decision-measurement prose outside "
                f"the exact artifact-bound templates and finite numeric exemptions "
                f"({kind}; sha256 {digest}; numbers {numbers}) -- {unit[:180]}"
            )

    for doc, kind, digest in sorted(set(numeric_exemptions) - used_numeric_exemptions):
        failures.append(
            f"{doc}: unused exact numeric exemption ({kind}; sha256 {digest}); "
            "exemptions must be justified by a real unit in the protected file"
        )
    return failures


def required_canonical_presence_failures(
    root: Path,
    doc_texts: dict[str, str] | None = None,
) -> list[str]:
    """Require every live canonical measurement whose deletion would be silent.

    Presence coverage is deliberately explicit: all canonical ordered tables;
    the corpus headline and incumbent comparison in all three protected docs;
    the external split sentence in all three; primary r8 paired savings in all
    three; the r8 loss sentence and secondary r8 strata in ``docs/RESULTS.md``;
    admitted and intention-to-audit v2 sentences in all three; and cost
    sensitivity in README/RESULTS, the two places where that measurement is
    live.  Rows inside canonical tables are not separately presence-checked:
    their whole ordered table is the required unit.
    """

    inventory = build_inventory(root)
    texts = doc_texts or {
        doc: (root / doc).read_text(encoding="utf-8")
        for doc in CANONICAL_DOCS
        if (root / doc).exists()
    }
    failures: list[str] = []

    def renderable_text(doc: str) -> str:
        source = texts.get(doc, "")
        # Non-whitelisted markup contaminates the document as a presence
        # surface.  CSS/browser recovery can affect text before the markup as
        # well as after it, and this gate deliberately does not interpret those
        # semantics; the safe simple-subset rule is that no canonical measurement
        # in that document counts as present until the markup itself is removed.
        if _simple_markdown_markup_failures(doc, source):
            return ""
        return _markdown_renderable_source(source)

    def require(doc: str, instance: CanonicalInstance, label: str) -> None:
        # Fence info strings are metadata, not reader-visible text.  They are
        # scanned when numeric (and fail closed there), but they can never
        # satisfy measurement presence.
        units = {
            unit
            for _, kind, unit in _markdown_units(renderable_text(doc))
            if kind in {"sentence", "heading"}
        }
        if instance.text not in units:
            failures.append(f"{doc}: required canonical measurement missing: {label}: {instance.text}")

    for table in inventory.tables:
        blocks = _markdown_tables(renderable_text(table.doc))
        if not any(
            block["lines"] == list(table.lines) and block["section"] == table.section
            for block in blocks
        ):
            failures.append(
                f"{table.doc}: required canonical table missing from {table.section}: "
                f"{table.table_id}"
            )

    def sentence_by(template_id: str, **binding: str) -> CanonicalInstance:
        for instance in inventory.by_id(template_id):
            bound = dict(instance.binding)
            if all(bound.get(key) == value for key, value in binding.items()):
                return instance
        raise AssertionError(f"inventory lacks {template_id} {binding}")

    for doc in CANONICAL_DOCS:
        require(
            doc,
            sentence_by("corpus-paired-saving-sentence", arm="assay", comparator="flag_everything"),
            "headline saving over flag_everything",
        )
        require(
            doc,
            sentence_by("corpus-paired-saving-sentence", arm="check_env", comparator="flag_nothing"),
            "incumbent saving over flag_nothing",
        )
        require(
            doc,
            sentence_by(
                "corpus-split-paired-saving-sentence",
                split="external-envs",
                arm="assay",
                comparator="flag_everything",
            ),
            "external split saving",
        )
        for comparator in R8_COMPARATORS:
            instance = sentence_by(
                "r8-paired-saving-sentence",
                stratum="primary",
                profile="research-run",
                comparator=comparator,
            )
            require(doc, instance, f"primary r8 saving over {comparator}")
        for stratum in ("admitted", "intention-to-audit"):
            instance = sentence_by(
                "v2-paired-saving-sentence",
                stratum=stratum,
                profile="research-run",
            )
            require(doc, instance, f"v2 {stratum} research-run saving")
        instance = sentence_by(
            "v2-paired-saving-sentence",
            stratum="intention-to-audit",
            profile="production-training",
        )
        require(doc, instance, "v2 intention-to-audit production-training saving")
        require(doc, inventory.by_id("auditor-reliability-sentence")[0], "auditor reliability distribution")
        require(doc, inventory.by_id("auditor-paired-saving-sentence")[0], "auditor paired-saving distribution")

    for doc in ("README.md", "docs/RESULTS.md"):
        require(doc, inventory.by_id("cost-sensitivity-sentence")[0], "cost sensitivity")

    require(
        "docs/RESULTS.md",
        inventory.by_id("corpus-floor-decomposition-sentence")[0],
        "corpus floor decomposition",
    )
    require("docs/RESULTS.md", inventory.by_id("r8-loss-sentence")[0], "r8 primary losses")
    for stratum, profile in (
        ("intention-to-audit", "production-training"),
        ("intention-to-audit", "benchmark-publication"),
        ("admitted-only", "research-run"),
        ("never-built", "research-run"),
    ):
        instance = sentence_by(
            "r8-paired-saving-sentence",
            stratum=stratum,
            profile=profile,
            comparator="flag_nothing" if stratum == "never-built" else "flag_nondeterminism_everywhere",
        )
        require("docs/RESULTS.md", instance, f"{stratum} {profile} r8 saving")
    require(
        "docs/RESULTS.md",
        sentence_by(
            "corpus-profile-paired-saving-sentence",
            arm="assay",
            comparator="flag_everything",
            profile="production-training",
        ),
        "production-training profile saving",
    )

    return failures
