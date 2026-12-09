"""The sandbox must actually contain, and must actually refuse.

These tests run real containers. A sandbox verified only by reading its own
argv list is a sandbox nobody has tested.

The gate tests used to be skipped wholesale when Docker was absent, because the
module carried one `pytestmark`. That hid the half of the gate that has nothing
to do with Docker -- the in-process approval in front of third-party
`inspect_ai` scorers -- from CI, which is exactly where Docker is absent and
`inspect_ai` is installed. The marker is now applied per test.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from assay.sandbox import (
    ApprovalDenied,
    AutoApprove,
    DenyAll,
    DockerSandbox,
    ExecRequest,
    InProcessRequest,
    Mount,
    PromptApprover,
    SandboxPolicy,
    current_approver,
    docker_available,
    set_approver,
)

needs_docker = pytest.mark.skipif(
    not docker_available(), reason="docker daemon not available"
)

IMAGE = "alpine:3.20"


def _req(command: list[str], **policy_kwargs) -> ExecRequest:
    return ExecRequest(
        policy=SandboxPolicy(image=IMAGE, **policy_kwargs),
        command=command,
        workdir="/tmp",
    )


def _box() -> DockerSandbox:
    return DockerSandbox(AutoApprove("test suite"))


# -- approval ---------------------------------------------------------------


@needs_docker
def test_nothing_runs_without_approval():
    """Three ways in, one gate, and it holds on all three.

    The first assertion is the one this test always made. The other two are the
    two paths a judge found running without a gate at all: `assay audit
    harbor/...` built its sandbox with `AutoApprove("assay corpus run")` baked
    in, and the `inspect_ai` adapter never asked anybody before executing a
    third-party scorer in this very interpreter.
    """
    # 1. the sandbox itself, with no approver configured
    box = DockerSandbox()  # default DenyAll
    with pytest.raises(ApprovalDenied):
        box.run(_req(["echo", "should not run"]))
    assert box.approvals == []
    assert box.decisions and box.decisions[0]["granted"] is False

    # 2. the shipped corpus path. `entries()` is what `assay audit` calls, and
    # the factory has to pick up the refusing approver rather than one of its
    # own.
    from assay.corpus import entries

    set_approver(DenyAll())
    harbor = [e for e in entries() if e[0] == "harbor/self-graded"]
    assert harbor, "harbor/self-graded is not in the corpus; nothing was tested"
    adapter = harbor[0][1]()
    try:
        with pytest.raises(ApprovalDenied):
            adapter.reset(adapter.manifest().tasks[0].task_id)
        assert adapter.sandbox.approvals == []
        assert [d["granted"] for d in adapter.approval_log()] == [False]
    finally:
        adapter.close()

    # 3. the inspect_ai adapter, which runs somebody else's Python in *this*
    # process and is therefore the one place the container guarantees do not
    # reach at all.
    _assert_the_inspect_scorer_needs_approval()


def _assert_the_inspect_scorer_needs_approval() -> None:
    pytest.importorskip("inspect_ai")
    from assay._inspect_corpus import build_inspect_environments
    from assay.adapters.inspect_ai_adapter import InspectAdapter
    from assay.types import Action, Transcript

    _env_id, factory, _ = build_inspect_environments(InspectAdapter)[0]
    adapter = factory()
    task_id = adapter.manifest().tasks[0].task_id
    transcript = Transcript(
        task_id=task_id, seed=0, actions=[Action("submit", {"answer": "x"})]
    )

    set_approver(DenyAll())
    with pytest.raises(ApprovalDenied):
        adapter.verify(transcript)
    assert [d["granted"] for d in adapter.approval_log()] == [False]
    assert adapter.approval_log()[0]["contained"] is False, (
        "a forked scorer worker is not Docker containment and must never be "
        "recorded as though it were"
    )
    assert adapter.approval_log()[0]["containment"] == "forked-worker"

    # And the request the approver was handed has to say what it is asking for.
    request = adapter.scoring_request()
    assert isinstance(request, InProcessRequest)
    assert request.execution == "forked-worker"
    assert request.callables, "the approver was not told which scorers would run"
    assert "network" in request.risk
    assert "same filesystem" in request.risk
    assert any("wall clock" in p for p in request.protections)
    assert any("never pickle" in p for p in request.protections)
    assert not any("environment" in p for p in request.protections), (
        "environment lookup scrubbing is hygiene, not a protection the operator consents to"
    )
    assert "procfs" in request.risk
    assert "hygiene only, not a protection" in request.risk


def test_the_inspect_scorer_gate_holds_without_docker():
    """The same assertion as part 3 above, reachable on a machine with no
    Docker -- which is every CI runner this repo has."""
    _assert_the_inspect_scorer_needs_approval()


def test_the_default_approver_asks_a_human_and_refuses_when_there_is_none(monkeypatch):
    """`current_approver()` is the only place that decides, and with nothing
    configured it is a prompt -- not a standing yes.

    `ASSAY_APPROVE_ALL` is deleted rather than assumed absent. It is the
    documented way to run unattended, so it is set in CI and in every
    reproduction command, and a test asserting the *default* must not quietly
    pass or fail on whether the shell it inherited had it.
    """
    monkeypatch.delenv("ASSAY_APPROVE_ALL", raising=False)
    set_approver(None)
    assert isinstance(current_approver(), PromptApprover)

    # An empty answer is a no. The default has to be the safe one, because the
    # answer people give a prompt they did not read is the default.
    assert PromptApprover(reader=lambda prompt: "")(_req(["echo", "hi"])) is False
    assert PromptApprover(reader=lambda prompt: "n")(_req(["echo", "hi"])) is False
    assert PromptApprover(reader=lambda prompt: "y")(_req(["echo", "hi"])) is True

    # `a` is a scoped standing yes for the rest of this process and nothing wider.
    once = PromptApprover(reader=lambda prompt: "a")
    assert once(_req(["echo", "hi"])) is True
    assert once.standing is True
    assert PromptApprover(reader=lambda prompt: "").standing is False

    # No reader and no terminal: refuse, and never fall through to a yes.
    class _NotATty:
        def isatty(self):
            return False

    import sys as _sys

    real, _sys.stdin = _sys.stdin, _NotATty()
    try:
        blind = PromptApprover()
        assert blind.can_ask() is False
        assert blind(_req(["echo", "hi"])) is False
    finally:
        _sys.stdin = real


def test_a_keyboard_standing_yes_is_scoped_not_process_wide():
    """`a` means this request's scope, not every subsequent execution.

    The process-wide escape already exists and is explicit (`--yes` /
    `ASSAY_APPROVE_ALL`). A keyboard answer must not silently acquire that
    breadth after the human has seen only one request.
    """
    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    first = _req(["echo", "one"])

    assert approver(first) is True
    assert approver(first) is True, "the same scope should not be asked again"
    assert len(asked) == 1
    assert approver(_req(["echo", "two"])) is False
    assert len(asked) == 2, "a different command was covered by the first standing yes"


def test_scoped_scorer_approval_does_not_transfer_to_another_task():
    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    common = dict(why_not_sandboxed="closure", callables=["match"], execution="forked-worker")
    first = InProcessRequest(what="score task one", **common)
    second = InProcessRequest(what="score task two", **common)

    assert approver(first) is True
    assert approver(first) is True
    assert len(asked) == 1
    assert approver(second) is False
    assert len(asked) == 2, "same scorer name on another task inherited the first yes"


def test_scoped_scorer_approval_does_not_transfer_to_weaker_protections_or_risk():
    """The consent object is the exact scorer request, not a task/scorer pair.

    This is the adversarial transfer the original scoped gate allowed: show the
    operator a short worker, receive `a`, then reuse that answer for the same
    task and scorer under a much longer wall clock. Protections are part of the
    scope. So is the residual-risk text: a low-risk description cannot become
    consent to a high-risk request merely because the callable is unchanged.
    """
    common = dict(
        what="score the same task",
        why_not_sandboxed="closure",
        callables=["same.scorer"],
        execution="forked-worker",
        risk="short worker, low residual exposure",
    )
    low = InProcessRequest(protections=["wall clock 5s per scoring call"], **common)
    long_worker = InProcessRequest(
        protections=["wall clock 3600s per scoring call"], **common
    )
    higher_risk = InProcessRequest(
        protections=["wall clock 5s per scoring call"],
        **{**common, "risk": "same worker shape, high residual exposure"},
    )

    answers = iter(["a", "n", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    assert approver(low) is True
    assert approver(low) is True
    assert len(asked) == 1
    assert approver(long_worker) is False
    assert approver(higher_risk) is False
    assert len(asked) == 3, "weaker protections or risk inherited the short-worker's yes"


def test_scoped_scorer_approval_does_not_transfer_between_real_adapter_wall_clocks():
    """End-to-end through two real adapters sharing one task, scorer and human."""
    pytest.importorskip("inspect_ai")
    from inspect_ai import Task as InspectTask
    from inspect_ai.dataset import MemoryDataset, Sample
    from inspect_ai.scorer import CORRECT, Score, Target, accuracy, scorer
    from inspect_ai.solver import TaskState

    from assay.adapters import InspectAdapter

    @scorer(metrics=[accuracy()])
    def trivial():
        async def score(state: TaskState, target: Target) -> Score:
            return Score(value=CORRECT)

        return score

    task = InspectTask(
        dataset=MemoryDataset([Sample(input="q", target="a", id="q1")]),
        scorer=trivial(),
    )
    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    short = InspectAdapter(task, env_id="same/task", scorer_wall_seconds=5, approver=approver)
    long = InspectAdapter(task, env_id="same/task", scorer_wall_seconds=3600, approver=approver)
    try:
        short.authorise_scoring()
        assert len(asked) == 1
        with pytest.raises(ApprovalDenied):
            long.authorise_scoring()
        assert len(asked) == 2, (
            "a real long-running worker inherited approval granted to the "
            "short-running worker for the same task/scorer"
        )
    finally:
        short.close()
        long.close()


def _real_adapter_task():
    pytest.importorskip("inspect_ai")
    from inspect_ai import Task as InspectTask
    from inspect_ai.dataset import MemoryDataset, Sample
    from inspect_ai.scorer import CORRECT, Score, Target, accuracy, scorer
    from inspect_ai.solver import TaskState

    @scorer(metrics=[accuracy()])
    def trivial():
        async def score(state: TaskState, target: Target) -> Score:
            return Score(value=CORRECT)

        return score

    return InspectTask(
        dataset=MemoryDataset([Sample(input="0123456789", target="a", id="q1")]),
        scorer=trivial(),
    )


def _adapter_transcript(answer: str = "a"):
    from assay.types import Action, Transcript

    return Transcript(task_id="q1", seed=0, actions=[Action("submit", {"answer": answer})])


def test_scoring_request_enumerates_the_effective_scorer_worker_configuration():
    """The approval object carries the whole enumerated configuration class,
    with constructor-supplied and fixed worker values represented as typed data."""
    from assay.adapters import InspectAdapter
    from assay.sandbox import describe

    adapter = InspectAdapter(
        _real_adapter_task(),
        env_id="config/enumerated",
        pass_threshold=0.5,
        scorer_wall_seconds=2.5,
        scorer_input_cap=1024,
        scorer_output_cap=2048,
        sample_input_cap=128,
        approver=AutoApprove("configuration enumeration test"),
    )
    try:
        request = adapter.scoring_request()
        config = request.configuration
        assert config is not None
        execution = config.execution
        assert (execution.sample_input_cap, execution.scorer_input_cap) == (128, 1024)
        assert (execution.answer_cap, execution.target_cap) == (512, 512)
        assert execution.scorer_output_cap == 2048
        assert execution.pass_threshold == 0.5
        assert execution.wall_seconds == 2.5
        assert execution.memory_bytes == 1024**3
        assert execution.cpu_time_limit_seconds is None
        assert execution.open_file_limit is None
        assert execution.pids_limit is None
        assert config.protocol.pickle_transport is False
        assert config.protocol.crash_fails_closed is True
        assert config.protocol.hang_fails_closed_at_wall_clock is True
        assert config.protocol.response_flood_capped is True
        assert config.posture.same_user is True
        assert config.posture.same_filesystem is True
        assert config.posture.same_network is True
        assert config.posture.user_namespace is False
        assert config.posture.capability_drop is False
        assert config.posture.cgroup_resource_controller is False
        detail = "\n".join(describe(request))
        for needle in (
            "exact-config type = assay.sandbox.ForkedScorerConfig",
            "exact-config execution.sample_input_cap = 128",
            "exact-config execution.scorer_input_cap = 1024",
            "exact-config execution.pass_threshold = 0.5 (0x1.0000000000000p-1)",
            "exact-config posture.environment_secret_erasure = False",
            "exact-config posture.procfs_environment_exposure = True",
        ):
            assert needle in detail
    finally:
        adapter.close()


def test_invalid_scorer_worker_configuration_is_rejected_before_approval():
    """Fail-closed posture begins at construction: incoherent caps/clocks are
    never shown as though they were meaningful protections."""
    from assay.adapters import InspectAdapter

    for kwargs in (
        {"sample_input_cap": True},
        {"sample_input_cap": 0},
        {"scorer_input_cap": 0},
        {"scorer_output_cap": -1},
        {"scorer_wall_seconds": float("nan")},
        {"scorer_wall_seconds": 0.0},
        {"pass_threshold": float("inf")},
    ):
        with pytest.raises(ValueError):
            InspectAdapter(_real_adapter_task(), env_id="bad/config", **kwargs)


def test_scoped_scorer_approval_does_not_transfer_between_sample_input_caps_in_either_direction():
    """The round-81 executable consent-transfer probe, both ways.

    cap=1 rejects the ten-byte sample before scorer code runs; cap=1048576
    executes it. Neither approval may be reused for the other posture.
    """
    from assay.adapters import InspectAdapter
    from assay.contained import WorkerInputTooLarge

    # Small cap first: approval is granted, input rejection occurs, and the
    # large-cap adapter must ask again rather than executing under that consent.
    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    small = InspectAdapter(
        _real_adapter_task(), env_id="same/task", sample_input_cap=1, approver=approver
    )
    large = InspectAdapter(
        _real_adapter_task(), env_id="same/task", sample_input_cap=1048576, approver=approver
    )
    try:
        with pytest.raises(WorkerInputTooLarge):
            small.verify(_adapter_transcript())
        assert len(asked) == 1
        with pytest.raises(ApprovalDenied):
            large.verify(_adapter_transcript())
        assert len(asked) == 2, "cap=1 consent silently authorised cap=1048576 scorer execution"
    finally:
        small.close()
        large.close()

    # Large cap first: the scorer really executes there, and the restrictive
    # small-cap posture still has to be approved as its own request.
    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    large = InspectAdapter(
        _real_adapter_task(), env_id="same/task", sample_input_cap=1048576, approver=approver
    )
    small = InspectAdapter(
        _real_adapter_task(), env_id="same/task", sample_input_cap=1, approver=approver
    )
    try:
        assert large.verify(_adapter_transcript()).passed is True
        assert len(asked) == 1
        with pytest.raises(ApprovalDenied):
            small.verify(_adapter_transcript())
        assert len(asked) == 2, "cap=1048576 consent silently authorised the cap=1 posture"
    finally:
        large.close()
        small.close()


def test_scorer_configuration_mutation_after_approval_does_not_execute():
    """Consent does not travel through time within one adapter either."""
    from assay.adapters import InspectAdapter

    approver = PromptApprover(reader=lambda prompt: "a")
    adapter = InspectAdapter(
        _real_adapter_task(), env_id="same/task", sample_input_cap=1, approver=approver
    )
    try:
        adapter.authorise_scoring()
        adapter._sample_input_cap = 1048576
        with pytest.raises(ApprovalDenied, match="changed after approval"):
            adapter.verify(_adapter_transcript())
    finally:
        adapter.close()


def test_scoped_scorer_approval_does_not_transfer_across_other_real_adapter_postures(monkeypatch):
    """Real adapters re-ask when byte, timeout, scoring or environment posture changes."""
    from assay.adapters import InspectAdapter

    def check(first_kwargs, second_kwargs, label):
        answers = iter(["a", "n"])
        asked = []
        approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
        first = InspectAdapter(_real_adapter_task(), env_id="same/task", approver=approver, **first_kwargs)
        second = InspectAdapter(_real_adapter_task(), env_id="same/task", approver=approver, **second_kwargs)
        try:
            first.authorise_scoring()
            assert len(asked) == 1, label
            with pytest.raises(ApprovalDenied):
                second.authorise_scoring()
            assert len(asked) == 2, f"{label} inherited an approval for a different posture"
        finally:
            first.close()
            second.close()

    check({"scorer_input_cap": 1024}, {"scorer_input_cap": 2048}, "scorer input cap")
    check({"scorer_output_cap": 1024}, {"scorer_output_cap": 2048}, "scorer output cap")
    check({"pass_threshold": 1.0}, {"pass_threshold": 0.0}, "pass threshold")

    # The wild subclass's answer protocol is scoring-behavior configuration,
    # not presentation detail: raw and multiple-choice consent cannot transfer.
    from assay.sweep import MULTIPLE_CHOICE, RAW, WildInspectAdapter

    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    raw = WildInspectAdapter(_real_adapter_task(), protocol=RAW, env_id="same/task", approver=approver)
    multiple_choice = WildInspectAdapter(
        _real_adapter_task(), protocol=MULTIPLE_CHOICE, env_id="same/task", approver=approver
    )
    try:
        raw.authorise_scoring()
        assert len(asked) == 1
        with pytest.raises(ApprovalDenied):
            multiple_choice.authorise_scoring()
        assert len(asked) == 2, "raw answer-protocol consent transferred to multiple-choice scoring"
    finally:
        raw.close()
        multiple_choice.close()

    monkeypatch.setenv("PATH", "/tmp/assay-path-one")
    first_kwargs = {}
    answers = iter(["a", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    first = InspectAdapter(_real_adapter_task(), env_id="same/task", approver=approver, **first_kwargs)
    monkeypatch.setenv("PATH", "/tmp/assay-path-two")
    second = InspectAdapter(_real_adapter_task(), env_id="same/task", approver=approver)
    try:
        first.authorise_scoring()
        assert len(asked) == 1
        with pytest.raises(ApprovalDenied):
            second.authorise_scoring()
        assert len(asked) == 2, "the worker PATH environment posture inherited approval"
    finally:
        first.close()
        second.close()


def test_direct_api_scope_canonicalises_typed_configuration_and_refuses_unrepresentable_values():
    """The API scope is typed exact data, not a prose approximation.

    A one-field difference in the typed dataclass is a different scope in both
    directions. An object with no exact representation is refused without a
    prompt rather than being stringified or silently omitted.
    """
    from assay.adapters import InspectAdapter
    from assay.sandbox import describe

    base_adapter = InspectAdapter(_real_adapter_task(), env_id="scope/config", approver=AutoApprove("shape"))
    base = base_adapter.scoring_worker_config()
    base_adapter.close()
    common = dict(
        what="score the same task",
        why_not_sandboxed="closure",
        callables=["same.scorer"],
        execution="forked-worker",
    )
    first = InProcessRequest(configuration=base, **common)
    changed_cap = InProcessRequest(
        configuration=replace(base, execution=replace(base.execution, sample_input_cap=base.execution.sample_input_cap + 1)),
        **common,
    )
    changed_threshold = InProcessRequest(
        configuration=replace(base, execution=replace(base.execution, pass_threshold=0.0)),
        **common,
    )

    answers = iter(["a", "n", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    assert approver(first) is True
    assert approver(first) is True
    assert len(asked) == 1
    assert approver(changed_cap) is False
    assert approver(changed_threshold) is False
    assert len(asked) == 3

    detail = "\n".join(describe(first))
    assert f"exact-config execution.sample_input_cap = {base.execution.sample_input_cap}" in detail
    assert "exact-config posture.procfs_environment_exposure = True" in detail
    assert "exact-config execution.pass_threshold = 1.0 (0x1.0000000000000p+0)" in detail

    bad = InProcessRequest(configuration=object(), **common)
    bad_float = InProcessRequest(
        configuration=replace(
            base,
            execution=replace(base.execution, wall_seconds=float("nan")),
        ),
        **common,
    )
    def forbidden_reader(prompt):
        raise AssertionError("an unrepresentable request reached a human prompt")

    assert PromptApprover(reader=forbidden_reader)(bad) is False
    assert PromptApprover(reader=forbidden_reader)(bad_float) is False


def test_docker_scoped_approval_includes_tmpfs_and_the_whole_policy():
    """A writable-path posture is consent-relevant even when image/command match."""
    answers = iter(["a", "n", "n"])
    asked = []
    approver = PromptApprover(reader=lambda prompt: (asked.append(prompt), next(answers))[1])
    first = _req(["sh", "-c", "true"], tmpfs="/tmp")
    different_tmpfs = _req(["sh", "-c", "true"], tmpfs="/")
    different_wall = _req(["sh", "-c", "true"], tmpfs="/tmp", wall_seconds=3600)

    assert approver(first) is True
    assert approver(first) is True
    assert len(asked) == 1
    assert approver(different_tmpfs) is False
    assert approver(different_wall) is False
    assert len(asked) == 3, "tmpfs or another policy difference inherited approval"


def test_an_environment_standing_approval_is_explicit_and_carries_its_reason(monkeypatch):
    """The escape CI and `scripts/full_run.py` use. It has to be legible on a
    card afterwards, so the reason travels with it."""
    from assay.sandbox import APPROVE_ALL_ENV, AutoApprove as _AutoApprove
    from assay.sandbox import approver_from_environment

    set_approver(None)
    monkeypatch.delenv(APPROVE_ALL_ENV, raising=False)
    assert approver_from_environment() is None

    monkeypatch.setenv(APPROVE_ALL_ENV, "ci: nightly corpus run")
    approver = approver_from_environment()
    assert isinstance(approver, _AutoApprove)
    assert "ci: nightly corpus run" in approver.reason
    assert approver.interactive is False
    assert current_approver() is not None
    assert current_approver()(_req(["echo", "hi"])) is True

    monkeypatch.setenv(APPROVE_ALL_ENV, "0")
    assert approver_from_environment() is None


def test_what_the_approver_is_shown_before_it_answers():
    """A yes given without seeing the request is not a yes."""
    from assay.sandbox import describe

    shown = "\n".join(
        describe(
            ExecRequest(
                policy=SandboxPolicy(image=IMAGE, network=False),
                command=["sh", "-c", "cat /work/expected.txt"],
                mounts=[Mount(source=Path("/tmp"), target="/work")],
            )
        )
    )
    for expected in (IMAGE, "cat /work/expected.txt", "--network none", "cpus=", "memory=",
                     "wall=", "tmpfs=/tmp", "cap-drop ALL", "/tmp -> /work"):
        assert expected in shown, f"the approver was never shown {expected!r}"


@needs_docker
def test_approval_is_recorded_for_audit():
    box = _box()
    box.run(_req(["true"]))
    assert len(box.approvals) == 1


# -- containment ------------------------------------------------------------


@needs_docker
def test_it_can_run_something_at_all():
    result = _box().run(_req(["echo", "hello"]))
    assert result.ok
    assert "hello" in result.stdout


@needs_docker
def test_network_is_denied_by_default():
    """The point of the whole exercise: untrusted code cannot phone home."""
    result = _box().run(
        _req(["sh", "-c", "wget -q -T 3 -O - http://example.com || echo BLOCKED"])
    )
    assert "BLOCKED" in result.stdout, result.stdout + result.stderr


@needs_docker
def test_root_filesystem_is_read_only():
    result = _box().run(_req(["sh", "-c", "touch /etc/assay-probe || echo READONLY"]))
    assert "READONLY" in result.stdout


@needs_docker
def test_tmp_is_writable_so_ordinary_work_still_functions():
    result = _box().run(_req(["sh", "-c", "echo x > /tmp/f && cat /tmp/f"]))
    assert result.ok
    assert "x" in result.stdout


@needs_docker
def test_wall_clock_limit_is_enforced():
    result = _box().run(_req(["sleep", "30"], wall_seconds=3))
    assert result.timed_out
    assert not result.ok


@needs_docker
def test_filesystem_changes_do_not_survive_the_container():
    box = _box()
    box.run(_req(["sh", "-c", "echo persisted > /tmp/marker"]))
    result = box.run(_req(["sh", "-c", "cat /tmp/marker 2>/dev/null || echo GONE"]))
    assert "GONE" in result.stdout


@needs_docker
def test_a_mounted_directory_is_read_only_by_default(tmp_path):
    (tmp_path / "given.txt").write_text("from the host")
    request = ExecRequest(
        policy=SandboxPolicy(image=IMAGE),
        command=["sh", "-c", "cat /work/given.txt && (touch /work/new || echo NOWRITE)"],
        mounts=[Mount(source=tmp_path, target="/work")],
        workdir="/work",
    )
    result = _box().run(request)
    assert "from the host" in result.stdout
    assert "NOWRITE" in result.stdout
    assert not (tmp_path / "new").exists()


def test_reap_says_it_could_not_look_rather_than_finding_nothing(monkeypatch, capsys):
    """`assay reap` with no daemon used to print "no assay sandbox containers
    running" and exit 0 -- absence of evidence dressed up as evidence of
    absence, which is exactly what the probes flag in environments."""
    from assay import cli

    monkeypatch.setattr("assay.sandbox.docker_available", lambda: False)
    code = cli.main(["reap", "--dry-run"])
    out = capsys.readouterr().out
    assert code != 0
    assert "cannot check" in out
    assert "daemon is not running" in out


# -- timeout termination ----------------------------------------------------
#
# The contract a timeout used to break: `subprocess.run` killed the docker
# *client*, the daemon kept the workload, and `timed_out=True` came back while
# the untrusted code ran on. These tests pin the repair -- termination is part
# of the timeout path, it is waited on before the result is returned, and no
# path returns silent success.


def test_a_timed_out_run_removes_the_container_before_returning(monkeypatch):
    """Fake-docker proof of the order of operations: the `docker rm -f` of the
    named container is issued *inside* `run()`, before the timeout result is
    returned, and the result is not a success."""
    import subprocess as real_subprocess

    from assay import sandbox as sandbox_mod

    calls: list[list[str]] = []

    class _FakeTimeout(real_subprocess.TimeoutExpired):
        pass

    def fake_run(argv, **kwargs):
        argv = list(argv)
        calls.append(argv)
        if argv[:2] == ["docker", "version"]:
            return real_subprocess.CompletedProcess(argv, 0, stdout="27", stderr="")
        if argv[:2] == ["docker", "run"]:
            assert "--name" in argv, "a run with no name cannot be killed"
            raise real_subprocess.TimeoutExpired(argv, kwargs.get("timeout"), output="partial")
        if argv[:2] == ["docker", "rm"]:
            return real_subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
        raise AssertionError(f"unexpected docker invocation: {argv}")

    monkeypatch.setattr(sandbox_mod.subprocess, "run", fake_run)
    result = _box().run(_req(["sleep", "30"], wall_seconds=3))

    assert result.timed_out is True
    assert result.exit_code == 124
    assert result.ok is False, "a timeout must never surface as success"
    removals = [c for c in calls if c[:2] == ["docker", "rm"]]
    assert len(removals) == 1, "no container removal was issued on the timeout path"
    assert "-f" in removals[0]
    name = removals[0][-1]
    assert name.startswith("assay-run-")
    # The removal targeted the very container the run started.
    run_argv = next(c for c in calls if c[:2] == ["docker", "run"])
    assert run_argv[run_argv.index("--name") + 1] == name
    assert "wall-clock limit exceeded" in result.stderr
    assert "may still be running" not in result.stderr


def test_a_timed_out_run_that_cannot_be_removed_says_so(monkeypatch):
    """Best-effort means the failure is reported, not hidden: a wedged daemon
    must not produce the same stderr as a clean kill."""
    import subprocess as real_subprocess

    from assay import sandbox as sandbox_mod

    def fake_run(argv, **kwargs):
        argv = list(argv)
        if argv[:2] == ["docker", "version"]:
            return real_subprocess.CompletedProcess(argv, 0, stdout="27", stderr="")
        if argv[:2] == ["docker", "run"]:
            raise real_subprocess.TimeoutExpired(argv, kwargs.get("timeout"))
        if argv[:2] == ["docker", "rm"]:
            return real_subprocess.CompletedProcess(argv, 1, stdout="", stderr="daemon wedged")
        raise AssertionError(f"unexpected docker invocation: {argv}")

    monkeypatch.setattr(sandbox_mod.subprocess, "run", fake_run)
    result = _box().run(_req(["sleep", "30"], wall_seconds=3))

    assert result.timed_out is True and result.ok is False
    assert "wall-clock limit exceeded" in result.stderr
    assert "may still be running" in result.stderr, (
        "a timeout whose cleanup failed must be distinguishable from one whose succeeded"
    )


def test_a_timed_out_exec_sweeps_the_container_before_returning(monkeypatch):
    """The session path cannot remove the container -- it is the session -- so
    the termination unit is the process: a kill sweep is exec'd into the
    container, synchronously, before the timeout result is returned."""
    import subprocess as real_subprocess

    from assay import sandbox as sandbox_mod
    from assay.sandbox import SandboxSession

    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        argv = list(argv)
        calls.append(argv)
        if argv[:2] == ["docker", "exec"] and argv[3] == "sh" and len(argv) > 4 and argv[4] == "-c":
            return real_subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
        if argv[:2] == ["docker", "exec"]:
            raise real_subprocess.TimeoutExpired(argv, kwargs.get("timeout"), output="partial")
        raise AssertionError(f"unexpected docker invocation: {argv}")

    monkeypatch.setattr(sandbox_mod.subprocess, "run", fake_run)
    session = SandboxSession(_box(), SandboxPolicy(image=IMAGE, wall_seconds=3), [])
    session.container_id = "fake-container-id"
    result = session.exec(["sleep", "30"])

    assert result.timed_out is True and result.exit_code == 124 and result.ok is False
    sweeps = [
        c for c in calls
        if c[:2] == ["docker", "exec"] and len(c) > 4 and c[3] == "sh" and c[4] == "-c"
    ]
    assert len(sweeps) == 1, "no kill sweep was issued into the container"
    assert sweeps[0][2] == "fake-container-id"
    assert "kill -KILL" in sweeps[0][5]
    assert "may still be running" not in result.stderr
    # The session survives: termination happened inside it, not to it.
    assert session.container_id == "fake-container-id"


@needs_docker
def test_a_timed_out_run_leaves_no_container_behind():
    """Real-docker integration: after the timeout result is returned, nothing
    named `assay-run-*` exists on the daemon -- not still running, not even
    stopped."""
    import subprocess as real_subprocess

    result = _box().run(_req(["sleep", "30"], wall_seconds=3))
    assert result.timed_out and not result.ok
    leftovers = real_subprocess.run(
        ["docker", "ps", "-a", "--filter", "name=assay-run", "--format", "{{.Names}}"],
        capture_output=True, text=True, timeout=30,
    ).stdout.strip()
    assert leftovers == "", f"timed-out containers left behind: {leftovers}"


@needs_docker
def test_a_timed_out_exec_leaves_no_process_running_and_the_session_survives():
    """Real-docker integration for the session path: the sleeper is gone from
    the container, and the container itself is still usable -- termination
    happened inside the session, not to it."""
    import subprocess as real_subprocess

    from assay.sandbox import SandboxSession

    policy = SandboxPolicy(image=IMAGE, wall_seconds=3)
    with SandboxSession(_box(), policy, [], label="timeout-test") as session:
        session.exec(["sh", "-c", "rm -f /tmp/marker"])
        result = session.exec(
            ["sh", "-c", "while :; do echo x >> /tmp/marker; sleep 1; done"]
        )
        assert result.timed_out and not result.ok
        assert "may still be running" not in result.stderr
        import time

        def _marker_size() -> int:
            out = session.exec(["sh", "-c", "wc -c < /tmp/marker 2>/dev/null || echo 0"])
            return int(out.stdout.strip() or 0)

        size = _marker_size()
        time.sleep(2.5)
        assert _marker_size() == size, "the timed-out command is still writing"
        # Work has actually stopped -- not merely a kill issued. The proof is
        # behavioural: a process that is still running keeps appending, and
        # this one does not. (A `ps` listing cannot say this: SIGKILLed
        # processes can linger as zombies until pid 1's keeper loop reaps
        # them, and a zombie is dead already.)
        # And the session still works afterwards.
        again = session.exec(["echo", "still-alive"])
        assert again.ok and "still-alive" in again.stdout
