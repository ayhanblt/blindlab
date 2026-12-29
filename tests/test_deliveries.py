"""Teslim test kabına girerken: içerik aynı kalır, tuzak bağlantılar dışarıda kalır."""

import io
import tarfile

import pytest

from blindlab.errors import DeliveryTooLarge
from blindlab.runner import files
from blindlab.runner.deliveries import add_delivery, delivered_names


def _entry(name, kind=tarfile.REGTYPE, link="", mode=0o644):
    entry = tarfile.TarInfo(f"workspace/{name}")
    entry.type, entry.linkname, entry.mode, entry.uid = kind, link, mode, 1000
    return entry


def _folder(name):
    return _entry(name, tarfile.DIRTYPE, mode=0o755)


def _link(name, target):
    return _entry(name, tarfile.SYMTYPE, target)


def _pass_through(tmp_path, *entries, read_only=True):
    delivery = tmp_path / "delivery.tar"
    with tarfile.open(delivery, "w") as tar:
        for entry in entries:
            data = entry.name.encode() if entry.isreg() else b""
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
    package = io.BytesIO()
    with tarfile.open(fileobj=package, mode="w|") as tar:
        add_delivery(tar, delivery, read_only=read_only)
    package.seek(0)
    with tarfile.open(fileobj=package) as tar:
        return {m.name.removeprefix("workspace/"): m for m in tar if m.name != "workspace"}


def test_checked_copy_is_readable_but_cannot_be_changed(tmp_path):
    files = [_entry("gizli", mode=0o600), _folder("alt"), _entry("alt/program", mode=0o700)]
    checked = _pass_through(tmp_path, *files)
    assert {name: (m.uid, m.mode) for name, m in checked.items()} == {
        "gizli": (0, 0o644),
        "alt": (0, 0o755),
        "alt/program": (0, 0o755),
    }
    copied = _pass_through(tmp_path, *files, read_only=False)
    assert (copied["gizli"].uid, copied["gizli"].mode) == (1000, 0o600)


@pytest.mark.parametrize(
    ("target", "kept"),
    [
        ("b.txt", True),
        ("../b.txt", True),
        ("/workspace/b.txt", True),
        ("yok", True),
        ("/tests/cevap.txt", False),
        ("../../tests/cevap.txt", False),
        ("/proc/self/cwd/cevap.txt", False),
        ("kok/../tests/cevap.txt", False),  # yazılışı içeride görünür, kok yüzünden dışarı çıkar
        ("../dis/cevap.txt", False),
        ("/", False),
        ("kendi", False),
    ],
)
def test_link_leaving_the_delivery_is_dropped(tmp_path, target, kept):
    entries = [
        _entry("b.txt"),
        _link("dis", "/tests"),
        _folder("alt"),
        _link("alt/kok", ".."),
        _link("alt/kendi", "kendi"),
        _link("alt/a", target),
    ]
    assert ("alt/a" in _pass_through(tmp_path, *entries)) is kept


@pytest.mark.parametrize("read_only", [True, False])
def test_nothing_is_written_through_a_link(tmp_path, read_only):
    """Gizlenen dosya adları çakışınca bir bağlantı ile klasör aynı adı alabilir."""
    seen = _pass_through(
        tmp_path,
        _link("***", "/usr/bin"),
        _folder("***"),
        _entry("***/sh"),
        _entry("sert", tarfile.LNKTYPE, "etc/passwd"),
        _entry("tamam"),
        read_only=read_only,
    )
    assert "***/sh" not in seen or seen["***"].isdir()  # bağlantı girdiyse altına yazılmaz
    assert "sert" not in seen and "tamam" in seen


@pytest.mark.parametrize("limit", ["MAX_DELIVERY_BYTES", "MAX_DELIVERY_ENTRIES"])
def test_stored_package_over_a_limit_does_not_enter_the_container(tmp_path, monkeypatch, limit):
    _pass_through(tmp_path, _entry("a"), _entry("b"))
    monkeypatch.setattr(files, limit, 1)
    with pytest.raises(DeliveryTooLarge):
        _pass_through(tmp_path, _entry("a"), _entry("b"))
    with pytest.raises(DeliveryTooLarge):
        delivered_names(tmp_path / "delivery.tar")
