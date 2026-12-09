"""The Auditor module split is behavioural compatibility, not a rewrite."""

import ast
import hashlib
import importlib
import json
import subprocess
from pathlib import Path

import pytest

from assay import auditor
from assay import auditor_semantics as semantics

ROOT = Path(__file__).resolve().parents[1]
SURFACE = json.loads((ROOT / "tests/fixtures/public_surface_8350a28.json").read_text())


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_public_surface_fixture_is_the_graded_base_commit():
    assert SURFACE["base_commit"] == "8350a28d5d80991b048e89da71018a67e64b6ca9"
    assert sorted(SURFACE["modules"]) == ["auditor", "sandbox", "sweep"]
    assert sorted(SURFACE["auditor_prompts"]) == ["_PARTS_SYSTEM", "_SYSTEM"]


def test_auditor_prompts_unchanged():
    for name, expected in SURFACE["auditor_prompts"].items():
        text = getattr(semantics, name)
        assert len(text) == expected["length"]
        assert digest(text) == expected["sha256"]
        assert getattr(auditor, name) is text


def test_public_names_survive_the_split():
    """The committed surface cache makes this test valid in archive exports too."""
    for module_name, names in SURFACE["modules"].items():
        module = importlib.import_module(f"assay.{module_name}")
        missing = [name for name in names if not hasattr(module, name)]
        assert not missing, f"assay.{module_name} lost public compatibility names: {missing}"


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


def ast_surface(source: str) -> tuple[list[str], dict[str, str]]:
    tree = ast.parse(source)
    names = []
    prompts = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and not node.name.startswith("__"):
            names.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and not target.id.startswith("__"):
                    names.append(target.id)
                if isinstance(target, ast.Name) and target.id in {"_SYSTEM", "_PARTS_SYSTEM"}:
                    prompts[target.id] = ast.literal_eval(node.value)
    return sorted(set(names)), prompts


def test_public_surface_fixture_matches_the_graded_commit_when_history_is_available():
    """The archive-safe cache is checked against git rather than trusted blindly."""
    extracted_modules = {}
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
        names, prompts = ast_surface(proc.stdout)
        extracted_modules[module_name] = names
        extracted_prompts.update(prompts)
    assert extracted_modules == SURFACE["modules"]
    for name, expected in SURFACE["auditor_prompts"].items():
        assert len(extracted_prompts[name]) == expected["length"]
        assert digest(extracted_prompts[name]) == expected["sha256"]
