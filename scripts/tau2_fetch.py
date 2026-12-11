"""Download the two pinned tau2-bench snapshots this measurement is scored on.

Neither snapshot is committed. tau2-bench's MIT licence is carried in both
pinned trees, but the rule this repo has followed for inspect_evals, OpenEnv
and ScienceAgentBench is that a verdict about someone else's benchmark ships
and a copy of it does not. The cache directory is gitignored; this script is
what makes the run reproducible.

    uv run --extra tau2 python scripts/tau2_fetch.py --fallback-mirror

Downloads a ~53 MB source tarball and keeps the part the audit needs: the
`tau2` package (so the probes drive the real environment and the real
deterministic evaluators, not a reimplementation of them) and the retail and
airline data. Then the verified fork's task files, licence, and FIXES.md.

The upstream host is the primary source. The independent mirror is Software
Heritage's public archive, addressed by the pinned revision tree IDs rather
than by a mutable branch or a re-uploaded copy. Mirror bytes are extracted and
checked against exactly the same sha256 pins as upstream bytes; a mirror that
cannot prove bit-for-bit content identity is refused.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from assay.tau2_truth import (  # noqa: E402
    BASE_REPO,
    BASE_REV,
    DOMAINS,
    VERIFIED_REPO,
    VERIFIED_REV,
    cache_dir,
    tau2_source_root,
    verified_dir,
)

#: sha256 of what the pinned revisions contained when this was first measured
#: (2026-12-02). A git sha pins the tree; this pins what the audit actually
#: reads, and it is checked before anything is written to the cache.
#:
#: The source tarball is not hashed as bytes: GitHub generates it on request and
#: does not promise the gzip stream is stable. `source_tree` is a digest over the
#: kept measurement files instead -- for each, in path order,
#: `path NUL sha256(content) LF`. The licence is not a measurement input, so it
#: has its own pin rather than changing the historical source-tree digest.
PINNED_SHA256 = {
    "source_tree": "18330d97b3bd377cf355171c07d2104768a98bfabe9ec4debb5310f610bea764",
    "retail-tasks.json": "04cef2fdf59745e1c890d0e722726f103685ce94ba8cd63035d9ff9c2744b157",
    "airline-tasks.json": "202f0cdb1cf4bc20b8a3284f00e212882a8dda8eaab81d1d69a5dd9676911ebe",
    "FIXES.md": "97b98ed35510189cdee595aca87e8a53d450b3846d76e20a9d51d18a25cf7faa",
    "LICENSE": "e67c5aa0074dfcaefd3c3a1aedb94cb539234aecd15d5a972574e3200e6252fe",
}


class ChecksumMismatch(RuntimeError):
    """What was downloaded is not what was pinned. Nothing was written."""


def _verify(name: str, digest: str) -> None:
    want = PINNED_SHA256[name]
    if digest != want:
        raise ChecksumMismatch(
            f"{name}: sha256 {digest} does not match the pinned {want}. The upstream "
            "revision is pinned by git sha, so this is a corrupted or substituted "
            "download. Nothing was written to the cache."
        )


def source_tree_digest(files: list[tuple[str, bytes]]) -> str:
    """Digest over (relative path, content) pairs, independent of tar framing."""
    h = hashlib.sha256()
    for path, data in sorted(files):
        h.update(path.encode() + b"\0" + hashlib.sha256(data).hexdigest().encode() + b"\n")
    return h.hexdigest()


RAW = "https://raw.githubusercontent.com/{repo}/{rev}/{path}"
TARBALL = "https://codeload.github.com/{repo}/tar.gz/{rev}"

# Software Heritage is a public archive independent of the upstream GitHub
# repositories. These are not mutable project URLs: they are vault cooking
# endpoints for the exact directory objects at the two pinned revisions. The
# directory IDs were resolved from the pinned revision IDs through Software
# Heritage's public revision API and are pinned here so a lookup cannot redirect
# the mirror to another tree.
SWH_API = "https://archive.softwareheritage.org/api/1"
SWH_DIRECTORY_IDS = {
    "source": "1440c0b9c4169195fb17dfbde0bb56fbec49e6aa",
    "verified": "18673ae961c828d5f0e1cee5119c8b33ef1ca237",
}
MIRRORS = {kind: f"{SWH_API}/vault/flat/swh:1:dir:{directory_id}/" for kind, directory_id in SWH_DIRECTORY_IDS.items()}
SOURCE_MIRROR_NAME = "tau2-bench-37199f3.tar.gz"
VERIFIED_MIRROR_NAME = "tau2-bench-verified-a470e45.tar.gz"


def _fetch(url: str, tries: int = 4, initial_delay: float = 5.0) -> bytes:
    delay = initial_delay
    for attempt in range(1, tries + 1):
        try:
            with urllib.request.urlopen(url, timeout=300) as resp:  # noqa: S310
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == tries:
                raise
            print(f"  fetch failed ({exc}); retry {attempt}/{tries - 1} in {delay:.0f}s", file=sys.stderr)
            time.sleep(delay)
            delay *= 2
    raise AssertionError("unreachable")


def _join_mirror(base: str, name: str) -> str:
    return base.rstrip("/") + "/" + name


def _fetch_prefer(urls: list[str], tries: int = 4, initial_delay: float = 5.0) -> bytes:
    errors = []
    for url in urls:
        try:
            print(f"  fetching {url}")
            return _fetch(url, tries=tries, initial_delay=initial_delay)
        except (urllib.error.URLError, TimeoutError) as exc:
            errors.append(f"{url}: {exc}")
    raise urllib.error.URLError("; ".join(errors))


def _json_request(url: str, *, post: bool = False, tries: int = 4, initial_delay: float = 5.0) -> dict[str, Any]:
    delay = initial_delay
    for attempt in range(1, tries + 1):
        try:
            request = urllib.request.Request(url, data=b"" if post else None, method="POST" if post else "GET")
            with urllib.request.urlopen(request, timeout=60) as resp:  # noqa: S310
                return json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if attempt == tries:
                raise
            print(f"  mirror status failed ({exc}); retry {attempt}/{tries - 1} in {delay:.0f}s", file=sys.stderr)
            time.sleep(delay)
            delay *= 2
    raise AssertionError("unreachable")


def _fetch_swh_vault(
    kind: str,
    *,
    tries: int = 4,
    initial_delay: float = 5.0,
    wait_seconds: float = 600.0,
    poll_seconds: float = 5.0,
) -> bytes:
    """Fetch an exact pinned tree through Software Heritage's vault.

    Cooking is asynchronous on first use. This function therefore requests the
    exact directory object, polls its status, and only then downloads the bundle.
    The bytes are still not trusted: callers validate the extracted content
    against PINNED_SHA256 before replacing the cache.
    """

    endpoint = MIRRORS[kind]
    print(f"  requesting Software Heritage vault for {SWH_DIRECTORY_IDS[kind]}")
    status = _json_request(endpoint, post=True, tries=tries, initial_delay=initial_delay)
    deadline = time.monotonic() + wait_seconds
    while status.get("status") in {"new", "pending"}:
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Software Heritage vault did not finish cooking within {wait_seconds:.0f}s")
        time.sleep(poll_seconds)
        status = _json_request(endpoint, tries=tries, initial_delay=initial_delay)
    if status.get("status") != "done":
        reason = status.get("progress_message") or "no reason supplied"
        raise urllib.error.URLError(f"Software Heritage vault cooking failed: {reason}")
    fetch_url = urllib.parse.urljoin(endpoint, status["fetch_url"])
    print(f"  fetching {fetch_url}")
    return _fetch(fetch_url, tries=tries, initial_delay=initial_delay)


def _fetch_mirror_blob(
    kind: str,
    asset_name: str,
    mirror_base: str | None,
    *,
    tries: int,
    initial_delay: float,
    swh_wait_seconds: float,
    swh_poll_seconds: float,
) -> bytes:
    if mirror_base:
        return _fetch_prefer([_join_mirror(mirror_base, asset_name)], tries=tries, initial_delay=initial_delay)
    return _fetch_swh_vault(
        kind,
        tries=tries,
        initial_delay=initial_delay,
        wait_seconds=swh_wait_seconds,
        poll_seconds=swh_poll_seconds,
    )


def _validate_member_name(name: str) -> None:
    """Reject traversal and absolute-path syntax before any extraction decision.

    This is checked for every member in the archive, not only the members the
    cache keeps: an archive carrying path-traversal syntax is malformed input,
    and malformed input is refused rather than normalized.
    """

    parts = name.split("/")
    if name.startswith("/") or any(part == ".." for part in parts):
        raise ChecksumMismatch(f"archive member has traversal or absolute-path syntax: {name!r}; nothing was written")


def _validate_member_shape(member: tarfile.TarInfo, relative: str) -> None:
    """Reject unexpected member types inside the extraction scope.

    Only regular files are ever written to the cache. A symlink, hardlink,
    device, fifo, or other non-file member whose path lands in the kept tree is
    refused rather than skipped; members outside the kept tree are never
    extracted, so only their names are validated. Directory metadata is never
    applied either: directories are created with default modes as file parents,
    so unpinned permission bits cannot shape the cache.
    """

    if member.isfile() or member.isdir():
        return
    if _in_kept_tree(relative):
        raise ChecksumMismatch(
            f"archive member {member.name!r} is not a regular file or directory "
            f"(type {member.type!r}) inside the kept tree; nothing was written"
        )


def _in_kept_tree(relative: str) -> bool:
    """Whether a normalized path is, or is an ancestor of, a kept path."""

    if not relative:
        return False
    if relative in {"LICENSE", "FIXES.md"} or _wanted(relative) or _is_verified_wanted(relative):
        return True
    kept_roots = ["src/tau2"] + [f"data/tau2/domains/{domain}" for domain in DOMAINS]
    return any(root.startswith(relative + "/") for root in kept_roots)


def _is_verified_wanted(relative: str) -> bool:
    wanted = {f"data/tau2/domains/{domain}/tasks.json" for domain in DOMAINS} | {"FIXES.md", "LICENSE"}
    return relative in wanted


def _member_relative_path(name: str) -> str:
    """Normalize GitHub's top-level archive directory and flat vault paths."""

    parts = [part for part in name.split("/") if part not in {"", "."}]
    if not parts:
        return ""
    if parts[0] in {"src", "data", "LICENSE", "FIXES.md"}:
        return "/".join(parts)
    return "/".join(parts[1:])


def _replace_tree_atomically(staging: Path, out: Path) -> None:
    """Move a fully written staging tree into place, preserving any old cache.

    The staging directory is a sibling of the target, so the final rename is a
    same-filesystem atomic operation. If anything fails before that point the
    pre-existing cache is untouched.
    """

    backup = out.parent / (out.name + ".replaced")
    if backup.exists():
        shutil.rmtree(backup)
    if out.exists():
        os.rename(out, backup)
    try:
        os.rename(staging, out)
    except OSError:
        if backup.exists() and not out.exists():
            os.rename(backup, out)
        raise
    if backup.exists():
        shutil.rmtree(backup)


def _wanted(relative_name: str) -> bool:
    """The package, and only the two domains this measurement scores.

    tau2-bench also ships telecom, whose task file alone is 14 MB. Unpacking it
    would triple the cache for data no probe here reads.
    """
    parts = relative_name.split("/")
    if parts[:2] == ["src", "tau2"]:
        return True
    if parts[:3] == ["data", "tau2", "domains"] and len(parts) > 3:
        return parts[3] in DOMAINS
    return False


def _unpack_source(
    out: Path,
    mirror_base: str | None = None,
    mirror_only: bool = False,
    fallback_mirror: bool = False,
    tries: int = 4,
    initial_delay: float = 5.0,
    swh_wait_seconds: float = 600.0,
    swh_poll_seconds: float = 5.0,
) -> None:
    url = TARBALL.format(repo=BASE_REPO, rev=BASE_REV)
    if mirror_only:
        blob = _fetch_mirror_blob(
            "source",
            SOURCE_MIRROR_NAME,
            mirror_base,
            tries=tries,
            initial_delay=initial_delay,
            swh_wait_seconds=swh_wait_seconds,
            swh_poll_seconds=swh_poll_seconds,
        )
    else:
        try:
            print(f"  fetching {url}")
            blob = _fetch(url, tries=tries, initial_delay=initial_delay)
        except (urllib.error.URLError, TimeoutError):
            if not fallback_mirror:
                raise
            print("  upstream failed; falling back to the pinned mirror", file=sys.stderr)
            blob = _fetch_mirror_blob(
                "source",
                SOURCE_MIRROR_NAME,
                mirror_base,
                tries=tries,
                initial_delay=initial_delay,
                swh_wait_seconds=swh_wait_seconds,
                swh_poll_seconds=swh_poll_seconds,
            )
    print(f"  {len(blob):,} bytes")
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        # Validate every member's name and shape before anything is extracted:
        # traversal or absolute-path syntax anywhere, and any non-file non-dir
        # member inside the kept tree, refuse the whole archive.
        members = tar.getmembers()
        for member in members:
            _validate_member_name(member.name)
            _validate_member_shape(member, _member_relative_path(member.name))
        files = []
        license_blob = None
        for member in members:
            relative = _member_relative_path(member.name)
            if not relative or not member.isfile():
                continue
            if _wanted(relative):
                extracted = tar.extractfile(member)
                if extracted is None:
                    raise ChecksumMismatch(f"could not read {relative}; nothing was written")
                files.append((relative, extracted.read()))
            elif relative == "LICENSE":
                extracted = tar.extractfile(member)
                if extracted is None:
                    raise ChecksumMismatch("could not read LICENSE; nothing was written")
                license_blob = extracted.read()
        if license_blob is None:
            raise ChecksumMismatch("source archive is missing LICENSE; nothing was written")
        # Before the old cache is touched and before anything is written.
        _verify("source_tree", source_tree_digest(files))
        _verify("LICENSE", hashlib.sha256(license_blob).hexdigest())
        print(f"  sha256 over {len(files)} kept measurement files matches the pin")
        print("  LICENSE sha256 matches the pin")
        # Extraction writes verified bytes into a sibling staging directory with
        # default modes -- tar metadata is never applied -- and the cache is
        # replaced by one atomic rename only after every write completes.
        out.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=out.name + ".staging-", dir=out.parent))
        try:
            for relative, data in files:
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            (staging / "LICENSE").write_bytes(license_blob)
            written = len(files) + 1
            _replace_tree_atomically(staging, out)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    print(f"  extracted {written} pinned files into {out}")


def _verified_files_from_mirror(blob: bytes) -> dict[str, bytes]:
    wanted = {f"data/tau2/domains/{domain}/tasks.json": f"{domain}-tasks.json" for domain in DOMAINS}
    wanted["FIXES.md"] = "FIXES.md"
    wanted["LICENSE"] = "LICENSE"
    out: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for member in tar.getmembers():
            _validate_member_name(member.name)
            _validate_member_shape(member, _member_relative_path(member.name))
        for member in tar.getmembers():
            if not member.isfile():
                continue
            rel = _member_relative_path(member.name)
            if rel in wanted:
                extracted = tar.extractfile(member)
                if extracted is None:
                    raise ChecksumMismatch(f"could not read {rel}; nothing was written")
                out[wanted[rel]] = extracted.read()
    missing = sorted(set(wanted.values()) - set(out))
    if missing:
        raise ChecksumMismatch(f"verified mirror tarball is missing {missing}; nothing was written")
    return out


def _write_verified_files(files: dict[str, bytes], ver: Path) -> None:
    """Verify the complete verified set before replacing the cache."""

    expected = {f"{domain}-tasks.json" for domain in DOMAINS} | {"FIXES.md", "LICENSE"}
    missing = sorted(expected - set(files))
    extra = sorted(set(files) - expected)
    if missing or extra:
        raise ChecksumMismatch(f"verified file set mismatch; missing={missing} extra={extra}; nothing was written")
    for name in sorted(files):
        _verify(name, hashlib.sha256(files[name]).hexdigest())
    ver.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=ver.name + ".staging-", dir=ver.parent))
    try:
        for name in sorted(files):
            blob = files[name]
            (staging / name).write_bytes(blob)
            print(f"  {name} {len(blob):>10,} bytes")
        _replace_tree_atomically(staging, ver)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise


def _discard_generated_python_bytecode(out: Path) -> None:
    """Remove bytecode generated beside the pinned source before trusting a cache.

    Python writes ``__pycache__`` into the source tree on first use. Those bytes
    are not measurement inputs, but they are executable loader inputs, so they
    are not whitelisted either: a cache is accepted only after generated bytecode
    is discarded and every remaining file proves itself against the pins.
    """

    for path in sorted(out.rglob("*"), key=lambda candidate: len(candidate.parts), reverse=True):
        if "__pycache__" not in path.parts or path.is_symlink():
            continue
        if path.is_file() and path.suffix in {".pyc", ".pyo"}:
            path.unlink()
        elif path.is_dir() and path.name == "__pycache__":
            try:
                path.rmdir()
            except OSError:
                # A non-bytecode payload remains. Strict validation below refuses it.
                pass


def _validated_source_cache(out: Path) -> bool:
    """Whether an existing source cache already proves the pinned content."""

    if not out.is_dir():
        return False
    _discard_generated_python_bytecode(out)
    files: list[tuple[str, bytes]] = []
    license_blob = None
    extras = []
    for path in sorted(out.rglob("*")):
        if path.is_symlink():
            return False
        if not path.is_file():
            continue
        relative = path.relative_to(out).as_posix()
        if relative == "LICENSE":
            license_blob = path.read_bytes()
        elif _wanted(relative):
            files.append((relative, path.read_bytes()))
        else:
            extras.append(relative)
    if extras or license_blob is None:
        return False
    try:
        _verify("source_tree", source_tree_digest(files))
        _verify("LICENSE", hashlib.sha256(license_blob).hexdigest())
    except ChecksumMismatch:
        return False
    print(f"  existing cache matches {len(files)} pinned measurement files and LICENSE; skipping download")
    return True


def _validated_verified_cache(ver: Path) -> bool:
    """Whether an existing verified cache already proves the pinned content."""

    if not ver.is_dir():
        return False
    expected = {f"{domain}-tasks.json" for domain in DOMAINS} | {"FIXES.md", "LICENSE"}
    if any(path.is_symlink() or path.is_dir() for path in ver.iterdir()):
        return False
    present = {path.name for path in ver.iterdir() if path.is_file()}
    if present != expected:
        return False
    try:
        for name in sorted(expected):
            _verify(name, hashlib.sha256((ver / name).read_bytes()).hexdigest())
    except ChecksumMismatch:
        return False
    print("  existing verified cache matches every pin; skipping download")
    return True


def _fetch_verified_upstream(tries: int, initial_delay: float) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for domain in DOMAINS:
        files[f"{domain}-tasks.json"] = _fetch(
            RAW.format(
                repo=VERIFIED_REPO,
                rev=VERIFIED_REV,
                path=f"data/tau2/domains/{domain}/tasks.json",
            ),
            tries=tries,
            initial_delay=initial_delay,
        )
    for name in ("FIXES.md", "LICENSE"):
        files[name] = _fetch(
            RAW.format(repo=VERIFIED_REPO, rev=VERIFIED_REV, path=name),
            tries=tries,
            initial_delay=initial_delay,
        )
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--mirror", action="store_true", help="use only the pinned mirror")
    source.add_argument("--fallback-mirror", action="store_true", help="try upstream first, then the pinned mirror")
    ap.add_argument(
        "--mirror-base",
        default=os.environ.get("ASSAY_TAU2_MIRROR"),
        help=(
            "optional base URL containing owner-published tarballs named like the issue-15 assets; "
            "when omitted, the pinned Software Heritage mirror is used"
        ),
    )
    ap.add_argument(
        "--force", action="store_true", help="download even when the existing cache already matches the pins"
    )
    ap.add_argument("--tries", type=int, default=4)
    ap.add_argument("--initial-delay", type=float, default=5.0)
    ap.add_argument(
        "--swh-wait-seconds",
        type=float,
        default=600.0,
        help="maximum time to wait for Software Heritage's first-pass vault cooking",
    )
    ap.add_argument("--swh-poll-seconds", type=float, default=5.0)
    args = ap.parse_args(argv)
    mirror_base = args.mirror_base if (args.mirror or args.fallback_mirror) else None
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    print(f"cache: {cache}")

    print(f"{BASE_REPO}@{BASE_REV[:10]}  (pre-fix task set + runnable environment)")
    source_root = tau2_source_root()
    source_ready = not args.force and _validated_source_cache(source_root)
    if not source_ready:
        _unpack_source(
            source_root,
            mirror_base=mirror_base,
            mirror_only=args.mirror,
            fallback_mirror=args.fallback_mirror,
            tries=args.tries,
            initial_delay=args.initial_delay,
            swh_wait_seconds=args.swh_wait_seconds,
            swh_poll_seconds=args.swh_poll_seconds,
        )

    print(f"{VERIFIED_REPO}@{VERIFIED_REV[:10]}  (post-fix task set + FIXES.md)")
    ver = verified_dir()
    verified_ready = not args.force and _validated_verified_cache(ver)
    files = None
    if not verified_ready:
        if not args.mirror:
            try:
                files = _fetch_verified_upstream(tries=args.tries, initial_delay=args.initial_delay)
            except (urllib.error.URLError, TimeoutError):
                if not args.fallback_mirror:
                    raise
                print("  upstream failed; falling back to the pinned mirror", file=sys.stderr)
        if files is None:
            mirror_files = _verified_files_from_mirror(
                _fetch_mirror_blob(
                    "verified",
                    VERIFIED_MIRROR_NAME,
                    mirror_base,
                    tries=args.tries,
                    initial_delay=args.initial_delay,
                    swh_wait_seconds=args.swh_wait_seconds,
                    swh_poll_seconds=args.swh_poll_seconds,
                )
            )
            files = mirror_files
        _write_verified_files(files, ver)
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
