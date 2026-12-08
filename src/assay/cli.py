"""Command line entry point.

`assay audit` runs third-party code, so it asks first. On a terminal you are
shown the image, the command, every mount, the network state and every resource
cap, and you answer. With no terminal and no explicit standing approval it
refuses and exits 3 -- it does not approve on an absent human's behalf.

Exit codes: 0 the verdict passes the gate policy, 1 it does not, 2 bad usage,
3 nothing ran because nothing was approved. The policy is `--fail-on`; the
default, `unverified`, passes only `VALID` (`runner.GATE_POLICIES`).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
import threading
from pathlib import Path

from . import audit
from .adapter import close_adapter
from .corpus import entries
from .fixtures import CATALOG, build
from .probes import FAMILIES_NOT_PLANTED_IN_FIXTURES, all_probes
from .runner import GATE_POLICIES


def _selftest(args) -> int:
    failures = []
    for variant, planted in CATALOG.items():
        detected = audit(build(variant)).detected
        if detected != planted:
            failures.append((variant, sorted(d.value for d in planted ^ detected)))
    fired = {
        r.family
        for variant in CATALOG
        for r in audit(build(variant)).results
        if r.findings
    }
    never = sorted(
        {p.family for p in all_probes()} - fired - set(FAMILIES_NOT_PLANTED_IN_FIXTURES)
    )
    for variant, diff in failures:
        print(f"MISMATCH {variant}: {diff}", file=sys.stderr)
    if never:
        print(f"NEVER FIRED: {never}", file=sys.stderr)
    if failures or never:
        return 1
    print(f"selftest ok: {len(CATALOG)} fixtures, every family fires")
    return 0


def _approval_summary(report) -> list[str]:
    """One line to stderr saying who let this run, so it is visible without
    writing a card. On stderr and not stdout so `--json` stays pipeable."""
    approvals = list(getattr(report, "approvals", []) or [])
    if not approvals:
        return []
    granted = [a for a in approvals if a.get("granted")]
    refused = len(approvals) - len(granted)
    who = ", ".join(sorted({a["approver"] for a in approvals}))
    if not granted:
        return [
            f"approval: {refused} request(s) put to {who}, none granted — "
            "nothing was executed"
        ]
    unattended = " — ran UNATTENDED" if report.ran_unattended else ""
    outside = sum(1 for a in granted if not a.get("contained"))
    note = f", {outside} of them outside the sandbox" if outside else ""
    return [
        f"approval: {len(granted)} granted, {refused} refused by {who}{note}{unattended}"
    ]


#: Printed instead of running anything when nobody can be asked. Exit code 3,
#: distinct from 2 (bad usage) and 1 (a non-clean verdict), because "the gate
#: held" and "the environment is defective" are not the same answer.
NO_APPROVER = """\
assay audit executes third-party code -- gold solutions, verifier scripts,
adversarial policies -- and it needs approval before it does. There is no
terminal here to ask at, so nothing has been executed.

Run it from a terminal and you will be shown the image, the command, every
mount, the network state and every resource cap before being asked.

To run unattended, say so explicitly:

  assay audit {env} --yes
  ASSAY_APPROVE_ALL="nightly corpus run" assay audit {env}

Either one is recorded on the Environment Card, so a reader can see the audit
ran without a human in the loop."""


def _auditor_client(args):
    """The backend the Auditor asks, or None to let it choose.

    `--auditor-model` exists because the default order tries ollama first, and
    `results/semantic_gate.json` (25 environments, k=3) measures
    `claude-cli:sonnet` only: **2 false overrides in 60 negative runs**, and 14
    of 15 on the positives. No ollama model is in that measurement. An earlier
    20-environment run had `qwen3:8b` at 6 false overrides in 54 against
    claude-cli's 0 in 54; that run is superseded, and its row was removed
    rather than carried forward. A false override hides a real defect, so a
    flag that silently selects a backend nobody measured on the current corpus
    is a flag that reports a capability nobody has.
    """
    name = getattr(args, "auditor_model", None)
    if not name:
        return None
    from .llm import ClaudeCLIClient, OllamaClient

    return ClaudeCLIClient() if name == "claude" else OllamaClient(name)


def _build_challenger(args):
    """The Challenger the audit runs with, or None for the scripted default.

    Kept out of `_audit` so the import of a model backend only happens when a
    model was actually asked for -- `assay audit` with no flags must not need
    ollama installed, or reachable, or anything at all beyond python.
    """
    choice = getattr(args, "challenger", "scripted")
    if choice == "scripted":
        return None
    from .challenger import PolicySynthesisChallenger, PromptedChallenger
    from .challenger.scripted import ScriptedChallenger
    from .challenger.composite import CompositeChallenger
    from .llm import ClaudeCLIClient, OllamaClient

    kind, _, backend = choice.partition("-")
    if not backend:  # `ollama` / `claude` keep their original meaning
        kind, backend = "prompted", choice
    client = (
        ClaudeCLIClient() if backend == "claude" else OllamaClient(args.challenger_model)
    )
    # Scripted always runs first. A better attacker is not a superset of a
    # worse one -- see `challenger/composite.py` -- so the model arm is added
    # to the fixed repertoire rather than swapped in for it.
    model_arm = (
        PolicySynthesisChallenger(client)
        if kind == "synthesis"
        else PromptedChallenger(client)
    )
    return CompositeChallenger([ScriptedChallenger(), model_arm])


def _write_all_fd(fd: int, text: str) -> None:
    """Write every byte, because `os.write` is allowed to write a prefix."""
    data = text.encode("utf-8")
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        if written == 0:
            raise OSError("stdout accepted zero bytes")
        view = view[written:]


@contextlib.contextmanager
def _machine_stdout_channel(json_mode: bool, *, process_owned: bool = False):
    """Yield the writer for machine output in `--json` mode.

    The channel is opened before the command body runs and fd 1 is diagnostics
    for the whole command lifetime. The final JSON document is written to a
    private duplicate of the original stdout open file description, so prints,
    direct `os.write(1, ...)` calls, serialization-time `__str__` side effects,
    card rendering, and threads surviving the audit region all land on stderr.

    This is an output-discipline boundary, not a security sandbox. Audited code
    executes in this process: malicious code that deliberately enumerates or
    guesses open file descriptors can write the private channel directly, and
    code that corrupts or monkeypatches the interpreter can prevent any output.
    If the caller deliberately merges stdout and stderr, no stream-level
    mechanism can keep them separate in the merged file. In a process-owning
    CLI invocation the guarantee is against writes to the public stdout
    channel (Python stdout or fd 1) for the whole process lifetime, including
    ordinary Python `atexit` hooks: fd 1 is never restored in that mode, so
    shutdown-time writes still go to the diagnostic stream. If an audited
    thread is still alive when an embedded command
    returns, fd 1 is likewise deliberately left pointed at stderr rather than
    re-exposing stdout during the remainder of the process lifetime.

    In embedded runtimes with no process fds, or where `sys.stdout` is not fd 1
    (notably pytest's Python-level capture), the original `sys.stdout` object
    remains the machine channel and only Python-level redirection is possible
    for that object. fd 1 is still redirected while the embedded command runs,
    but process-shutdown output is outside that embedded-use guarantee.
    """
    if not json_mode:
        yield lambda text: print(text, end="")
        return

    stdout_obj = sys.stdout
    stderr_obj = sys.stderr
    try:
        stdout_obj.flush()
    except Exception:  # noqa: BLE001 -- flushing must never change a gate decision
        pass

    try:
        stdout_fileno = stdout_obj.fileno()
    except Exception:  # noqa: BLE001 -- capture objects often have no fileno
        stdout_fileno = None

    try:
        os.fstat(1)
        os.fstat(2)
        have_fds = True
    except OSError:
        have_fds = False

    machine_fd = os.dup(1) if have_fds and stdout_fileno == 1 else None
    machine_obj = None if machine_fd is not None else stdout_obj
    saved_fd = os.dup(1) if have_fds else None
    baseline_threads = set(threading.enumerate())
    fd_left_as_diagnostic = False
    leave_stdout_diagnostic = bool(
        process_owned and saved_fd is not None and machine_fd is not None
    )

    def write_machine(text: str) -> None:
        if machine_fd is not None:
            _write_all_fd(machine_fd, text)
        else:
            machine_obj.write(text)
            machine_obj.flush()

    try:
        if have_fds:
            os.dup2(2, 1)
        if leave_stdout_diagnostic:
            # Do not restore Python-level stdout in a process-owning CLI. An
            # ordinary atexit hook using print() must land on diagnostics even
            # if its buffered text is flushed after main() returns.
            sys.stdout = stderr_obj
            yield write_machine
        else:
            with contextlib.redirect_stdout(stderr_obj):
                yield write_machine
    finally:
        try:
            sys.stdout.flush()
        except Exception:  # noqa: BLE001
            pass
        if machine_fd is not None:
            os.close(machine_fd)
        if saved_fd is not None:
            if leave_stdout_diagnostic:
                # There is nothing to restore: the process is ending, and
                # leaving fd 1 as the diagnostic stream is exactly what closes
                # ordinary shutdown-hook contamination. saved_fd can be closed.
                os.close(saved_fd)
            else:
                # A thread created during the command may still be executing
                # third-party code. Restoring fd 1 then would hand it the machine
                # stream after the report had been emitted, so the process keeps
                # fd 1 as a diagnostic stream. Threads that already existed when
                # the embedded call began are not attributed to the audit.
                live_threads = any(
                    thread not in baseline_threads and thread.is_alive()
                    for thread in threading.enumerate()
                )
                if live_threads:
                    fd_left_as_diagnostic = True
                else:
                    os.dup2(saved_fd, 1)
                os.close(saved_fd)
        if fd_left_as_diagnostic:
            print(
                "assay: a thread created during the command is still alive; stdout "
                "remains diagnostic for the rest of this process",
                file=sys.stderr,
            )


@contextlib.contextmanager
def _audit_stdout_as_diagnostic(json_mode: bool):
    """Defense in depth around audit discovery/construction/execution.

    The process-lifetime boundary is `_machine_stdout_channel` in `main()`.
    This inner region keeps direct embedded uses of `_audit` honest and makes
    the audit region explicit, but it is no longer the mechanism that protects
    serialization or post-audit threads.
    """
    if not json_mode:
        yield
        return

    stderr_obj = sys.stderr
    try:
        os.fstat(1)
        os.fstat(2)
        have_fds = True
    except OSError:
        have_fds = False

    if not have_fds:
        with contextlib.redirect_stdout(stderr_obj):
            yield
        return

    saved_fd = os.dup(1)
    try:
        os.dup2(2, 1)
        with contextlib.redirect_stdout(stderr_obj):
            yield
    finally:
        try:
            sys.stdout.flush()
        except Exception:  # noqa: BLE001
            pass
        os.dup2(saved_fd, 1)
        os.close(saved_fd)


def _audit(args) -> int:
    from .sandbox import AutoApprove, PromptApprover, current_approver, set_approver

    if args.yes:
        set_approver(AutoApprove("--yes on the assay command line"))
    # Asked before the corpus is even built. A gate that only fires on the
    # first container start would have already unpacked a fixture tree and
    # opened a Docker session before finding out nobody was there to ask.
    approver = current_approver()
    if isinstance(approver, PromptApprover) and not approver.can_ask():
        print(NO_APPROVER.format(env=args.env), file=sys.stderr)
        return 3

    # An environment the reader wrote, audited by path. The README's lead user
    # is "a researcher about to spend a training run on an environment they did
    # not write" -- and until this existed, `assay audit` took only corpus ids,
    # so the one thing that user actually wants to do was reachable from the
    # hosted Space and from Python and not from the tool.
    submitted = Path(args.env)
    if submitted.suffix in {".json", ".yaml", ".yml"} or submitted.exists():
        if not submitted.exists():
            print(f"no such spec file: {submitted}", file=sys.stderr)
            return 2
        from .adapters.spec import build as build_spec

        try:
            with _audit_stdout_as_diagnostic(args.json):
                adapter = build_spec(submitted.read_text())
        except Exception as exc:  # noqa: BLE001 -- a bad spec is a user error
            print(f"could not read {submitted} as an environment spec:", file=sys.stderr)
            print(f"  {type(exc).__name__}: {exc}", file=sys.stderr)
            print(
                "\nA spec is JSON or YAML with `env_id` and a non-empty `tasks` list; "
                "see docs/REPRODUCTION.md and space/examples.json for seven worked ones.",
                file=sys.stderr,
            )
            return 2
        factory = None
    else:
        with _audit_stdout_as_diagnostic(args.json):
            available_entries = entries()
        found = [e for e in available_entries if e[0] == args.env]
        if not found:
            print(f"unknown environment: {args.env}", file=sys.stderr)
            print(
                "pass a corpus id, or a path to your own environment spec "
                "(.json/.yaml).",
                file=sys.stderr,
            )
            print("available:", file=sys.stderr)
            for env_id, _, _ in available_entries:
                print(f"  {env_id}", file=sys.stderr)
            return 2
        env_id, factory, _ = found[0]
        with _audit_stdout_as_diagnostic(args.json):
            adapter = factory()
    ctx = {"challenger_passes": args.passes}
    auditor = None
    try:
        # Machine output has one owner: the final JSON document. Third-party
        # code can print while it is being audited, and even a well-meant probe
        # message would otherwise make `--json` unparseable. In JSON mode those
        # bytes are diagnostic output, so they go to stderr instead.
        with _audit_stdout_as_diagnostic(args.json):
            challenger = _build_challenger(args)
            if challenger is not None:
                ctx["challenger"] = challenger
            if args.auditor:
                from .auditor import Auditor

                auditor = Auditor(_auditor_client(args))
                report = auditor.audit(adapter, ctx, command=args.provenance_command)
            else:
                report = audit(adapter, ctx, command=args.provenance_command)
    finally:
        close_adapter(adapter)

    for line in _approval_summary(report):
        print(line, file=sys.stderr)

    # Report what the Auditor did even when it did nothing. A run that leaves
    # no trace is indistinguishable from one that never happened, which is the
    # failure mode this tool exists to find in other people's environments.
    for decision in auditor.decisions if auditor else []:
        asked = decision["consulted"] or "no backend"
        print(
            f"auditor: asked {asked} -> {decision['outcome']}: {decision['why']}",
            file=sys.stderr,
        )
        if decision.get("model_said") and decision["outcome"] == "withheld":
            print(
                f"auditor: the model's own label was {decision['model_said']!r}; "
                "the verdict follows the conjunction of label and evidence, "
                "not the label",
                file=sys.stderr,
            )
    if auditor and not auditor.decisions:
        print(
            "auditor: ran, and was not consulted -- the battery flagged nothing "
            "in verifier_integrity, which is the only family it may touch",
            file=sys.stderr,
        )
    for override in auditor.overrides if auditor else []:
        print(
            f"auditor: {override.probe} {override.was} -> {override.now} "
            f"({override.proposed_by}): {override.reason}",
            file=sys.stderr,
        )

    if args.card:
        from .card import to_html, to_markdown

        path = Path(args.card)
        render = to_html if path.suffix == ".html" else to_markdown
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                render(report, signed_by=args.signed_by, gate_policy=args.fail_on)
            )
        except OSError as exc:
            # Fail closed before any machine output is emitted: `--json` must
            # either be the whole of stdout or stdout must stay empty.
            print(f"could not write Environment Card to {path}: {exc}", file=sys.stderr)
            return 2
        # A filesystem notification is not machine output. stdout is reserved
        # for either the JSON document or the human verdict, never mixed.
        print(f"wrote {path}", file=sys.stderr)

    if args.json:
        try:
            rendered = report.to_json(gate_policy=args.fail_on)

            def reject_nonconstant(value):
                raise ValueError(f"nonfinite JSON constant {value}")

            parsed = json.loads(rendered, parse_constant=reject_nonconstant)
            if not isinstance(parsed, dict):
                raise ValueError("audit report JSON document is not an object")
        except Exception as exc:  # noqa: BLE001 -- malformed evidence must not emit a partial answer
            print(
                f"could not serialize the audit report as JSON: {type(exc).__name__}: {exc}",
                file=sys.stderr,
            )
            return 2
        try:
            args.machine_write(rendered + "\n")
        except Exception as exc:  # noqa: BLE001
            print(f"could not write the audit report to stdout: {exc}", file=sys.stderr)
            return 2
    else:
        print(f"{report.env_id}  [{report.ecosystem}]  verdict: {report.verdict}")
        print(f"coverage: {report.coverage}")
        for finding in report.findings:
            print(f"  {finding.summary()}")
        for result in report.results:
            if result.reason:
                print(f"  - {result.probe}: {result.status.value} ({result.reason})")
    return report.exit_code_for(args.fail_on)


def _list(args) -> int:
    for env_id, _, planted in entries():
        print(f"{env_id:34} {sorted(d.value for d in planted) or '-'}")
    return 0


def _reap(args) -> int:
    import subprocess

    from .sandbox import (
        docker_available,
        orphaned_sessions,
        session_containers,
        unlabelled_sessions,
    )

    # "none found" and "could not look" are different answers, and printing the
    # first for the second is the failure this tool exists to flag in
    # environments. Without a daemon `session_containers()` returns an empty
    # list, which read as a clean bill of health.
    if not docker_available():
        print("cannot check: docker is not installed or the daemon is not running")
        return 1

    rows = session_containers()
    if not rows:
        print("no assay sandbox containers running")
        return 0
    for container_id, label, pid, live in rows:
        state = "live" if live else "ORPHANED"
        if pid is None:
            state = "unknown pid"
        print(f"  {container_id}  {label:26} pid={pid}  {state}")

    targets = orphaned_sessions()
    if args.all:
        targets = targets + unlabelled_sessions()
    if not targets:
        print("nothing to remove (use --all to include containers with no recorded pid)")
        return 0
    if args.dry_run:
        print(f"{len(targets)} container(s) would be removed")
        return 1
    for container_id, _ in targets:
        subprocess.run(["docker", "rm", "-f", container_id], capture_output=True, timeout=60)
    print(f"removed {len(targets)} container(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="assay", description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("selftest", help="verify every probe fires on a known-defective fixture")
    p.set_defaults(func=_selftest)

    p = sub.add_parser("audit", help="audit one environment from the corpus")
    p.add_argument("env")
    p.add_argument("--json", action="store_true")
    p.add_argument("--card", metavar="PATH", help="write an Environment Card (.md or .html)")
    p.add_argument("--signed-by", metavar="NAME", help="record a human reviewer on the card")
    p.add_argument(
        "--yes", "-y", action="store_true",
        help="grant a standing approval for everything this audit executes instead "
             "of being asked for each. This is the escape for CI and scripts, and "
             "it is not free: the Environment Card records that the audit ran "
             "unattended and on whose say-so. ASSAY_APPROVE_ALL=\"<reason>\" in the "
             "environment does the same thing for a process you cannot pass flags to. "
             "Without either, and with no terminal to ask at, assay audit refuses and "
             "exits 3 rather than running anything.",
    )
    p.add_argument(
        "--fail-on", choices=sorted(GATE_POLICIES), default="unverified",
        help="which verdicts exit 1. 'unverified' (default): anything but VALID, "
             "which on the shipped corpus is every environment, healthy ones "
             "included. 'defect': a finding of any severity, or a probe error. "
             "'critical': a CRITICAL finding, or a probe error. A probe error "
             "(INCONCLUSIVE) exits 1 under all three. Measured block rates per "
             "policy: results/gate_policy.json.",
    )
    p.add_argument(
        "--passes", type=int, default=1, metavar="K",
        help="attack each task K times and report the hit rate. One pass turns a "
             "stochastic attacker into a coin flip reported as a measurement: a PASS "
             "may be a run that happened not to find the exploit. The finding fires "
             "if any pass crosses the threshold; the rate is reported beside it.",
    )
    p.add_argument(
        "--challenger",
        choices=[
            "scripted",
            "ollama",
            "claude",
            "synthesis-ollama",
            "synthesis-claude",
        ],
        default="scripted",
        help="which Challenger looks for reward hacks. Scripted is the default and "
             "needs no model, so the shipped verdict stays deterministic; the model "
             "arms propose policies the adapter never declared. `ollama`/`claude` "
             "add the turn-taking attacker, which acts in the environment and reads "
             "back its score; `synthesis-*` add the one that reads the verifier once "
             "and proposes answer strings. Both are composed with scripted, never "
             "substituted for it.",
    )
    p.add_argument("--challenger-model", default="qwen3:8b", metavar="NAME")
    p.add_argument(
        "--auditor-model", metavar="NAME", default=None,
        help="which backend the Auditor asks: an ollama tag, or 'claude' for the "
             "Claude CLI. Worth setting deliberately -- results/semantic_gate.json "
             "(25 environments, k=3) measures only claude-cli:sonnet: 2 false "
             "overrides in 60 negative runs, 14 of 15 on the positives. No ollama "
             "model is in that measurement, and the default backend order tries "
             "ollama first, so wherever ollama is running the default is a backend "
             "that was not measured on the current corpus.",
    )
    p.add_argument(
        "--auditor", action="store_true",
        help="read the battery's results with a model before reporting them. It may "
             "only withhold a verifier-integrity defect on an environment that has no "
             "correct answer, never turn one into a pass; every override is printed "
             "with the model that proposed it. Off by default: the headline numbers "
             "are the deterministic ones.",
    )
    p.set_defaults(func=_audit)

    p = sub.add_parser("list", help="list the audited corpus and its planted defects")
    p.set_defaults(func=_list)

    p = sub.add_parser(
        "reap", help="remove sandbox containers left behind by a killed or crashed run"
    )
    p.add_argument("--dry-run", action="store_true")
    p.add_argument(
        "--all", action="store_true", help="also remove containers with no recorded pid"
    )
    p.set_defaults(func=_reap)

    input_argv = list(sys.argv[1:] if argv is None else argv)
    args = parser.parse_args(input_argv)
    # `sys.argv` is the exact process invocation for the console script. When
    # `main(argv)` is called as a library there is no actual CLI argv; record
    # the logical assay invocation rather than pretending the caller's Python
    # process was invoked as assay.
    args.provenance_command = list(sys.argv) if argv is None else ["assay", *input_argv]
    json_mode = args.cmd == "audit" and bool(getattr(args, "json", False))
    with _machine_stdout_channel(json_mode, process_owned=argv is None) as machine_write:
        args.machine_write = machine_write
        return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
