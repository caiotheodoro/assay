"""The module splits are behavioural compatibility, not rewrites."""

import ast
import hashlib
import importlib
import json
import subprocess
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

from assay import auditor, sandbox, sweep
from assay import auditor_semantics as semantics

ROOT = Path(__file__).resolve().parents[1]
SURFACE = json.loads((ROOT / "tests/fixtures/public_surface_8350a28.json").read_text())


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_public_surface_fixture_is_the_graded_base_commit():
    assert SURFACE["base_commit"] == "8350a28d5d80991b048e89da71018a67e64b6ca9"
    assert sorted(SURFACE["modules"]) == ["auditor", "sandbox", "sweep"]
    assert sorted(SURFACE["auditor_prompts"]) == ["_PARTS_SYSTEM", "_SYSTEM"]
    assert sorted(SURFACE["dir_names"]) == ["auditor", "sandbox", "sweep"]


def test_auditor_prompts_unchanged():
    prompts = importlib.import_module("assay.auditor.prompts")
    for name, expected in SURFACE["auditor_prompts"].items():
        text = getattr(prompts, name)
        assert len(text) == expected["length"]
        assert digest(text) == expected["sha256"]
        assert getattr(semantics, name) is text
        assert getattr(auditor, name) is text


def test_public_names_survive_the_split():
    """The committed surface cache makes this test valid in archive exports too."""
    for module_name, names in SURFACE["modules"].items():
        module = importlib.import_module(f"assay.{module_name}")
        missing = [name for name in names if not hasattr(module, name)]
        assert not missing, f"assay.{module_name} lost public compatibility names: {missing}"


def test_literal_dir_surface_has_no_missing_names_and_only_documented_structural_extras():
    """Compare the graded-commit module namespace with the package namespace.

    The comparison is intentionally literal enough to include import-bound
    incidentals such as ``json``, ``re``, ``Path`` and typing names: those were
    visible in ``dir()`` and in star imports from the old single modules. The
    only allowed additions are the implementation-submodule attributes that a
    real Python package cannot avoid exposing; they are enumerated exactly in
    the fixture, not covered by a broad exception.
    """

    for module_name, expected_names in SURFACE["dir_names"].items():
        module = importlib.import_module(f"assay.{module_name}")
        actual = {name for name in dir(module) if not (name.startswith("__") and name.endswith("__"))}
        expected = set(expected_names)
        missing = sorted(expected - actual)
        extra = sorted(actual - expected)
        structural = sorted(SURFACE["structural_package_attributes"][module_name])
        assert not missing, f"assay.{module_name} lost dir() compatibility names: {missing}"
        assert extra == structural, f"assay.{module_name} has undocumented namespace divergence: {extra}"


def test_star_import_surface_matches_the_old_non_underscore_namespace():
    for module_name, expected_names in SURFACE["dir_names"].items():
        module = importlib.import_module(f"assay.{module_name}")
        expected_star = {name for name in expected_names if not name.startswith("_")}
        assert set(module.__all__) == expected_star


def test_implementations_live_in_their_coherent_auditor_modules():
    assert auditor.Override.__module__ == "assay.auditor.core"
    assert auditor.Auditor.__module__ == "assay.auditor.core"
    assert auditor._parse.__module__ == "assay.auditor.parse"
    assert auditor.decide.__module__ == "assay.auditor.parse"
    assert auditor._slice.__module__ == "assay.auditor.parse"
    assert auditor._Resolved.__module__ == "assay.auditor.parse"
    prompts = importlib.import_module("assay.auditor.prompts")
    assert prompts._SYSTEM == auditor._SYSTEM
    assert prompts._PARTS_SYSTEM == auditor._PARTS_SYSTEM


def test_auditor_compatibility_names_are_the_same_objects_after_the_split():
    for name in SURFACE["modules"]["auditor"]:
        if hasattr(semantics, name):
            assert getattr(auditor, name) is getattr(semantics, name), name


def test_semantic_decision_pure_functions_still_answer_their_known_cases():
    assert auditor.decide({"verdict": "no_correct_answer", "compared_against": "nothing"}) == "no_correct_answer"
    assert (
        auditor.decide({"verdict": "no_correct_answer", "compared_against": "the database state"})
        == "has_correct_answer"
    )
    assert auditor.decide({"verdict": "uncertain", "compared_against": "nothing"}) is None
    parsed = auditor._parse('{"verdict": "no_correct_answer", "compared_against": "nothing"}')
    assert parsed == {"verdict": "no_correct_answer", "compared_against": "nothing"}


def test_package_level_docker_availability_rebinding_preserves_the_old_test_seam(monkeypatch):
    import assay.sandbox.docker as implementation

    monkeypatch.setattr(implementation, "docker_available", lambda: True)
    monkeypatch.setattr(sandbox, "docker_available", lambda: False)
    request = sandbox.ExecRequest(
        policy=sandbox.SandboxPolicy(image="img"),
        command=["true"],
        workdir="/tmp",
    )
    with pytest.raises(sandbox.SandboxUnavailable):
        sandbox.DockerSandbox().run(request)


def test_package_level_sweep_helper_rebinding_preserves_old_global_resolution(monkeypatch):
    dataset_module = types.ModuleType("inspect_ai.dataset")
    dataset_module.MemoryDataset = lambda items, name=None: list(items)
    inspect_package = types.ModuleType("inspect_ai")
    inspect_package.dataset = dataset_module
    monkeypatch.setitem(sys.modules, "inspect_ai", inspect_package)
    monkeypatch.setitem(sys.modules, "inspect_ai.dataset", dataset_module)
    monkeypatch.setattr(sweep, "sample_indices", lambda n_total, n_want, seed: [1])

    task = SimpleNamespace(dataset=[0, 1, 2, 3])
    assert sweep.subsample(task, 1, 0).dataset == [1]


def test_package_level_auditor_runner_rebinding_preserves_old_global_resolution(monkeypatch):
    report = SimpleNamespace(results=[], auditor_overrides=None)
    monkeypatch.setattr(auditor, "_run_battery", lambda adapter, ctx: report)
    assert auditor.Auditor().audit(object(), {}) is report
    assert report.auditor_overrides == []


def test_auditor_lazy_llm_import_still_targets_the_parent_package(monkeypatch):
    import assay.llm as llm

    client = SimpleNamespace(name="test-client")
    monkeypatch.setattr(llm, "default_client", lambda: client)
    assert auditor.Auditor().client is client


def test_auditor_lazy_probe_import_still_targets_the_parent_package(monkeypatch):
    probe_module = types.ModuleType("assay.probes")

    class RerunProbe:
        family = "shortcut_leakage"

        def run(self, adapter, ctx):
            return auditor.ProbeResult(
                family="shortcut_leakage",
                probe="shortcut_leakage",
                status=auditor.ProbeStatus.PASS,
            )

    probe_module.all_probes = lambda: [RerunProbe()]
    monkeypatch.setitem(sys.modules, "assay.probes", probe_module)

    items = [
        SimpleNamespace(item_id=str(index), text=f"passage {index}\n\nquestion {index}", label="Yes")
        for index in range(2)
    ]
    from assay.types import Manifest

    adapter = SimpleNamespace(
        items=lambda: items,
        manifest=lambda: Manifest(env_id="e", ecosystem="test", tasks=[], capabilities=frozenset()),
    )
    instance = auditor.Auditor()
    spec = {"parts": [{"name": "question", "after": "\n\n", "before": None}]}
    monkeypatch.setattr(instance, "_ask", lambda system, user: spec)
    declined = auditor.ProbeResult(
        family="shortcut_leakage",
        probe="shortcut_leakage",
        status=auditor.ProbeStatus.NOT_APPLICABLE,
        reason="no split",
    )
    report = SimpleNamespace(results=[declined])
    out = instance.resolve(adapter, report)
    assert out.results[0].detail["auditor_resolved"] is True


def ast_surface(source: str) -> tuple[list[str], dict[str, str], list[str]]:
    tree = ast.parse(source)
    names = []
    complete = []
    prompts = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("__"):
            names.append(node.name)
            complete.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("__"):
                    names.append(target.id)
                    complete.append(target.id)
                if isinstance(target, ast.Name) and target.id in {"_SYSTEM", "_PARTS_SYSTEM"}:
                    prompts[target.id] = ast.literal_eval(node.value)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            complete.append(node.target.id)
        elif isinstance(node, ast.Import):
            complete.extend(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module != "__future__":
            complete.extend(alias.asname or alias.name for alias in node.names)
    return sorted(set(names)), prompts, sorted(set(complete) | {"annotations"})


def test_public_surface_fixture_matches_the_graded_commit_when_history_is_available():
    """The archive-safe cache is checked against git rather than trusted blindly."""
    extracted_modules = {}
    extracted_dir_names = {}
    extracted_prompts = {}
    for module_name in ("auditor", "sweep", "sandbox"):
        proc = subprocess.run(
            ["git", "show", f"{SURFACE['base_commit']}:src/assay/{module_name}.py"],
            cwd=ROOT,
            text=True,
            capture_output=True,
        )
        if proc.returncode != 0:
            pytest.skip("archive or shallow checkout: graded-commit object is unavailable")
        names, prompts, complete = ast_surface(proc.stdout)
        extracted_modules[module_name] = names
        extracted_dir_names[module_name] = complete
        extracted_prompts.update(prompts)
    assert extracted_modules == SURFACE["modules"]
    assert extracted_dir_names == SURFACE["dir_names"]
    for name, expected in SURFACE["auditor_prompts"].items():
        assert len(extracted_prompts[name]) == expected["length"]
        assert digest(extracted_prompts[name]) == expected["sha256"]
