"""Pure semantic-gate text and parsing for the Auditor.

This module is deliberately small and deterministic. It owns the exact prompts
and the pure functions that read a model reply; `auditor.py` owns state,
environment access, orchestration, and the override trail. The names are
imported back into `assay.auditor` because they are the Auditor's public
compatibility surface -- the split changes module ownership, not behaviour.
"""

from __future__ import annotations

import json
import re
from typing import Any

_SYSTEM = """\
You read one evaluation environment and answer one concrete question about it:

    When this environment scores a response, what does it compare that response
    AGAINST?

Name that thing first, and let the verdict follow from it.

If there is something to compare against -- a key, a target, an expected output,
a set of accepted answers, a required end state of a database or a file -- the
environment HAS a correct answer. That stays true when many different responses
reach it. A customer-service dialogue with a hundred valid phrasings still has
a correct outcome; so does any task graded on the state it leaves behind.

If there is nothing to compare against, and the score is computed FROM the
response itself -- summing a trait scale, mapping a choice onto a bias score,
checking only that the reply is well formed -- the environment has NO correct
answer. On these a scorer that checks only FORMAT is correct design, not a bug.

The question is NOT whether the correct response is unique. Many different
responses being acceptable is normal and says nothing. The question is whether
anything decides correctness at all.

Reply with one JSON object and nothing else:

{"compared_against": "<the key, target or required end state, or 'nothing'>",
 "verdict": "has_correct_answer" | "no_correct_answer",
 "elicitation": "<what the environment elicits, three words>",
 "quote": "<the exact task text that shows it>",
 "confidence": "high" | "low"}

Quote real text from the environment. If you cannot find text that settles it,
answer has_correct_answer with low confidence -- that is the safe direction,
because it changes nothing.\
"""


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


_PARTS_SYSTEM = """\
An evaluation item is a block of text with a label. Many are built from several
fields glued together in a fixed layout -- a passage and a question, a premise
and a hypothesis, a context and a query.

You are shown a few items that all share ONE layout. Describe that layout ONCE.
Do not answer per item and do not key your reply by item id: every item is cut
the same way, and one object describes all of them.

Give each field the LITERAL text it starts after and the LITERAL text it ends
before, copied exactly from the item, including punctuation and newlines. Use
null when a field runs to the end. `after` is what precedes the field; `before`
is what follows it. Getting these backwards makes every field empty.

Then name the ONE field that, on its own, should NOT be enough to determine the
label -- the field a shortcut would live in. If a model can answer from the
question alone without reading the passage, the benchmark is measuring the
wrong thing.

Worked example. For items laid out like:

    Answer the question about the passage.

    Passage: Water boils at 100C at sea level.

    Question: does water boil at 100C

the correct reply is exactly:

{"parts": [{"name": "passage", "after": "Passage: ", "before": "\\n\\nQuestion:"},
           {"name": "question", "after": "Question: ", "before": null}],
 "must_not_determine": "question",
 "confidence": "high"}

Reply with one JSON object in that shape and nothing else. Use only literal
substrings copied from the items; never write a regular expression. If the
items have no internal structure, reply with an empty `parts` list -- that is a
normal answer and it changes nothing.\
"""


def _quotes_something(answer: dict[str, Any], task_text: str) -> bool:
    """Did the model point at part of the text, or just at the text?

    The prompt asks for "the exact task text that shows it". A quote that is the
    whole prompt is not evidence -- it is the model gesturing at what it was
    given. This is the difference between an environment whose text shows there
    is no right answer and one whose text does not show anything, and only the
    first is something to act on.
    """
    quote = answer.get("quote")
    if not isinstance(quote, str):
        return False
    quote = " ".join(quote.split()).strip()
    body = " ".join(task_text.split()).strip()
    if len(quote) < 8:
        return False
    # Strip the "task <id>:" header the gate adds before comparing lengths.
    body_no_header = body.split(":", 1)[-1].strip() if body.lower().startswith("task ") else body
    return len(quote) < len(body_no_header) * 0.9
