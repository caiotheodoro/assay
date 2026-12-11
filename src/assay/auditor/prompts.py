"""Exact prompt text for the Auditor's semantic gate.

These strings are measurement inputs. They are copied byte-for-byte from the
pre-split auditor implementation; tests bind their lengths and SHA-256 digests
to the graded commit because semantic-gate outcomes depend on them.
"""

from __future__ import annotations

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
