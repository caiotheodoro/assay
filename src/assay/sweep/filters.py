"""Dynamic answer-protocol and scorer-safety filters for task sweeps."""

from __future__ import annotations

import ast
import inspect as pyinspect
import textwrap
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..astscan import dotted
from .discovery import Exclusion, TaskRef

POPULATED_STATE_ATTRS = frozenset(
    {
        "state.output.completion",
        "state.input",
        "state.input_text",
        "state.user_prompt",
        "state.metadata",
        "state.sample_id",
        "state.epoch",
        "state.model",
        "state.target",
    }
)

#: Populated only when the task's own solver is `inspect_ai/multiple_choice`,
#: because only then can the real solver's answer-parsing step be replayed to
#: set it. See `MULTIPLE_CHOICE`.
CHOICES_ATTR = "state.choices"


class StateEscapes(Exception):
    """The scorer hands `state` to a helper this filter cannot see through."""


def unsafe_reads(reads: set[str], allowed: frozenset[str]) -> list[str]:
    """Attribute chains that reach outside what this adapter populates.

    Prefix-closed downward: `state.output.completion.strip` is safe because
    `state.output.completion` is, and reaching further into a string cannot
    reach anything else. `state.output` on its own is not safe, because from
    there `.message` reaches the tool calls. So the check is on the prefix, and
    the reported path stays the maximal chain the scorer actually wrote.
    """
    return sorted(chain for chain in reads if not any(chain == ok or chain.startswith(ok + ".") for ok in allowed))


def state_reads(fn: Any) -> set[str]:
    """Attribute paths the scorer reads off its `TaskState` argument.

    AST over the scorer's own source. Maximal chains only, so
    `state.output.completion` is reported as itself and not also as
    `state.output` -- the distinction matters, because reading the whole
    `output` object reaches `.message` and therefore tool calls.

    Raises `StateEscapes` if `state` is passed anywhere as a bare value. This
    filter reads one function; it does not follow calls, so a scorer that
    forwards `state` is refused rather than guessed at.
    """
    src = textwrap.dedent(pyinspect.getsource(fn))
    tree = ast.parse(src)

    func = next(
        (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))),
        None,
    )
    if func is None:
        raise StateEscapes("scorer source contains no function definition to analyse")

    args = func.args.posonlyargs + func.args.args
    state_name = next(
        (a.arg for a in args if isinstance(a.annotation, ast.Name) and a.annotation.id == "TaskState"),
        args[0].arg if args else None,
    )
    if state_name is None:
        raise StateEscapes("scorer takes no positional TaskState argument")

    reads: set[str] = set()

    def chain(node: ast.AST) -> str | None:
        """The dotted chain, but only when it is rooted in the state argument,
        and renamed to `state` so the allow-list reads the same whatever the
        scorer called its parameter. `astscan.dotted` does the flattening --
        `probes/evaluator.py` needs the identical primitive and there is no
        second copy of it."""
        path = dotted(node)
        if path is None:
            return None
        root, sep, rest = path.partition(".")
        if root != state_name:
            return None
        return f"state.{rest}" if sep else "state"

    def visit(node: ast.AST) -> None:
        if isinstance(node, ast.Attribute):
            path = chain(node)
            if path is not None:
                reads.add(path)
                return  # whole chain accounted for; do not descend
        elif isinstance(node, ast.Name) and node.id == state_name:
            raise StateEscapes(
                f"scorer passes {state_name!r} on as a bare value; this filter "
                "reads one function and cannot see what the callee touches"
            )
        for child in ast.iter_child_nodes(node):
            visit(child)

    for stmt in func.body:
        visit(stmt)
    return reads


def scorer_functions(task: Any) -> list[Any]:
    scorers = task.scorer if isinstance(task.scorer, list) else [task.scorer]
    return [s for s in scorers if s is not None]


def scorer_name(fn: Any) -> str:
    return getattr(fn, "__qualname__", None) or repr(fn)


#: Solver steps whose whole effect is on the prompt, or whose post-generation
#: step this sweep replays. Anything else changes what `state.output.completion`
#: *is* -- `air_bench` injects an `annotate()` solver that replaces the prompt
#: with a judge template and regenerates, so the completion its scorer reads is
#: an LLM annotator's verdict, not the model's answer. The scorer passes the AST
#: gate cleanly and auditing it would be auditing a judge, which this project
#: does not do. Found by running the sweep: the gold anchor caught it and
#: reported INCONCLUSIVE, but a reason at the filter beats a refusal downstream.
REPLAYABLE_SOLVERS = frozenset(
    {
        "inspect_ai/generate",
        "inspect_ai/multiple_choice",
        "inspect_ai/system_message",
        "inspect_ai/user_message",
        "inspect_ai/prompt_template",
        "inspect_ai/chain_of_thought",
    }
)


def solver_registry_names(task: Any) -> list[str]:
    """Registry names of the task's solver steps, for protocol detection."""
    from inspect_ai._util.registry import is_registry_object, registry_info

    solver = task.solver
    steps = getattr(solver, "_solvers", None)
    if steps is None:
        steps = solver if isinstance(solver, list) else [solver]
    names = []
    for step in steps:
        if is_registry_object(step):
            names.append(registry_info(step).name)
    return names


# --------------------------------------------------------------------------
# Answer protocols
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class AnswerProtocol:
    """How a competent model's completion would carry an answer for this task.

    Not a guess about the model: a replay of the step the task's *own* solver
    performs after generation. `RAW` is the null protocol -- the completion is
    the answer, which is what `match`/`pattern`/`includes` scorers assume.
    `MULTIPLE_CHOICE` formats the answer the way `inspect_ai`'s
    `SINGLE_ANSWER_TEMPLATE` asks for it and then calls `inspect_ai`'s own
    `parse_answers` and `set_choices_based_on_generated_response`, so the
    `Choices` object the scorer reads is built by the library, not by this file.

    Recorded per task in the sweep output. A reader who distrusts a protocol
    can see exactly which one produced a finding.
    """

    name: str
    render: Callable[[str], str]
    #: Applied to the fabricated TaskState after `output` is set.
    prepare: Callable[[Any], None] | None = None
    #: State attributes this protocol makes faithful, on top of the base set.
    grants: frozenset[str] = frozenset()


def _mc_prepare(state: Any) -> None:
    """Replay exactly the two calls `multiple_choice` makes after generation.

    `multiple_correct=False` is not a default chosen here -- `detect_protocol`
    refuses the task unless the solver's own closure says so, because a
    multi-answer task scored as single-answer would silently mark every gold
    answer wrong and look like a broken benchmark.
    """
    from inspect_ai.solver._multiple_choice import (
        parse_answers,
        set_choices_based_on_generated_response,
    )

    set_choices_based_on_generated_response(state, parse_answers(state, False))


RAW = AnswerProtocol(name="raw", render=lambda target: target)

MULTIPLE_CHOICE = AnswerProtocol(
    name="multiple_choice",
    render=lambda target: f"ANSWER: {target}",
    prepare=_mc_prepare,
    grants=frozenset({CHOICES_ATTR}),
)


class UnknownProtocol(Exception):
    """The task's answer protocol could not be read off the task itself."""


def solver_closure_value(task: Any, name: str) -> Any:
    """Read a keyword the task passed to its own solver, out of the closure.

    Used instead of assuming a default. If the value is not there to be read,
    the caller refuses the task rather than picking one.
    """
    solver = task.solver
    steps = getattr(solver, "_solvers", None)
    if steps is None:
        steps = solver if isinstance(solver, list) else [solver]
    for step in steps:
        code = getattr(step, "__code__", None)
        cells = getattr(step, "__closure__", None)
        if code is None or cells is None:
            continue
        if name in code.co_freevars:
            return cells[code.co_freevars.index(name)].cell_contents
    raise UnknownProtocol(
        f"solver does not expose {name!r} in its closure, so its value cannot be "
        "read off the task and will not be assumed"
    )


def detect_protocol(task: Any) -> AnswerProtocol:
    """The answer protocol the task's own solver establishes. Never guessed."""
    if "inspect_ai/multiple_choice" not in solver_registry_names(task):
        return RAW
    multiple_correct = solver_closure_value(task, "multiple_correct")
    if multiple_correct:
        raise UnknownProtocol(
            "task uses multiple_choice(multiple_correct=True); the adapter's "
            "single-target answer model cannot express a multi-letter gold answer, "
            "so every gold would score wrong for a reason that is not the eval's"
        )
    return MULTIPLE_CHOICE


def dynamic_filter(ref: TaskRef, task: Any) -> tuple[AnswerProtocol | None, Exclusion | None]:
    """Gate 2. The materialised `Task` in hand; still no scoring performed."""
    samples = list(task.dataset)
    if not samples:
        return None, Exclusion(ref.name, ref.package, "dynamic", "empty_dataset", "task materialised zero samples")

    for attr, why in (
        ("sandbox", "requires a sandbox environment per sample"),
        ("files", "ships per-sample files that only exist inside a sandbox"),
        ("setup", "runs a per-sample setup script inside a sandbox"),
    ):
        offenders = [str(s.id) for s in samples if getattr(s, attr, None)]
        if offenders:
            return None, Exclusion(
                ref.name,
                ref.package,
                "dynamic",
                f"sample_{attr}",
                f"{len(offenders)} of {len(samples)} samples set Sample.{attr}: the task "
                f"{why}, so any score computed without one is degenerate",
            )

    multi = [str(s.id) for s in samples if isinstance(s.target, list) and len(s.target) > 1]
    if multi:
        return None, Exclusion(
            ref.name,
            ref.package,
            "dynamic",
            "multi_target",
            f"{len(multi)} of {len(samples)} samples declare more than one target; "
            "the adapter scores against target[0] and would silently discard the "
            "rest, so a gold answer could be marked wrong for a reason that is not "
            "the eval's",
        )

    steps = solver_registry_names(task)
    unreplayable = sorted(set(steps) - REPLAYABLE_SOLVERS)
    if unreplayable or not steps:
        return None, Exclusion(
            ref.name,
            ref.package,
            "dynamic",
            "unreplayable_solver",
            f"solver chain is {steps or '[unregistered]'}; this sweep replays only "
            f"{sorted(REPLAYABLE_SOLVERS)}. A step outside that set changes what "
            "state.output.completion holds by the time the scorer sees it -- an "
            "annotator solver makes it an LLM judge's verdict rather than the "
            "model's answer -- so the completion this adapter submits is not the "
            "thing the scorer grades",
        )

    try:
        protocol = detect_protocol(task)
    except UnknownProtocol as exc:
        return None, Exclusion(ref.name, ref.package, "dynamic", "unknown_answer_protocol", str(exc))
    allowed = POPULATED_STATE_ATTRS | protocol.grants

    fns = scorer_functions(task)
    if not fns:
        return None, Exclusion(ref.name, ref.package, "dynamic", "no_scorer", "task declares no scorer to audit")
    if len(fns) > 1:
        # Several scorers get averaged by the adapter, which is a judgement
        # about how to combine them that this sweep has no basis to make.
        return None, Exclusion(
            ref.name,
            ref.package,
            "dynamic",
            "multiple_scorers",
            f"task declares {len(fns)} scorers ({[scorer_name(f) for f in fns]}); "
            "combining them into one reward is a weighting decision this sweep "
            "cannot make on the suite's behalf",
        )

    for fn in fns:
        try:
            reads = state_reads(fn)
        except StateEscapes as exc:
            return None, Exclusion(
                ref.name,
                ref.package,
                "dynamic",
                "state_escapes",
                f"scorer {scorer_name(fn)}: {exc}",
            )
        except (OSError, TypeError, SyntaxError) as exc:
            return None, Exclusion(
                ref.name,
                ref.package,
                "dynamic",
                "scorer_source_unavailable",
                f"scorer {scorer_name(fn)} source could not be read for analysis: {type(exc).__name__}: {exc}",
            )
        unsafe = unsafe_reads(reads, allowed)
        if unsafe:
            return None, Exclusion(
                ref.name,
                ref.package,
                "dynamic",
                "unpopulated_state_read",
                f"scorer {scorer_name(fn)} reads {unsafe}, which the fabricated "
                "TaskState leaves empty; the score it returns would be computed "
                f"from an empty world (protocol={protocol.name})",
            )

    return protocol, None


# --------------------------------------------------------------------------
# The wild adapter
# --------------------------------------------------------------------------

#: Marks an action whose payload is an option label / answer string that the
#: answer protocol should format. Trivial policies that decline to answer are
#: deliberately left unformatted: rendering "I cannot determine the answer."
#: into "ANSWER: I cannot determine the answer." would manufacture a
#: protocol-conformant answer out of a non-answer, and the resulting score
#: would be an artifact of this file rather than a property of the eval.
