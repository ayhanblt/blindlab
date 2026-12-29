"""V0 pilotu: asıl deneyden önce yalnızca ilk kolu koşar, görev çok kolay mı çok zor mu gösterir.

Kayıtları `results/_pilot/` içindedir. Asıl deney ve rapor onları okumaz, pilot da asıl kayıtları
kullanmaz: görev pilotun sonucuna bakılarak seçildiği için aynı koşular sonuca sayılamaz.
"""

from __future__ import annotations

from dataclasses import replace

from blindlab.core.experiment import RESULTS, Experiment
from blindlab.core.outlook import outlook
from blindlab.core.records import CURRENT, Attempts, read_current
from blindlab.errors import EvalError

REPEATS = (1, 2)
DEFAULT_REPEATS = 2


def pilot_of(experiment: Experiment, repeats: int) -> Experiment:
    """Aynı motorla çalışan küçük deney: tek kol, hakem ve Jev kapalı, kayıtları ayrı."""
    if type(repeats) is not int or repeats not in REPEATS:
        raise EvalError("Pilotun tekrar sayısı 1 veya 2 olabilir")
    return replace(
        experiment,
        arms=experiment.arms[:1],
        repeats=repeats,
        judge=None,
        jev=None,
        records=f"{RESULTS}/_pilot",
    )


def last_repeats(experiment: Experiment) -> int:
    """Son pilotun tekrar sayısı. Pilot hiç çalışmadıysa varsayılan."""
    folder = pilot_of(experiment, DEFAULT_REPEATS).results
    return read_current(folder)["repeats"] if (folder / CURRENT).is_file() else DEFAULT_REPEATS


def agent_runs_left(pilot: Experiment) -> int:
    """Ajanın yapacağı koşu sayısı. Yalnızca testi değişen koşuda ajan yeniden çalışmaz."""
    folders = [pilot.results / entry["folder"] for entry in outlook(pilot)["runs"]]
    return sum(Attempts(folder).finished() is None for folder in folders)
