# Security and containment boundary

Assay executes code written by the environment it is auditing. The default is
still **deny**: without an interactive approval, `assay audit --yes`, or
`ASSAY_APPROVE_ALL="<reason>"`, no container command and no third-party scorer
is executed. A keyboard answer of `a` is scoped to the exact command/scorer
request shape, including the complete sandbox policy (tmpfs included), the
scorer protections/residual-risk text shown at the prompt, and a typed
canonical rendering of the scorer-worker configuration; the only process-wide
approvals are the explicit unattended ones. The canonical rendering is not a
stringified object: numeric, boolean, string, sequence and dataclass values are
encoded with their types, floats use exact hexadecimal representation, and a
value with no exact representation makes the request refuse closed rather than
being silently omitted from consent.

## Docker workloads

Harbor-style executable workloads run through `DockerSandbox` with network off
by default, all capabilities dropped, `no-new-privileges`, a read-only root,
bounded cpu/memory/pids, and synchronous timeout cleanup. Those properties are
tested in `tests/test_sandbox.py`.

## inspect_ai scorers

`inspect_ai` scorers are live Python closures over an already-constructed task.
They generally cannot be pickled into a clean interpreter or reconstructed
inside a container without re-entering the task factory, so clean-interpreter
or container reconstruction is structurally unavailable to the generic adapter.
The worker mechanism requires `fork(2)`; on platforms without it, inspect_ai
scoring fails closed rather than silently dropping back to in-process execution.

Since this hardening change, scorer calls no longer execute in the auditor's
interpreter. The adapter forks a single-use worker (`src/assay/contained.py`)
for each scoring call and speaks to it with length-prefixed JSON only. This
also covers subclass scoring overrides, including the wild sweep's:

- default wall clock: 5 seconds per scoring call;
- default request cap: 64 KiB, with answer and target individually bounded at
  half that cap and sample input rejected above the configured sample cap
  (256 KiB by default) rather than truncated;
- default response cap: 64 KiB;
- scorer profile values are depth/item/character bounded;
- standard input/output/error are detached, unrelated inherited file
  descriptors are closed, and file-size/address-space rlimits are applied
  (default 1 GiB address space and 16 MiB per written file). The child's
  `os.environ` lookup table is cleared as hygiene, but that is **not a
  protection** and is deliberately not listed as one;
- the worker process group is SIGKILLed when the scoring call ends, including
  after a timeout or protocol violation;
- the parent never unpickles worker output.

The approval scope includes the effective typed values, not merely those
sentences: `sample_input_cap`, `scorer_input_cap`, the derived answer and
target caps, `scorer_output_cap`, `pass_threshold`, scorer wall clock,
address-space and file-size rlimits, the exact absence of CPU-time, open-file
and pid-count limits, nice increment, frame format, the absence of pickle
transport, JSON/finite-reward validation, oversize/malformed-input and output
rejection, crash/exit/hang/flood fail-closed semantics, timeout/protocol-error
kill behavior, post-failure refusal, single-use workers, subclass-override
containment and override/protocol identity (including raw versus
multiple-choice answer-protocol posture), permitted worker operations,
profile-value character/item/depth/node bounds, process-group and session
cleanup, stdio and inherited-fd handling, the exact preserved child `PATH`,
environment-lookup clearing, procfs/fork-memory exposure, same-user /
same-filesystem / same-network posture, and the absence of user, mount, network
and pid namespaces, seccomp, capability drops, cgroup resource control and
working-directory isolation. Changing any one of them
changes the approval scope in both directions; an approval for a small
cap is not approval for a large cap, and the reverse is equally true. The
adapter also re-checks the effective typed configuration at scoring time, so
mutating a cap after approval does not make that consent travel through time.

Executable regression/breakout evidence is in `tests/test_contained_scorer.py`:
`sys.exit` and `os._exit` do not exit the auditor, a hanging scorer is killed,
oversized inputs are rejected before the scorer runs, oversized outputs are
rejected, ordinary child `os.environ` lookups are cleared, child memory writes
do not mutate the parent, and scorer state does not carry into the next scoring
call. Three tests are deliberately negative evidence: a synthetic object already
present in parent Python memory is visible to the forked scorer, exec-time and
parent environment bytes remain recoverable through procfs despite environment
lookup scrubbing, and a same-user filesystem write still succeeds.

## What remains true, deliberately

The forked scorer worker is **not a sandbox**. It remains the same operating
system user, on the same filesystem and network. There is no user, mount or
network namespace, no seccomp filter, and no capability drop. The test named
`test_filesystem_breakout_remains_possible_and_is_the_documented_residual`
proves a scorer can still write a file in a writable directory.

Because the worker is created by `fork`, it inherits a copy of the parent's
memory as of fork time. Clearing `os.environ` in the child removes ordinary
environment lookups only; it does **not** erase memory and is not a secrecy
control. On Linux, exec-time environment bytes remain recoverable through the
worker's `/proc/self/environ`, and because there is no user or pid namespace
boundary the same-user worker can also read the auditor parent's
`/proc/<ppid>/environ`. Secrets already materialised into Python objects before
the fork are copied with the memory image. Therefore environment scrubbing is
not a protection against deliberate secret recovery. Do not audit an untrusted
inspect_ai task from a process whose environment or memory holds secrets.
Prefer a dedicated audit process started with only the minimum environment
required, and use real container/VM isolation when environment secrecy is the
requirement.

Task construction is also outside this boundary. Importing a suite, calling its
factory and materialising its dataset can all execute third-party Python before
an `InspectAdapter` exists, and this change does not contain those steps. The
wild sweep already isolates task construction in separate processes for crash
and timeout reasons; that is not a filesystem/network sandbox either. The new
worker boundary covers `scorer(state, target)` calls after construction, not
the constructor that produced the task.

Forking a multi-threaded host process can copy locks in a held state. The
shipped CLI/probe path is single-threaded at scoring time; embedding
applications that are not should construct and audit inspect_ai environments in
a dedicated process.

Process-group cleanup is not cgroup cleanup. An ordinary subprocess stays in
the worker's group and is killed with it; a scorer that explicitly starts a new
session can escape that cleanup. Nothing here changes that because there is no
pid namespace or cgroup boundary.

A scorer remains trusted for the score it returns. Containment bounds what its
execution does to the auditor; it cannot prove that a verifier's answer is
semantically correct. That is what the probe battery is for.

## Cards

Environment Cards distinguish `docker`, `forked-worker`, and `in-process`
containment. `forked-worker` is deliberately still `contained: false`: the
boolean means full Docker containment, and widening it would hide the residual
filesystem/network boundary rather than disclose it.
