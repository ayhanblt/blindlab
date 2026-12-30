"""Studio'nun adresleri. Yeni özellik: bir işlev yaz, `ROUTES` listesine ekle."""

from __future__ import annotations

import base64
import re
from collections.abc import Callable
from dataclasses import asdict

from blindlab import __version__
from blindlab.core import environment, task_files
from blindlab.core.crew import require_parallel
from blindlab.core.experiment import load_experiment
from blindlab.core.pilot import pilot_of
from blindlab.errors import EvalError
from blindlab.report.marks import MARKS
from blindlab.studio import calibration, drafts, monitor, review
from blindlab.studio.request import File, Request

Handler = Callable[[Request], dict | File]


def about(request: Request) -> dict:
    marks = {name: {"label": mark.label, "icon": mark.icon} for name, mark in MARKS.items()}
    return {"version": __version__, "marks": marks}


def show_environment(request: Request) -> dict:
    installation = request.studio.sessions.installation
    return asdict(environment.survey()) | {"installation": installation and installation.view()}


def prepare_environment(request: Request) -> dict:
    request.studio.sessions.install()
    return {}


def experiments(request: Request) -> dict:
    library = request.studio.library
    return {
        "experiments": library.experiments(),
        "templates": library.templates(),
        "folder": str(library.folder),
    }


def open_experiment(request: Request) -> dict:
    return {"id": request.studio.library.open(request.body["path"])}


def create_experiment(request: Request) -> dict:
    library = request.studio.library
    return {"id": library.create(request.body["template"], request.body["name"])}


def create_blank(request: Request) -> dict:
    return {"id": request.studio.library.create_blank(request.body["name"])}


def draft(request: Request) -> dict:
    return drafts.read_draft(request.root) | {"name": request.root.name}


def check(request: Request) -> dict:
    """Kaydedilmemiş formun hatası ve uyarıları."""
    body = request.body
    try:
        experiment = drafts.check_draft(
            request.root, body["form"], body["prompts"], body.get("tasks")
        )
    except EvalError as exc:
        return {"problem": str(exc), "plan": [], "warnings": []}
    return {"problem": None} | monitor.preflight(experiment)


def save(request: Request) -> dict:
    body = request.body
    drafts.save_draft(
        request.root, body["version"], body["form"], body["prompts"], body.get("tasks")
    )
    return draft(request)


def add_task(request: Request) -> dict:
    body = request.body
    return drafts.add_task(request.root, body["version"], body["id"], body["prompt"])


def add_file(request: Request) -> dict:
    body = request.body
    content = base64.b64decode(body["content"], validate=True)
    task_files.add_file(request.root, body["task"], body["place"], body["name"], content)
    return _files(request)


def delete_file(request: Request) -> dict:
    body = request.body
    task_files.delete_file(request.root, body["task"], body["place"], body["name"])
    return _files(request)


def _files(request: Request) -> dict:
    folder = task_files.task_folder(request.root, request.body["task"])
    return {"files": task_files.list_files(folder, request.body["place"])}


def golden_status(request: Request) -> dict:
    task = request.query["task"]
    check = request.studio.sessions.check(request.root, task)
    return calibration.check_view(request.root, task, check)


def start_golden(request: Request) -> dict:
    task = request.body["task"]
    task_files.solution_folder(request.root, task)  # görev veya çözüm yoksa hemen söylenir
    request.studio.sessions.start_check(request.root, task)
    return {}


def stop_golden(request: Request) -> dict:
    request.studio.sessions.stop_check(request.root, request.body["task"])
    return {}


def show_chat(request: Request) -> dict:
    chat = request.studio.sessions.chat(request.root)
    return chat.view() | {"programs": environment.programs()}


def send_message(request: Request) -> dict:
    chat = request.studio.sessions.chat(request.root)
    chat.send(request.body["program"], request.body["text"])
    return {}


def stop_chat(request: Request) -> dict:
    request.studio.sessions.chat(request.root).stop()
    return {}


def clear_chat(request: Request) -> dict:
    request.studio.sessions.chat(request.root).clear()
    return {}


def apply_proposal(request: Request) -> dict:
    """Sohbette önerilenlerden yalnızca kullanıcının seçtikleri yazılır."""
    chat = request.studio.sessions.chat(request.root)
    chat.apply(request.body["paths"], request.body["seen"])
    return {}


def status(request: Request) -> dict:
    return monitor.status(request.root, request.session) | {"name": request.root.name}


def start(request: Request) -> dict:
    body = request.body
    parallel = require_parallel(body.get("parallel", 1))
    request.studio.sessions.start(request.root, body.get("auto_wait") is True, parallel)
    return {}


def stop(request: Request) -> dict:
    request.studio.sessions.stop(request.root)
    return {}


def pilot_status(request: Request) -> dict:
    asked = request.query.get("repeats")
    session = request.studio.sessions.pilot(request.root)
    return calibration.pilot_view(request.root, session, int(asked) if asked else None)


def start_pilot(request: Request) -> dict:
    body = request.body
    repeats = pilot_of(load_experiment(request.root), body["repeats"]).repeats
    request.studio.sessions.start_pilot(request.root, body.get("auto_wait") is True, repeats)
    return {}


def stop_pilot(request: Request) -> dict:
    request.studio.sessions.stop_pilot(request.root)
    return {}


def run_detail(request: Request) -> dict:
    query = request.query
    place = query["task"], query["arm"], int(query["repeat"])
    return monitor.run_detail(request.root, request.session, *place)


def results(request: Request) -> dict:
    address = f"/api/experiments/{request.key}"
    view = monitor.report_view(request.root, address, request.session)
    return view | {"name": request.root.name, "review": review.progress(request.root)}


def shared_report(request: Request) -> File:
    content = monitor.shared_report(request.root)
    return File(content, "text/html; charset=utf-8", f"{request.root.name}-rapor.html")


def picture(request: Request) -> File:
    kind, content = monitor.picture(request.root, request.query)
    return File(content, kind)


def clip(request: Request) -> File:
    kind, content = monitor.clip(request.root, request.query)
    return File(content, kind)


def show_pair(request: Request) -> dict:
    found = review.show_pair(request.root, request.query.get("pair"))
    return found | {"name": request.root.name}


def choose(request: Request) -> dict:
    body = request.body
    found = review.choose(request.root, body["pair"], body["choice"], body["note"], body["seen"])
    return found | {"name": request.root.name}


def review_code(request: Request) -> dict:
    return review.code(request.root, request.query["pair"])


def review_file(request: Request) -> File:
    opened, name = review.file(request.root, request.query)
    return File(opened.content, opened.kind, name, opened.locked)


_ONE = "/api/experiments/([0-9a-f]{12})"
ROUTES: list[tuple[str, re.Pattern[str], Handler]] = [
    (method, re.compile(address), handler)
    for method, address, handler in (
        ("GET", "/api/about", about),
        ("GET", "/api/environment", show_environment),
        ("POST", "/api/environment/prepare", prepare_environment),
        ("GET", "/api/experiments", experiments),
        ("POST", "/api/experiments/open", open_experiment),
        ("POST", "/api/experiments/create", create_experiment),
        ("POST", "/api/experiments/blank", create_blank),
        ("GET", f"{_ONE}/draft", draft),
        ("POST", f"{_ONE}/draft/check", check),
        ("POST", f"{_ONE}/draft", save),
        ("POST", f"{_ONE}/tasks", add_task),
        ("POST", f"{_ONE}/files/add", add_file),
        ("POST", f"{_ONE}/files/delete", delete_file),
        ("GET", f"{_ONE}/chat", show_chat),
        ("POST", f"{_ONE}/chat/send", send_message),
        ("POST", f"{_ONE}/chat/stop", stop_chat),
        ("POST", f"{_ONE}/chat/clear", clear_chat),
        ("POST", f"{_ONE}/chat/apply", apply_proposal),
        ("GET", f"{_ONE}/golden", golden_status),
        ("POST", f"{_ONE}/golden/start", start_golden),
        ("POST", f"{_ONE}/golden/stop", stop_golden),
        ("GET", f"{_ONE}/pilot", pilot_status),
        ("POST", f"{_ONE}/pilot/start", start_pilot),
        ("POST", f"{_ONE}/pilot/stop", stop_pilot),
        ("GET", f"{_ONE}/run", status),
        ("GET", f"{_ONE}/run/detail", run_detail),
        ("POST", f"{_ONE}/run/start", start),
        ("POST", f"{_ONE}/run/stop", stop),
        ("GET", f"{_ONE}/results", results),
        ("GET", f"{_ONE}/report.html", shared_report),
        ("GET", f"{_ONE}/picture", picture),
        ("GET", f"{_ONE}/clip", clip),
        ("GET", f"{_ONE}/review", show_pair),
        ("POST", f"{_ONE}/review", choose),
        ("GET", f"{_ONE}/review/code", review_code),
        ("GET", f"{_ONE}/review/file", review_file),
    )
]
