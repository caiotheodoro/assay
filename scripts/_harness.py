"""Small shared helpers for post-freeze study scripts.

This module is deliberately outside `src/assay`: the frozen harnesses keep their
own copies, while new pre-registration tooling shares one implementation rather
than diverging.  Nothing here contacts a network, a model, or a human.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path: str | Path, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def ensure_output_outside_v2_canonical(path: str | Path, repo_root: str | Path = ROOT) -> Path:
    """Resolve an output path and refuse both canonical v2 evidence roots.

    The check is against the absolute resolved target, never against the
    caller's spelling or the process working directory.  It is a static
    prefreeze boundary, not a concurrency control: a future registered writer
    must use a separate governed evidence path rather than weakening this.
    """
    target = Path(path).expanduser().resolve()
    root = Path(repo_root).expanduser().resolve()
    for canonical in ((root / "results" / "v2").resolve(), (root / "results" / "v2_labels").resolve()):
        if target == canonical or target.is_relative_to(canonical):
            raise ValueError(f"output {target} is inside canonical evidence root {canonical}")
    return target


def read_jsonl(path: str | Path) -> list[dict[str, Any]]:
    rows = []
    for lineno, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if line.strip():
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{lineno}: JSONL row is not an object")
            rows.append(row)
    return rows


def write_jsonl(path: str | Path, rows: list[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows), encoding="utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def sha256_file(path: str | Path) -> str:
    return sha256_bytes(Path(path).read_bytes())


def git(*args: str, cwd: str | Path = ROOT, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=Path(cwd),
        text=True,
        capture_output=True,
        check=False,
    )
    if check and proc.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed: {proc.stderr.strip()}")
    return proc.stdout.strip()


def is_ancestor(ancestor: str, descendant: str, cwd: str | Path = ROOT) -> bool:
    proc = subprocess.run(
        ["git", "merge-base", "--is-ancestor", ancestor, descendant],
        cwd=Path(cwd),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return proc.returncode == 0


def commit_for_path(path: str, cwd: str | Path = ROOT) -> str | None:
    out = git("log", "-1", "--format=%H", "--", path, cwd=cwd, check=False)
    return out or None
