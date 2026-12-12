"""Adversarial regressions for implementation-correctness defects.

These tests pin boundaries rather than benchmark outcomes: adapter teardown,
untrusted-spec validation, regex work accounting, and the inspect_ai type
contract. They intentionally use hostile/off-by-one inputs because the defects
they regress were found by exactly those inputs.
"""

from __future__ import annotations

import importlib.util
import json
import math
import re
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

import assay.adapters.spec as spec_module
from assay.adapter import closing_adapter
from assay.adapters.spec import MAX_SPEC_BYTES, MAX_TEXT, MAX_TEXT_BYTES, EnvSpec, SpecError, build
from assay.runner import ProbeStatus, audit
from assay.safe_regex import (
    PatternBudgetExhausted,
    PatternTooSlow,
    regex_work_budget,
    search,
)
from assay.types import Manifest

ROOT = Path(__file__).resolve().parents[1]


# -- adapter lifecycle -------------------------------------------------------


class CloseCounter:
    def __init__(self) -> None:
        self.closes = 0

    def close(self) -> None:
        self.closes += 1

    def manifest(self) -> Manifest:
        return Manifest(env_id="test/close", ecosystem="test", tasks=[], capabilities=frozenset())


class ContextCloseCounter(CloseCounter):
    def __enter__(self):
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def test_closing_adapter_closes_a_non_context_manager_exactly_once_on_success():
    adapter = CloseCounter()
    with closing_adapter(adapter):
        pass
    assert adapter.closes == 1


def test_closing_adapter_closes_exactly_once_when_the_body_raises():
    adapter = CloseCounter()
    with pytest.raises(RuntimeError, match="probe exploded"):
        with closing_adapter(adapter):
            raise RuntimeError("probe exploded")
    assert adapter.closes == 1


def test_closing_adapter_does_not_double_close_a_context_manager_adapter():
    """`HarborAdapter.__exit__` is already `close`; the shared seam must not stack both."""
    adapter = ContextCloseCounter()
    assert adapter.closes == 0
    with closing_adapter(adapter):
        pass
    assert adapter.closes == 1


class ExplodingCloseCounter(CloseCounter):
    def close(self) -> None:
        super().close()
        raise RuntimeError("close exploded")


def test_closing_adapter_close_only_failure_propagates_fail_closed():
    adapter = ExplodingCloseCounter()
    with pytest.raises(RuntimeError, match="close exploded") as raised:
        with closing_adapter(adapter):
            pass
    assert adapter.closes == 1
    assert raised.value.__context__ is None


def test_closing_adapter_body_failure_stays_primary_when_close_also_fails():
    adapter = ExplodingCloseCounter()
    with pytest.raises(ValueError, match="body exploded") as raised:
        with closing_adapter(adapter):
            raise ValueError("body exploded")
    assert adapter.closes == 1
    assert raised.value.__context__ is None


def _load_full_run():
    spec = importlib.util.spec_from_file_location("full_run_for_lifecycle_test", ROOT / "scripts" / "full_run.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_full_run_closes_a_plain_close_only_adapter_on_success(monkeypatch):
    full_run = _load_full_run()
    adapter = CloseCounter()
    report = SimpleNamespace(detected=frozenset(), unchecked=frozenset())
    monkeypatch.setattr(full_run, "audit", lambda *_args, **_kwargs: report)

    result = full_run.run_assay([("test/close", lambda: adapter, frozenset())])

    assert len(result.outcomes) == 1
    assert adapter.closes == 1


def test_full_run_closes_a_plain_close_only_adapter_on_failure(monkeypatch):
    full_run = _load_full_run()
    adapter = CloseCounter()

    def explode(*_args, **_kwargs):
        raise RuntimeError("audit exploded")

    monkeypatch.setattr(full_run, "audit", explode)
    with pytest.raises(RuntimeError, match="audit exploded"):
        full_run.run_assay([("test/close", lambda: adapter, frozenset())])
    assert adapter.closes == 1


def test_runner_scripts_do_not_reimplement_the_close_bypass():
    """The defect was three local `_closing` implementations that no-op'd plain close()."""
    offenders = []
    for path in (ROOT / "scripts").glob("*.py"):
        text = path.read_text()
        if "def _closing(" in text or "class _NullCtx" in text:
            offenders.append(path.name)
    assert offenders == []


# -- public spec boundary ----------------------------------------------------


def _task_spec(field: str, value) -> dict:
    return {"env_id": "x", "tasks": [{"task_id": "t", "instruction": "do it", "target": "done", field: value}]}


def test_task_text_character_cap_boundary_is_exact():
    assert EnvSpec.parse(_task_spec("instruction", "a" * MAX_TEXT)).tasks[0].instruction == "a" * MAX_TEXT
    with pytest.raises(SpecError, match=rf"tasks\[0\]\.instruction is {MAX_TEXT + 1} chars"):
        EnvSpec.parse(_task_spec("instruction", "a" * (MAX_TEXT + 1)))


def test_task_text_utf8_byte_cap_boundary_and_off_by_one_are_exact():
    exact = "é" * (MAX_TEXT_BYTES // 2)  # two UTF-8 bytes per character
    assert len(exact.encode("utf-8")) == MAX_TEXT_BYTES
    assert EnvSpec.parse(_task_spec("target", exact)).tasks[0].target == exact

    one_byte_over = "é" * (MAX_TEXT_BYTES // 2 - 1) + "aaa"  # 19998 + 3 bytes
    assert len(one_byte_over.encode("utf-8")) == MAX_TEXT_BYTES + 1
    assert len(one_byte_over) < MAX_TEXT
    with pytest.raises(SpecError, match=rf"tasks\[0\]\.target is {MAX_TEXT_BYTES + 1} UTF-8 bytes"):
        EnvSpec.parse(_task_spec("target", one_byte_over))


class LieEncode(str):
    def encode(self, encoding="utf-8", errors="strict"):
        return b""


def test_lying_encode_subclass_is_rejected_before_the_field_byte_cap():
    lying = LieEncode("é" * (MAX_TEXT_BYTES // 2 + 1))
    assert len(str.encode(lying, "utf-8")) > MAX_TEXT_BYTES
    with pytest.raises(SpecError, match="plain str exactly"):
        EnvSpec.parse(_task_spec("target", lying))


def test_subclassed_serialized_spec_document_is_rejected_before_measurement():
    raw = LieEncode(json.dumps({"env_id": "x", "tasks": [{"target": "y"}]}))
    with pytest.raises(SpecError, match="plain str exactly"):
        EnvSpec.parse(raw)


def test_plain_exact_strings_remain_accepted_and_stay_plain():
    target = "é" * (MAX_TEXT_BYTES // 2)
    parsed = EnvSpec.parse(_task_spec("target", target))
    assert type(parsed.tasks[0].target) is str
    assert parsed.tasks[0].target == target


@pytest.mark.parametrize(
    ("field", "where"),
    [
        ("task_id", "tasks[0].task_id"),
        ("instruction", "tasks[0].instruction"),
        ("target", "tasks[0].target"),
        ("gold", "tasks[0].gold"),
        ("known_wrong", "tasks[0].known_wrong"),
    ],
)
def test_every_task_text_field_is_capped_not_only_instructions(field: str, where: str):
    with pytest.raises(SpecError, match=rf"{re.escape(where)} is {MAX_TEXT + 1} chars"):
        EnvSpec.parse(_task_spec(field, "x" * (MAX_TEXT + 1)))


def test_asserts_and_trivial_answers_are_capped_text_fields():
    spec = _task_spec("asserts", ["x" * (MAX_TEXT + 1)])
    with pytest.raises(SpecError, match=r"tasks\[0\]\.asserts\[0\]"):
        EnvSpec.parse(spec)

    spec = {"env_id": "x", "tasks": [{"target": "y"}], "trivial_answers": ["x" * (MAX_TEXT + 1)]}
    with pytest.raises(SpecError, match=r"trivial_answers\[0\]"):
        EnvSpec.parse(spec)


def test_split_item_text_parts_and_label_obey_the_same_type_and_size_contract():
    base = {
        "env_id": "x",
        "tasks": [{"target": "y"}],
        "train": [{"item_id": "i", "text": "train", "label": "y", "parts": {"part": "value"}}],
    }
    assert EnvSpec.parse(base).train[0].parts == {"part": "value"}

    oversized = json.loads(json.dumps(base))
    oversized["train"][0]["parts"]["part"] = "x" * (MAX_TEXT + 1)
    with pytest.raises(SpecError, match=r"train\[0\]\.parts"):
        EnvSpec.parse(oversized)

    bad_label = json.loads(json.dumps(base))
    bad_label["train"][0]["label"] = float("nan")
    with pytest.raises(SpecError, match="finite JSON numbers"):
        EnvSpec.parse(bad_label)

    bad_text = json.loads(json.dumps(base))
    bad_text["train"][0]["text"] = 7
    with pytest.raises(SpecError, match=r"train\[0\]\.text must be a string"):
        EnvSpec.parse(bad_text)


@pytest.mark.parametrize("bad", [None, 7, 1.5, [], {}])
def test_malformed_task_field_types_are_rejected_not_coerced(bad):
    with pytest.raises(SpecError, match=r"tasks\[0\]\.instruction must be a string"):
        EnvSpec.parse(_task_spec("instruction", bad))


@pytest.mark.parametrize("bad", [float("nan"), float("inf")])
def test_nonfinite_numbers_are_rejected_before_semantic_validation(bad):
    assert not math.isfinite(bad)
    with pytest.raises(SpecError, match="finite JSON numbers"):
        EnvSpec.parse(_task_spec("instruction", bad))


def test_wrong_container_types_are_rejected_even_when_empty():
    spec = {"env_id": "x", "tasks": [{"target": "y"}], "train": [{"item_id": "i", "text": "train", "parts": []}]}
    with pytest.raises(SpecError, match="parts"):
        EnvSpec.parse(json.dumps(spec))

    spec = {"env_id": "x", "tasks": [{"target": "y", "asserts": {}}]}
    with pytest.raises(SpecError, match="asserts"):
        EnvSpec.parse(json.dumps(spec))

    spec = {"env_id": "x", "tasks": [{"target": "y"}], "trivial_answers": {}}
    with pytest.raises(SpecError, match="trivial_answers"):
        EnvSpec.parse(json.dumps(spec))


def test_nonfinite_numeric_target_is_not_silently_stringified():
    assert math.isnan(float("nan"))
    with pytest.raises(SpecError, match="finite JSON numbers"):
        EnvSpec.parse(_task_spec("target", float("nan")))


def test_unpaired_surrogate_text_is_a_structured_rejection():
    with pytest.raises(SpecError, match=r"must be valid UTF-8"):
        EnvSpec.parse(_task_spec("instruction", "\ud800"))


def _spec_json_with_padding(padding: int) -> str:
    prefix = '{"env_id":"x","tasks":[{"target":"y"}],"pad":"'
    suffix = '"}'
    return prefix + ("p" * padding) + suffix


def test_total_spec_byte_cap_boundary_and_off_by_one_are_exact():
    fixed = len(_spec_json_with_padding(0).encode("utf-8"))
    exact_padding = MAX_SPEC_BYTES - fixed
    exact = _spec_json_with_padding(exact_padding)
    assert len(exact.encode("utf-8")) == MAX_SPEC_BYTES
    assert EnvSpec.parse(exact).env_id == "x"

    over = _spec_json_with_padding(exact_padding + 1)
    assert len(over.encode("utf-8")) == MAX_SPEC_BYTES + 1
    with pytest.raises(SpecError, match=rf"the spec is {MAX_SPEC_BYTES + 1} UTF-8 bytes"):
        EnvSpec.parse(over)


def _forbid_serialized_load(monkeypatch):
    def forbidden_load(_raw):
        raise AssertionError("over-cap serialized input reached the JSON/YAML parser")

    monkeypatch.setattr(EnvSpec, "_load", staticmethod(forbidden_load))


def test_malformed_over_cap_serialized_input_fails_at_byte_cap_before_parsing(monkeypatch):
    _forbid_serialized_load(monkeypatch)
    malformed = "{" + ("x" * MAX_SPEC_BYTES)
    assert len(malformed.encode("utf-8")) == MAX_SPEC_BYTES + 1
    message = rf"^the spec is {MAX_SPEC_BYTES + 1} UTF-8 bytes; the cap is {MAX_SPEC_BYTES}$"
    with pytest.raises(SpecError, match=message):
        EnvSpec.parse(malformed)


def test_valid_over_cap_serialized_input_fails_at_byte_cap_before_parsing(monkeypatch):
    _forbid_serialized_load(monkeypatch)
    fixed = len(_spec_json_with_padding(0).encode("utf-8"))
    over = _spec_json_with_padding(MAX_SPEC_BYTES - fixed + 1)
    assert len(over.encode("utf-8")) == MAX_SPEC_BYTES + 1
    json.loads(over)
    message = rf"^the spec is {MAX_SPEC_BYTES + 1} UTF-8 bytes; the cap is {MAX_SPEC_BYTES}$"
    with pytest.raises(SpecError, match=message):
        EnvSpec.parse(over)


# -- canonical direct-submission boundary -------------------------------------


def _compact_json_bytes(value) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))


def test_materialized_attack_shape_is_a_direct_semantic_byte_count_probe():
    """The verifier's over-cap shape really is 4,002,824 semantic bytes."""
    rows = [{"target": "a" * MAX_TEXT_BYTES} for _ in range(200)]
    assert all(len(row["target"].encode("utf-8")) == MAX_TEXT_BYTES for row in rows)
    semantic = {"env_id": "x", "tasks": rows}
    assert _compact_json_bytes(semantic) == 4_002_824
    assert _compact_json_bytes(semantic) > MAX_SPEC_BYTES
    with pytest.raises(SpecError, match=rf"the spec is {4_002_824} UTF-8 bytes"):
        EnvSpec.parse(semantic)


def test_empty_hostile_dict_subclass_cannot_materialize_rows_after_measurement():
    big = "a" * MAX_TEXT_BYTES
    rows = [{"target": big} for _ in range(200)]
    calls: list[tuple[object, object]] = []

    class MaterializingDict(dict):
        def get(self, key, default=None):
            calls.append(("get", key))
            if key == "env_id":
                return "x"
            if key == "tasks":
                return rows
            return default

    raw = MaterializingDict()
    assert _compact_json_bytes(raw) == 2
    with pytest.raises(SpecError, match="exact built-in dict/list"):
        EnvSpec.parse(raw)
    assert calls == []


def test_dict_subclass_cannot_hide_fields_behind_overridden_keys_values_or_items():
    calls: list[str] = []

    class HiddenDict(dict):
        def keys(self):
            calls.append("keys")
            return ()

        def values(self):
            calls.append("values")
            return ()

        def items(self):
            calls.append("items")
            return ()

    hidden = HiddenDict()
    dict.__setitem__(hidden, "ignored", LieEncode("not plain"))
    raw = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": hidden}
    with pytest.raises(SpecError, match="exact built-in dict/list"):
        EnvSpec.parse(raw)
    assert calls == []


def test_hostile_get_iteration_and_items_methods_are_never_trusted():
    calls: list[str] = []

    class HostileDict(dict):
        def get(self, key, default=None):
            calls.append("get")
            return {"env_id": "x", "tasks": [{"target": "y"}]}.get(key, default)

        def __iter__(self):
            calls.append("iter")
            return iter(())

        def items(self):
            calls.append("items")
            return iter(())

    with pytest.raises(SpecError, match="exact built-in dict/list"):
        EnvSpec.parse(HostileDict())
    assert calls == []


class ListSubclass(list):
    pass


class DictSubclass(dict):
    pass


@pytest.mark.parametrize("payload", [LieEncode("x"), ListSubclass([]), DictSubclass({})])
def test_nested_subclass_strings_and_containers_fail_closed(payload):
    raw = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": [["ok", payload]]}
    with pytest.raises(SpecError, match="plain str exactly|exact built-in dict/list"):
        EnvSpec.parse(raw)


def test_cyclic_and_shared_containers_are_noncanonical_and_fail_closed():
    cyclic = {"env_id": "x", "tasks": [{"target": "y"}]}
    cyclic["self"] = cyclic
    with pytest.raises(SpecError, match="cyclic containers"):
        EnvSpec.parse(cyclic)

    shared_child: list[str] = []
    shared = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": [shared_child, shared_child]}
    with pytest.raises(SpecError, match="shared containers"):
        EnvSpec.parse(shared)


def test_canonicalization_is_iterative_for_deep_exact_containers():
    depth = 5_000
    root: list = []
    current = root
    for _ in range(depth):
        child: list = []
        current.append(child)
        current = child
    canonical = spec_module.canonicalize_submission_input(root)
    count = 0
    while canonical:
        assert type(canonical) is list
        canonical = canonical[0]
        count += 1
    assert count == depth


@pytest.mark.parametrize("bad", [(), b"bytes", {"set-member"}, object()])
def test_tuple_bytes_set_and_objects_are_rejected_fail_closed(bad):
    raw = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": bad}
    with pytest.raises(SpecError, match="unsupported non-JSON data"):
        EnvSpec.parse(raw)


def test_non_string_mapping_keys_are_rejected_even_in_ignored_fields():
    raw = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": {1: "one"}}
    with pytest.raises(SpecError, match="^the spec mapping keys must be plain str exactly$"):
        EnvSpec.parse(raw)


def test_metaclass_controlled_type_name_never_executes_for_a_non_string_key():
    events: list[str] = []

    class ExplodingNameMeta(type):
        @property
        def __name__(cls):
            events.append("name-read")
            raise RuntimeError("attacker-chosen diagnostic escape")

    class NonStringKey(metaclass=ExplodingNameMeta):
        pass

    key = NonStringKey()
    with pytest.raises(RuntimeError, match="attacker-chosen diagnostic escape"):
        _ = type(key).__name__
    assert events == ["name-read"]
    events.clear()

    raw = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": {key: "value"}}
    with pytest.raises(SpecError, match="^the spec mapping keys must be plain str exactly$") as raised:
        EnvSpec.parse(raw)
    assert type(raised.value) is SpecError
    assert events == []


def test_class_spoofing_object_is_rejected_without_calling_its_class_property():
    accesses = 0

    class ClassSpoof:
        @property
        def __class__(self):
            nonlocal accesses
            accesses += 1
            return dict

    with pytest.raises(SpecError, match="unsupported non-JSON data"):
        EnvSpec.parse({"env_id": "x", "tasks": [{"target": "y"}], "unknown": ClassSpoof()})
    assert accesses == 0


def test_mutation_after_canonicalization_cannot_alter_measured_or_validated_copy(monkeypatch):
    raw = {
        "env_id": "x",
        "tasks": [{"task_id": "t", "instruction": "do it", "target": "done"}],
        "unknown": {"kept": "original"},
    }
    measured = []
    real_spec_size = spec_module._spec_size

    def measuring(canonical):
        measured.append(canonical)
        # Canonicalization has already happened when measurement begins. Mutating
        # every caller-owned container here must affect neither the measured copy
        # nor the semantic validation that follows measurement.
        raw.clear()
        raw["env_id"] = "attacker"
        raw["tasks"] = [{"target": "x" * (MAX_TEXT_BYTES + 1)}]
        return real_spec_size(canonical)

    monkeypatch.setattr(spec_module, "_spec_size", measuring)
    parsed = EnvSpec.parse(raw)

    assert parsed.env_id == "x"
    assert parsed.tasks[0].target == "done"
    assert len(measured) == 1
    canonical = measured[0]
    assert canonical is not raw
    assert canonical["tasks"] is not raw["tasks"]
    assert canonical["tasks"][0]["target"] == "done"
    assert canonical["unknown"] == {"kept": "original"}


def _direct_spec_with_padding(padding: int) -> dict:
    return {"env_id": "x", "tasks": [{"target": "y"}], "pad": "p" * padding}


def test_direct_mapping_compact_byte_cap_boundary_is_exact():
    fixed = _compact_json_bytes(_direct_spec_with_padding(0))
    exact_padding = MAX_SPEC_BYTES - fixed
    exact = _direct_spec_with_padding(exact_padding)
    assert _compact_json_bytes(exact) == MAX_SPEC_BYTES
    assert EnvSpec.parse(exact).env_id == "x"

    over = _direct_spec_with_padding(exact_padding + 1)
    assert _compact_json_bytes(over) == MAX_SPEC_BYTES + 1
    with pytest.raises(SpecError, match=rf"the spec is {MAX_SPEC_BYTES + 1} UTF-8 bytes"):
        EnvSpec.parse(over)


def test_ordinary_exact_json_scalars_are_copied_counted_and_ignored_when_unknown():
    unknown = {
        "string": "text",
        "integer": 7,
        "float": 1.5,
        "true": True,
        "false": False,
        "null": None,
        "nested": [{"string": "x"}, 2],
    }
    raw = {"env_id": "x", "tasks": [{"target": "y"}], "unknown": unknown}
    canonical = spec_module.canonicalize_submission_input(raw)
    assert canonical == raw
    assert canonical is not raw
    assert canonical["unknown"] is not unknown
    assert type(canonical["unknown"]["nested"]) is list
    assert _compact_json_bytes(canonical) == _compact_json_bytes(raw)
    assert EnvSpec.parse(raw).env_id == "x"


# -- regex verifier caching and per-audit work budget ------------------------


def _fake_subprocess_run(calls: list[dict]):
    def run(*_args, **kwargs):
        payload = json.loads(kwargs["input"])
        calls.append(payload)
        return SimpleNamespace(
            returncode=0,
            stdout=json.dumps({"hit": payload["text"] == "yes"}),
            stderr="",
        )

    return run


def test_identical_regex_inputs_are_cached_and_mutated_inputs_are_not(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    with regex_work_budget() as budget:
        assert search("answer", "yes") is True
        assert search("answer", "yes") is True
        assert len(calls) == 1

        assert search("answer", "yes!") is False
        assert len(calls) == 2
        assert search("answer", "yes!") is False
        assert len(calls) == 2

        assert budget.spent_evaluations == 2
        assert len(budget.cache) == 2


class EvilStr(str):
    def __hash__(self):
        return 1

    def __eq__(self, other):
        return isinstance(other, str)

    def __ne__(self, other):
        return not isinstance(other, str)


def test_hostile_equality_hash_subclasses_never_enter_the_regex_cache(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    with regex_work_budget() as budget:
        with pytest.raises(TypeError, match="pattern must be str exactly"):
            search(EvilStr("^yes$"), "yes")
        with pytest.raises(TypeError, match="pattern must be str exactly"):
            search(EvilStr("^definitely-not-yes$"), "yes")
        assert calls == []
        assert budget.cache == {}


def test_stateful_subclass_mutation_cannot_reuse_or_poison_a_cache_entry(monkeypatch):
    class StatefulStr(str):
        def __new__(cls, value, state):
            obj = str.__new__(cls, value)
            obj.state = state
            return obj

        def __hash__(self):
            return 1 if self.state else 2

        def __eq__(self, other):
            return self.state and isinstance(other, str)

    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    hostile = StatefulStr("^yes$", False)
    with regex_work_budget() as budget:
        with pytest.raises(TypeError, match="pattern must be str exactly"):
            search(hostile, "yes")
        hostile.state = True
        with pytest.raises(TypeError, match="pattern must be str exactly"):
            search(hostile, "yes")
    assert calls == []
    assert budget.cache == {}


def test_plain_exact_regex_strings_keep_the_positive_cache_control(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    pattern = "answer"
    text = "yes"
    assert type(pattern) is str and type(text) is str
    with regex_work_budget():
        assert search(pattern, text) is True
        assert search(pattern, text) is True
    assert len(calls) == 1
    assert calls[0] == {"pattern": "answer", "text": "yes"}


def test_a_cached_regex_timeout_is_replayed_without_paying_for_it_twice(monkeypatch):
    calls = []

    def timeout(*_args, **kwargs):
        calls.append(json.loads(kwargs["input"]))
        raise subprocess.TimeoutExpired(cmd=["child"], timeout=2.0)

    monkeypatch.setattr(subprocess, "run", timeout)
    with regex_work_budget():
        with pytest.raises(PatternTooSlow):
            search("(a+)+$", "a" * 31 + "!")
        with pytest.raises(PatternTooSlow):
            search("(a+)+$", "a" * 31 + "!")
    assert len(calls) == 1


def test_regex_evaluation_budget_exhaustion_fails_closed_instead_of_guessing(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    with regex_work_budget(evaluations=1):
        assert search("answer", "yes") is True
        before = len(calls)
        with pytest.raises(PatternBudgetExhausted, match="cap of 1"):
            search("answer", "different input")
    assert len(calls) == before


def test_regex_cpu_budget_exhaustion_fails_closed(monkeypatch):
    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    readings = iter((0.0, 0.25))
    monkeypatch.setattr("assay.safe_regex._children_cpu", lambda: next(readings))
    with regex_work_budget(cpu_seconds=0.10):
        assert search("answer", "yes") is True
        with pytest.raises(PatternBudgetExhausted, match="child CPU"):
            search("answer", "different input")
    assert len(calls) == 1


def test_regex_rejects_non_string_inputs_and_nonfinite_timeouts():
    with pytest.raises(TypeError, match="pattern must be str"):
        search(None, "text")
    with pytest.raises(TypeError, match="text must be str"):
        search("pattern", None)
    for timeout in (0, -1, float("nan"), float("inf"), "2"):
        with pytest.raises(ValueError, match="timeout must be a finite positive number"):
            search("pattern", "text", timeout=timeout)


def test_budget_exhaustion_surfaces_as_probe_error_and_inconclusive_audit(monkeypatch):
    import assay.runner as runner_module

    calls: list[dict] = []
    monkeypatch.setattr(subprocess, "run", _fake_subprocess_run(calls))
    real_budget = runner_module.regex_work_budget
    monkeypatch.setattr(runner_module, "regex_work_budget", lambda: real_budget(evaluations=1))

    spec = {
        "env_id": "x/regex",
        "verifier": "regex",
        "tasks": [
            {
                "task_id": "q1",
                "instruction": "say yes",
                "target": "^yes$",
                "gold": "yes",
                "known_wrong": "no",
            }
        ],
    }
    report = audit(build(spec))
    errors = report.by_status(ProbeStatus.ERROR)
    assert errors, "budget exhaustion must not be read as a non-match or a pass"
    assert report.verdict == "INCONCLUSIVE"
    assert any("cap of 1" in r.reason for r in errors)


# -- inspect_ai TaskState contract ------------------------------------------


def test_fabricated_task_state_uses_the_real_modelname_type_and_roundtrips_fields():
    pytest.importorskip("inspect_ai")
    from inspect_ai import Task as InspectTask
    from inspect_ai.dataset import MemoryDataset, Sample
    from inspect_ai.model import ModelName
    from inspect_ai.scorer import CORRECT, Score, Target, accuracy, scorer
    from inspect_ai.solver import TaskState

    seen: list[tuple[TaskState, Target]] = []

    @scorer(metrics=[accuracy()])
    def capture_state():
        async def score(state: TaskState, target: Target) -> Score:
            seen.append((state, target))
            return Score(value=CORRECT)

        return score

    from assay.sweep.execution import RAW, WildInspectAdapter

    task = InspectTask(
        dataset=MemoryDataset([Sample(input="capital?", target="Paris", id="q1", metadata={"kind": "geography"})]),
        scorer=capture_state(),
    )
    adapter = WildInspectAdapter(task, protocol=RAW)
    result = adapter._score_with(adapter._samples[0], "Paris", "Paris")
    assert result.passed is True
    state, target = seen[0]
    assert isinstance(state.model, ModelName)
    assert str(state.model) == "assay/probe"
    assert state.sample_id == "q1"
    assert state.input == "capital?"
    assert state.output.completion == "Paris"
    assert target.text == "Paris"
    assert state.metadata["kind"] == "geography"
