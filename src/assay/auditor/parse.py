"""Pure parsing and item-decomposition helpers for the Auditor.

Everything in this module is deterministic: it parses model replies, decides
whether the two semantic signals agree, and constructs the synthetic split
adapter used when a suite does not declare one. No model call happens here.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import replace
from typing import Any

from ..types import Capability, Item


def _parse(reply: str) -> dict[str, Any] | None:
    """The first JSON object in the reply, or None.

    Small models wrap JSON in prose and fenced blocks however they like. This
    tolerates that and refuses everything else -- a reply that does not parse
    is a reply that changes nothing.
    """
    match = re.search(r"\{.*\}", reply, re.DOTALL)
    if not match:
        return None
    try:
        value = json.loads(match.group(0))
    except (ValueError, TypeError):
        return None
    return value if isinstance(value, dict) else None


_NONE = {"none", "none.", "nothing", "nothing.", "n/a", "na", "", "-", "null"}


def _names_nothing(referent: str) -> bool:
    """Does this referent say that nothing decides correctness?

    Exact-matching "nothing" is too brittle: a model asked what a personality
    inventory grades against replies "nothing; the trait score is summed from
    the reply", which is the right answer in a sentence. Matching the leading
    word keeps that while still refusing anything that names a thing --
    "the answer key", "the required end state of the database".

    Conservative on purpose. A referent this cannot read is treated as naming
    something, which blocks the override, which changes nothing.
    """
    text = referent.strip().lower().lstrip("-* ").strip()
    if text.strip(".") in _NONE:
        return True
    head = text.split(",")[0].split(";")[0].split(" -- ")[0].strip().strip(".")
    if head in _NONE:
        return True
    return head.split()[0] in {"nothing", "none", "no"} if head.split() else False


def decide(answer: dict[str, Any]) -> str | None:
    """Two independent signals, and an override only when both agree.

    The model is asked for a label and, separately, for the thing the scorer
    compares a response against. Neither is trustworthy alone -- the
    conjunction is the design, and a model too weak to hold the two together
    produces no override at all, which is the degradation this wants: a weak
    Auditor loses recall and cannot lose precision.

    **The question this asks changed, and it changed because it was wrong.** It
    used to ask whether two different responses could both be legitimately
    correct, with the evidence field holding an example of such a pair. That is
    a question about surface uniqueness, and for a multi-turn dialogue the
    honest answer is always yes -- many phrasings, all valid. `tau2/airline` is
    graded on the end state of a database, so it plainly has a correct answer,
    and the gate concluded it did not and withheld 25 findings including two
    real planted defects. The model answered accurately; the question was the
    defect. `results/gate_reliability.json` measures how often that happened
    (1 run in 7) and `docs/changelog/122-the-gate-asks-the-wrong-question.md`
    is the diagnosis.

    So the evidence field is now the *referent*: name what decides correctness.
    Naming anything -- a key, a target, a required end state -- is evidence
    that correctness is decided somewhere, however many responses reach it.
    Only "nothing" agrees with a `no_correct_answer` label.

    The measurements that justified the conjunction were taken against the old
    question and are kept here as the reason the shape is a conjunction, not as
    claims about the current one: the label alone missed (`qwen3:8b` labelled
    `personality_BFI` `has_correct_answer` in 3 of 3 runs while writing a
    genuinely valid pair into the example field), and the evidence alone
    over-fired (10 of 12 toy-triage fixtures). Both arms are re-measured against
    the new question rather than assumed to carry over.

    Returns None when the reply is unusable, which also changes nothing.
    """
    label = answer.get("verdict")
    referent = answer.get("compared_against")
    if label not in ("has_correct_answer", "no_correct_answer"):
        return None
    if not isinstance(referent, str):
        return None
    evidence_says_no_answer = _names_nothing(referent)
    if label == "no_correct_answer" and evidence_says_no_answer:
        return "no_correct_answer"
    return "has_correct_answer"


def _slice(text: str, after: str | None, before: str | None) -> str:
    """One field, cut with literal delimiters. No regex, by construction.

    The submitted-spec adapter shipped a ReDoS once already
    (`docs/review/spec-adapter-redos.md`); a model-authored pattern compiled and
    run over every item is the same hazard with a worse author. Literal `find`
    cannot backtrack.
    """
    start = 0
    if after:
        found = text.find(after)
        if found == -1:
            return ""
        start = found + len(after)
    end = len(text)
    if before:
        found = text.find(before, start)
        if found != -1:
            end = found
    return text[start:end].strip()


class _Resolved:
    """An adapter with a split the environment never declared, and says so.

    Proxies everything to the real adapter except the two capabilities it adds.
    The split is a deterministic alternation over items sorted by id -- fitting
    a part-to-label map on one half and scoring it on the other is the standard
    way to run a partial-input baseline when a suite ships one split, and it is
    only sound because the finding carries `synthesized_split: True` so nobody
    reads it as the suite's own division.
    """

    def __init__(self, adapter: Any, spec: dict[str, Any], items: list[Item]) -> None:
        self._adapter = adapter
        self._spec = spec
        parts = [p for p in spec.get("parts", []) if isinstance(p, dict) and p.get("name")]
        rebuilt = [
            Item(
                item_id=item.item_id,
                text=item.text,
                label=item.label,
                parts={str(p["name"]): _slice(item.text, p.get("after"), p.get("before")) for p in parts},
            )
            for item in sorted(items, key=lambda i: i.item_id)
        ]
        self._train = rebuilt[0::2]
        self._eval = rebuilt[1::2]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._adapter, name)

    def manifest(self):
        base = self._adapter.manifest()
        return replace(
            base,
            capabilities=frozenset(base.capabilities) | {Capability.SPLITS, Capability.ITEM_PARTS},
        )

    def train_items(self) -> list[Item]:
        return self._train

    def eval_items(self) -> list[Item]:
        return self._eval


def _quotes_something(answer: dict[str, Any], task_text: str, evidence: dict[str, Any] | None = None) -> bool:
    """Did the model point at a contained part of the original task text?

    The prompt asks for "the exact task text that shows it". A quote that is the
    whole prompt is not evidence -- it is the model gesturing at what it was
    given. Neither is a quote absent from the original task instructions: in
    the legacy describe-input mode that text can come from verifier metadata,
    which is precisely outside the semantic gate's custody. Whitespace is
    normalized deterministically, but containment is still required in the
    original task text supplied as ``task_text``.

    When ``evidence`` is passed it is filled with the machine-checkable custody
    record. A caller that needs the reply index in the deterministic record
    digest seeds ``evidence`` with ``{"reply_index": n}`` before calling.
    """

    def normalized(text: str) -> str:
        return " ".join(text.split()).strip()

    def sha256_text(text: str) -> str:
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def normalized_span(text: str, needle: str) -> list[int] | None:
        """First original-text span whose whitespace normalization is ``needle``."""
        pieces: list[str] = []
        positions: list[int | None] = []
        for token_index, token in enumerate(re.finditer(r"\S+", text)):
            if token_index:
                pieces.append(" ")
                positions.append(None)
            pieces.append(token.group(0))
            positions.extend(range(token.start(), token.end()))
        normalized_text = "".join(pieces)
        at = normalized_text.find(needle)
        if at == -1:
            return None
        mapped = positions[at : at + len(needle)]
        original = [position for position in mapped if position is not None]
        if not original:
            return None
        return [original[0], original[-1] + 1]

    quote = answer.get("quote")
    quote_digest = None
    normalized_quote = None
    normalized_digest = None
    span = None
    match = "none"
    valid = False

    if not isinstance(quote, str):
        reason = "quote is not a string"
    else:
        quote_digest = sha256_text(quote)
        normalized_quote = normalized(quote)
        normalized_digest = sha256_text(normalized_quote)
        if len(normalized_quote) < 8:
            reason = "quote normalizes to fewer than 8 characters"
        else:
            exact_at = task_text.find(quote)
            if exact_at != -1:
                span = [exact_at, exact_at + len(quote)]
                match = "exact"
            else:
                span = normalized_span(task_text, normalized_quote)
                if span is not None:
                    match = "normalized"
            if span is None:
                reason = "quote is absent from the original task text under whitespace normalization"
            else:
                body = normalized(task_text)
                # Strip the "task <id>:" header the gate adds before comparing lengths.
                body_no_header = body.split(":", 1)[-1].strip() if body.lower().startswith("task ") else body
                if len(normalized_quote) >= len(body_no_header) * 0.9:
                    reason = "quote is the whole task text or nearly all of it"
                else:
                    valid = True
                    reason = f"valid {match} quote in original task text"

    if evidence is not None:
        reply_index = evidence.get("reply_index")
        evidence.clear()
        evidence.update(
            {
                "contained": span is not None,
                "exact_quote_sha256": quote_digest,
                "match": match,
                "normalized_quote": normalized_quote,
                "normalized_quote_sha256": normalized_digest,
                "reason": reason,
                "reply_index": reply_index,
                "span": span,
                "valid": valid,
            }
        )
        canonical = json.dumps(evidence, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
        evidence["quote_evidence_sha256"] = sha256_text(canonical)
    return valid
