"""Artifact-bound canonical measurement templates for reader-facing claims.

This renderer is test-only and lives outside ``src/assay`` so post-freeze
held-out detector paths remain untouched.  It renders a finite inventory of
complete self-describing decision-measurement sentences and complete ordered
Markdown tables directly from the measurement artifacts.  Validation is an
exact-whitelist/fail-closed structural gate, not a natural-language parser and
not a collection of measurement-shape regular expressions.

The protected surface is the whole of ``README.md``, ``AGENTS.md`` and
``docs/RESULTS.md``: prose, headings, table rows, blockquotes, HTML, and the
contents of fenced code blocks.  A logical unit containing digit-like numeric
syntax (including rendering-equivalent entities/compatibility digits) or an
English written-out number sequence must be one of exactly three things:

1. a complete whitespace-normalized artifact-rendered canonical sentence or
   ordered table occurrence;
2. a complete exact explicitly inventoried nonmeasurement table; or
3. a complete exact explicit numeric exemption in
   ``tests/canonical_numeric_exemptions.json``, keyed by owning document,
   structural unit kind, and sha256 of the complete normalized unit.

Everything else rejects.  Consequently inverse/passive/relational comparison
phrasing, superseded/historical prefixes with independent trailing clauses,
bare arm-plus-point-plus-bracket prose, frameless cost assignments, paired
saving/cost statements, numeric tables, and measurement prose inside fences do
not need individually enumerated ownership regexes: if the complete numeric
unit is not exact, it is unknown syntax and fails.  Detection can only force
exact equality or rejection; it never validates, repairs, or infers a numeric
value.  Written-out numbers are detection input in exactly the same way.  The
written-number lexicon is finite English cardinal/ordinal vocabulary, not a
general multilingual number parser.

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

Known scope boundary: logical units are punctuation-only and the gate does not
resolve cross-sentence references or rhetorical framing.  It closes numeric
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
from pathlib import Path
from typing import Iterable


CANONICAL_DOCS = ("README.md", "AGENTS.md", "docs/RESULTS.md")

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


def _norm(text: str) -> str:
    """Whitespace normalization only; no case folding or markdown interpretation."""

    return re.sub(r"\s+", " ", text).strip()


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
# rendering normalization) or any written cardinal/ordinal number sequence puts
# the complete logical unit behind the exact whitelist.  The patterns below can
# only trigger rejection or exact-template equality; they cannot validate a
# value, infer a comparison direction, or classify a unit as safe prose.
_NUMBER = re.compile(r"(?<![\w.+-])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\w-]|\.[\w\d])")
_NUMBER_WORD_TOKEN = (
    r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
    r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|"
    r"thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|million|billion|"
    r"first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|"
    r"eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth|"
    r"eighteenth|nineteenth|twentieth|thirtieth|fortieth|fiftieth|sixtieth|"
    r"seventieth|eightieth|ninetieth|hundredth|thousandth|once|twice"
)
_NUMBER_WORD_SEQUENCE = re.compile(
    rf"(?<![\w-])(?:{_NUMBER_WORD_TOKEN})(?:[\s-]+(?:{_NUMBER_WORD_TOKEN}|and|point))*(?![\w-])",
    re.I,
)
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
    """Whether text contains an English written-out number sequence."""

    return bool(_NUMBER_WORD_SEQUENCE.search(text))


def _contains_numeric_quantity(text: str) -> bool:
    """Numeric content after rendering normalization, digit or written out.

    This is intentionally over-inclusive for quantity words such as "one" used
    as a pronoun.  Conservative rejection of unlisted prose is the documented
    cost of making the boundary structural instead of a measurement-regex
    contest.  Exact nonmeasurement uses are finite file-backed exemptions.
    """

    rendered = _numeric_scan_text(text)
    return _digitlike_text(text) or _written_number_text(rendered)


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

    stripped = raw.strip()
    while stripped.startswith(">"):
        stripped = stripped[1:].lstrip()
    return stripped


def _markdown_units(text: str) -> list[tuple[int, str, str]]:
    """Return ``(line, kind, normalized-text)`` for every scannable logical unit.

    Table rows are independent units outside fences.  Paragraphs hard-wrap, but
    bullets, numbered items, headings, blank lines and fenced code are hard
    boundaries: a marker in one bullet cannot classify text in another.
    Sentence splitting is punctuation-only and never resolves references or
    scope.  Fenced code is scanned as one complete ordered block rather than
    skipped; exact legitimate command/output blocks must be inventoried as
    whole blocks, so appending a measurement sentence or table inside a fence
    changes the block and fails closed.  Headings are units too.
    """

    units: list[tuple[int, str, str]] = []
    paragraph: list[str] = []
    paragraph_start = 0
    in_fence = False
    fence_start = 0
    fence_lines: list[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph, paragraph_start
        if not paragraph:
            return
        flattened = _norm(" ".join(paragraph))
        start = paragraph_start
        paragraph = []
        sentence_start = 0
        for match in re.finditer(r"[.!?][*_`]*(?=\s|$)", flattened):
            end = match.end()
            piece = flattened[sentence_start:end].strip()
            if piece:
                units.append((start, "sentence", piece))
            sentence_start = end + 1
        tail = flattened[sentence_start:].strip()
        if tail:
            units.append((start, "sentence", tail))

    def flush_fence(kind: str = "fence") -> None:
        nonlocal fence_lines
        if not fence_lines:
            return
        content = _norm(" ".join(line.strip() for line in fence_lines))
        if content:
            units.append((fence_start, kind, content))
        fence_lines = []

    for number, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        structural = _strip_blockquote_marker(raw)
        if structural.startswith("```") or structural.startswith("~~~"):
            flush_paragraph()
            fence_info = re.sub(r"^[`~]+", "", structural).strip()
            if fence_info:
                units.append((number, "fence-info", _norm(fence_info)))
            if in_fence:
                flush_fence("fence")
                in_fence = False
            else:
                in_fence = True
                fence_start = number
                fence_lines = []
            continue
        if in_fence:
            fence_lines.append(raw)
            continue
        if not stripped:
            flush_paragraph()
            continue
        if structural.startswith("#"):
            flush_paragraph()
            units.append((number, "heading", _norm(structural)))
            continue
        if structural.startswith("|"):
            flush_paragraph()
            units.append((number, "row", _norm(structural)))
            continue
        item = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.*)$", structural)
        if item:
            flush_paragraph()
            paragraph = [item.group(1)]
            paragraph_start = number
            continue
        if not paragraph:
            paragraph_start = number
        paragraph.append(structural)
    flush_paragraph()
    if in_fence:
        flush_fence("fence-unclosed")
    return units


def _markdown_tables(text: str) -> list[dict]:
    """Contiguous Markdown table blocks with line span and enclosing heading.

    GitHub-flavoured Markdown does not require outer pipes.  A table is
    recognized structurally from a pipe-containing header followed by a
    separator row, whether or not rows start with ``|``.  Rows continue while
    they contain a pipe.  Fences are **not** an invisibility cloak: pipe-table
    structure is recognized inside fenced blocks too.  Fence delimiters still
    break contiguity, and headings inside fences do not become document
    sections because they are code text rather than Markdown structure.
    """

    def table_text(raw: str) -> str:
        return _strip_blockquote_marker(raw)

    def is_separator(raw: str) -> bool:
        stripped = table_text(raw).strip("|").strip()
        if not stripped:
            return False
        cells = [cell.strip() for cell in stripped.split("|")]
        return all(re.fullmatch(r":?-+:?", cell) for cell in cells)

    blocks: list[dict] = []
    lines = text.splitlines()
    section = ""
    number = 0
    in_fence = False
    while number < len(lines):
        stripped = table_text(lines[number])
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            number += 1
            continue
        if stripped.startswith("#") and not in_fence:
            section = stripped
            number += 1
            continue
        if (
            "|" not in stripped
            or number + 1 >= len(lines)
            or not is_separator(lines[number + 1])
        ):
            number += 1
            continue

        start = number
        block_section = section
        block: list[str] = []
        while number < len(lines) and "|" in table_text(lines[number]):
            block.append(_norm(table_text(lines[number])))
            number += 1
        blocks.append(
            {
                "start": start + 1,
                "end": number,
                "section": block_section,
                "lines": block,
                "line_numbers": set(range(start + 1, number + 1)),
            }
        )
    return blocks


def _table_digest(lines: list[str]) -> str:
    """Exact digest of a normalized Markdown table block."""

    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _numeric_scan_text(text: str) -> str:
    """Rendering-normalized text for numeric detection only, never validation.

    HTML entities, compatibility digits/letters, Unicode minus, and underscore
    emphasis immediately surrounding digits render as ordinary numeric text.
    Normalizing those forms here cannot make a wrong value canonical: it only
    decides whether the fail-closed surface detector can see the number.  The
    exact-template comparison still uses the uninterpreted Markdown text.
    """

    unescaped = html.unescape(text)
    for invisible in ("\u200b", "\u200c", "\u200d", "\ufeff"):
        unescaped = unescaped.replace(invisible, "")
    unescaped = re.sub(r"<!--.*?-->", "", unescaped, flags=re.S)
    unescaped = re.sub(r"</?[A-Za-z][^>]*>", "", unescaped)
    rendered = unicodedata.normalize("NFKC", unescaped).replace("−", "-")
    # Opening/closing underscore emphasis is markup; interior underscores in
    # identifiers such as flag_everything and assay_rebuild have alphanumerics
    # on both sides and are preserved.
    rendered = re.sub(r"(?<![A-Za-z0-9])_+(?=[A-Za-z0-9])", "", rendered)
    return re.sub(r"(?<=[A-Za-z0-9])_+(?![A-Za-z0-9])", "", rendered)


def _has_numeric_rendering(text: str) -> bool:
    """Numeric content after Markdown/HTML entity rendering as well as in source."""

    return _contains_numeric_quantity(text)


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
    digit-like or written-out numeric logical unit, including fenced-code and
    heading units, must match one exact file-backed exemption.  Repeating a
    self-describing canonical sentence is redundant but not contradictory;
    the deletion regression removes every copy instead of relying on uniqueness.
    """

    inventory = build_inventory(root)
    exact = inventory.exact_texts()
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

        blocks = _markdown_tables(text)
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
                row for row in (block["lines"][0], *block["lines"][2:]) if _has_numeric_rendering(row)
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
        for match in re.finditer(r"<table\b[^>]*>(.*?)(?:</table>|$)", text, re.I | re.S):
            body = match.group(1)
            if _has_numeric_rendering(body):
                line = text.count("\n", 0, match.start()) + 1
                failures.append(
                    f"{doc}:{line}: numeric HTML table outside the explicit table inventory"
                )

        units = _markdown_units(text)
        for line, kind, unit in units:
            if line in valid_table_lines:
                continue
            if kind == "row" and unit in exact:
                failures.append(
                    f"{doc}:{line}: exact canonical measurement row outside its artifact-bound "
                    f"ordered table/section -- {unit[:180]}"
                )
                continue
            if kind != "row" and unit in exact:
                continue
            digest = _numeric_unit_digest(unit)
            exemption_key = (doc, kind, digest)
            if exemption_key in numeric_exemptions:
                used_numeric_exemptions.add(exemption_key)
                continue
            if not _contains_numeric_quantity(unit):
                continue
            if kind == "row" and row_has_known_arm(unit) and _digitlike_text(_numeric_scan_text(unit)):
                numbers = ", ".join(sorted(set(_NUMBER.findall(_numeric_scan_text(unit)))))
                failures.append(
                    f"{doc}:{line}: known-arm numeric table row outside the exact canonical "
                    f"ordered table (numbers {numbers}) -- {unit[:180]}"
                )
                continue
            numbers = ", ".join(sorted(set(_NUMBER.findall(_numeric_scan_text(unit)))))
            if not numbers and _written_number_text(_numeric_scan_text(unit)):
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

    def require(doc: str, instance: CanonicalInstance, label: str) -> None:
        units = {unit for _, _, unit in _markdown_units(texts.get(doc, ""))}
        if instance.text not in units:
            failures.append(f"{doc}: required canonical measurement missing: {label}: {instance.text}")

    for table in inventory.tables:
        blocks = _markdown_tables(texts.get(table.doc, ""))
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
