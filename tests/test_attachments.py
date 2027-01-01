"""Rapora isteğe bağlı eklenenler: kol açıklaması ve `kanit/` klasöründeki videolar."""

import re

import pytest

from blindlab.cli import main
from blindlab.core.clips import find_clips
from blindlab.core.experiment import load_experiment
from blindlab.core.outlook import outlook
from blindlab.core.records import write_current
from blindlab.errors import EvalError
from studio_client import opened

ABOUT = "Kısa kural <b>eklendi</b>"
ARMS = f"""
[[arms]]
id = "a"
agent = "sahte"
[[arms]]
id = "b"
agent = "sahte"
description = "{ABOUT}"
"""
PLAIN = "default-src 'none'; style-src 'unsafe-inline'"


@pytest.fixture
def finished(folder):
    """İki kolu bitmiş deney. Docker açılmaz, yalnızca kayıtlar vardır."""
    folder.experiment(ARMS, judge=False)
    folder.task()
    folder.agent("true")
    runs = []
    for arm in "ab":
        place = f"g1/{arm}/r01-x"
        folder.write(
            f"results/{place}/attempt-1/record.json",
            '{"failure": null, "agent_seconds": 1, "image": null}',
        )
        runs.append({"task": "g1", "arm": arm, "repeat": 1, "folder": place, "tests": None})
    write_current(folder.results, {"repeats": 1, "tasks": ["g1"], "arms": ["a", "b"], "runs": runs})
    return folder


def _report(folder):
    assert main(["report", str(folder.root)]) == 0
    return (folder.results / "report.html").read_text(encoding="utf-8")


def _policy(html):
    return re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1]


def test_description_opens_the_report_and_never_changes_the_run(finished, capsys):
    html = _report(finished)
    assert html.count("<h2>Ne kıyaslandı?") == 1 and "Kısa kural &lt;b&gt;eklendi&lt;/b&gt;" in html
    assert html.index("<h2>Ne kıyaslandı?") < html.index("<h2>Karşılaştırma")
    assert f"b: {ABOUT}" in capsys.readouterr().out
    experiment = load_experiment(finished.root)
    assert ABOUT not in experiment.arms[1].prompt_for(experiment.tasks[0])


def test_report_without_extras_stays_a_single_file(finished):
    finished.experiment(ARMS.replace("description", "# description"), judge=False)
    html = _report(finished)
    assert _policy(html) == PLAIN and "<h2>Ne kıyaslandı?" not in html
    assert not re.search(r"<video|<script| src=", html)


def test_old_report_opens_even_if_the_definition_is_broken(finished):
    finished.write("experiment.toml", "bozuk [")
    assert "<h2>Ne kıyaslandı?" not in _report(finished)


def test_description_must_be_text(finished):
    finished.experiment(ARMS.replace(f'"{ABOUT}"', "3"), judge=False)
    with pytest.raises(EvalError, match="description"):
        load_experiment(finished.root)


def test_video_is_linked_and_only_the_needed_permission_is_given(finished, capsys):
    finished.write("results/kanit/g1/a.mp4", "film")
    html = _report(finished)
    assert '<video controls playsinline preload="metadata" src="kanit/g1/a.mp4"' in html
    assert _policy(html) == f"{PLAIN}; media-src 'self'" and "<script" not in html
    assert str(finished.results / "kanit") in capsys.readouterr().out

    finished.write("results/kanit/g1/a.webp", "kapak")
    html = _report(finished)
    assert 'poster="kanit/g1/a.webp"' in html
    assert _policy(html) == f"{PLAIN}; media-src 'self'; img-src 'self'"


def test_video_note_is_shown_under_its_video_and_changes_no_run(finished):
    finished.write("results/kanit/g1/a.mp4", "film")
    finished.write("results/kanit/g1/b.mp4", "film")
    plain, planned = _report(finished), outlook(load_experiment(finished.root))["runs"]
    finished.write("results/kanit/g1/a.txt", f"1. tekrar,\n <b>kaldı</b> {finished.root}/x\n")
    noted = _report(finished)
    [note] = re.findall(r"</video><p>(.*?)</p></figure>", noted)
    assert note.startswith("1. tekrar, &lt;b&gt;kaldı&lt;/b&gt;") and str(finished.root) not in note
    assert noted.replace(f"<p>{note}</p>", "") == plain  # notsuz video eskisi gibi görünür
    assert outlook(load_experiment(finished.root))["runs"] == planned


def test_only_plain_files_of_known_arms_are_shown(finished, tmp_path):
    outside = tmp_path / "gizli.mp4"
    outside.write_text("gizli")
    finished.write("results/kanit/g1/baska.mp4", "kol yok")
    finished.write("results/kanit/g1/a.html", "video değil")
    (finished.results / "kanit/g1/b.mp4").symlink_to(outside)
    assert find_clips(finished.results, ["g1"], ["a", "b"]) == ()
    finished.write("results/kanit/g1/a.mp4", "film")
    (finished.results / "kanit/g1/a.txt").symlink_to(outside)
    assert [clip.note for clip in find_clips(finished.results, ["g1"], ["a"])] == [""]
    (finished.results / "kanit/g2").symlink_to(tmp_path)
    assert find_clips(finished.results, ["g2"], ["gizli"]) == ()


def test_studio_plays_the_same_video_from_its_own_address(finished):
    finished.write("results/kanit/g1/a.mp4", "0123456789")
    with opened(finished.root.parent) as studio:
        key = studio.post("experiments/open", path=str(finished.root))[1]["id"]
        view = studio.get(f"experiments/{key}/results")[1]
        source = re.search(r'<video[^>]* src="([^"]+)"', view["html"])[1].replace("&amp;", "&")
        assert view["clips"] is True
        status, headers, content = studio.raw("GET", source, Range="bytes=2-4")
        assert (status, headers["Content-Type"], content) == (206, "video/mp4", b"234")
        for wrong in (
            source.replace("part=video", "part=poster"),
            source.replace("arm=a", "arm=.."),
        ):
            assert studio.raw("GET", wrong)[0] == 400
