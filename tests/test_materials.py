"""Hakemin gördüğü dosyalar: kolu ele veren hiçbir şey girmez."""

import io
import tarfile

from blindlab.runner.materials import Material, Side


def _package(path, *names, links=None):
    with tarfile.open(path, "w") as tar:
        for name in names:
            entry = tarfile.TarInfo(f"workspace/{name.rstrip('/')}")
            entry.mtime, entry.uid = 1_800_000_000, 1000
            if name.endswith("/"):
                entry.type, entry.mode = tarfile.DIRTYPE, 0o755
                tar.addfile(entry)
                continue
            data = b"\x89PNG\0" if name.endswith((".png", ".mp4")) else name.encode()
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))
        for name, target in (links or {}).items():
            entry = tarfile.TarInfo(f"workspace/{name}")
            entry.type, entry.linkname = tarfile.SYMTYPE, target
            tar.addfile(entry)
    return path


def _seen(first, second, start=None, **extra):
    stream = io.BytesIO()
    Material(start, (first, second), **extra).write(stream)
    stream.seek(0)
    with tarfile.open(fileobj=stream) as tar:
        return {
            m.name.removeprefix("workspace/"): (m, m.isreg() and tar.extractfile(m).read())
            for m in tar
            if m.name.startswith("workspace/")
        }


def test_arm_files_git_history_and_dates_are_removed(tmp_path):
    (tmp_path / "asil").write_text("asıl ayar")
    names = ["cozum.py", "KURALLAR.md", ".ajan/", ".ajan/hook.sh", ".git/", ".git/log", "ayar"]
    first = Side(
        _package(tmp_path / "1.tar", *names, "src/", "src/ek.md", "src/a.py"),
        hidden=frozenset({"KURALLAR.md", ".ajan/hook.sh", "src/ek.md"}),
        restored={"ayar": tmp_path / "asil"},
    )
    seen = _seen(first, Side(_package(tmp_path / "2.tar", "cozum.py", "bos/")))
    assert {name for name in seen if name.startswith("A/")} == {
        "A/delivery",
        "A/delivery/cozum.py",
        "A/delivery/src",
        "A/delivery/src/a.py",
        "A/delivery/ayar",
    }
    assert "B/delivery/bos" in seen  # ajanın kendi boş klasörü kalır
    assert seen["A/delivery/ayar"][1] == "asıl ayar".encode()
    delivered = [m for name, (m, _) in seen.items() if "/delivery/" in name]
    assert {m.uid for m in delivered} == {0}
    assert all(m.mtime < 1_700_000_000 for m in delivered)


def test_links_never_reach_the_other_candidate(tmp_path):
    links = {
        "iyi": "a.txt",
        "tam": "/workspace/a.txt",
        "rakip": "../../B/delivery/a.txt",
        "dolambac": "../workspace/a.txt",
        "tam-rakip": "/workspace/../workspace/B/delivery/a.txt",
    }
    seen = _seen(
        Side(_package(tmp_path / "1.tar", "a.txt", links=links)),
        Side(_package(tmp_path / "2.tar", "a.txt")),
    )
    found = {n.split("/")[-1]: m.linkname for n, (m, _) in seen.items() if m.issym()}
    assert found == {"iyi": "a.txt", "tam": "/workspace/A/delivery/a.txt"}


def test_evidence_the_judge_cannot_open_is_kept_out_and_named(tmp_path):
    step = tmp_path / "ekran"
    step.mkdir()
    links = {"kopuk.txt": "/workspace/ekran.txt", "kendi.txt": "kendi.txt"}
    _package(step / "files.tar", "a.png", "film.mp4", "not.txt", links=links)
    (step / "stdout.log").write_text("çıktı")
    (step / "stderr.log").write_text("")
    delivery = _package(tmp_path / "d.tar", "x")
    side = Side(delivery, evidence=(step,), media=("png",))
    assert side.unreadable() == {step: {"film.mp4", *links}}
    base = "evidence/ekran"
    assert side.shown_evidence() == {
        f"{base}/stdout.log",
        f"{base}/files/a.png",
        f"{base}/files/not.txt",
    }
    seen = _seen(side, Side(delivery))
    files = {n.removeprefix("A/") for n, (m, _) in seen.items() if m.isreg() and "evidence" in n}
    assert files == side.shown_evidence()


def test_index_lists_exactly_what_the_judge_can_open(tmp_path):
    names = ["a.txt", "alt/", "alt/b.txt", ".git/", ".git/log", "KURALLAR.md"]
    first = Side(_package(tmp_path / "1.tar", *names), hidden=frozenset({"KURALLAR.md"}))
    second = Side(_package(tmp_path / "2.tar", "c.txt"))
    assert "files.txt" not in _seen(first, second)
    index = _seen(first, second, index=True)["files.txt"][1].decode().splitlines()
    assert index == [
        "/workspace/A/delivery/a.txt",
        "/workspace/A/delivery/alt/b.txt",
        "/workspace/B/delivery/c.txt",
    ]
