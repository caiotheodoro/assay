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

import hashlib
import io
import shutil
import sys
import tarfile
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


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=300) as resp:  # noqa: S310
        return resp.read()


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


def _unpack_source(out: Path) -> None:
    url = TARBALL.format(repo=BASE_REPO, rev=BASE_REV)
    print(f"  fetching {url}")
    blob = _fetch(url)
    print(f"  {len(blob):,} bytes")
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tar:
        members = [m for m in tar.getmembers() if _wanted(m.name)]
        files = [
            (m.name.split("/", 1)[1], tar.extractfile(m).read()) for m in members if m.isfile()
        ]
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


def main() -> int:
    cache = cache_dir()
    cache.mkdir(parents=True, exist_ok=True)
    print(f"cache: {cache}")

    print(f"{BASE_REPO}@{BASE_REV[:10]}  (pre-fix task set + runnable environment)")
    _unpack_source(tau2_source_root())

    print(f"{VERIFIED_REPO}@{VERIFIED_REV[:10]}  (post-fix task set + FIXES.md)")
    ver = verified_dir()
    ver.mkdir(parents=True, exist_ok=True)
    for domain in DOMAINS:
        blob = _fetch(
            RAW.format(
                repo=VERIFIED_REPO,
                rev=VERIFIED_REV,
                path=f"data/tau2/domains/{domain}/tasks.json",
            )
        )
        _verify(f"{domain}-tasks.json", hashlib.sha256(blob).hexdigest())
        (ver / f"{domain}-tasks.json").write_bytes(blob)
        print(f"  {domain}-tasks.json {len(blob):>10,} bytes")
    blob = _fetch(RAW.format(repo=VERIFIED_REPO, rev=VERIFIED_REV, path="FIXES.md"))
    _verify("FIXES.md", hashlib.sha256(blob).hexdigest())
    (ver / "FIXES.md").write_bytes(blob)
    print(f"  FIXES.md {len(blob):>16,} bytes")
    print("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
