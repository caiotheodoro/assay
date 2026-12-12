"""Matching a pattern somebody else wrote, without handing them the process.

Python's `re` backtracks, so a short pattern can take arbitrarily long on a
short input. `(a+)+$` against 31 characters takes about 100 seconds here. That
is fine when the pattern is yours and fatal when it arrives over the network:
the submitted-spec adapter accepts a regex verifier, and a public Space running
it in-process is a denial of service with a dozen-byte payload.

Catching `re.error` does not help. That fires when a pattern fails to compile.
A pattern that compiles cleanly and runs forever is not an error.

So the match runs in a subprocess under a wall clock, which is the same
boundary `sandbox.py` already draws around untrusted environment code — a
timeout is only enforceable where something else can kill the thing that
overran. No new dependency, and about 30ms per call, which is affordable for a
verifier that runs once per item and unaffordable for nothing else here.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import time

try:
    import resource
except ImportError:  # pragma: no cover - Pyodide/Windows have no RUSAGE_CHILDREN
    resource = None  # type: ignore[assignment]
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any

DEFAULT_TIMEOUT = 2.0
#: Per-audit ceiling for regex verifier work. These bounds are not a semantic
#: judgement about any one pattern: below them every byte-identical input is
#: answered exactly, and past them the audit errors instead of being kept busy.
DEFAULT_CPU_BUDGET = 8.0
DEFAULT_WALL_BUDGET = 12.0
DEFAULT_EVALUATION_BUDGET = 256

_CHILD = r"""
import json, re, sys
payload = json.load(sys.stdin)
try:
    hit = re.search(payload["pattern"], payload["text"]) is not None
except re.error as exc:
    print(json.dumps({"error": str(exc)}))
else:
    print(json.dumps({"hit": hit}))
"""


class PatternTooSlow(RuntimeError):
    """The pattern did not finish inside its budget.

    Reported rather than swallowed. A verifier that cannot decide is not a
    verifier that said no, and an environment whose scoring hangs is itself a
    finding worth surfacing.
    """


class PatternInvalid(ValueError):
    """The pattern does not compile."""


class PatternBudgetExhausted(PatternTooSlow):
    """This audit has already spent its regex budget.

    This is deliberately a `PatternTooSlow`: the caller must treat it as an
    ERROR, never as a non-match. A budgeted verifier did not say no; it was
    not allowed to keep working.
    """


@dataclass
class RegexWorkBudget:
    """Cache and accounting for one audit's regex verifier work."""

    cpu_seconds: float = DEFAULT_CPU_BUDGET
    wall_seconds: float = DEFAULT_WALL_BUDGET
    evaluations: int = DEFAULT_EVALUATION_BUDGET
    spent_cpu: float = 0.0
    spent_wall: float = 0.0
    spent_evaluations: int = 0
    cache: dict[tuple[str, str, float], tuple[bool, Any]] = field(default_factory=dict)

    def exhaustion(self) -> str | None:
        if self.spent_evaluations >= self.evaluations:
            return f"{self.spent_evaluations} regex evaluations reaches this audit's cap of {self.evaluations}"
        if self.spent_cpu >= self.cpu_seconds:
            return f"{self.spent_cpu:.3f}s regex child CPU reaches this audit's cap of {self.cpu_seconds:.3f}s"
        if self.spent_wall >= self.wall_seconds:
            return f"{self.spent_wall:.3f}s regex wall time reaches this audit's cap of {self.wall_seconds:.3f}s"
        return None


_CURRENT_BUDGET: ContextVar[RegexWorkBudget | None] = ContextVar("assay_regex_work_budget", default=None)


@contextmanager
def regex_work_budget(
    *,
    cpu_seconds: float = DEFAULT_CPU_BUDGET,
    wall_seconds: float = DEFAULT_WALL_BUDGET,
    evaluations: int = DEFAULT_EVALUATION_BUDGET,
):
    """Install one regex cache/work budget for the enclosed audit.

    The cache key is the exact plain-string `(pattern, text, timeout)` triple,
    so mutating either input by even one code point is a miss. Non-exact `str`
    subclasses are rejected before keying: equality, hashing, hidden state, and
    overridden string methods are outside this contract. Outcomes cached include
    compile errors and observed timeouts. Compile errors are deterministic for
    the same bytes; wall-clock timeouts are scheduler/load-sensitive observations,
    cached only so one audit does not pay repeatedly for the same fail-closed
    exhaustion path.
    """
    for name, value in (("cpu_seconds", cpu_seconds), ("wall_seconds", wall_seconds)):
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be a finite positive number")
    if not isinstance(evaluations, int) or isinstance(evaluations, bool) or evaluations <= 0:
        raise ValueError("evaluations must be a positive integer")
    budget = RegexWorkBudget(float(cpu_seconds), float(wall_seconds), evaluations)
    token = _CURRENT_BUDGET.set(budget)
    try:
        yield budget
    finally:
        _CURRENT_BUDGET.reset(token)


def _children_cpu() -> float:
    if resource is None:
        return 0.0
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return usage.ru_utime + usage.ru_stime


def _evaluate(pattern: str, text: str, timeout: float) -> bool:
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _CHILD],
            input=json.dumps({"pattern": pattern, "text": text}),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise PatternTooSlow(
            f"pattern {pattern[:60]!r} did not finish within {timeout}s against {len(text)} characters"
        ) from exc
    if proc.returncode != 0:
        raise PatternTooSlow(f"pattern evaluation failed: {proc.stderr.strip()[:200]}")
    result = json.loads(proc.stdout)
    if "error" in result:
        raise PatternInvalid(result["error"])
    return bool(result["hit"])


def search(pattern: str, text: str, timeout: float = DEFAULT_TIMEOUT) -> bool:
    """True if `pattern` matches `text`. Raises rather than hanging.

    Inside `regex_work_budget` the answer is memoised by exact accepted input.
    The cache never rewrites a result: a hit returns the same boolean and a cached
    failure raises the same failure class for the same exact plain-string byte
    sequence; a one character mutation is a different key and is evaluated
    independently. Subclasses of `str` are rejected rather than trusted, because
    their equality, hash, hidden state, or overridden methods need not describe
    the bytes Python will match.
    """
    if type(pattern) is not str:
        raise TypeError(f"pattern must be str exactly, got {type(pattern).__name__}")
    if type(text) is not str:
        raise TypeError(f"text must be str exactly, got {type(text).__name__}")
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be a finite positive number")
    timeout = float(timeout)
    key = (pattern, text, timeout)
    budget = _CURRENT_BUDGET.get()
    if budget is not None and key in budget.cache:
        ok, value = budget.cache[key]
        if ok:
            return value
        raise value
    if budget is not None:
        exhausted = budget.exhaustion()
        if exhausted is not None:
            raise PatternBudgetExhausted(exhausted)

    cpu0 = _children_cpu()
    wall0 = time.monotonic()
    try:
        outcome: tuple[bool, Any] = (True, _evaluate(pattern, text, timeout))
    except (PatternTooSlow, PatternInvalid) as exc:
        outcome = (False, exc)
    finally:
        if budget is not None:
            budget.spent_cpu += max(0.0, _children_cpu() - cpu0)
            budget.spent_wall += max(0.0, time.monotonic() - wall0)
            budget.spent_evaluations += 1

    if budget is not None:
        budget.cache[key] = outcome
    ok, value = outcome
    if ok:
        return value
    raise value
