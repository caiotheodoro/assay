"""A small forked worker boundary for code that cannot be re-entered cleanly.

This is not Docker and this module does not pretend otherwise. It exists for
`inspect_ai` scorers: they are live Python closures over an already-built task,
so a fresh interpreter cannot generally reconstruct them. The worker is created
with `fork(2)` after the task exists, and the scorer executes there rather
than in the auditor's interpreter.

The boundary that is real:

* scorer crashes, `sys.exit`, hangs, output floods and most memory bombs do
  not execute in, or take down, the auditing process;
* requests and responses are length-prefixed JSON with byte caps -- the parent
  never unpickles anything the scorer-controlled child wrote;
* the child is a separate session/process group, so a timeout can SIGKILL the
  scorer and anything it spawned underneath it;
* inherited stdout/stderr/stdin are redirected, `os.environ` lookups are
  cleared as hygiene except that the exact worker `PATH` is preserved,
  inherited unrelated file descriptors are closed, and file-size/address-space
  rlimits are applied.

The boundary that is not real:

* same user, same filesystem, same network. There is no user namespace, mount
  namespace, network namespace, seccomp filter or capability drop;
* because the child is forked rather than cleanly re-entered, it inherits a
  copy of the parent's memory as it existed at fork time. Clearing `os.environ`
  in the child is lookup hygiene only, not secrecy: exec-time environment bytes
  remain recoverable through `/proc/self/environ`, the same-user child can read
  the auditor parent's `/proc/<ppid>/environ`, and a secret already
  materialised into a Python object before the fork is copied with the memory
  image;
* forking a process that has other threads running can copy their locks in a
  held state. The shipped audit path is single-threaded at scoring time; a host
  application that embeds Assay and scores from multiple threads should not
  treat this as a complete worker-isolation mechanism.

Those limits are why the approval record says *forked worker*, not *sandbox*.
"""

from __future__ import annotations

import json
import os
import resource
import select
import signal
import struct
import time
from typing import Any, Callable

FRAME = struct.Struct("!I")
DEFAULT_MEMORY_BYTES = 1024**3
DEFAULT_FILE_BYTES = 16 * 1024**2
DEFAULT_CHILD_PATH = "/usr/bin:/bin"
FD_FALLBACK_SCAN_LIMIT = 256
NICE_INCREMENT = 10
FRAME_FORMAT = "length-prefixed-json-uint32be"


class WorkerError(RuntimeError):
    """The worker boundary itself failed."""


class WorkerInputTooLarge(WorkerError):
    """The request exceeded the configured byte cap and was not sent."""


class WorkerOutputError(WorkerError):
    """The response was oversized, malformed, or otherwise untrustworthy."""


class WorkerTimeout(WorkerError):
    """The worker did not answer inside its wall-clock budget."""


class WorkerDied(WorkerError):
    """The worker process exited or was killed while a call was outstanding."""


def write_frame(fd: int, payload: dict[str, Any], cap: int) -> None:
    """Write one length-prefixed JSON frame, refusing oversize output."""
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(raw) > cap:
        raise WorkerOutputError(f"frame is {len(raw)} bytes, over the {cap}-byte cap")
    data = FRAME.pack(len(raw)) + raw
    written = 0
    while written < len(data):
        written += os.write(fd, data[written:])


def _read_exact(fd: int, n: int) -> bytes | None:
    out = bytearray()
    while len(out) < n:
        chunk = os.read(fd, n - len(out))
        if not chunk:
            return None
        out += chunk
    return bytes(out)


def read_frame(fd: int, cap: int) -> dict[str, Any] | None:
    """Read one trusted-shape frame in the child. `None` means clean EOF."""
    head = _read_exact(fd, FRAME.size)
    if head is None:
        return None
    (n,) = FRAME.unpack(head)
    if n > cap:
        raise WorkerOutputError(f"incoming frame declares {n} bytes, over the {cap}-byte cap")
    raw = _read_exact(fd, n)
    if raw is None:
        return None
    value = json.loads(raw.decode("utf-8"))
    if not isinstance(value, dict):
        raise WorkerOutputError("worker frames must carry a JSON object")
    return value


def _write_all_timeout(fd: int, data: bytes, deadline: float) -> bool:
    written = 0
    while written < len(data):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return False
        _, ready, _ = select.select([], [fd], [], remaining)
        if not ready:
            return False
        written += os.write(fd, data[written:])
    return True


def _read_exact_timeout(fd: int, n: int, deadline: float) -> bytes | None:
    out = bytearray()
    while len(out) < n:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise WorkerTimeout("worker did not answer within its wall-clock budget")
        ready, _, _ = select.select([fd], [], [], remaining)
        if not ready:
            raise WorkerTimeout("worker did not answer within its wall-clock budget")
        chunk = os.read(fd, n - len(out))
        if not chunk:
            return None
        out += chunk
    return bytes(out)


def _close_inherited_fds(keep: set[int]) -> None:
    """Close unrelated inherited descriptors, best-effort and Linux-portable.

    A forked child inherits every descriptor the auditor happened to hold:
    files, sockets, cache handles, terminals. They are not needed to score a
    completion, and closing them is cheap. `/proc` is used when available;
    elsewhere only the known control descriptors are preserved and the rest of
    the low fd range is swept.
    """
    try:
        fds = [int(name) for name in os.listdir("/proc/self/fd") if name.isdigit()]
    except (FileNotFoundError, PermissionError):
        fds = list(range(FD_FALLBACK_SCAN_LIMIT))
    for fd in fds:
        if fd in keep or fd in (0, 1, 2):
            continue
        try:
            os.close(fd)
        except OSError:
            pass


def _harden_child(
    control_read: int,
    control_write: int,
    memory_bytes: int | None,
    file_bytes: int,
    child_path: str,
) -> None:
    """Reduce what the forked scorer inherits. Never raises by design."""
    try:
        os.setsid()
    except OSError:
        pass

    # The scorer gets no controlling terminal and cannot write into the audit's
    # log stream or spoof the approval prompt. Errors are returned as JSON.
    try:
        devnull = os.open(os.devnull, os.O_RDWR)
        for fd in (0, 1, 2):
            os.dup2(devnull, fd)
        if devnull > 2:
            os.close(devnull)
    except OSError:
        pass

    # Environment variables are the ordinary way API keys reach a process, so
    # clearing the child's lookup table is still worthwhile hygiene against an
    # accidental `os.environ` read. It is not secrecy and must never be presented
    # as a protection: procfs can expose exec-time and parent environment bytes,
    # and fork copies memory already materialised into Python objects.
    os.environ.clear()
    os.environ["PATH"] = child_path

    if memory_bytes is not None:
        try:
            resource.setrlimit(resource.RLIMIT_AS, (memory_bytes, memory_bytes))
        except (OSError, ValueError):
            pass
    try:
        resource.setrlimit(resource.RLIMIT_FSIZE, (file_bytes, file_bytes))
    except (OSError, ValueError):
        pass
    try:
        os.nice(NICE_INCREMENT)
    except OSError:
        pass
    _close_inherited_fds({control_read, control_write})


class ContainedWorker:
    """One forked child speaking capped JSON frames.

    Construct through `start`. The child callable is deliberately not stored on
    the returned object: it usually closes over its owner, and storing it would
    make a reference cycle that keeps the worker process alive.
    """

    def __init__(
        self,
        pid: int,
        read_fd: int,
        write_fd: int,
        *,
        input_cap: int,
        output_cap: int,
        wall_seconds: float,
    ) -> None:
        self.pid = pid
        self._read_fd = read_fd
        self._write_fd = write_fd
        self.input_cap = input_cap
        self.output_cap = output_cap
        self.wall_seconds = wall_seconds
        self.closed = False

    @classmethod
    def start(
        cls,
        child_main: Callable[[int, int], None],
        *,
        input_cap: int = 64 * 1024,
        output_cap: int = 64 * 1024,
        wall_seconds: float = 5.0,
        memory_bytes: int | None = DEFAULT_MEMORY_BYTES,
        file_bytes: int = DEFAULT_FILE_BYTES,
        child_path: str | None = None,
    ) -> "ContainedWorker":
        if not hasattr(os, "fork"):
            raise WorkerError("the forked scorer worker requires os.fork")
        if child_path is None:
            child_path = os.environ.get("PATH", DEFAULT_CHILD_PATH)
        request_read, request_write = os.pipe()
        response_read, response_write = os.pipe()
        pid = os.fork()
        if pid == 0:
            try:
                os.close(request_write)
                os.close(response_read)
                _harden_child(request_read, response_write, memory_bytes, file_bytes, child_path)
                child_main(request_read, response_write)
            except BaseException:
                # The child must never return into the caller's stack. Its one
                # reportable channel is the worker protocol; setup failures are
                # indistinguishable from death at this outermost layer.
                pass
            finally:
                os._exit(1)

        os.close(request_read)
        os.close(response_write)
        return cls(
            pid,
            response_read,
            request_write,
            input_cap=input_cap,
            output_cap=output_cap,
            wall_seconds=wall_seconds,
        )

    def _wait_status(self, blocking: bool = False) -> int | None:
        try:
            done, status = os.waitpid(self.pid, 0 if blocking else os.WNOHANG)
        except ChildProcessError:
            return -1
        return status if done == self.pid else None

    def kill(self) -> None:
        """SIGKILL the worker's whole process group, synchronously."""
        if self.closed:
            return
        try:
            os.killpg(self.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            try:
                os.kill(self.pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        try:
            os.waitpid(self.pid, 0)
        except ChildProcessError:
            pass
        self.closed = True
        for fd in (self._read_fd, self._write_fd):
            try:
                os.close(fd)
            except OSError:
                pass

    def close(self) -> None:
        """Terminate the worker. The protocol has no state worth preserving."""
        self.kill()

    def call(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Send one request and return one validated JSON object.

        Any timeout or malformed response kills the worker. Continuing to use a
        worker after either would mean trusting the next byte stream boundary
        to mean what the protocol says it means, which is exactly what cannot
        be known once the two sides have desynchronised.
        """
        if self.closed:
            raise WorkerDied("the scorer worker is closed")
        try:
            raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise WorkerInputTooLarge(f"worker request is not JSON-serialisable: {exc}") from exc
        if len(raw) > self.input_cap:
            raise WorkerInputTooLarge(
                f"worker request is {len(raw)} bytes, over the {self.input_cap}-byte cap"
            )
        deadline = time.monotonic() + self.wall_seconds
        frame = FRAME.pack(len(raw)) + raw
        try:
            if not _write_all_timeout(self._write_fd, frame, deadline):
                raise WorkerTimeout("worker did not accept its request within the wall-clock budget")
            head = _read_exact_timeout(self._read_fd, FRAME.size, deadline)
            if head is None:
                status = self._wait_status()
                raise WorkerDied(f"scorer worker exited before answering (wait status {status})")
            (n,) = FRAME.unpack(head)
            if n > self.output_cap:
                raise WorkerOutputError(
                    f"worker response declares {n} bytes, over the {self.output_cap}-byte cap"
                )
            body = _read_exact_timeout(self._read_fd, n, deadline)
            if body is None:
                status = self._wait_status()
                raise WorkerDied(f"scorer worker exited mid-response (wait status {status})")
            value = json.loads(body.decode("utf-8"))
            if not isinstance(value, dict):
                raise WorkerOutputError("worker response is not a JSON object")
            return value
        except (OSError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            self.kill()
            if isinstance(exc, OSError):
                raise WorkerDied(f"scorer worker I/O failed: {exc}") from exc
            raise WorkerOutputError(f"worker response was malformed: {exc}") from exc
        except (WorkerTimeout, WorkerOutputError, WorkerDied):
            self.kill()
            raise
