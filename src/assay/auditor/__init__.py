"""The Auditor: the judgement the probe battery deliberately does not make.

`runner.audit` is dumb on purpose -- it applies every registered probe and
records what happened. Its docstring has said since the first commit that
"deciding which probes are worth running, and reading the results, is the
Auditor agent's job". This module is that agent. Until now it did not exist,
and the comment described a seam nobody had filled.

What lives here is the work a script provably cannot do, and nothing else.
The division is the whole argument:

    The script owns mechanism. The model owns meaning.

A probe can establish that a verifier accepts an inverted spec. That is a
mechanical fact and a program should decide it, because a program decides it
the same way every time. What a probe cannot establish is whether accepting an
inverted spec is a *defect* -- and on a personality inventory it is not, because
the question has no correct answer and a format check is the right design.
`docs/COVERAGE.md` works through that case at length and ends: "The right fix is
a capability an eval can withhold -- 'this environment has no correct answer' --
and it does not exist yet." This supplies it.

Three properties make that safe enough to ship:

1. **The model proposes; a deterministic guard decides what it may touch.**
   Only `verifier_integrity` results are in scope, only DEFECT may move, and
   only to NOT_APPLICABLE. The model can never turn a defect into a pass, and
   it can never reach a probe family it was not given.
2. **Fail closed.** No model, an unreachable one, or a reply that does not
   parse means no override. The deterministic verdict stands unchanged. A
   degraded Auditor loses recall, never precision.
3. **Nothing is silent.** Every override is recorded with the model that
   proposed it, the evidence it quoted, and the verdict it replaced, and it is
   printed on the Environment Card. A reader who disagrees can see exactly what
   was changed and undo it by dropping one flag.
"""

from __future__ import annotations

import json as json
import re as re
import sys
from dataclasses import dataclass, field, replace
from typing import Any

from .._module_compat import install_rebinding_compatibility as _install_rebinding_compatibility
from ..adapter import EnvAdapter
from ..llm import LLMClient, LLMUnavailable
from ..runner import AuditReport
from ..runner import audit as _run_battery  # noqa: F401 - deliberate private compatibility re-export
from ..types import Capability, Item, ProbeResult, ProbeStatus, digest
from . import core as _core_module
from . import parse as _parse_module
from . import prompts as _prompts_module
from .core import ESCALATION_FLOOR, SEMANTIC_SCOPE, Auditor, Override
from .parse import _NONE as _NONE
from .parse import (
    _names_nothing as _names_nothing,
)
from .parse import (
    _parse as _parse,
)
from .parse import (
    _quotes_something as _quotes_something,
)
from .parse import (
    _Resolved as _Resolved,
)
from .parse import (
    _slice as _slice,
)
from .parse import (
    decide,
)
from .prompts import _PARTS_SYSTEM as _PARTS_SYSTEM
from .prompts import _SYSTEM as _SYSTEM

__all__ = [
    "Any",
    "AuditReport",
    "Auditor",
    "Capability",
    "ESCALATION_FLOOR",
    "EnvAdapter",
    "Item",
    "LLMClient",
    "LLMUnavailable",
    "Override",
    "ProbeResult",
    "ProbeStatus",
    "SEMANTIC_SCOPE",
    "annotations",
    "dataclass",
    "decide",
    "digest",
    "field",
    "json",
    "re",
    "replace",
]

_install_rebinding_compatibility(sys.modules[__name__], (_core_module, _parse_module, _prompts_module))
del _core_module, _parse_module, _prompts_module, _install_rebinding_compatibility, sys
