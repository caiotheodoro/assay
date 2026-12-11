"""Docker containment, sessions, and container reaping helpers."""

from __future__ import annotations

import os
import shutil
import subprocess
import uuid
from typing import Any

from .approval import Approver, DenyAll, approver_record
from .policy import (
    ApprovalDenied,
    ExecRequest,
    InProcessRequest,
    Mount,
    SandboxPolicy,
    SandboxResult,
    SandboxUnavailable,
    describe,
    summarise,
)


def docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        return (
            subprocess.run(
                ["docker", "version", "--format", "{{.Server.Version}}"],
                capture_output=True,
                timeout=10,
            ).returncode
            == 0
        )
    except (OSError, subprocess.SubprocessError):
        return False


class DockerSandbox:
    def __init__(self, approver: Approver | None = None) -> None:
        self.approver: Approver = approver or DenyAll()
        self.approvals: list[ExecRequest] = []
        #: Every decision, granted or refused, in the order they were made.
        #: `approvals` holds only what was allowed to run; a card that showed
        #: only those would be a record of the gate opening and never of it
        #: holding, which is the half worth reading.
        self.decisions: list[dict[str, Any]] = []

    def decide(self, request: ExecRequest | InProcessRequest) -> bool:
        """Put one request to the approver and write down what came back."""
        granted = bool(self.approver(request))
        self.decisions.append(
            {
                **approver_record(self.approver),
                "granted": granted,
                "contained": isinstance(request, ExecRequest),
                "what": summarise(request),
                "detail": describe(request),
            }
        )
        return granted

    def _argv(self, request: ExecRequest) -> list[str]:
        p = request.policy
        argv = [
            "docker",
            "run",
            "--rm",
            "--network",
            "bridge" if p.network else "none",
            "--cpus",
            str(p.cpus),
            "--memory",
            p.memory,
            "--pids-limit",
            str(p.pids),
            "--workdir",
            request.workdir,
            # Drop every capability; nothing here needs one.
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
        ]
        if p.read_only_root:
            argv += ["--read-only", "--tmpfs", f"{p.tmpfs}:rw,exec,size=64m"]
        for mount in request.mounts:
            mode = "ro" if mount.read_only else "rw"
            argv += ["-v", f"{mount.source.resolve()}:{mount.target}:{mode}"]
        argv += [p.image, *request.command]
        return argv

    #: Bound on the cleanup calls themselves. `docker rm -f` is SIGKILL, not
    #: SIGTERM -- there is no grace period to wait out, so if it has not
    #: returned in this long the daemon is wedged, and waiting longer converts
    #: a leaked container into a hung audit. This is what "best-effort
    #: synchronous" means here: the cleanup is issued and waited on before the
    #: timeout result is returned, but it is not waited on forever, because no
    #: userspace program can force the daemon to answer.
    CLEANUP_TIMEOUT = 15

    def _force_remove(self, name_or_id: str) -> str | None:
        """Best-effort synchronous `docker rm -f`. Returns None on success,
        or a one-line description of the failure for the result's stderr --
        never raises, because a cleanup failure must not convert a returned
        timeout into an exception the caller never expected."""
        try:
            proc = subprocess.run(
                ["docker", "rm", "-f", "-v", name_or_id],
                capture_output=True,
                text=True,
                timeout=self.CLEANUP_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"container removal did not complete ({type(exc).__name__})"
        if proc.returncode != 0:
            return f"container removal failed: {proc.stderr.strip()[:200]}"
        return None

    def run(self, request: ExecRequest) -> SandboxResult:
        if not docker_available():
            raise SandboxUnavailable("docker is not installed or the daemon is not running")
        if not self.decide(request):
            raise ApprovalDenied(
                f"execution of {' '.join(request.command)!r} in {request.policy.image} was not approved; nothing ran"
            )
        self.approvals.append(request)
        argv = list(self._argv(request))
        # A unique name, because there is no other handle. `docker run` in the
        # foreground prints no container id, and the id is exactly what a
        # timeout cleanup needs. The labels make the worst case recoverable:
        # if both the timeout cleanup and `--rm` fail, the container is still
        # labelled with the creating pid and `assay reap` can find it once
        # this process is gone.
        name = f"assay-run-{uuid.uuid4().hex[:16]}"
        argv[2:2] = [
            "--name",
            name,
            "--label",
            "assay-session=run",
            "--label",
            f"assay-pid={os.getpid()}",
        ]
        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=request.policy.wall_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            # `subprocess.run` has already SIGKILLed the docker *client* on the
            # host. That kills nothing inside the container: the daemon owns
            # the workload, the client was only attached to it, and `--rm`
            # removes a container when it *exits*, not when the client goes
            # away. Returning here is the bug this branch exists to close --
            # a timeout-shaped result while the untrusted work ran on. The
            # container is the termination unit, so it is removed, and the
            # removal is waited on before the result is returned. Best-effort,
            # synchronously: see CLEANUP_TIMEOUT.
            cleanup_failure = self._force_remove(name)
            stderr = "wall-clock limit exceeded"
            if cleanup_failure is not None:
                stderr += f"; {cleanup_failure} -- the container may still be running"
            return SandboxResult(
                exit_code=124,
                stdout=(exc.stdout or b"").decode(errors="replace")
                if isinstance(exc.stdout, bytes)
                else (exc.stdout or ""),
                stderr=stderr,
                timed_out=True,
            )
        return SandboxResult(proc.returncode, proc.stdout, proc.stderr)


# --------------------------------------------------------------------------
# Persistent sessions
# --------------------------------------------------------------------------


class SandboxSession:
    """A container held open across many commands.

    Starting a container costs about four seconds on Docker Desktop. A full
    probe battery replays a dozen policies, so paying that per command puts the
    audit into the minutes and makes the reproduction guide a worse promise.
    `docker exec` into a container that is already running costs roughly a
    fifth of a second.

    Isolation is unchanged -- same network, capability, filesystem, and
    resource policy, applied once at creation. What is traded is isolation
    *between episodes inside one session*: they share a filesystem namespace,
    separated by directory rather than by container. Each episode gets its own
    subdirectory under the session root and runs with that as its working
    directory. For policies Assay itself constructs this is safe; a session is
    never shared across two different environments under audit.
    """

    def __init__(
        self,
        sandbox: DockerSandbox,
        policy: SandboxPolicy,
        mounts: list[Mount],
        *,
        label: str = "assay",
    ) -> None:
        self.sandbox = sandbox
        self.policy = policy
        self.mounts = mounts
        self.label = label
        self.container_id: str | None = None
        self.exec_count = 0

    # -- lifecycle ---------------------------------------------------------

    def start(self) -> SandboxSession:
        if not docker_available():
            raise SandboxUnavailable("docker is not installed or the daemon is not running")
        request = ExecRequest(
            policy=self.policy,
            command=["sh", "-c", "while :; do sleep 3600; done"],
            mounts=self.mounts,
        )
        if not self.sandbox.decide(request):
            raise ApprovalDenied(f"opening a sandbox session in {self.policy.image} was not approved; nothing ran")
        self.sandbox.approvals.append(request)

        argv = self.sandbox._argv(request)
        # `--rm` cannot be combined with detached reuse; drop it and remove
        # explicitly in stop(), so a crash never leaves a container behind
        # silently -- it leaves one named for this label.
        argv = [a for a in argv if a != "--rm"]
        argv.insert(2, "-d")
        argv.insert(3, "--label")
        argv.insert(4, f"assay-session={self.label}")
        # The creating pid, so a later reap can tell a live session from a
        # container left behind by a process that is gone.
        argv.insert(5, "--label")
        argv.insert(6, f"assay-pid={os.getpid()}")
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise SandboxUnavailable(f"could not start session container: {proc.stderr.strip()}")
        self.container_id = proc.stdout.strip()
        return self

    #: `docker rm -f` is SIGKILL, not SIGTERM -- there is no grace period to
    #: wait out. If it has not returned in this long the daemon is wedged, and
    #: waiting longer converts a leaked container into a hung test run.
    STOP_TIMEOUT = 15

    def stop(self) -> None:
        """Remove the container. Never raises, never blocks teardown.

        This used to be a 60-second `subprocess.run(..., capture_output=True)`
        with `TimeoutExpired` uncaught, which on a slow daemon meant a full
        minute of total silence and then an exception raised out of a fixture
        finaliser -- a test suite that finished its last test and never printed
        a summary line. Teardown that can hang is worse than teardown that can
        fail, because the failure at least says something.

        `container_id` is cleared *before* the call on purpose. If removal
        fails the container survives, still carrying its `assay-session` and
        `assay-pid` labels, so `assay reap` can find it. A leak that is
        labelled is recoverable; a leak this object still believes it owns is
        not.
        """
        cid, self.container_id = self.container_id, None
        if not cid:
            return
        try:
            subprocess.run(
                ["docker", "rm", "-f", "-v", cid],
                capture_output=True,
                timeout=self.STOP_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError):
            # Deliberately swallowed. The container is now a labelled orphan
            # and `assay reap` is exactly the tool for it.
            pass

    def __enter__(self) -> SandboxSession:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()

    # -- execution ---------------------------------------------------------

    #: Shell sweep run inside the container when an exec hits the wall clock.
    #: SIGKILLs every process but pid 1 (the session keeper, whose death would
    #: end the container) and the sweeping shell itself, twice, because a
    #: process forked during the first pass is not in the first pass's list.
    #: Builtins only -- glob expansion, `${x#/proc/}`, `[`, `kill` -- so the
    #: sweep spawns no subprocesses of its own for a straggler to hide behind.
    #:
    #: What this does and does not promise. It is synchronous: the sweep is
    #: issued and waited on before the timeout result is returned. It is
    #: best-effort: a process forking faster than two passes, or stuck in
    #: uninterruptible kernel sleep, can outlive it, and no userspace program
    #: can promise otherwise. What bounds that residue is the container
    #: itself -- the caps applied at creation still hold, the network is still
    #: off, and stop() removes the container and everything in it. Commands
    #: are executed strictly in sequence in every shipped use of this class;
    #: a caller running concurrent execs in one session would see the sweep
    #: kill the other's work, which is one more reason not to.
    KILL_SWEEP = (
        "for pass in 1 2; do "
        "for proc in /proc/[0-9]*; do "
        "pid=${proc#/proc/}; "
        '[ "$pid" = 1 ] && continue; '
        '[ "$pid" = "$$" ] && continue; '
        'kill -KILL "$pid" 2>/dev/null; '
        "done; "
        "done; "
        "true"
    )

    def _kill_exec_leftovers(self) -> str | None:
        """Best-effort synchronous sweep of everything the timed-out command
        left running inside the session container. Returns None when the
        sweep completed, or a one-line failure description for the result's
        stderr -- never raises, for the same reason as `_force_remove`."""
        if not self.container_id:
            return "the session container is gone; nothing to sweep"
        try:
            proc = subprocess.run(
                ["docker", "exec", self.container_id, "sh", "-c", self.KILL_SWEEP],
                capture_output=True,
                text=True,
                timeout=DockerSandbox.CLEANUP_TIMEOUT,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return f"the in-container kill sweep did not complete ({type(exc).__name__})"
        if proc.returncode != 0:
            return f"the in-container kill sweep failed: {proc.stderr.strip()[:200]}"
        return None

    def exec(self, command: list[str], workdir: str = "/work") -> SandboxResult:
        if not self.container_id:
            raise SandboxUnavailable("session is not running; call start() first")
        self.exec_count += 1
        try:
            proc = subprocess.run(
                ["docker", "exec", "--workdir", workdir, self.container_id, *command],
                capture_output=True,
                text=True,
                timeout=self.policy.wall_seconds,
            )
        except subprocess.TimeoutExpired as exc:
            # Same bug shape as the one-shot path, different termination unit.
            # The killed process was the docker *client*; the command inside
            # the container ran on. The container cannot be removed here --
            # it is the session, shared across episodes -- so the termination
            # unit is the process: everything in the container but the keeper
            # is SIGKILLed, synchronously, before this result is returned.
            # Best-effort in the one way userspace cannot close; see
            # KILL_SWEEP.
            sweep_failure = self._kill_exec_leftovers()
            stderr = "wall-clock limit exceeded"
            if sweep_failure is not None:
                stderr += f"; {sweep_failure} -- the command may still be running"
            stdout = exc.stdout or ""
            if isinstance(stdout, bytes):
                stdout = stdout.decode(errors="replace")
            return SandboxResult(124, stdout, stderr, timed_out=True)
        return SandboxResult(proc.returncode, proc.stdout, proc.stderr)


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, owned by someone else
    return True


def session_containers() -> list[tuple[str, str, int | None, bool]]:
    """Every Assay session container: (id, label, creating pid, still live)."""
    if not docker_available():
        return []
    proc = subprocess.run(
        [
            "docker",
            "ps",
            "--filter",
            "label=assay-session",
            # .Labels is a comma-joined string in ps templates, not a map --
            # `index` on it silently yields nothing and every container
            # disappears from the listing.
            "--format",
            '{{.ID}}\t{{.Label "assay-session"}}\t{{.Label "assay-pid"}}',
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    rows = []
    for line in proc.stdout.strip().splitlines():
        parts = line.split("\t")
        if not parts or not parts[0]:
            continue
        container_id = parts[0]
        label = parts[1] if len(parts) > 1 else ""
        pid = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else None
        # No pid label means the container predates pid labelling. Unknown, so
        # treated as live: reaping something that might be in use is worse than
        # leaving it for an explicit --all.
        live = _pid_alive(pid) if pid is not None else True
        rows.append((container_id, label, pid, live))
    return rows


def orphaned_sessions() -> list[tuple[str, str]]:
    """Containers whose creating process is gone.

    A session is removed in stop(), but a killed or crashed process never gets
    there. Liveness is decided by whether the creating pid still exists -- an
    earlier version reaped by label alone, which would have torn down a running
    audit to tidy up after a dead one.
    """
    return [(container_id, label) for container_id, label, _pid, live in session_containers() if not live]


def unlabelled_sessions() -> list[tuple[str, str]]:
    """Session containers with no creating pid recorded, so liveness is
    unknown. Removed only when explicitly asked for."""
    return [(container_id, label) for container_id, label, pid, _live in session_containers() if pid is None]
