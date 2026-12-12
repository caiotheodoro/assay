"""Small shared helpers for post-freeze study scripts.

This module is deliberately outside `src/assay`: the frozen harnesses keep their
own copies, while new pre-registration tooling shares one implementation rather
than diverging.  Nothing here contacts a network, a model, or a human.
"""

from __future__ import annotations

import hashlib
import json
import os
import stat
import subprocess
import unicodedata
from dataclasses import dataclass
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
    """Read the existing JSONL fixture input through the strict byte codec.

    Blank rows are input errors with row numbers. This helper remains a legacy
    convenience for already-consumed label fixtures; strict archive custody
    callers must classify and open through the admission primitives below.
    """
    try:
        from v2_evidence_schema import strict_jsonl_object_bytes

        return strict_jsonl_object_bytes(Path(path).read_bytes(), what=str(path))
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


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


# -- strict shallow filesystem admission --------------------------------------


@dataclass(frozen=True)
class AdmissionPolicy:
    max_entries: int = 256
    max_record_bytes: int = 1024 * 1024
    max_total_bytes: int = 16 * 1024 * 1024
    max_path_bytes: int = 1024


@dataclass(frozen=True)
class AdmissionIssue:
    code: str
    where: str
    detail: str

    def as_dict(self) -> dict[str, str]:
        return {"code": self.code, "where": self.where, "detail": self.detail}


class StrictAdmissionError(OSError):
    def __init__(self, code: str, where: str, detail: str):
        self.code = code
        self.where = where
        self.detail = detail
        super().__init__(f"{where}: {code}: {detail}")

    def as_dict(self) -> dict[str, str]:
        return AdmissionIssue(self.code, self.where, self.detail).as_dict()


@dataclass(frozen=True)
class AdmissionCandidate:
    name: str
    path: Path
    device: int
    inode: int
    size: int
    mtime_ns: int
    ctime_ns: int


@dataclass(frozen=True)
class AdmissionPlan:
    root: Path
    root_kind: str
    root_device: int | None
    root_inode: int | None
    candidates: tuple[AdmissionCandidate, ...]
    issues: tuple[AdmissionIssue, ...]
    total_candidate_bytes: int


def _shown(name: str) -> str:
    return name.encode("unicode_escape", errors="backslashreplace").decode("ascii")


def _valid_member_name(name: str) -> str | None:
    if not name or name in {".", ".."} or "/" in name or "\\" in name or "\x00" in name:
        return "empty, dotted, or separator-containing member name"
    try:
        name.encode("utf-8", errors="strict")
    except UnicodeEncodeError:
        return "member name is not valid UTF-8 without surrogate escapes"
    if any(unicodedata.category(char).startswith("C") for char in name):
        return "member name contains a control character"
    return None


def _path_too_long(path: Path, policy: AdmissionPolicy) -> bool:
    return len(os.fsencode(os.path.abspath(os.fspath(path)))) > policy.max_path_bytes


def _candidate(
    path: Path, name: str, st: os.stat_result, policy: AdmissionPolicy
) -> tuple[AdmissionCandidate | None, AdmissionIssue | None]:
    where = _shown(name)
    if st.st_nlink != 1:
        return None, AdmissionIssue("E_HARDLINK_SHARED_INODE", where, f"regular candidate has st_nlink {st.st_nlink}")
    if st.st_size > policy.max_record_bytes:
        return None, AdmissionIssue("E_FILE_TOO_LARGE", where, f"size {st.st_size} exceeds {policy.max_record_bytes}")
    return (
        AdmissionCandidate(
            name=name,
            path=path,
            device=st.st_dev,
            inode=st.st_ino,
            size=st.st_size,
            mtime_ns=st.st_mtime_ns,
            ctime_ns=st.st_ctime_ns,
        ),
        None,
    )


def classify_shallow_archive(path: str | Path, policy: AdmissionPolicy | None = None) -> AdmissionPlan:
    """Classify one shallow draft1 archive without following symlinks.

    The returned plan is complete before any payload open. Fatal issues remain
    in the plan rather than raising so callers can refuse all bytes together.
    """
    policy = policy or AdmissionPolicy()
    root = Path(os.path.abspath(os.fspath(path)))
    issues: list[AdmissionIssue] = []
    candidates: list[AdmissionCandidate] = []
    total = 0

    try:
        root_stat = os.lstat(root)
    except FileNotFoundError:
        return AdmissionPlan(
            root, "missing", None, None, (), (AdmissionIssue("E_ROOT_MISSING", ".", "archive root does not exist"),), 0
        )
    except OSError as exc:
        return AdmissionPlan(
            root,
            "unknown",
            None,
            None,
            (),
            (AdmissionIssue("E_READ_FAILED", ".", f"root metadata failed: {exc.__class__.__name__}"),),
            0,
        )

    if stat.S_ISLNK(root_stat.st_mode):
        issues.append(AdmissionIssue("E_ROOT_SYMLINK", ".", "archive root is a symlink"))
        return AdmissionPlan(root, "symlink", root_stat.st_dev, root_stat.st_ino, (), tuple(issues), 0)
    if not (stat.S_ISREG(root_stat.st_mode) or stat.S_ISDIR(root_stat.st_mode)):
        issues.append(AdmissionIssue("E_ROOT_SPECIAL", ".", "archive root is neither a regular file nor a directory"))
        return AdmissionPlan(root, "special", root_stat.st_dev, root_stat.st_ino, (), tuple(issues), 0)
    if _path_too_long(root, policy):
        issues.append(
            AdmissionIssue("E_PATH_TOO_LONG", ".", f"archive root path exceeds {policy.max_path_bytes} bytes")
        )

    if stat.S_ISREG(root_stat.st_mode):
        name_error = _valid_member_name(root.name)
        if name_error:
            issues.append(AdmissionIssue("E_NAME_INVALID", _shown(root.name), name_error))
        else:
            candidate, issue = _candidate(root, root.name, root_stat, policy)
            if issue:
                issues.append(issue)
            if candidate:
                candidates.append(candidate)
                total += candidate.size
        return AdmissionPlan(root, "file", root_stat.st_dev, root_stat.st_ino, tuple(candidates), tuple(issues), total)

    flags = _open_flags()
    if flags is None:
        issues.append(
            AdmissionIssue("E_PLATFORM_UNSUPPORTED", ".", "nonfollowing directory-relative enumeration is unavailable")
        )
        return AdmissionPlan(root, "directory", root_stat.st_dev, root_stat.st_ino, (), tuple(issues), 0)
    _, dir_flags = flags
    dir_fd: int | None = None
    try:
        try:
            dir_fd = os.open(root, dir_flags)
        except OSError as exc:
            issues.append(AdmissionIssue("E_OPEN_RACE", ".", f"directory open failed: {exc.__class__.__name__}"))
            return AdmissionPlan(root, "directory", root_stat.st_dev, root_stat.st_ino, (), tuple(issues), 0)
        opened_root = os.fstat(dir_fd)
        if (opened_root.st_dev, opened_root.st_ino) != (root_stat.st_dev, root_stat.st_ino):
            issues.append(AdmissionIssue("E_OPEN_RACE", ".", "archive root changed during classification"))
            return AdmissionPlan(root, "directory", root_stat.st_dev, root_stat.st_ino, (), tuple(issues), 0)

        try:
            with os.scandir(dir_fd) as iterator:
                names = []
                for entry in iterator:
                    names.append(entry.name)
                    if len(names) > policy.max_entries:
                        break
        except OSError as exc:
            issues.append(
                AdmissionIssue("E_READ_FAILED", ".", f"directory enumeration failed: {exc.__class__.__name__}")
            )
            return AdmissionPlan(root, "directory", root_stat.st_dev, root_stat.st_ino, (), tuple(issues), 0)

        names.sort(key=os.fsencode)
        if len(names) > policy.max_entries:
            issues.append(AdmissionIssue("E_TOO_MANY_ENTRIES", ".", f"more than {policy.max_entries} archive entries"))
            names = names[: policy.max_entries]

        for name in names:
            where = _shown(name)
            name_error = _valid_member_name(name)
            if name_error:
                issues.append(AdmissionIssue("E_NAME_INVALID", where, name_error))
                continue
            child = root / name
            if _path_too_long(child, policy):
                issues.append(
                    AdmissionIssue("E_PATH_TOO_LONG", where, f"member path exceeds {policy.max_path_bytes} bytes")
                )
                continue
            try:
                st = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
            except OSError as exc:
                issues.append(
                    AdmissionIssue("E_READ_FAILED", where, f"member metadata failed: {exc.__class__.__name__}")
                )
                continue
            mode = st.st_mode
            if stat.S_ISLNK(mode):
                issues.append(
                    AdmissionIssue("E_ENTRY_SYMLINK", where, "symlink entries are never followed or admitted")
                )
            elif stat.S_ISDIR(mode):
                issues.append(
                    AdmissionIssue(
                        "E_ENTRY_UNEXPECTED_DIRECTORY", where, "shallow draft1 archives cannot contain directories"
                    )
                )
            elif stat.S_ISREG(mode):
                if not name.endswith(".json"):
                    issues.append(AdmissionIssue("E_UNEXPECTED_FILE", where, "regular non-JSON member is unexpected"))
                    continue
                candidate, issue = _candidate(child, name, st, policy)
                if issue:
                    issues.append(issue)
                if candidate:
                    candidates.append(candidate)
                    total += candidate.size
            elif stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode) or stat.S_ISCHR(mode) or stat.S_ISBLK(mode):
                issues.append(
                    AdmissionIssue("E_ENTRY_SPECIAL", where, "FIFO, socket, and device entries are not admitted")
                )
            else:
                issues.append(AdmissionIssue("E_ENTRY_TYPE_UNKNOWN", where, "member type is unknown"))

        if total > policy.max_total_bytes:
            issues.append(
                AdmissionIssue(
                    "E_ARCHIVE_TOO_LARGE", ".", f"admitted record bytes {total} exceed {policy.max_total_bytes}"
                )
            )
    finally:
        _close_quietly(dir_fd)
    return AdmissionPlan(root, "directory", root_stat.st_dev, root_stat.st_ino, tuple(candidates), tuple(issues), total)


@dataclass(frozen=True)
class AdmittedBytes:
    candidate: AdmissionCandidate
    data: bytes
    sha256: str


def _open_flags() -> tuple[int, int] | None:
    needed = ("O_RDONLY", "O_CLOEXEC", "O_NOFOLLOW", "O_NONBLOCK", "O_DIRECTORY")
    if not all(hasattr(os, name) for name in needed):
        return None
    file_flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
    dir_flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_DIRECTORY
    return file_flags, dir_flags


def _close_quietly(fd: int | None) -> None:
    if fd is not None:
        try:
            os.close(fd)
        except OSError:
            pass


def read_admitted_bytes_once(
    plan: AdmissionPlan,
    candidate: AdmissionCandidate,
    policy: AdmissionPolicy | None = None,
) -> AdmittedBytes:
    """Open one classified regular file nonfollowing and read its bytes once."""
    policy = policy or AdmissionPolicy()
    flags = _open_flags()
    where = _shown(candidate.name)
    if flags is None:
        raise StrictAdmissionError(
            "E_PLATFORM_UNSUPPORTED", where, "nonfollowing directory-relative open is unavailable"
        )
    file_flags, dir_flags = flags
    parent_fd: int | None = None
    fd: int | None = None
    try:
        if plan.root_kind == "directory":
            parent_path = plan.root
            open_name = candidate.name
        elif plan.root_kind == "file":
            parent_path = candidate.path.parent
            open_name = candidate.path.name
        else:
            raise StrictAdmissionError("E_ROOT_SPECIAL", ".", f"cannot open root kind {plan.root_kind}")
        try:
            parent_fd = os.open(parent_path, dir_flags)
        except OSError as exc:
            raise StrictAdmissionError("E_OPEN_RACE", where, f"parent open failed: {exc.__class__.__name__}") from None
        parent_stat = os.fstat(parent_fd)
        if plan.root_kind == "directory" and (parent_stat.st_dev, parent_stat.st_ino) != (
            plan.root_device,
            plan.root_inode,
        ):
            raise StrictAdmissionError("E_OPEN_RACE", ".", "archive root changed after classification")
        try:
            fd = os.open(open_name, file_flags, dir_fd=parent_fd)
        except OSError as exc:
            raise StrictAdmissionError(
                "E_OPEN_RACE", where, f"nonfollowing open failed: {exc.__class__.__name__}"
            ) from None
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode):
            raise StrictAdmissionError("E_OPEN_TYPE_MISMATCH", where, "opened object is not a regular file")
        if (before.st_dev, before.st_ino) != (candidate.device, candidate.inode):
            raise StrictAdmissionError("E_OPEN_RACE", where, "opened inode differs from classified inode")
        if before.st_size > policy.max_record_bytes:
            raise StrictAdmissionError(
                "E_FILE_TOO_LARGE", where, f"size {before.st_size} exceeds {policy.max_record_bytes}"
            )

        chunks: list[bytes] = []
        size = 0
        while True:
            try:
                chunk = os.read(fd, min(65536, policy.max_record_bytes + 1 - size))
            except OSError as exc:
                raise StrictAdmissionError("E_READ_FAILED", where, f"read failed: {exc.__class__.__name__}") from None
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
            if size > policy.max_record_bytes:
                raise StrictAdmissionError(
                    "E_FILE_TOO_LARGE", where, "file grew beyond the record byte limit while reading"
                )
        data = b"".join(chunks)
        after = os.fstat(fd)
        same_identity = (after.st_dev, after.st_ino) == (candidate.device, candidate.inode) and stat.S_ISREG(
            after.st_mode
        )
        same_metadata = (
            after.st_size == candidate.size
            and after.st_mtime_ns == candidate.mtime_ns
            and after.st_ctime_ns == candidate.ctime_ns
        )
        if not same_identity:
            raise StrictAdmissionError("E_OPEN_RACE", where, "file identity changed while open")
        if len(data) != candidate.size or not same_metadata:
            raise StrictAdmissionError("E_FILE_CHANGED", where, "file size or metadata changed during read")
        return AdmittedBytes(candidate, data, hashlib.sha256(data).hexdigest())
    finally:
        _close_quietly(fd)
        _close_quietly(parent_fd)
