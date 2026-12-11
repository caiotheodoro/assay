"""Retry and mirror plumbing for the pinned tau2 snapshot fetch."""

import hashlib
import io
import sys
import tarfile
import urllib.error
from pathlib import Path

import pytest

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
    with pytest.raises(urllib.error.URLError):
        tau2_fetch._fetch("https://example.invalid/x", tries=2, initial_delay=0)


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
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="missing"):
        tau2_fetch._verified_files_from_mirror(stream.getvalue())


def test_mirror_is_a_pinned_public_archive_not_an_invented_mutable_url():
    assert tau2_fetch.MIRRORS == {
        "source": (
            "https://archive.softwareheritage.org/api/1/vault/flat/swh:1:dir:1440c0b9c4169195fb17dfbde0bb56fbec49e6aa/"
        ),
        "verified": (
            "https://archive.softwareheritage.org/api/1/vault/flat/swh:1:dir:18673ae961c828d5f0e1cee5119c8b33ef1ca237/"
        ),
    }
    assert tau2_fetch.SWH_DIRECTORY_IDS["source"] == "1440c0b9c4169195fb17dfbde0bb56fbec49e6aa"
    assert tau2_fetch.SWH_DIRECTORY_IDS["verified"] == "18673ae961c828d5f0e1cee5119c8b33ef1ca237"
    assert all("/tree/" not in url and "/blob/" not in url for url in tau2_fetch.MIRRORS.values())
    assert tau2_fetch.SOURCE_MIRROR_NAME == "tau2-bench-37199f3.tar.gz"
    assert tau2_fetch.VERIFIED_MIRROR_NAME == "tau2-bench-verified-a470e45.tar.gz"


def test_mirror_blob_defaults_to_software_heritage_and_custom_base_keeps_asset_names(monkeypatch):
    calls = []

    def fake_swh(kind, **kwargs):
        calls.append((kind, kwargs))
        return b"swh-bytes"

    monkeypatch.setattr(tau2_fetch, "_fetch_swh_vault", fake_swh)
    assert (
        tau2_fetch._fetch_mirror_blob(
            "source", "ignored.tar.gz", None, tries=1, initial_delay=0, swh_wait_seconds=0, swh_poll_seconds=0
        )
        == b"swh-bytes"
    )
    assert calls[0][0] == "source"

    seen = []

    def fake_prefer(urls, tries, initial_delay):
        seen.extend(urls)
        return b"custom-bytes"

    monkeypatch.setattr(tau2_fetch, "_fetch_prefer", fake_prefer)
    assert (
        tau2_fetch._fetch_mirror_blob(
            "verified",
            tau2_fetch.VERIFIED_MIRROR_NAME,
            "https://mirror.example/assets/",
            tries=1,
            initial_delay=0,
            swh_wait_seconds=0,
            swh_poll_seconds=0,
        )
        == b"custom-bytes"
    )
    assert seen == ["https://mirror.example/assets/" + tau2_fetch.VERIFIED_MIRROR_NAME]


def test_swh_vault_polls_until_done_then_downloads(monkeypatch):
    statuses = iter(
        [
            {"status": "pending", "fetch_url": "raw/"},
            {"status": "done", "fetch_url": "raw/"},
        ]
    )
    posts = []

    def fake_json(url, *, post=False, tries, initial_delay):
        posts.append((url, post))
        return next(statuses)

    downloads = []

    def fake_fetch(url, tries, initial_delay):
        downloads.append(url)
        return b"bundle"

    monkeypatch.setattr(tau2_fetch, "_json_request", fake_json)
    monkeypatch.setattr(tau2_fetch, "_fetch", fake_fetch)
    monkeypatch.setattr(tau2_fetch.time, "sleep", lambda seconds: None)
    out = tau2_fetch._fetch_swh_vault("source", tries=1, initial_delay=0, wait_seconds=10, poll_seconds=0)
    assert out == b"bundle"
    assert posts[0] == (tau2_fetch.MIRRORS["source"], True)
    assert posts[1] == (tau2_fetch.MIRRORS["source"], False)
    assert downloads == [tau2_fetch.MIRRORS["source"] + "raw/"]


def test_swh_vault_failed_cooking_refuses(monkeypatch):
    monkeypatch.setattr(
        tau2_fetch,
        "_json_request",
        lambda url, **kwargs: {"status": "failed", "progress_message": "missing object", "fetch_url": "raw/"},
    )
    with pytest.raises(urllib.error.URLError, match="missing object"):
        tau2_fetch._fetch_swh_vault("verified", tries=1, initial_delay=0, wait_seconds=0, poll_seconds=0)


def test_member_relative_path_accepts_github_and_flat_mirror_layouts():
    assert tau2_fetch._member_relative_path("tau2-bench-sha/src/tau2/x.py") == "src/tau2/x.py"
    assert tau2_fetch._member_relative_path("src/tau2/x.py") == "src/tau2/x.py"
    assert tau2_fetch._member_relative_path("tau2-bench-sha/LICENSE") == "LICENSE"
    assert tau2_fetch._member_relative_path("LICENSE") == "LICENSE"


def test_tampered_verified_bytes_raise_before_replacing_the_cache(tmp_path, monkeypatch):
    good = {
        "retail-tasks.json": b"retail",
        "airline-tasks.json": b"airline",
        "FIXES.md": b"fixes",
        "LICENSE": b"license",
    }
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {**tau2_fetch.PINNED_SHA256, **{name: hashlib.sha256(blob).hexdigest() for name, blob in good.items()}},
    )
    ver = tmp_path / "verified"
    tau2_fetch._write_verified_files(good, ver)
    assert (ver / "FIXES.md").read_bytes() == b"fixes"

    tampered = {**good, "FIXES.md": b"tampered"}
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="FIXES.md"):
        tau2_fetch._write_verified_files(tampered, ver)
    assert (ver / "FIXES.md").read_bytes() == b"fixes"


def test_verified_mirror_requires_the_license_file():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        for name in ("FIXES.md", "data/tau2/domains/retail/tasks.json", "data/tau2/domains/airline/tasks.json"):
            data = b"{}"
            info = tarfile.TarInfo("tau2-bench-verified-x/" + name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="LICENSE"):
        tau2_fetch._verified_files_from_mirror(stream.getvalue())


def test_license_pin_is_present_and_sha256_shaped():
    digest = tau2_fetch.PINNED_SHA256["LICENSE"]
    assert len(digest) == 64
    assert all(char in "0123456789abcdef" for char in digest)


def test_source_hash_mismatch_refuses_before_cache_replacement(tmp_path, monkeypatch):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        for name, data in (
            ("tau2-bench-x/src/tau2/wrong.py", b"wrong"),
            ("tau2-bench-x/LICENSE", b"license"),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    monkeypatch.setattr(tau2_fetch, "_fetch", lambda *args, **kwargs: stream.getvalue())
    out = tmp_path / "tau2_src"
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="source_tree"):
        tau2_fetch._unpack_source(out, tries=1, initial_delay=0)
    assert not out.exists()


def test_existing_source_cache_is_reused_only_when_the_pins_match(tmp_path, monkeypatch):
    out = tmp_path / "tau2_src"
    source_file = out / "src" / "tau2" / "module.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_bytes(b"x = 1\n")
    license_file = out / "LICENSE"
    license_file.write_bytes(b"license")
    files = [("src/tau2/module.py", b"x = 1\n")]
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {
            **tau2_fetch.PINNED_SHA256,
            "source_tree": tau2_fetch.source_tree_digest(files),
            "LICENSE": hashlib.sha256(b"license").hexdigest(),
        },
    )
    assert tau2_fetch._validated_source_cache(out) is True
    source_file.write_bytes(b"x = 2\n")
    assert tau2_fetch._validated_source_cache(out) is False


def test_existing_source_cache_discards_python_bytecode_but_not_other_extras(tmp_path, monkeypatch):
    out = tmp_path / "tau2_src"
    source_file = out / "src" / "tau2" / "module.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_bytes(b"x = 1\n")
    (out / "LICENSE").write_bytes(b"license")
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {
            **tau2_fetch.PINNED_SHA256,
            "source_tree": tau2_fetch.source_tree_digest([("src/tau2/module.py", b"x = 1\n")]),
            "LICENSE": hashlib.sha256(b"license").hexdigest(),
        },
    )
    bytecode = out / "src" / "tau2" / "__pycache__" / "module.cpython-312.pyc"
    bytecode.parent.mkdir()
    bytecode.write_bytes(b"generated bytecode")
    assert tau2_fetch._validated_source_cache(out) is True
    assert not bytecode.exists()
    (out / "src" / "tau2" / "unexpected.txt").write_bytes(b"unexpected")
    assert tau2_fetch._validated_source_cache(out) is False


def test_existing_source_cache_rejects_unexpected_files(tmp_path, monkeypatch):
    out = tmp_path / "tau2_src"
    source_file = out / "src" / "tau2" / "module.py"
    source_file.parent.mkdir(parents=True)
    source_file.write_bytes(b"x = 1\n")
    (out / "LICENSE").write_bytes(b"license")
    (out / "unexpected.txt").write_bytes(b"unexpected")
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {
            **tau2_fetch.PINNED_SHA256,
            "source_tree": tau2_fetch.source_tree_digest([("src/tau2/module.py", b"x = 1\n")]),
            "LICENSE": hashlib.sha256(b"license").hexdigest(),
        },
    )
    assert tau2_fetch._validated_source_cache(out) is False


def test_existing_verified_cache_requires_exact_file_set_and_hashes(tmp_path, monkeypatch):
    ver = tmp_path / "verified"
    ver.mkdir()
    good = {
        "retail-tasks.json": b"retail",
        "airline-tasks.json": b"airline",
        "FIXES.md": b"fixes",
        "LICENSE": b"license",
    }
    for name, blob in good.items():
        (ver / name).write_bytes(blob)
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {**tau2_fetch.PINNED_SHA256, **{name: hashlib.sha256(blob).hexdigest() for name, blob in good.items()}},
    )
    assert tau2_fetch._validated_verified_cache(ver) is True
    (ver / "extra.json").write_bytes(b"{}")
    assert tau2_fetch._validated_verified_cache(ver) is False
    (ver / "extra.json").unlink()
    (ver / "LICENSE").write_bytes(b"tampered")
    assert tau2_fetch._validated_verified_cache(ver) is False


def test_verified_cache_rejects_symlinks(tmp_path, monkeypatch):
    ver = tmp_path / "verified"
    ver.mkdir()
    good = {
        "retail-tasks.json": b"retail",
        "airline-tasks.json": b"airline",
        "FIXES.md": b"fixes",
        "LICENSE": b"license",
    }
    for name, blob in good.items():
        (ver / name).write_bytes(blob)
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {**tau2_fetch.PINNED_SHA256, **{name: hashlib.sha256(blob).hexdigest() for name, blob in good.items()}},
    )
    target = ver / "LICENSE"
    target.unlink()
    target.symlink_to(tmp_path / "elsewhere")
    assert tau2_fetch._validated_verified_cache(ver) is False


def _source_archive_bytes(extra_member=None):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        for name, data in (("pkg/src/tau2/module.py", b"x = 1\n"), ("pkg/LICENSE", b"license")):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
        if extra_member is not None:
            extra_member(tar)
    return stream.getvalue()


def _pin_test_source(monkeypatch):
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {
            **tau2_fetch.PINNED_SHA256,
            "source_tree": tau2_fetch.source_tree_digest([("src/tau2/module.py", b"x = 1\n")]),
            "LICENSE": hashlib.sha256(b"license").hexdigest(),
        },
    )


def _seed_old_cache(out):
    old = out / "src" / "tau2"
    old.mkdir(parents=True)
    (out / "src" / "tau2" / "module.py").write_bytes(b"x = 1\n")
    (out / "LICENSE").write_bytes(b"license")


def test_archive_with_traversal_member_is_refused_before_extraction(tmp_path, monkeypatch):
    _pin_test_source(monkeypatch)

    def evil(tar):
        info = tarfile.TarInfo("pkg/src/tau2/../../evil")
        info.size = 0
        tar.addfile(info, io.BytesIO(b""))

    monkeypatch.setattr(tau2_fetch, "_fetch", lambda *args, **kwargs: _source_archive_bytes(evil))
    out = tmp_path / "tau2_src"
    _seed_old_cache(out)
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="traversal"):
        tau2_fetch._unpack_source(out, tries=1, initial_delay=0)
    assert (out / "src/tau2/module.py").read_bytes() == b"x = 1\n"
    assert not (tmp_path / "evil").exists()


def test_archive_with_absolute_path_member_is_refused(tmp_path, monkeypatch):
    _pin_test_source(monkeypatch)

    def evil(tar):
        info = tarfile.TarInfo("/etc/passwd-copy")
        info.size = 0
        tar.addfile(info, io.BytesIO(b""))

    monkeypatch.setattr(tau2_fetch, "_fetch", lambda *args, **kwargs: _source_archive_bytes(evil))
    out = tmp_path / "tau2_src"
    _seed_old_cache(out)
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="traversal|absolute"):
        tau2_fetch._unpack_source(out, tries=1, initial_delay=0)
    assert (out / "src/tau2/module.py").read_bytes() == b"x = 1\n"


def test_archive_with_symlink_member_inside_the_kept_tree_is_refused(tmp_path, monkeypatch):
    _pin_test_source(monkeypatch)

    def evil(tar):
        info = tarfile.TarInfo("pkg/src/tau2/evil-link")
        info.type = tarfile.SYMTYPE
        info.linkname = "/etc/passwd"
        tar.addfile(info)

    monkeypatch.setattr(tau2_fetch, "_fetch", lambda *args, **kwargs: _source_archive_bytes(evil))
    out = tmp_path / "tau2_src"
    _seed_old_cache(out)
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="not a regular file"):
        tau2_fetch._unpack_source(out, tries=1, initial_delay=0)
    assert (out / "src/tau2/module.py").read_bytes() == b"x = 1\n"


def test_a_clean_archive_extracts_the_pinned_files_without_tar_metadata(tmp_path, monkeypatch):
    _pin_test_source(monkeypatch)
    monkeypatch.setattr(tau2_fetch, "_fetch", lambda *args, **kwargs: _source_archive_bytes())
    out = tmp_path / "tau2_src"
    tau2_fetch._unpack_source(out, tries=1, initial_delay=0)
    assert (out / "src/tau2/module.py").read_bytes() == b"x = 1\n"
    assert (out / "LICENSE").read_bytes() == b"license"
    assert not list(tmp_path.glob("*.staging-*"))
    assert not (tmp_path / "tau2_src.replaced").exists()


def test_extraction_failure_preserves_the_old_cache_and_leaves_no_staging(tmp_path, monkeypatch):
    _pin_test_source(monkeypatch)
    monkeypatch.setattr(tau2_fetch, "_fetch", lambda *args, **kwargs: _source_archive_bytes())
    out = tmp_path / "tau2_src"
    _seed_old_cache(out)

    def boom(staging, target):
        raise OSError("simulated replacement failure")

    monkeypatch.setattr(tau2_fetch, "_replace_tree_atomically", boom)
    with pytest.raises(OSError, match="simulated replacement failure"):
        tau2_fetch._unpack_source(out, tries=1, initial_delay=0)
    assert (out / "src/tau2/module.py").read_bytes() == b"x = 1\n"
    assert not list(tmp_path.glob("*.staging-*"))


def test_replace_tree_atomically_swaps_and_cleans_up(tmp_path):
    out = tmp_path / "cache"
    out.mkdir()
    (out / "old").write_bytes(b"old")
    staging = tmp_path / "cache.staging-test"
    staging.mkdir()
    (staging / "new").write_bytes(b"new")
    tau2_fetch._replace_tree_atomically(staging, out)
    assert (out / "new").read_bytes() == b"new"
    assert not (out / "old").exists()
    assert not (tmp_path / "cache.replaced").exists()
    assert not staging.exists()


def test_verified_mirror_archive_with_traversal_member_is_refused():
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as tar:
        info = tarfile.TarInfo("pkg/../../evil")
        info.size = 0
        tar.addfile(info, io.BytesIO(b""))
    with pytest.raises(tau2_fetch.ChecksumMismatch, match="traversal"):
        tau2_fetch._verified_files_from_mirror(stream.getvalue())


def test_verified_write_failure_preserves_the_old_cache(tmp_path, monkeypatch):
    good = {
        "retail-tasks.json": b"retail",
        "airline-tasks.json": b"airline",
        "FIXES.md": b"fixes",
        "LICENSE": b"license",
    }
    monkeypatch.setattr(
        tau2_fetch,
        "PINNED_SHA256",
        {**tau2_fetch.PINNED_SHA256, **{name: hashlib.sha256(blob).hexdigest() for name, blob in good.items()}},
    )
    ver = tmp_path / "verified"
    tau2_fetch._write_verified_files(good, ver)
    assert (ver / "FIXES.md").read_bytes() == b"fixes"

    def boom(staging, target):
        raise OSError("simulated replacement failure")

    monkeypatch.setattr(tau2_fetch, "_replace_tree_atomically", boom)
    with pytest.raises(OSError, match="simulated replacement failure"):
        tau2_fetch._write_verified_files(good, ver)
    assert (ver / "FIXES.md").read_bytes() == b"fixes"
    assert not list(tmp_path.glob("*.staging-*"))
