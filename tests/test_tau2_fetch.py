"""Retry and mirror plumbing for the pinned tau2 snapshot fetch."""

import io
import sys
import tarfile
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import tau2_fetch  # noqa: E402


def test_fetch_retries_then_succeeds(monkeypatch):
    calls = []

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"payload"

    def fake(url, timeout):
        calls.append(url)
        if len(calls) < 3:
            raise urllib.error.URLError("temporary")
        return Resp()

    monkeypatch.setattr(tau2_fetch.urllib.request, "urlopen", fake)
    monkeypatch.setattr(tau2_fetch.time, "sleep", lambda seconds: None)
    assert tau2_fetch._fetch("https://example.invalid/x", tries=4, initial_delay=0) == b"payload"
    assert calls == ["https://example.invalid/x"] * 3


def test_fetch_retry_exhaustion_raises(monkeypatch):
    monkeypatch.setattr(tau2_fetch.time, "sleep", lambda seconds: None)

    def fake(url, timeout):
        raise urllib.error.URLError("down")

    monkeypatch.setattr(tau2_fetch.urllib.request, "urlopen", fake)
    try:
        tau2_fetch._fetch("https://example.invalid/x", tries=2, initial_delay=0)
    except urllib.error.URLError:
        pass
    else:
        raise AssertionError("retry exhaustion must raise")


def test_fallback_order_upstream_then_mirror(monkeypatch):
    seen = []

    def fake(url, tries, initial_delay):
        seen.append(url)
        if len(seen) == 1:
            raise urllib.error.URLError("upstream flaky")
        return b"mirror-bytes"

    monkeypatch.setattr(tau2_fetch, "_fetch", fake)
    out = tau2_fetch._fetch_prefer(["https://upstream", "https://mirror/asset"], tries=1, initial_delay=0)
    assert out == b"mirror-bytes"
    assert seen == ["https://upstream", "https://mirror/asset"]


def test_verified_mirror_requires_all_pinned_files():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        data = b"{}"
        info = tarfile.TarInfo("tau2-bench-verified-x/FIXES.md")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    try:
        tau2_fetch._verified_files_from_mirror(stream.getvalue())
    except tau2_fetch.ChecksumMismatch as exc:
        assert "missing" in str(exc)
    else:
        raise AssertionError("incomplete mirror tarball must fail closed")


def test_no_mirror_url_is_invented():
    assert tau2_fetch.MIRRORS == {}
    assert tau2_fetch.SOURCE_MIRROR_NAME == "tau2-bench-37199f3.tar.gz"
    assert tau2_fetch.VERIFIED_MIRROR_NAME == "tau2-bench-verified-a470e45.tar.gz"
