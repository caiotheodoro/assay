"""Artifact-bound canonical measurement templates for reader-facing claims.

This module is intentionally not a natural-language parser.  It renders a small
inventory of complete Markdown rows or complete sentences directly from the
measurement artifacts, then accepts only byte-for-byte template instances after
ASCII whitespace normalization.  A numeric sentence in the protected decision
surface that is not exactly one of those instances is a validation failure.

Protected surface, deliberately narrow: expected-loss/cost/price assignments
for measured arms, paired expected-loss savings/margins/intervals for measured
arm pairs, and the single canonical cost-sensitivity sentence.  The admitted
template inventory is finite: corpus loss rows/sentences, corpus paired-saving
rows/sentences, corpus split rows and the external split saving, r8 loss and
paired-saving rows/sentences, v2 paired-saving sentences, and cost sensitivity.

Exact remaining exclusions are finite and conservative: counts and census
ratios; detection-quality measurements such as recall, precision, findings and
benchmark judge outcomes; literature/version/effort figures; explicitly retired
or superseded historical prose; and post hoc robustness/decomposition analyses
whose numeric values are left in artifacts rather than restated in the protected
docs.  These exclusions never validate a decision measurement.  If a numeric
sentence carries arm price ownership, paired-comparison ownership, or a CI
lookalike in that decision surface, complete-template mismatch is rejection.
Unsupported numeric decision-measurement prose has been canonicalized or removed
rather than left outside the surface silently.
"""

from __future__ import annotations

import json
import re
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


@dataclass(frozen=True)
class CanonicalInstance:
    """One rendered artifact-bound use of a template."""

    template_id: str
    text: str
    artifact: str
    binding: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class RenderedInventory:
    instances: tuple[CanonicalInstance, ...]
    template_ids: tuple[str, ...]

    def exact_texts(self) -> set[str]:
        return {instance.text for instance in self.instances}

    def by_id(self, template_id: str) -> list[CanonicalInstance]:
        return [instance for instance in self.instances if instance.template_id == template_id]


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

    instances: list[CanonicalInstance] = []

    def add(template_id: str, text: str, artifact: str, **binding: object) -> None:
        instances.append(
            CanonicalInstance(
                template_id=template_id,
                text=_norm(text),
                artifact=artifact,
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
        "| Loss (`research-run`) | "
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
                f"| Saving over `{comparator}` | {_number(point)}, 95% CI {ci_text} |",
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

    template_ids = tuple(
        (
            "corpus-loss-row-ci",
            "corpus-loss-row-plain",
            "corpus-loss-sentence",
            "corpus-paired-saving-row",
            "corpus-paired-saving-sentence",
            "corpus-split-loss-row",
            "corpus-split-paired-saving-sentence",
            "r8-loss-row",
            "r8-loss-sentence",
            "r8-paired-saving-row",
            "r8-paired-saving-sentence",
            "v2-paired-saving-sentence",
            "cost-sensitivity-sentence",
        )
    )
    return RenderedInventory(tuple(instances), template_ids)


_NUMBER = re.compile(r"(?<![\w.+-])[-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?(?![\w-]|\.[\w\d])")
_BRACKET_PAIR = re.compile(r"\[\s*[-+]?\d+(?:\.\d+)?\s*,\s*[-+]?\d+(?:\.\d+)?\s*\]")
_PRICE_WORD = re.compile(r"\b(?:expected\s+loss|loss(?:es)?|costs?|cost|prices?|priced|price)\b", re.I)
_NUMERIC_TOKEN = r"[-+]?\d+(?:\.\d+)?"
_COMPARISON_SHAPE = re.compile(
    rf"(?:\b(?:saves?|saved)\s+(?:[a-z-]+\s+){{0,3}}{_NUMERIC_TOKEN}\s+(?:over|against)\b"
    rf"|\b(?:saving|margin)\s+(?:over|against)\b[^.!?]{{0,100}}?\b(?:is|was|were|of)?\s*{_NUMERIC_TOKEN}\b"
    rf"|\b(?:saving|margin)\s+of\s+{_NUMERIC_TOKEN}\s+(?:over|against)\b"
    rf"|\b(?:loses?|lost|worse)\b[^.!?]{{0,80}}?\bby\s+{_NUMERIC_TOKEN}\b"
    rf"|\b{_NUMERIC_TOKEN}\s+saved\b"
    rf"|\bvs\.?\b[^.!?]{{0,80}}?\b{_NUMERIC_TOKEN}\b)",
    re.I,
)
_SCORE_WORD = re.compile(r"\b(?:scores?|scored|returns?|returned|yields?|yielded|reports?|reported)\s+", re.I)
_CI_WORD = re.compile(r"\b(?:CI|C\.I\.|confidence[-\s]+interval|interval)\b", re.I)
_FRAME_WORD = re.compile(
    r"\b(?:research-run|production-training|benchmark-publication|r8_rebuild|rebuild\s+frame|expected\s+loss)\b",
    re.I,
)
_MEASUREMENT_SUBJECT = re.compile(r"\b(?:check|comparator|assay_rebuild)\b", re.I)
_RETIRED = re.compile(
    r"\b(?:at the time|an earlier|earlier revision|before the suite grew|previously|historical|"
    r"superseded|used to|at that revision|it originally|prediction held|predicted)\b",
    re.I,
)
_DETECTION_QUALITY_CONTEXT = re.compile(
    r"\b(?:recall|precision|BenchGuard|ScienceAgentBench|ABA|arXiv|true findings|spurious|false alarms?|no finding|zero findings|NOT_APPLICABLE|UNVERIFIED|gate_reliability)\b",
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


def _arm_pattern() -> re.Pattern:
    arms = sorted(CORPUS_ARMS + R8_COMPARATORS + ("assay_rebuild",), key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9_])(?:" + "|".join(re.escape(arm) for arm in arms) + r")(?![a-z0-9_])", re.I)


_ARM = _arm_pattern()


def _in_protected_surface(sentence: str) -> bool:
    """Whether a numeric sentence is in the narrow decision-measurement surface.

    This predicate only decides what must fail closed.  It never validates a
    value: validation is exclusively exact equality with a rendered template.
    """

    if not _NUMBER.search(sentence):
        return False
    if _RETIRED.search(sentence):
        return False
    has_arm = bool(_ARM.search(sentence) or re.search(r"\bAssay\b", sentence))
    has_subject = has_arm or bool(_MEASUREMENT_SUBJECT.search(sentence))
    has_price = bool(_PRICE_WORD.search(sentence))
    has_comparison = bool(_COMPARISON_SHAPE.search(sentence))
    has_ci = bool(_CI_WORD.search(sentence) and _BRACKET_PAIR.search(sentence))
    frame_score = bool(_SCORE_WORD.search(sentence))

    # Pure counts/ratios with no explicit arm price/comparison ownership are
    # outside the narrow surface.  If an arm or comparison subject is present,
    # this exemption deliberately does not apply.
    if not has_subject and not has_comparison and not has_price:
        return False
    if frame_score and _DETECTION_QUALITY_CONTEXT.search(sentence) and not (has_price or has_comparison):
        return False
    if has_arm and (has_price or frame_score):
        return True
    if has_subject and has_comparison:
        return True
    if has_ci and (has_comparison or has_subject):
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


def validate_canonical_measurements(
    root: Path,
    doc_texts: dict[str, str] | None = None,
) -> list[str]:
    """Validate the protected decision-measurement surface in the three docs."""

    inventory = build_inventory(root)
    exact = inventory.exact_texts()
    failures: list[str] = []
    texts = doc_texts or {
        doc: (root / doc).read_text(encoding="utf-8")
        for doc in CANONICAL_DOCS
        if (root / doc).exists()
    }

    for doc in CANONICAL_DOCS:
        text = texts.get(doc)
        if text is None:
            failures.append(f"{doc}: missing protected document")
            continue
        for line, kind, unit in _markdown_units(text):
            if unit in exact:
                continue
            if _in_protected_surface(unit):
                numbers = ", ".join(sorted(set(_NUMBER.findall(unit))))
                failures.append(
                    f"{doc}:{line}: unsupported numeric decision-measurement prose outside "
                    f"the exact artifact-bound templates ({kind}; numbers {numbers}) -- {unit[:180]}"
                )
    return failures


def required_canonical_presence_failures(
    root: Path,
    doc_texts: dict[str, str] | None = None,
) -> list[str]:
    """Require the canonical instances whose deletion would otherwise pass silently."""

    inventory = build_inventory(root)
    texts = doc_texts or {
        doc: (root / doc).read_text(encoding="utf-8")
        for doc in CANONICAL_DOCS
        if (root / doc).exists()
    }
    normalized = {doc: _norm(text) for doc, text in texts.items()}
    failures: list[str] = []

    def require(doc: str, instance: CanonicalInstance, label: str) -> None:
        haystack = normalized.get(doc, "")
        # Rows are line units; sentences are logical sentence units.  Presence
        # is exact-unit equality, not substring matching, so a negation or
        # cross-reference cannot ride on either side.
        units = {unit for _, _, unit in _markdown_units(texts.get(doc, ""))}
        if instance.text not in units:
            failures.append(f"{doc}: required canonical measurement missing: {label}: {instance.text}")

    for arm in HEADLINE_ARMS:
        row = next(
            instance for instance in inventory.by_id("corpus-loss-row-ci")
            if dict(instance.binding)["arm"] == arm
        )
        require("README.md", row, f"README corpus loss row for {arm}")
    for arm in CORPUS_ARMS:
        row = next(
            instance for instance in inventory.by_id("corpus-loss-row-plain")
            if dict(instance.binding)["arm"] == arm
        )
        require("AGENTS.md", row, f"AGENTS corpus loss row for {arm}")

    def sentence_by(template_id: str, **binding: str) -> CanonicalInstance:
        for instance in inventory.by_id(template_id):
            bound = dict(instance.binding)
            if all(bound.get(key) == value for key, value in binding.items()):
                return instance
        raise AssertionError(f"inventory lacks {template_id} {binding}")

    corpus_headline = sentence_by(
        "corpus-paired-saving-sentence", arm="assay", comparator="flag_everything"
    )
    for doc in CANONICAL_DOCS:
        require(doc, corpus_headline, "headline saving over flag_everything")

    r8_primary = [
        sentence_by(
            "r8-paired-saving-sentence",
            stratum="primary",
            profile="research-run",
            comparator=comparator,
        )
        for comparator in R8_COMPARATORS
    ]
    for doc in CANONICAL_DOCS:
        for instance in r8_primary:
            require(doc, instance, f"primary r8 saving over {dict(instance.binding)['comparator']}")

    for instance in inventory.by_id("r8-loss-row") + inventory.by_id("r8-loss-sentence"):
        require("docs/RESULTS.md", instance, "r8 primary losses")
    for instance in inventory.by_id("r8-paired-saving-row"):
        if dict(instance.binding)["stratum"] == "primary":
            require("docs/RESULTS.md", instance, "primary r8 saving table row")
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

    return failures
