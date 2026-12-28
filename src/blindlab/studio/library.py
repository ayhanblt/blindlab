"""Studio'nun gösterdiği deney klasörleri: bulunanlar, elle açılanlar ve hazır örnekler."""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from collections.abc import Iterator
from pathlib import Path

from blindlab.core.experiment import DEFINITION, Experiment, load_experiment
from blindlab.errors import EvalError

HOME = "~/blindlab-deneyler"
FORMER_HOME = "~/evalcore-deneyler"  # önceki adla kurulan deneyler burada, listelenmeye devam eder
_EXAMPLES = Path(__file__).parents[3] / "examples"
_DEPTH = 2
_NAME = re.compile(r"[^\W_][\w .-]{0,79}")


class Library:
    """Tarayıcı klasörleri yalnızca kimlikle ister. Kimliği olmayan klasöre ulaşılamaz."""

    def __init__(self, folder: Path, *others: Path) -> None:
        self.folder = folder.expanduser().resolve()  # yeni deneyler buraya kurulur
        self._places = [self.folder, *(other.resolve() for other in others)]
        self._known: dict[str, Path] = {}

    def experiments(self) -> list[dict]:
        found = dict.fromkeys(root for place in self._places for root in _find(place, _DEPTH))
        opened = [root for root in self._known.values() if (root / DEFINITION).is_file()]
        roots = sorted({*found, *opened}, key=lambda root: (root.name, str(root)))
        return [{"id": self._remember(root), "path": str(root)} | _about(root) for root in roots]

    def templates(self) -> list[dict]:
        """Kota harcamayan örnek önce gelir."""
        found = [{"id": root.name} | _about(root) for root in _find(_EXAMPLES, 1)]
        return sorted(found, key=lambda template: template.get("online", True))

    def open(self, path: str) -> str:
        root = Path(path.strip()).expanduser()
        if not path.strip() or not root.is_absolute():
            raise EvalError("Deney klasörünün tam yolunu yaz (ör. /Users/ad/deneyler/deneyim)")
        if not (root / DEFINITION).is_file():
            raise EvalError(f"Bu klasörde {DEFINITION} yok: {root}")
        return self._remember(root.resolve())

    def create(self, template: str, name: str) -> str:
        """Örneği kayıtları olmadan kopyalar. Kopyalama yarıda kalırsa deney oluşmaz."""
        source = next((root for root in _find(_EXAMPLES, 1) if root.name == template), None)
        if source is None:
            raise EvalError(f"Örnek bulunamadı: {template}")
        name = name.strip()
        if not _NAME.fullmatch(name):
            raise EvalError("Deney adı harf veya rakamla başlamalı, içinde / olmamalı")
        target = self.folder / name
        if target.exists():
            raise EvalError(f"Bu adda bir klasör zaten var: {target}")
        self.folder.mkdir(parents=True, exist_ok=True)
        partial = self.folder / f".{name}.partial"
        shutil.rmtree(partial, ignore_errors=True)
        shutil.copytree(source, partial, ignore=shutil.ignore_patterns("results", ".DS_Store"))
        partial.rename(target)
        return self._remember(target)

    def root(self, key: str) -> Path:
        if not (root := self._known.get(key)):
            raise EvalError("Bu deney açık değil. Deneyler sayfasından yeniden aç.")
        return root

    def _remember(self, root: Path) -> str:
        key = hashlib.sha256(str(root).encode()).hexdigest()[:12]
        self._known[key] = root
        return key


def scale(experiment: Experiment) -> str:
    sizes = f"{len(experiment.tasks)} görev × {len(experiment.arms)} kol"
    return f"{sizes} × {experiment.repeats} tekrar"


def online_agents(experiment: Experiment) -> list[str]:
    """İnternete çıkan, yani gerçek bir modele bağlanabilen ajanlar."""
    agents = [arm.agent for arm in experiment.arms]
    agents += [experiment.judge.agent] if experiment.judge else []
    return list(dict.fromkeys(agent.name for agent in agents if agent.network))


def _about(root: Path) -> dict:
    found = {"name": root.name, "about": _comment(root / DEFINITION), "problem": None}
    try:
        experiment = load_experiment(root)
        found |= {"scale": scale(experiment), "online": bool(online_agents(experiment))}
    except (EvalError, OSError) as exc:
        found["problem"] = str(exc)
    return found


def _comment(path: Path) -> str:
    """Dosyanın başındaki açıklama."""
    lines = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("#"):
            break
        lines.append(line.lstrip("# ").strip())
    return " ".join(lines)


def _find(place: Path, depth: int) -> Iterator[Path]:
    if (place / DEFINITION).is_file():
        yield place
        return
    if depth == 0:
        return
    try:
        folders = sorted(entry.path for entry in os.scandir(place) if entry.is_dir())
    except OSError:  # klasör yok veya okunmasına izin yok
        return
    for folder in map(Path, folders):
        if not folder.name.startswith("."):
            yield from _find(folder, depth - 1)
