"""Çalıştır ve İzle ile Sonuç ve Paylaş ekranlarının verisi. Sayıları rapor modülünden alır."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from urllib.parse import urlencode

from blindlab.core.clips import Clip, read_clip
from blindlab.core.comparisons import Comparison
from blindlab.core.crew import PARALLEL, PARALLEL_ADVICE
from blindlab.core.experiment import Experiment, load_experiment
from blindlab.core.inspection import Picture, pictures, read_picture, read_transcript
from blindlab.core.jev import describe as describe_jev
from blindlab.core.judging import describe
from blindlab.core.outlook import outlook
from blindlab.core.records import CURRENT, read_current
from blindlab.core.results import load_result, load_results, read_results
from blindlab.errors import EvalError
from blindlab.report import jev, judge, live, page
from blindlab.report.prices import load_prices
from blindlab.report.text import clean, holding, waiting
from blindlab.studio.library import online_agents, scale, sizes
from blindlab.studio.sessions import Session


def preflight(experiment: Experiment) -> dict:
    """Çalıştırmadan önce görülmesi gerekenler: ne kadar iş var, neye dikkat edilmeli?

    `facts` aynı bilginin kısa etiketleridir, uzun açıklaması etikete basınca görünür.
    """
    runs = len(experiment.tasks) * len(experiment.arms) * experiment.repeats
    plan, warnings = [f"{scale(experiment)} = {runs} koşu"], []
    if agents := online_agents(experiment):
        warnings.append(
            f"Gerçek ajan çalışacak: {', '.join(agents)}. Kota veya API ücreti harcayabilir."
        )
    facts = [{"text": text} for text in (*sizes(experiment), f"{runs} koşu")]
    if chosen := describe(experiment):
        plan.append(judge.plan(chosen))
        facts.append({"text": "Hakem: Açık", "detail": plan[-1]})
        warnings += judge.warnings(chosen)
    elif len(experiment.arms) < 2:
        plan.append("Tek kollu deneyde hakem çalışmaz.")
        facts.append({"text": "Hakem: Kapalı", "detail": plan[-1]})
    else:
        plan.append("Hakem kapalı.")
        facts.append({"text": "Hakem: Kapalı"})
    if chosen := describe_jev(experiment):
        plan.append(jev.plan(chosen))
        facts.append({"text": "Jev: Açık", "detail": plan[-1]})
        warnings += jev.warnings(chosen)
    return {"plan": plan, "facts": facts, "warnings": warnings}


def status(root: Path, session: Session | None) -> dict:
    experiment = load_experiment(root)
    results = read_results(experiment.results, plan_of(experiment, session))
    found = {
        "tasks": results.tasks,
        "arms": results.arms,
        "repeats": results.repeats,
        "runs": live.states(results),
        "totals": live.totals(results, load_prices(root)),
        "session": session and session_view(session),
        "parallel": {"choices": PARALLEL, "advice": PARALLEL_ADVICE},
    }
    return found | preflight(experiment)


def session_view(session: Session) -> dict:
    steps = session.steps if session.active else ()
    pause = session.pause if session.active else None
    held = session.held if session.active else None
    return session.view() | {
        "auto_wait": session.auto_wait,
        "parallel": session.parallel,
        "pause": pause and [waiting(pause, datetime.now(UTC)), clean(pause.reason)],
        "judged": session.judged,
        "audited": session.audited,
        "auditing": any(step.audit for step in steps),
        "steps": [{"task": s.task, "arms": s.arms, "repeat": s.repeat} for s in steps],
        "held": held and [holding(held.running), clean(held.reason)],
    }


def run_detail(root: Path, session: Session | None, task: str, arm: str, repeat: int) -> dict:
    experiment = load_experiment(root)
    entry = _entry(plan_of(experiment, session), task, arm, repeat)
    agent = next((known.agent for known in experiment.arms if known.id == arm), None)
    result = load_result(experiment.results, entry)
    said = read_transcript(experiment.results, entry, agent and agent.output)
    return {
        "facts": live.facts(result, load_prices(root)),
        "message": said.message if said else "",
        "output": said.output if said else "",
        "errors": said.errors if said else "",
        "attempts": said.attempts if said else 0,
        "folder": str(experiment.results / entry["folder"]),
    }


def report_view(root: Path, address: str, session: Session | None) -> dict:
    """Paylaşılan raporun gövdesi. Farkı: hakemin gördüğü yerel görseller burada da görünür.

    Rapora eklenen videolar Studio'nun kendi adresinden açılır.
    """
    folder = root / "results"
    if not (folder / CURRENT).is_file():
        return {"html": "", "outdated": False, "clips": False}
    current = read_current(folder)

    def attach(comparison: Comparison) -> str:
        shown = [_figures(folder, current, address, comparison, arm) for arm in comparison.arms]
        return f'<div class="pictures">{"".join(shown)}</div>' if any(shown) else ""

    results = load_results(folder)
    served = replace(results, clips=tuple(_served(address, clip) for clip in results.clips))
    html = page.article(root.name, served, load_prices(root), root, attach)
    running = session is not None and session.active
    changed = not running and outdated(root, current)
    return {"html": html, "outdated": changed, "clips": bool(results.clips)}


def shared_report(root: Path) -> bytes:
    folder = root / "results"
    return page.save(folder, root.name, load_results(folder), load_prices(root)).read_bytes()


def picture(root: Path, query: dict[str, str]) -> tuple[str, bytes]:
    folder = root / "results"
    entry = _entry(read_current(folder), query["task"], query["arm"], int(query["repeat"]))
    return read_picture(folder, entry, Picture(query["step"], query["name"]))


def clip(root: Path, query: dict[str, str]) -> tuple[str, bytes]:
    """Rapora eklenen video veya kapağı. Dosya yolu değil, yalnızca görev ve kol adı alınır."""
    folder, poster = root / "results", query["part"] == "poster"
    for found in load_results(folder).clips:
        if (found.task, found.arm) == (query["task"], query["arm"]) and (
            found.poster or not poster
        ):
            return read_clip(folder, found, poster=poster)
    raise EvalError("Böyle bir video yok")


def plan_of(experiment: Experiment, session: Session | None) -> dict:
    """Deney sürerken motorun planı geçerlidir, sonrasında dosyaların şimdiki hali."""
    if session and session.active and session.planned:
        return read_current(experiment.results)
    return outlook(experiment)


def outdated(root: Path, current: dict) -> bool:
    """Deney dosyaları son çalıştırmadan sonra değişti mi?"""
    try:
        return outlook(load_experiment(root))["runs"] != current["runs"]
    except EvalError:
        return True


def _entry(plan: dict, task: str, arm: str, repeat: int) -> dict:
    for entry in plan["runs"]:
        if (entry["task"], entry["arm"], entry["repeat"]) == (task, arm, repeat):
            return entry
    raise EvalError(f"Böyle bir koşu yok: {task} / {arm} / {repeat}")


def _served(address: str, clip: Clip) -> Clip:
    def source(part: str) -> str:
        query = {"task": clip.task, "arm": clip.arm, "part": part}
        return f"{address}/clip?{urlencode(query)}"

    return replace(clip, video=source("video"), poster=clip.poster and source("poster"))


def _figures(folder: Path, current: dict, address: str, comparison: Comparison, arm: str) -> str:
    place = {"task": comparison.task, "arm": arm, "repeat": comparison.repeat}
    figures = []
    for found in pictures(folder, _entry(current, *place.values())):
        query = urlencode(place | {"step": found.step, "name": found.name})
        name = escape(f"{arm}: {found.step}/{found.name}")
        source = escape(f"{address}/picture?{query}")
        figures.append(
            f'<figure><img src="{source}" alt="{name}" loading="lazy">'
            f"<figcaption>{name}</figcaption></figure>"
        )
    return "".join(figures)
