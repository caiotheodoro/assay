"""Sweep published inspect_evals tasks for genuine, unplanted defects.

The corpus in `_inspect_corpus.py` audits environments whose defects this repo
planted itself. That measures the detector. It does not tell you whether the
evals people actually train and publish against are sound. This module points
the same probe battery at `inspect_evals` -- 246 registered `@task` callables
across 129 packages in the installed distribution -- and reports what it finds.

Pointing it there naively would be worse than useless, and the reason is the
whole design of this file.

The problem
-----------
`InspectAdapter` scores by fabricating a `TaskState` that carries the
completion and nothing else, then calling the scorer directly. For a scorer
whose entire world is `(completion, target)` -- `match`, `includes`, `pattern`,
`exact` -- that is exactly faithful. For a scorer that reads sandbox filesystem
state, a tool-call transcript, or `state.store`, it is not faithful and it does
not raise: it returns a degenerate score computed from an empty world. Every
such score looks like a finding. A sweep that reported them would emit
fabricated defect reports against real published benchmarks, which is a worse
outcome for this project than finding nothing at all.

So the filter is a correctness requirement, not a performance optimisation, and
it refuses loudly rather than skipping quietly. Three gates, cheapest first:

1. `static_filter` -- no dataset materialised, no network. Name denylist for
   the known agentic families, container artifacts (`compose.yaml`,
   `values.yaml`, `Dockerfile`) anywhere in the package, and a source-token
   scan of the package for sandbox / store / tool / message / model-judge use.
   Deliberately coarse: it excludes at package granularity, so a package with
   one LLM-graded scorer loses its purely lexical tasks too. Over-exclusion
   costs coverage; under-exclusion costs the truth of every number downstream.

2. `dynamic_filter` -- after materialising, with the real `Task` object in
   hand. `Sample.sandbox`/`files`/`setup` set anywhere in the dataset, and an
   AST gate (`state_reads`) over each scorer's own source establishing that it
   reads only attributes of `TaskState` this adapter actually populates. A
   scorer that passes `state` on to a helper is refused, because this filter
   cannot see through the call.

3. `gold_anchor` -- per item, and the one that makes the results trustworthy.
   Submit the sample's own declared target as the completion. If the scorer
   marks it correct, this adapter is demonstrably speaking that scorer's answer
   protocol well enough for it to recognise a right answer, and any subsequent
   "the scorer accepted something it should not have" on that item is a
   statement about the eval. If gold does *not* pass, a broken eval and a
   mis-fitted probe are indistinguishable from here, so the item is dropped and
   counted under `gold_unverified` -- never reported as `GOLD_FAILS`.

Gate 3 is asymmetric on purpose. It makes `GOLD_FAILS` unreportable in the
wild, which is a real loss, and makes everything it does report resistant to
the fabrication mode above.

Scope
-----
Only tasks whose source lives under `inspect_evals/` are in scope. The
`register/` entries the project added since May 2026 are YAML pointers to
third-party repositories; they are not Python, not importable, and are not
shipped in the installed wheel at all -- `installed_scope()` states this and
checks it rather than asserting it.

Cost
----
Importing `inspect_evals._registry` is network-free. *Calling* a task factory
materialises `.dataset` and hits the HF Hub, so a fully offline sweep is
impossible. Budget one network hit per task; `DatasetCache` makes re-runs and
triage free.
"""

from __future__ import annotations

import ast as ast
import inspect as pyinspect
import json as json
import pathlib as pathlib
import random as random
import re as re
import signal as signal
import sys as sys
import textwrap as textwrap
import time as time
from dataclasses import dataclass, field
from typing import (  # noqa: UP035 - graded-commit compatibility re-exports the original typing objects
    Any,
    Callable,
    Iterator,
)

from .._module_compat import install_rebinding_compatibility as _install_rebinding_compatibility
from ..adapters.inspect_ai_adapter import ANSWER_TOOL, InspectAdapter
from ..astscan import dotted
from ..types import Action, Capability, Score, Transcript
from . import discovery as _discovery_module
from . import execution as _execution_module
from . import filters as _filters_module
from .discovery import (
    _RISK_REASON as _RISK_REASON,
)
from .discovery import (
    CONTAINER_ARTIFACTS,
    DENY_PACKAGES,
    DENY_PREFIXES,
    PACKAGE,
    RISK_TOKENS,
    Exclusion,
    TaskRef,
    enumerate_tasks,
    installed_scope,
    out_of_scope_tasks,
    package_signals,
    static_filter,
)
from .discovery import (
    _registered_task_objects as _registered_task_objects,
)
from .discovery import (
    _unwrap as _unwrap,
)
from .execution import (
    AS_ANSWER,
    HARD_TIMEOUT,
    Anchor,
    TaskSweep,
    WildInspectAdapter,
    deterministic_task_args,
    gold_anchor,
    sample_indices,
    subsample,
    subsample_ids,
    sweep,
    sweep_task,
    sweep_task_isolated,
)
from .execution import (
    _sweep_task as _sweep_task,
)
from .filters import (
    CHOICES_ATTR,
    MULTIPLE_CHOICE,
    POPULATED_STATE_ATTRS,
    RAW,
    REPLAYABLE_SOLVERS,
    AnswerProtocol,
    StateEscapes,
    UnknownProtocol,
    detect_protocol,
    dynamic_filter,
    scorer_functions,
    scorer_name,
    solver_closure_value,
    solver_registry_names,
    state_reads,
    unsafe_reads,
)
from .filters import (
    _mc_prepare as _mc_prepare,
)

__all__ = [
    "ANSWER_TOOL",
    "AS_ANSWER",
    "Action",
    "Anchor",
    "AnswerProtocol",
    "Any",
    "CHOICES_ATTR",
    "CONTAINER_ARTIFACTS",
    "Callable",
    "Capability",
    "DENY_PACKAGES",
    "DENY_PREFIXES",
    "Exclusion",
    "HARD_TIMEOUT",
    "InspectAdapter",
    "Iterator",
    "MULTIPLE_CHOICE",
    "PACKAGE",
    "POPULATED_STATE_ATTRS",
    "RAW",
    "REPLAYABLE_SOLVERS",
    "RISK_TOKENS",
    "Score",
    "StateEscapes",
    "TaskRef",
    "TaskSweep",
    "Transcript",
    "UnknownProtocol",
    "WildInspectAdapter",
    "annotations",
    "ast",
    "dataclass",
    "detect_protocol",
    "deterministic_task_args",
    "dotted",
    "dynamic_filter",
    "enumerate_tasks",
    "field",
    "gold_anchor",
    "installed_scope",
    "json",
    "out_of_scope_tasks",
    "package_signals",
    "pathlib",
    "pyinspect",
    "random",
    "re",
    "sample_indices",
    "scorer_functions",
    "scorer_name",
    "signal",
    "solver_closure_value",
    "solver_registry_names",
    "state_reads",
    "static_filter",
    "subsample",
    "subsample_ids",
    "sweep",
    "sweep_task",
    "sweep_task_isolated",
    "sys",
    "textwrap",
    "time",
    "unsafe_reads",
]

_install_rebinding_compatibility(sys.modules[__name__], (_discovery_module, _filters_module, _execution_module))
del _discovery_module, _filters_module, _execution_module, _install_rebinding_compatibility
