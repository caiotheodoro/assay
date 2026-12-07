"""Build the task again, in a fresh interpreter, and see whether it is the same task.

`probes/determinism.py` asks "same seed, same episode" of an environment that
has already been built: it resets and replays inside one adapter. It cannot
see a task whose *construction* is unseeded, because the items it replays were
fixed when the adapter was made. The held-out run of 2026-12-03 showed the
cost: eight `lab_bench` tasks shuffle samples and answer choices with no seed,
upstream later fixed all eight, and `seed_determinism` passed every one
(`results/v2_heldout/score.json`).

This module asks the earlier question. It calls the task factory with its
default arguments in `builds` separate child processes and compares what each
one produced: per sample, a hash of `(input, choices, target)`, in dataset
order. Fresh processes matter. An unseeded `random.shuffle` differs between
two calls in one process and between two processes; a task that memoises its
dataset differs only between processes; a task that reseeds the global RNG
differs in neither. Only the cross-process comparison is the one a second
user of the task actually experiences.

Three outcomes, never two:

- `IDENTICAL`: every build produced the same samples in the same order.
- `DIFFERS`: at least two builds disagree. `kind` says how: `sample_order`
  (the same samples, reordered: a `--limit` run then scores different
  samples) or `sample_content` (the samples themselves changed, e.g. the
  answer choices were reshuffled and the target letter moved).
- `NOT_BUILT`: a build raised, timed out, or produced no samples. Nothing was
  compared, so nothing is claimed in either direction.

What it does not see: nondeterminism in the solver, scorer or sandbox; a
shuffle that only an optional argument turns on; a difference beyond the first
`MAX_SAMPLES` samples. Residual chance of calling a reordering task identical
is at most `1/n!` per pair of builds for a uniform shuffle of `n` samples,
which is below 1e-2 once `n >= 5` and is reported with `n` beside every result.

The factory is third-party code and runs uncontained in the child process.
Callers state that they accept this (`approve=`), as everywhere else here.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

BUILDS = 3
MAX_SAMPLES = 5000
BUILD_TIMEOUT_S = 600
MARKER = "<<<ASSAY-REBUILD>>>"

IDENTICAL = "IDENTICAL"
DIFFERS = "DIFFERS"
NOT_BUILT = "NOT_BUILT"

_ADDRESS = re.compile(r"0x[0-9a-fA-F]{6,}")
#: Keys inspect_ai fills with a fresh random value on every construction. They
#: identify a message object, not its content.
_VOLATILE_KEYS = frozenset({"id"})


def canonical(value: Any) -> Any:
    """A JSON-able form of a sample field that is equal iff the content is."""
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        value = dump(mode="json")
    if isinstance(value, dict):
        return {str(k): canonical(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0])) if k not in _VOLATILE_KEYS}
    if isinstance(value, (list, tuple)):
        return [canonical(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return _ADDRESS.sub("0x", repr(value))


def sample_hash(sample: Any) -> str:
    payload = {
        "input": canonical(getattr(sample, "input", None)),
        "choices": canonical(getattr(sample, "choices", None)),
        "target": canonical(getattr(sample, "target", None)),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def fingerprint(task: Any, max_samples: int = MAX_SAMPLES) -> dict[str, Any]:
    """What one build produced. Runs in the child."""
    dataset = task.dataset
    n = len(dataset)
    hashes = [sample_hash(dataset[i]) for i in range(min(n, max_samples))]
    return {"n_samples": n, "n_hashed": len(hashes), "sample_hashes": hashes}


def load_factory(target: str) -> Any:
    """`module.path:function`, or the name of a task registered by `inspect_evals`."""
    if ":" in target:
        import importlib

        module, name = target.split(":", 1)
        return getattr(importlib.import_module(module), name)
    from .sweep import enumerate_tasks

    for ref in enumerate_tasks():
        if ref.name == target:
            return ref.factory
    raise LookupError(f"no registered task named {target!r}")


def _child(target: str, max_samples: int) -> None:
    factory = load_factory(target)
    task = factory()
    print(MARKER + json.dumps(fingerprint(task, max_samples)), flush=True)


@dataclass
class RebuildResult:
    target: str
    status: str
    kind: str | None = None
    reason: str | None = None
    builds_requested: int = BUILDS
    builds_completed: int = 0
    n_samples: list[int] = field(default_factory=list)
    n_hashed: int = 0
    distinct_builds: int = 0
    #: Of the hashed positions, how many hold a different sample in some build.
    positions_differing: int = 0
    #: Samples (by content) present in one build and absent from another.
    samples_not_shared: int = 0
    build_digests: list[str] = field(default_factory=list)
    build_seconds: list[float] = field(default_factory=list)

    @property
    def nondeterministic(self) -> bool:
        return self.status == DIFFERS

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compare(target: str, prints: list[dict[str, Any]], builds: int = BUILDS) -> RebuildResult:
    """Pure comparison of build fingerprints. No process is started here."""
    out = RebuildResult(target=target, status=NOT_BUILT, builds_requested=builds, builds_completed=len(prints))
    out.n_samples = [p["n_samples"] for p in prints]
    if len(prints) < 2:
        out.reason = "fewer than two builds completed"
        return out
    if min(p["n_hashed"] for p in prints) == 0:
        out.reason = "a build produced no samples"
        return out
    seqs = [p["sample_hashes"] for p in prints]
    out.n_hashed = min(len(s) for s in seqs)
    out.build_digests = [hashlib.sha256("\n".join(s).encode()).hexdigest()[:16] for s in seqs]
    out.distinct_builds = len(set(out.build_digests))
    if out.distinct_builds == 1:
        out.status = IDENTICAL
        return out
    out.status = DIFFERS
    first = seqs[0]
    out.positions_differing = sum(
        1 for i in range(out.n_hashed) if any(s[i] != first[i] for s in seqs[1:])
    ) + (max(len(s) for s in seqs) - out.n_hashed)
    bags = [sorted(s) for s in seqs]
    if all(b == bags[0] for b in bags[1:]) and len(set(out.n_samples)) == 1 and out.n_samples[0] == len(first):
        out.kind = "sample_order"
    else:
        # Either the content changed, or the dataset is larger than the hashed
        # prefix and a reordering moved different samples into it. The second
        # cannot be told from the first without hashing everything, so it is
        # reported under the weaker name only when the whole dataset was hashed.
        sets = [set(s) for s in seqs]
        out.samples_not_shared = len(set.union(*sets) - set.intersection(*sets))
        out.kind = "sample_content" if all(p["n_hashed"] == p["n_samples"] for p in prints) else "sample_order_or_content"
    return out


def rebuild_check(
    target: str,
    *,
    approve: str,
    builds: int = BUILDS,
    timeout: int = BUILD_TIMEOUT_S,
    max_samples: int = MAX_SAMPLES,
    python: str | None = None,
    env: dict[str, str] | None = None,
    watchdog: Callable[[], str | None] | None = None,
) -> RebuildResult:
    """Build `target` `builds` times, each in its own process, and compare.

    `approve` is the operator's stated reason for running a third-party task
    factory uncontained. An empty reason is refused.

    `watchdog`, if given, is polled about once a second while a build runs. A
    non-empty return value is a reason to stop (a cache directory that outgrew
    its allowance, say): the build's process group is killed and the result is
    `NOT_BUILT` with that reason.
    """
    if not approve or not approve.strip():
        raise PermissionError("rebuild_check runs a third-party task factory uncontained; pass approve='<reason>'")
    if builds < 2:
        raise ValueError("a rebuild comparison needs at least two builds")
    code = "import sys;from assay.rebuild import _child;_child(sys.argv[1], int(sys.argv[2]))"
    prints: list[dict[str, Any]] = []
    seconds: list[float] = []
    reason = None
    for _ in range(builds):
        started = time.monotonic()
        proc = subprocess.Popen(
            [python or sys.executable, "-c", code, target, str(max_samples)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
            env={**(env if env is not None else os.environ), "HF_HUB_DISABLE_PROGRESS_BARS": "1"},
        )
        out = err = ""
        stop = None
        while True:
            try:
                out, err = proc.communicate(timeout=1.0)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() - started > timeout:
                    stop = f"build_timeout: a build did not finish within {timeout}s and its process group was killed"
                elif watchdog is not None:
                    why = watchdog()
                    stop = f"build_stopped: {why}" if why else None
                if stop:
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        proc.kill()
                    proc.communicate()
                    break
        if stop:
            seconds.append(round(time.monotonic() - started, 2))
            reason = stop
            break
        seconds.append(round(time.monotonic() - started, 2))
        if MARKER not in out:
            tail = (err or out or "").strip().splitlines()[-1:] or ["no output"]
            reason = f"build_failed: exit {proc.returncode}: {tail[0][:300]}"
            break
        prints.append(json.loads(out.split(MARKER, 1)[1].splitlines()[0]))
    if reason is not None:
        # One failed build means the builds that did finish were not followed
        # by the comparison this check promises. Two finished builds that
        # already differ are still a difference; anything else is not a pass.
        result = compare(target, prints, builds) if len(prints) >= 2 else RebuildResult(target, NOT_BUILT, builds_requested=builds, builds_completed=len(prints), n_samples=[p["n_samples"] for p in prints])
        if result.status != DIFFERS:
            result.status, result.kind = NOT_BUILT, None
        result.reason = reason
    else:
        result = compare(target, prints, builds)
    result.build_seconds = seconds
    return result
