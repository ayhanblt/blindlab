"""Paketleme: kolun dosyası önceliklidir, gelen paket kaydedilirken bozulmaz ve açılmaz."""

import io
import tarfile

import pytest

from blindlab.errors import DeliveryTooLarge
from blindlab.runner import files
from blindlab.runner.files import Bundle, changes, store_delivery
from blindlab.runner.masking import MaskingReader, secrets_in_home


def _pack(entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w") as tar:
        for name, kind, data, link in entries:
            entry = tarfile.TarInfo(name)
            entry.type, entry.size, entry.linkname = kind, len(data), link
            tar.addfile(entry, io.BytesIO(data))
    stream.seek(0)
    return stream


def test_arm_files_replace_start_files_and_links_are_not_followed(tmp_path):
    secret = tmp_path / "gizli.txt"
    secret.write_text("GIZLI")
    start, arm = tmp_path / "start", tmp_path / "arm"
    (start / "belge").mkdir(parents=True)
    (start / "belge" / "eski.md").write_text("eski")
    (start / "a.txt").write_text("başlangıç")
    (start / "bag").symlink_to(secret)
    arm.mkdir()
    (arm / "a.txt").write_text("kol")
    (arm / "belge").write_text("artık dosya")

    bundle = Bundle(start, arm)
    stream = io.BytesIO()
    bundle.write(stream)
    assert b"GIZLI" not in stream.getvalue()
    stream.seek(0)
    with tarfile.open(fileobj=stream) as tar:
        assert tar.extractfile("workspace/a.txt").read() == b"kol"
        assert tar.getmember("workspace/bag").issym()
        assert "workspace/belge/eski.md" not in tar.getnames()


def test_untouched_files_are_not_reported_as_changes(tmp_path):
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "x.sh").write_text("#!/bin/sh\n")
    (tmp_path / "bin" / "x.sh").chmod(0o755)
    (tmp_path / "bag").symlink_to("bin/x.sh")
    bundle = Bundle(tmp_path)
    stream = io.BytesIO()
    bundle.write(stream)
    stream.seek(0)
    delivery, skipped = store_delivery(stream, io.BytesIO())
    assert changes(bundle.manifest, delivery) == {"added": [], "changed": [], "deleted": []}
    assert skipped == []


def test_delivery_keeps_contents_and_reports_what_it_skips():
    incoming = _pack(
        [
            ("workspace", tarfile.DIRTYPE, b"", ""),
            ("workspace/a.txt", tarfile.REGTYPE, b"yeni", ""),
            ("workspace/es", tarfile.LNKTYPE, b"", "workspace/a.txt"),
            ("workspace/kacis", tarfile.SYMTYPE, b"", "/etc/passwd"),
            ("workspace/boru", tarfile.FIFOTYPE, b"", ""),
        ]
    )
    stored = io.BytesIO()
    delivery, skipped = store_delivery(incoming, stored)
    stored.seek(0)
    with tarfile.open(fileobj=stored) as tar:
        assert tar.extractfile("workspace/a.txt").read() == b"yeni"
        assert tar.getnames() == ["workspace/a.txt", "workspace/es", "workspace/kacis"]
    assert delivery["es"] == delivery["a.txt"]
    assert delivery["kacis"] == "link:/etc/passwd"
    assert skipped == ["boru"]
    assert changes({"eski.txt": "x", "a.txt": "y"}, delivery) == {
        "added": ["es", "kacis"],
        "changed": ["a.txt"],
        "deleted": ["eski.txt"],
    }


def test_delivery_over_a_limit_is_refused_instead_of_being_cut(monkeypatch):
    entries = [(f"workspace/{name}", tarfile.REGTYPE, b"12345", "") for name in "abc"]
    monkeypatch.setattr(files, "MAX_DELIVERY_BYTES", 15)
    monkeypatch.setattr(files, "MAX_DELIVERY_ENTRIES", 3)
    assert len(store_delivery(_pack(entries), io.BytesIO())[0]) == 3  # tam sınırdaki sığar
    monkeypatch.setattr(files, "MAX_DELIVERY_ENTRIES", 2)
    with pytest.raises(DeliveryTooLarge, match="2 girdiden fazlası"):
        store_delivery(_pack(entries), io.BytesIO())
    monkeypatch.setattr(files, "MAX_DELIVERY_ENTRIES", 3)
    monkeypatch.setattr(files, "MAX_DELIVERY_BYTES", 14)
    with pytest.raises(DeliveryTooLarge, match="MB sınırını aştı"):
        store_delivery(_pack(entries), io.BytesIO())


def test_secret_is_found_wherever_the_read_boundary_falls():
    data = b"a-SIFRE-b-SIFRESI-SIFR"
    for size in range(1, len(data) + 1):
        reader = MaskingReader(io.BytesIO(data), [b"SIFRE", b"SIFRESI"])
        parts = list(iter(lambda reader=reader, size=size: reader.read(size), b""))
        assert b"".join(parts) == b"a-*****-b-*******-SIFR"
        assert all(len(part) == size for part in parts[:-1])


def test_only_keys_are_collected_from_a_login():
    key = b"ya29.A0aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789"
    text = (
        b"-" * 60 + b' {"t":"' + key + b'","u":"https://www.googleapis.com/auth/cloud-platform1"}'
    )
    path = b" /home/agent/.gemini/antigravity-cli/builtin/skills/memory "
    package = _pack([("agent/oturum", tarfile.REGTYPE, text + path, "")])
    assert secrets_in_home(package.getvalue()) == (key,)
