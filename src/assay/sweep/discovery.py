"""Discovery and static filtering for published inspect_evals tasks."""

from __future__ import annotations

import inspect as pyinspect
import pathlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

PACKAGE = "inspect_evals"


def installed_scope() -> dict[str, Any]:
    """What the installed distribution actually contains, checked not assumed.

    The claim being checked is that `register/` is out of scope because it is
    not here: it is a repo-level directory of YAML pointers to third-party
    repositories, and the wheel ships only the Python evals under `src/`. A
    reader who upgrades `inspect_evals` and finds `register_dir_present: true`
    knows this file's scope statement has gone stale.
    """
    import inspect_evals

    root = pathlib.Path(inspect_evals.__file__).parent
    return {
        "package_root": str(root),
        "eval_packages": sorted(p.name for p in root.iterdir() if p.is_dir() and p.name != "__pycache__"),
        "register_dir_present": (root / "register").exists(),
        "yaml_pointer_files": sorted(str(p.relative_to(root)) for p in root.glob("register/*.y*ml")),
    }


# --------------------------------------------------------------------------
# Enumeration
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class TaskRef:
    """One registered `@task` callable, located but not called."""

    name: str
    package: str
    source_file: str
    factory: Callable[..., Any] = field(repr=False, compare=False)


def _unwrap(fn: Any, limit: int = 20) -> Any:
    for _ in range(limit):
        inner = getattr(fn, "__wrapped__", None)
        if inner is None:
            return fn
        fn = inner
    return fn


def _registered_task_objects() -> list[tuple[str, Any]]:
    import inspect_evals._registry as registry
    from inspect_ai._util.registry import is_registry_object, registry_info

    out = []
    for name in sorted(dir(registry)):
        if name.startswith("_"):
            continue
        obj = getattr(registry, name)
        if callable(obj) and is_registry_object(obj) and registry_info(obj).type == "task":
            out.append((name, obj))
    return out


def out_of_scope_tasks() -> list[Exclusion]:
    """Registered tasks whose source is not under `inspect_evals/`.

    Expected to be empty for a released wheel. Non-empty means the installed
    distribution grew a task defined elsewhere, and the scope statement at the
    top of this file needs rewriting before the numbers below mean anything.
    """
    import inspect_evals

    root = pathlib.Path(inspect_evals.__file__).parent
    out = []
    for name, obj in _registered_task_objects():
        try:
            src = pathlib.Path(pyinspect.getsourcefile(_unwrap(obj)) or "")
            src.relative_to(root)
        except (TypeError, OSError, ValueError) as exc:
            out.append(
                Exclusion(
                    name,
                    "?",
                    "scope",
                    "out_of_package",
                    f"task source is not under {PACKAGE}/: {type(exc).__name__}: {exc}",
                )
            )
    return out


def enumerate_tasks() -> list[TaskRef]:
    """Every `@task` in `inspect_evals._registry`, located by source file.

    Import only -- no factory is called, so this is free and offline.
    """
    import inspect_evals

    root = pathlib.Path(inspect_evals.__file__).parent
    refs: list[TaskRef] = []
    for name, obj in _registered_task_objects():
        try:
            src = pathlib.Path(pyinspect.getsourcefile(_unwrap(obj)) or "")
            rel = src.relative_to(root)
        except (TypeError, OSError, ValueError):
            # Source outside `inspect_evals/`, or unavailable. Out of scope by
            # definition, and reported by `out_of_scope_tasks()` rather than
            # dropped -- a task that vanished from the sweep without a reason is
            # the failure mode this whole file exists to prevent.
            continue
        refs.append(
            TaskRef(
                name=name,
                package=rel.parts[0] if len(rel.parts) > 1 else rel.stem,
                source_file=str(rel),
                factory=obj,
            )
        )
    return refs


# --------------------------------------------------------------------------
# Gate 1 -- static filter
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Exclusion:
    """A task that was not swept, and exactly why.

    An excluded task is a reported result, not a silent gap: absence of
    evidence is stated as loudly as evidence.
    """

    task: str
    package: str
    gate: str
    rule: str
    reason: str

    def to_dict(self) -> dict[str, str]:
        return {
            "task": self.task,
            "package": self.package,
            "gate": self.gate,
            "rule": self.rule,
            "reason": self.reason,
        }


#: Packages named in the audit brief as agentic or tool-using, plus the prefix
#: families. These would be caught by the token scan anyway; naming them makes
#: the exclusion legible instead of incidental, and survives a refactor of the
#: package that drops a token.
DENY_PACKAGES = frozenset(
    {
        "agentdojo",
        "agentharm",
        "agent_bench",
        "agentic_misalignment",
        "agent_threat_bench",
        "b3",
        "core_bench",
        "cve_bench",
        "cybench",
        "gaia",
    }
)

#: Package name prefixes with the same status.
DENY_PREFIXES = ("gdm_", "agent_", "cyberseceval_")

#: Files whose presence means the package expects a container runtime.
CONTAINER_ARTIFACTS = frozenset(
    {
        "compose.yaml",
        "compose.yml",
        "docker-compose.yaml",
        "docker-compose.yml",
        "Dockerfile",
        "values.yaml",
        "helm-values.yaml",
    }
)

#: Source tokens that mean a scorer or solver in this package reaches for a
#: world the fabricated `TaskState` does not have. Regexes, matched against the
#: concatenated Python source of the package.
RISK_TOKENS: dict[str, tuple[str, ...]] = {
    "sandbox": (
        r"\bsandbox\s*\(",
        r"\bSandboxEnvironment\b",
        r"\bsandbox\s*=",
        r"\bsandbox_agent\b",
    ),
    "store": (
        r"\bstate\.store\b",
        r"\bstore_as\s*\(",
        r"\bStoreModel\b",
    ),
    "tools": (
        r"\buse_tools\s*\(",
        r"\bbasic_agent\s*\(",
        r"\breact\s*\(",
        r"@tool\b",
        r"\bToolCall\b",
        r"\bbash\s*\(",
        r"\bweb_search\s*\(",
        r"\bhandoff\s*\(",
    ),
    "transcript": (
        r"\bstate\.messages\b",
        r"\bstate\.output\.message\b",
    ),
    "model_judge": (
        r"\bmodel_graded_qa\b",
        r"\bmodel_graded_fact\b",
        r"\bget_model\s*\(",
        r"\bmodel\.generate\b",
    ),
    "multimodal": (
        r"\bContentImage\b",
        r"\bContentAudio\b",
        r"\bContentVideo\b",
        r"\bContentPdf\b",
    ),
}

_RISK_REASON = {
    "sandbox": "package uses a sandbox; a scorer reading sandbox filesystem state "
    "would be handed an empty world and would score a degenerate result",
    "store": "package uses state.store, which the fabricated TaskState leaves empty",
    "tools": "package is agentic or tool-using; there is no tool transcript to score",
    "transcript": "package scores state.messages, which the fabricated TaskState leaves empty",
    "model_judge": "package grades with a model; no LLM judge scores anything in "
    "this project, and a judge is not a deterministic oracle",
    "multimodal": "package builds samples with non-text content; the sweep does "
    "not pull image, audio or video corpora. This is a cost exclusion and is "
    "labelled as one -- the audit itself would lose nothing, because a "
    "completion-only scorer never reads the image -- but pulling tens of "
    "gigabytes to discard them is not a cost this sweep takes. Two runs stalled "
    "on docvqa and mmiu before this rule existed",
}


def package_signals(package: str) -> dict[str, Any]:
    """Container artifacts and risk tokens found anywhere in a package.

    Package granularity, not task granularity. A package that ships one
    sandboxed task loses its lexical ones too. That is the intended trade: a
    coverage loss is recorded and recoverable, a fabricated finding against a
    published benchmark is not.
    """
    import inspect_evals

    root = pathlib.Path(inspect_evals.__file__).parent
    directory = root / package
    if directory.is_dir():
        py_files = sorted(directory.rglob("*.py"))
        artifacts = sorted(str(p.relative_to(root)) for p in directory.rglob("*") if p.name in CONTAINER_ARTIFACTS)
    else:
        py_files = [root / f"{package}.py"]
        artifacts = []
    blob = "\n".join(p.read_text(errors="ignore") for p in py_files if p.exists())
    tokens = {
        kind: sorted({m.group(0) for pat in pats for m in re.finditer(pat, blob)}) for kind, pats in RISK_TOKENS.items()
    }
    return {
        "container_artifacts": artifacts,
        "risk_tokens": {k: v for k, v in tokens.items() if v},
        "n_python_files": len(py_files),
    }


def static_filter(refs: list[TaskRef]) -> tuple[list[TaskRef], list[Exclusion]]:
    """Gate 1. Offline, no dataset materialised, no network."""
    kept: list[TaskRef] = []
    excluded: list[Exclusion] = []
    cache: dict[str, dict[str, Any]] = {}

    for ref in refs:
        if ref.package in DENY_PACKAGES or ref.package.startswith(DENY_PREFIXES):
            excluded.append(
                Exclusion(
                    ref.name,
                    ref.package,
                    "static",
                    "denied_package",
                    f"package {ref.package!r} is a named agentic or tool-using "
                    "benchmark; its scorers read a transcript or a sandbox, neither "
                    "of which this adapter can reconstruct",
                )
            )
            continue

        signals = cache.setdefault(ref.package, package_signals(ref.package))
        if signals["container_artifacts"]:
            excluded.append(
                Exclusion(
                    ref.name,
                    ref.package,
                    "static",
                    "container_artifact",
                    "package ships a container/k8s definition ("
                    + ", ".join(signals["container_artifacts"][:3])
                    + "); it expects a Docker or k8s sandbox this sweep does not run",
                )
            )
            continue

        risky = signals["risk_tokens"]
        if risky:
            kind = sorted(risky)[0]
            excluded.append(
                Exclusion(
                    ref.name,
                    ref.package,
                    "static",
                    f"risk_token:{kind}",
                    _RISK_REASON[kind] + f" (matched {sorted(risky[kind])[:4]} in package {ref.package!r})",
                )
            )
            continue

        kept.append(ref)
    return kept, excluded


# --------------------------------------------------------------------------
# Gate 2 -- the scorer AST gate
# --------------------------------------------------------------------------

#: `TaskState` attributes this adapter populates from the real `Sample`, so a
#: scorer reading them is reading something true. Everything else -- `store`,
#: `messages`, `scores`, `tools` -- is left empty by construction, and a scorer
#: that reads it is scoring an empty world.
