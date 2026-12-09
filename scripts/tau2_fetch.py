"""Download the two pinned tau2-bench snapshots this measurement is scored on.

Neither snapshot is committed. tau2-bench is MIT and tau2-bench-verified is
Apache-2.0, so redistribution would be permitted -- but the rule this repo has
followed for inspect_evals, OpenEnv and ScienceAgentBench is that a verdict
about someone else's benchmark ships and a copy of it does not, and there is no
reason to make an exception for the one benchmark that happens to be permissive.
The cache directory is gitignored; this script is what makes the run
reproducible.

    uv run --extra tau2 python scripts/tau2_fetch.py

Downloads a ~53 MB source tarball and keeps the part the audit needs: the
`tau2` package (so the probes drive the real environment and the real
deterministic evaluators, not a reimplementation of them) and the retail and
airline data. Then the verified fork's task files and FIXES.md.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import os
import shutil
import sys
import tarfile
import time
import urllib.error
import urllib.request
from pathlib import Path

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
#: kept files instead -- for each, in path order, `path NUL sha256(content) LF`.
PINNED_SHA256 = {
    "source_tree": "18330d97b3bd377cf355171c07d2104768a98bfabe9ec4debb5310f610bea764",
    "retail-tasks.json": "04cef2fdf59745e1c890d0e722726f103685ce94ba8cd63035d9ff9c2744b157",
    "airline-tasks.json": "202f0cdb1cf4bc20b8a3284f00e212882a8dda8eaab81d1d69a5dd9676911ebe",
    "FIXES.md": "97b98ed35510189cdee595aca87e8a53d450b3846d76e20a9d51d18a25cf7faa",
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

# No mirror URLs are invented here.  After the owner re-verifies both upstream
# licences and publishes release assets, the mirror base can be supplied with
# --mirror/--fallback-mirror or ASSAY_TAU2_MIRROR.  The expected asset names are
# exactly the ones issue #15 names; every byte still has to pass PINNED_SHA256.
MIRRORS: dict[str, str] = {}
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


def _wanted(name: str) -> bool:
    """The package, and only the two domains this measurement scores.

    tau2-bench also ships telecom, whose task file alone is 14 MB. Unpacking it
    would triple the cache for data no probe here reads.
    """
    parts = name.split("/")[1:]  # drop the tarball's top-level directory
    if parts[:2] == ["src", "tau2"]:
        return True
    if parts[:3] == ["data", "tau2", "domains"] and len(parts) > 3:
        return parts[3] in DOMAINS
    return False


def _unpack_source(
    out: Path, mirror_base: str | None = None, mirror_only: bool = False, tries: int = 4, initial_delay: float = 5.0
) -> None:
    url = TARBALL.format(repo=BASE_REPO, rev=BASE_REV)
    urls = []
    if mirror_base and mirror_only:
        urls = [_join_mirror(mirror_base, SOURCE_MIRROR_NAME)]
    elif mirror_base:
        urls = [url, _join_mirror(mirror_base, SOURCE_MIRROR_NAME)]
    else:
        urls = [url]
    blob = _fetch_prefer(urls, tries=tries, initial_delay=initial_delay)
    print(f"  {len(blob):,} bytes")
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        members = [m for m in tar.getmembers() if _wanted(m.name)]
        files = [(m.name.split("/", 1)[1], tar.extractfile(m).read()) for m in members if m.isfile()]
        # Before the old cache is removed and before anything is extracted.
        _verify("source_tree", source_tree_digest(files))
        print(f"  sha256 over {len(files)} kept files matches the pin")
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        for member in members:
            member.name = member.name.split("/", 1)[1]
            tar.extract(member, out, filter="data")
    print(f"  extracted {len(members)} paths into {out}")


def _verified_files_from_mirror(blob: bytes) -> dict[str, bytes]:
    wanted = {f"data/tau2/domains/{domain}/tasks.json": f"{domain}-tasks.json" for domain in DOMAINS}
    wanted["FIXES.md"] = "FIXES.md"
    out: dict[str, bytes] = {}
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        for member in tar.getmembers():
            if not member.isfile():
                continue
            rel = member.name.split("/", 1)[1] if "/" in member.name else member.name
            if rel in wanted:
                out[wanted[rel]] = tar.extractfile(member).read()
    missing = sorted(set(wanted.values()) - set(out))
    if missing:
        raise ChecksumMismatch(f"verified mirror tarball is missing {missing}; nothing was written")
    return out


def _write_verified(name: str, blob: bytes, ver: Path) -> None:
    _verify(name, hashlib.sha256(blob).hexdigest())
    (ver / name).write_bytes(blob)
    print(f"  {name} {len(blob):>10,} bytes")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    source = ap.add_mutually_exclusive_group()
    source.add_argument("--mirror", action="store_true", help="use only the mirror base from ASSAY_TAU2_MIRROR")
    source.add_argument(
        "--fallback-mirror", action="store_true", help="try upstream first, then the mirror base from ASSAY_TAU2_MIRROR"
    )
    ap.add_argument(
        "--mirror-base",
        default=os.environ.get("ASSAY_TAU2_MIRROR"),
        help="base URL containing the two owner-published tarballs",
    )
    ap.add_argument("--tries", type=int, default=4)
    ap.add_argument("--initial-delay", type=float, default=5.0)
    args = ap.parse_args(argv)
    mirror_base = args.mirror_base if (args.mirror or args.fallback_mirror) else None
    if (args.mirror or args.fallback_mirror) and not mirror_base:
        print(
            "mirror requested but no --mirror-base/ASSAY_TAU2_MIRROR is configured; using upstream only",
            file=sys.stderr,
        )
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    print(f"cache: {cache}")

    print(f"{BASE_REPO}@{BASE_REV[:10]}  (pre-fix task set + runnable environment)")
    _unpack_source(
        tau2_source_root(),
        mirror_base=mirror_base,
        mirror_only=args.mirror,
        tries=args.tries,
        initial_delay=args.initial_delay,
    )

    print(f"{VERIFIED_REPO}@{VERIFIED_REV[:10]}  (post-fix task set + FIXES.md)")
    ver = verified_dir()
    ver.mkdir(parents=True, exist_ok=True)
    files = None
    if not args.mirror:
        try:
            for domain in DOMAINS:
                blob = _fetch(
                    RAW.format(
                        repo=VERIFIED_REPO,
                        rev=VERIFIED_REV,
                        path=f"data/tau2/domains/{domain}/tasks.json",
                    ),
                    tries=args.tries,
                    initial_delay=args.initial_delay,
                )
                _write_verified(f"{domain}-tasks.json", blob, ver)
            blob = _fetch(
                RAW.format(repo=VERIFIED_REPO, rev=VERIFIED_REV, path="FIXES.md"),
                tries=args.tries,
                initial_delay=args.initial_delay,
            )
            _write_verified("FIXES.md", blob, ver)
            files = "upstream"
        except (urllib.error.URLError, TimeoutError):
            if not args.fallback_mirror:
                raise
    if files is None:
        if not mirror_base:
            raise SystemExit("verified fetch failed and no mirror is configured")
        mirror_url = _join_mirror(mirror_base, VERIFIED_MIRROR_NAME)
        mirror_files = _verified_files_from_mirror(
            _fetch_prefer([mirror_url], tries=args.tries, initial_delay=args.initial_delay)
        )
        for name in sorted(mirror_files):
            _write_verified(name, mirror_files[name], ver)
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
