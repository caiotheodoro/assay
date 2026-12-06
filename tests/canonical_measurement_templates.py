"""Artifact-bound canonical measurement templates for reader-facing claims.

This renderer is test-only and lives outside `src/assay` so post-freeze held-out
detector paths remain untouched.  It is intentionally not a natural-language parser.  It renders a finite
inventory of complete self-describing sentences and complete ordered Markdown
tables directly from the measurement artifacts, then accepts only byte-for-byte
template instances after ASCII whitespace normalization.  Table validation is
structural: header, separator, row order, row text, document, and enclosing
section are one unit.  A correct row elsewhere does not satisfy presence, a
contradictory additional row invalidates the table, and repeating a canonical
row is forbidden by the ordered-table rule; repeated self-describing sentences are harmless and deletion controls remove every copy.

Protected surface, deliberately narrow: expected-loss/cost/price assignments
for measured arms, paired expected-loss savings/margins/intervals for measured
arm pairs, auditor reliability/paired-saving distributions, corpus floor
decomposition, corpus split measurements, r8/v2 held-out measurements, and cost
sensitivity.  Numeric comparison syntax is closed even when its subject or
comparator is generic, pronominal, inverse, passive, or absent: a numeric unit
containing a comparison lemma (save/saved/saving/margin/over/against/vs/versus)
in any order enters exact-canonical-or-reject unless it matches one of the
finite explicit nonmeasurement forms below.  Detection can only force exact
canonical equality or rejection, never validate a value.

Exact remaining exclusions are finite and conservative: counts and census
ratios; detection-quality measurements such as recall, precision, findings and
benchmark judge outcomes when the sentence is not also a decision price or
paired-comparison claim; literature/version/effort figures; explicit
sentence-opening retired/superseded/withdrawn historical-record frames
(a bare ``previously`` or ``historically`` adverb is not an exemption); and post hoc
robustness/decomposition analyses whose numeric values are left in artifacts
rather than restated in the protected docs.  These exclusions never validate a
decision measurement.  If a numeric sentence carries arm price ownership,
paired-comparison ownership, or a CI lookalike in that decision surface,
complete-template mismatch is rejection.  Unsupported numeric
decision-measurement prose has been canonicalized or removed rather than left
outside the surface silently.  Numeric Markdown and HTML tables are likewise
closed: a table with numeric content is either one exact artifact-rendered
canonical measurement table or one exact explicitly inventoried nonmeasurement
table; unknown numeric tables in protected docs reject regardless of row
labels, aliases, or entity-rendered spellings.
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


_NUMBER = re.compile(r"(?<![\w.+-])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\w-]|\.[\w\d])")
_BRACKET_PAIR = re.compile(r"\[\s*[-+]?\d+(?:\.\d+)?\s*,\s*[-+]?\d+(?:\.\d+)?\s*\]")
_PRICE_WORD = re.compile(r"\b(?:expected\s+loss|loss(?:es)?|costs?|cost|prices?|priced|price)\b", re.I)
_NUMERIC_TOKEN = r"[-+]?\d+(?:\.\d+)?"
_COMPARISON_TERM = r"(?:saves?|saved|savings?|margins?|over|against|vs\.?|versus)"
# Order-invariant comparison syntax.  Because this predicate is evaluated only
# after a number has been found in the same logical unit, any comparison lemma
# anywhere in that unit is comparison syntax in either order.  There is no
# proximity or auxiliary-verb window for an attacker to step outside.  Win/beat
# /lose-by forms remain comparison syntax even though they are not needed for
# the save/margin closure itself.
_COMPARISON_SHAPE = re.compile(
    rf"(?:\b{_COMPARISON_TERM}\b"
    rf"|\b(?:loses?|lost|worse|wins?|won|beats?|beat)\b[^.!?]{{0,80}}?\bby\s+{_NUMERIC_TOKEN}\b)",
    re.I,
)
_DECISION_COMPARISON_LEMMA = re.compile(r"\b(?:saves?|saved|savings?|margins?)\b", re.I)
_SCORE_WORD = re.compile(r"\b(?:scores?|scored|returns?|returned|yields?|yielded|reports?|reported)\s+", re.I)
_CI_WORD = re.compile(r"\b(?:CI|C\.I\.|confidence[-\s]+interval|interval)\b", re.I)
_FRAME_WORD = re.compile(
    r"\b(?:research-run|production-training|benchmark-publication|r8_rebuild|rebuild\s+frame|expected\s+loss)\b",
    re.I,
)
_MEASUREMENT_SUBJECT = re.compile(r"\b(?:check|comparator|assay_rebuild)\b|(?<![a-z0-9_])assay\.rebuild(?![a-z0-9_])", re.I)
# A historical record is exempt only when it explicitly says it is retired,
# superseded, withdrawn, or otherwise non-current.  Bare adverbs such as
# "previously" and "historically" are not exemptions: they are exactly the
# laundering tokens this gate exists to reject.
_EXPLICIT_RETIRED = re.compile(
    r"^\s*(?:"
    r"(?:this|the)\s+superseded\s+historical\s+(?:record|figure)\s+is\s+(?:retained\s+only\s+for\s+provenance|that)\b"
    r"|superseded\s+historical\s+record\s*:"
    r"|in\s+(?:a|the)\s+superseded\s+(?:historical\s+(?:record|figure|measurement|result)|\d+(?:\.\d+)?-environment\s+computation)\b"
    r"|historical\s*,\s*superseded\s*(?:—|--?)"
    r"|(?:this|the)\s+(?:retired|withdrawn|retracted)\s+(?:historical\s+)?(?:claim|record|figure|measurement|result)\s*(?::|,|\s+is\b)"
    r")",
    re.I,
)


def _is_explicit_retired_record(sentence: str) -> bool:
    """Whether the retired/superseded marker grammatically owns this unit.

    The marker is one of the finite sentence-opening record frames above and
    must precede the first numeric/price/comparison token in the same logical
    unit.  A trailing, conditional, or unrelated use of "superseded" is not a
    historical context for the claim and cannot suppress ownership.
    """

    marker = _EXPLICIT_RETIRED.search(sentence.replace("*", ""))
    if marker is None:
        return False
    positions = []
    for pattern in (_NUMBER, _PRICE_WORD, _COMPARISON_SHAPE):
        hit = pattern.search(sentence.replace("*", "") if pattern is _COMPARISON_SHAPE else sentence)
        if hit is not None:
            positions.append(hit.start())
    return bool(positions) and marker.start() < min(positions)

_DETECTION_QUALITY_CONTEXT = re.compile(
    r"\b(?:recall|precision|BenchGuard|ScienceAgentBench|ABA|arXiv|true findings|spurious|false alarms?|no finding|zero findings|NOT_APPLICABLE|UNVERIFIED|gate_reliability|shingles?|contamination)\b",
    re.I,
)
# Explicit nonmeasurement numeric forms in the protected docs.  These are not
# silently ignored: each is a finite lexical class and the sentence is still
# rejected when it also contains price/comparison ownership syntax.
_COUNT_UNIT = re.compile(
    r"[-+]?\d+(?:\.\d+)?\s*(?:%|x\s*\d+|tasks?|packages?|samples?|environments?|findings?|labels?|"
    r"workers?|runs?|tests?|classes?|profiles?|resamples?|seeds?|commits?|releases?|packages?|"
    r"seconds?|minutes?|hours?|gb|mb|s\b)",
    re.I,
)
_RATIO_OR_COUNT = re.compile(r"\b\d+\s*(?:/|of|out of)\s*\d+\b", re.I)

# Comparison syntax is not exempted merely because a detection-quality noun is
# nearby.  The forms below are the finite nonmeasurement comparison uses that
# currently occur in the protected docs: denominator/population uses of "over",
# detector-agreement comparisons, benchmark literature comparisons, effort
# totals, and cost-model input parameters.  They are intentionally narrower
# than the detection-quality vocabulary itself.
_POPULATION_OVER = re.compile(
    r"\b(?:measured\s+over\s+the\s+corpus|(?:bootstrap\s+)?resamples?\s+over\s+environments|"
    r"resampling\s+over\s+environments|summed\s+over\s+tasks|best\s+match\s+over\s+the\s+train\s+set|"
    r"precision\s+only\s+over\s+findings|mean\s+over\s+seeds|shards\s+over\s+\d+\s+minutes|"
    r"over\s+\d+\s+(?:lengths|slot\s+densities|slot-value\s+positions))\b",
    re.I,
)
_DETECTOR_COMPARISON_FORM = re.compile(
    r"(?:\b\d+\s+true\s+findings\s+and\s+\d+\s+spurious\s+against\s+\d+\s+labelled\s+tasks\b"
    r"|\b\d+\s+of\s+\d+(?:\s+runs)?(?:\s+and\s+\**\d+\s+of\s+\d+\**(?:\s+runs)?)?\s+against\s+a\s+set\b"
    r"|\b\d+/\d+\s+on\s+ground-truth\s+annotation\s+errors\s+against\s+\d+/\d+\s+on\s+instruction\s+under-specification\b"
    r"|\bexternal\s+recall\s+number\s+was\s+chance\s+\(p\s*=\s*[-+]?\d+(?:\.\d+)?\)\s+against\s+a\s+floor\b"
    r"|\bhits?\s+vs\.?\s*[-+]?\d+(?:\.\d+)?\s+expected\b"
    r"|\bscored\s+head-to-head\s+against\s+BenchGuard\'s\s+\d+\s+defects\b"
    r"|\bfour\s+against\s+real\s+containers\b"
    r"|\breviewer'?s\s+three\s+templates\s+gave\s+\d+,\s*\d+\s+and\s+\d+\s+against\s+\d+,\s*\d+\s+and\s+\d+\b)",
    re.I,
)
_LITERATURE_COMPARISON_FORM = re.compile(
    r"(?:\b\d+(?:\.\d+)?%\s+against\s+a\s+stronger\s+attacker\b"
    r"|\bRunning\s+probes\s+against\s+a\s+live\s+harness\b"
    r"|\bstatic-vs-trajectory\b"
    r"|\bstatement\s+about\s+the\s+per-environment\s+interval\s+against\b)",
    re.I,
)


_COST_PROFILE_INPUT = re.compile(
    r"\bprices\s+a\s+missed\s+CRITICAL\s+at\s+[-+]?\d+(?:\.\d+)?\s+against\s+a\s+false\s+alarm\s+at\s+[-+]?\d+(?:\.\d+)?"
    r"(?:,\s*and\s+`?[A-Za-z0-9_-]+`?\s+at\s+[-+]?\d+(?:\.\d+)?\s+against\s+[-+]?\d+(?:\.\d+)?)?\b",
    re.I,
)


def _explicit_nonmeasurement_comparison(sentence: str) -> bool:
    """Whether every comparator in a numeric unit is explicitly nonmeasurement.

    The explicit nonmeasurement spans are masked, not merely detected.  A
    detection-quality, literature, population, effort, or cost-input phrase
    therefore cannot launder a second numeric comparison in the same logical
    unit: the leftover text must contain either no number or no comparison
    lemma for the exemption to apply.  This helper never validates a value.
    """

    residual = sentence
    for pattern in (
        _POPULATION_OVER,
        _DETECTOR_COMPARISON_FORM,
        _LITERATURE_COMPARISON_FORM,
        _COST_PROFILE_INPUT,
    ):
        residual = pattern.sub(" ", residual)
    residual_comparison_text = residual.replace("*", "")
    return not (_NUMBER.search(residual) and _COMPARISON_SHAPE.search(residual_comparison_text))


def _arm_pattern() -> re.Pattern:
    arms = sorted(CORPUS_ARMS + R8_COMPARATORS + ("assay_rebuild",), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9_])(?:" + "|".join(re.escape(arm) for arm in arms) + r")(?![a-z0-9_])", re.I)


_ARM = _arm_pattern()


def _in_protected_surface(sentence: str) -> bool:
    """Whether a numeric sentence is in the narrow decision-measurement surface.

    This predicate only decides what must fail closed.  It never validates a
    value: validation is exclusively exact equality with a rendered template.
    Ownership is computed before every exemption so that a detection-quality
    noun or historical adverb cannot launder an otherwise explicit price or
    paired-comparison claim.
    """

    sentence = _numeric_scan_text(sentence)
    if not _NUMBER.search(sentence):
        return False
    arm_scan_text = sentence.replace("assay.rebuild", "rebuild-check")
    # Asterisks are rendering emphasis, not part of the numeric syntax.  Strip
    # them only for comparison detection so `**999.0** was saved` is the same
    # inverse/passive numeric unit as its unrendered spelling.  Numeric-scan
    # normalization has already removed underscore emphasis adjacent to digits;
    # interior underscores remain significant characters in arm names.
    comparison_scan_text = sentence.replace("*", "")
    has_arm = bool(_ARM.search(arm_scan_text) or re.search(r"\bAssay\b", sentence))
    has_subject = has_arm or bool(_MEASUREMENT_SUBJECT.search(sentence))
    has_price = bool(_PRICE_WORD.search(sentence))
    has_comparison = bool(_COMPARISON_SHAPE.search(comparison_scan_text))
    has_decision_comparison = bool(_DECISION_COMPARISON_LEMMA.search(sentence)) and has_comparison
    has_ci = bool(_CI_WORD.search(sentence) and _BRACKET_PAIR.search(sentence))
    frame_score = bool(_SCORE_WORD.search(sentence))
    explicit_arm_price = bool(has_price and (has_arm or has_subject))
    generic_frame_price = bool(has_price and _FRAME_WORD.search(sentence))

    # Explicitly non-current records are the only historical exemption.  Bare
    # "previously"/"historically" adverbs deliberately do not appear here.
    if _is_explicit_retired_record(sentence):
        return False

    # Comparison/price ownership precedes every nonmeasurement exemption.  In
    # particular, save/saving/margin syntax is closed in active, passive, and
    # inverse order even when the actor or comparator is generic or absent, and
    # even if the sentence also mentions false alarms, recall, precision, or
    # other detector-quality vocabulary.
    if has_decision_comparison or explicit_arm_price:
        return True
    if has_comparison:
        if not _explicit_nonmeasurement_comparison(sentence):
            return True
        return False
    if generic_frame_price and not _COST_PROFILE_INPUT.search(sentence):
        return True

    # Pure counts/ratios with no explicit arm price ownership are outside the
    # narrow surface.  Because comparison syntax was handled above, this
    # exemption cannot suppress a numeric comparator in any order.
    if not has_subject and not has_price and not (has_arm and _FRAME_WORD.search(sentence)):
        return False
    if frame_score and _DETECTION_QUALITY_CONTEXT.search(sentence) and not has_price:
        return False
    if _DETECTION_QUALITY_CONTEXT.search(sentence) and not has_subject:
        return False
    if has_arm and (frame_score or _FRAME_WORD.search(sentence)):
        return True
    if has_ci and has_subject:
        return True
    if _MEASUREMENT_SUBJECT.search(sentence) and (has_price or (_FRAME_WORD.search(sentence) and frame_score)):
        return True
    return False


def _markdown_units(text: str) -> list[tuple[int, str, str]]:
    """Return ``(line, kind, normalized-text)`` for rows and logical sentences.

    Table rows are independent units.  Paragraphs hard-wrap, but bullets,
    numbered items, headings, blank lines and fenced code are hard boundaries:
    a marker in one bullet cannot classify text in another.  Sentence splitting
    is punctuation-only and never resolves references or scope.
    """

    units: list[tuple[int, str, str]] = []
    paragraph: list[str] = []
    paragraph_start = 0
    in_fence = False

    def flush_paragraph() -> None:
        nonlocal paragraph, paragraph_start
        if not paragraph:
            return
        flattened = _norm(" ".join(paragraph))
        start = paragraph_start
        paragraph = []
        pos = 0
        sentence_start = 0
        for match in re.finditer(r"[.!?][*_`]*(?=\s|$)", flattened):
            end = match.end()
            piece = flattened[sentence_start:end].strip()
            if piece:
                units.append((start, "sentence", piece))
            sentence_start = end + 1
            pos = end
        tail = flattened[sentence_start:].strip()
        if tail:
            units.append((start, "sentence", tail))

    lines = text.splitlines()
    for number, raw in enumerate(lines, 1):
        stripped = raw.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            flush_paragraph()
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not stripped or stripped.startswith("#"):
            flush_paragraph()
            continue
        if stripped.startswith("|"):
            flush_paragraph()
            units.append((number, "row", _norm(stripped)))
            continue
        item = re.match(r"^(?:[-*+]\s+|\d+[.)]\s+)(.*)$", stripped)
        if item:
            flush_paragraph()
            paragraph = [item.group(1)]
            paragraph_start = number
            continue
        if not paragraph:
            paragraph_start = number
        paragraph.append(stripped)
    flush_paragraph()
    return units


def _markdown_tables(text: str) -> list[dict]:
    """Contiguous Markdown table blocks with line span and enclosing heading.

    GitHub-flavoured Markdown does not require outer pipes.  A table is therefore
    recognized structurally from a pipe-containing header followed by a separator
    row, whether or not rows start with ``|``.  Rows continue while they contain
    a pipe.  This is deliberately fail-closed: a rendering-equivalent cost table
    cannot escape merely by omitting the leading pipe.
    """

    def table_text(raw: str) -> str:
        """Table-source text, stripping blockquote markers but not list markers."""

        stripped = raw.strip()
        while stripped.startswith(">"):
            stripped = stripped[1:].lstrip()
        return stripped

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
        if in_fence:
            number += 1
            continue
        if stripped.startswith("#"):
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

    return bool(_NUMBER.search(text) or _NUMBER.search(_numeric_scan_text(text)))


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
    """Validate the protected decision-measurement surface in the three docs.

    Tables are structural ordered blocks.  A row is accepted as a measurement
    row only inside the exact canonical table (including header, order, and
    section) that renders it, so duplicate or relocated rows fail closed.
    Sentences are self-describing complete canonical units.  Repeating a
    self-describing sentence is redundant but not contradictory; the deletion
    regression removes every copy instead of relying on uniqueness.
    """

    inventory = build_inventory(root)
    exact = inventory.exact_texts()
    failures: list[str] = []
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
            if kind == "row" and row_has_known_arm(unit) and _NUMBER.search(unit):
                numbers = ", ".join(sorted(set(_NUMBER.findall(unit))))
                failures.append(
                    f"{doc}:{line}: known-arm numeric table row outside the exact canonical "
                    f"ordered table (numbers {numbers}) -- {unit[:180]}"
                )
                continue
            rendered_unit = html.unescape(unit)
            if _in_protected_surface(unit) or (rendered_unit != unit and _in_protected_surface(rendered_unit)):
                number_source = rendered_unit if rendered_unit != unit else unit
                numbers = ", ".join(sorted(set(_NUMBER.findall(number_source))))
                failures.append(
                    f"{doc}:{line}: unsupported numeric decision-measurement prose outside "
                    f"the exact artifact-bound templates ({kind}; numbers {numbers}) -- {unit[:180]}"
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
