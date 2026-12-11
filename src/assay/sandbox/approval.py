"""Approval gates for consequential sandboxed and in-process execution."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol, TextIO

from .policy import _BARE_TRUE, _FALSEY, APPROVE_ALL_ENV, ExecRequest, InProcessRequest, describe


class Approver(Protocol):
    def __call__(self, request: ExecRequest | InProcessRequest) -> bool: ...


@dataclass(frozen=True)
class DenyAll:
    """What a `DockerSandbox()` with no approver gets. Refuses everything.

    This is not the approver the shipped CLI resolves to -- `current_approver()`
    is -- and saying otherwise was the bug this file used to have. It is the
    floor underneath every caller who forgot to pass one.
    """

    label: ClassVar[str] = "DenyAll"
    interactive: ClassVar[bool] = False
    reason: ClassVar[str] = "no approver was configured, so nothing was allowed to run"

    def __call__(self, request: ExecRequest | InProcessRequest) -> bool:
        return False


@dataclass(frozen=True)
class AutoApprove:
    """Explicit standing approval, for CI, batch scripts and tests.

    Carrying a reason is not decoration: an approval nobody can account for
    later is the same as no approval. The reason is carried through to the
    Environment Card, where it is what tells a reader the audit ran unattended.
    """

    reason: str

    interactive: ClassVar[bool] = False

    @property
    def label(self) -> str:
        return f"AutoApprove({self.reason!r})"

    def __call__(self, request: ExecRequest | InProcessRequest) -> bool:
        return True


#: Printed instead of a prompt when there is nobody to prompt. It names both
#: escapes, because a gate that blocks without saying how to proceed gets
#: routed around rather than answered.
NO_TERMINAL = (
    "refused: there is no terminal here to ask at, and Assay does not approve on "
    "an absent human's behalf. To run unattended, say so explicitly -- `assay "
    f'audit --yes`, or {APPROVE_ALL_ENV}="<reason>" in the environment for CI and '
    "batch scripts. Either one is recorded on the Environment Card as an "
    "unattended run."
)


@dataclass
class PromptApprover:
    """Show the request in full, then ask a human.

    Three answers: `y` for this one request, `n` (the default, and what an
    empty line means) to refuse, `a` to grant a standing approval for the rest
    of this process. `a` exists because one audit starts a dozen containers and
    a gate that asks twelve times gets answered by holding down the y key,
    which is not consent either.

    The standing answer lives on the instance, so it lasts exactly as long as
    the process that was asked and never leaks into another run.

    This class existed once before and was deleted in slice 22e as dead code --
    correctly, at the time: it was never constructed and never wired to a flag.
    It is back, and it is now what `current_approver()` returns by default.
    """

    stream: TextIO | None = None
    #: Injected by tests. Real runs read from the terminal.
    reader: Callable[[str], str] | None = None
    #: Set by answering `a`.
    standing: bool = False

    label: ClassVar[str] = "PromptApprover"
    interactive: ClassVar[bool] = True
    reason: ClassVar[str] = "a human was shown the request and answered at the time"

    def can_ask(self) -> bool:
        """Whether there is anybody to ask. Checked before anything is built."""
        if self.reader is not None:
            return True
        try:
            return bool(sys.stdin is not None and sys.stdin.isatty())
        except (AttributeError, OSError, ValueError):
            return False

    def __call__(self, request: ExecRequest | InProcessRequest) -> bool:
        if self.standing:
            return True
        out = self.stream or sys.stderr
        print("", file=out)
        print("assay is about to run untrusted third-party code:", file=out)
        for line in describe(request):
            print(line, file=out)
        if not self.can_ask():
            print(f"  {NO_TERMINAL}", file=out, flush=True)
            return False
        # The question goes to the same stream as the description, flushed,
        # rather than riding along as `input()`'s prompt argument. `input()`
        # writes its prompt to stdout, so a caller that had redirected stdout
        # got a process that sat waiting on an answer to a question it had
        # never displayed -- a gate that hangs silently is worse than one that
        # refuses loudly.
        question = "  run it? [y]es / [N]o / yes to [a]ll: "
        print(question, file=out, end="", flush=True)
        try:
            raw = self.reader(question) if self.reader is not None else input()
            answer = raw.strip().lower()
        except (EOFError, KeyboardInterrupt, OSError):
            print("\n  refused: no answer given, so nothing ran", file=out, flush=True)
            return False
        print("", file=out, flush=True)
        if answer in {"a", "all"}:
            self.standing = True
            return True
        return answer in {"y", "yes"}


def approver_record(approver: Approver) -> dict[str, Any]:
    """How an approver describes itself on a card or in a trajectory."""
    return {
        "approver": str(getattr(approver, "label", type(approver).__name__)),
        "interactive": bool(getattr(approver, "interactive", False)),
        "reason": str(getattr(approver, "reason", "")),
    }


_PROCESS_APPROVER: Approver | None = None
_PROMPT: PromptApprover | None = None


def set_approver(approver: Approver | None) -> None:
    """Fix the approver for this process; `None` restores normal resolution.

    The CLI calls this for `--yes`. Tests call it to grant themselves the
    standing approval CI has, and to take it away again when what they are
    testing *is* the gate.
    """
    global _PROCESS_APPROVER, _PROMPT
    _PROCESS_APPROVER = approver
    _PROMPT = None


def approver_from_environment() -> AutoApprove | None:
    """The standing approval a CI job or a batch script leaves in the env."""
    raw = os.environ.get(APPROVE_ALL_ENV, "").strip()
    if raw.lower() in _FALSEY:
        return None
    said = "no reason given" if raw.lower() in _BARE_TRUE else raw
    return AutoApprove(f"unattended, {APPROVE_ALL_ENV} in the environment: {said}")


def current_approver() -> Approver:
    """The approver every shipped path goes through.

    Resolution order, with no fourth branch: whatever `set_approver` was told
    (which is how `--yes` arrives), then a standing approval in the
    environment, then a human at a terminal. With none of those,
    `PromptApprover` finds nobody to ask and refuses.

    The prompt approver is cached so that one `a` answer covers a whole audit
    rather than the first container only.
    """
    global _PROMPT
    if _PROCESS_APPROVER is not None:
        return _PROCESS_APPROVER
    from_env = approver_from_environment()
    if from_env is not None:
        return from_env
    if _PROMPT is None:
        _PROMPT = PromptApprover()
    return _PROMPT


# --------------------------------------------------------------------------
# Runner
# --------------------------------------------------------------------------
