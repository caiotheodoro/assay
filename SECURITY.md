# Security and containment boundary

Assay executes code written by the environment it is auditing. The default is
still **deny**: without an interactive approval, `assay audit --yes`, or
`ASSAY_APPROVE_ALL="<reason>"`, no container command and no third-party scorer
is executed. A keyboard answer of `a` is scoped to the same command/scorer
request shape; the only process-wide approvals are the explicit unattended
ones.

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
- default request cap: 64 KiB, with answer and target individually bounded and
  sample input rejected above 256 KiB rather than truncated;
- default response cap: 64 KiB;
- scorer profile values are depth/item/character bounded;
- the worker environment is scrubbed, standard input/output/error are detached,
  unrelated inherited file descriptors are closed, and file-size/address-space
  rlimits are applied (default 1 GiB address space and 16 MiB per written file);
- the worker process group is SIGKILLed when the scoring call ends, including
  after a timeout or protocol violation;
- the parent never unpickles worker output.

Executable regression/breakout evidence is in `tests/test_contained_scorer.py`:
`sys.exit` and `os._exit` do not exit the auditor, a hanging scorer is killed,
oversized inputs are rejected before the scorer runs, oversized outputs are
rejected, environment variables are scrubbed, child memory writes do not
mutate the parent, and scorer state does not carry into the next scoring call.
Two tests are deliberately negative evidence: a synthetic
object already present in parent Python memory is visible to the forked scorer,
and a same-user filesystem write still succeeds.

## What remains true, deliberately

The forked scorer worker is **not a sandbox**. It remains the same operating
system user, on the same filesystem and network. There is no user, mount or
network namespace, no seccomp filter, and no capability drop. The test named
`test_filesystem_breakout_remains_possible_and_is_the_documented_residual`
proves a scorer can still write a file in a writable directory.

Because the worker is created by `fork`, it inherits a copy of the parent's
memory as of fork time. Clearing `os.environ` in the child removes environment
variables, but it cannot remove secrets already materialised into Python
objects before the fork. Do not audit an untrusted inspect_ai task from a
process that holds secrets in live Python objects. Prefer a dedicated audit
process with only the minimum environment required.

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
