"""Kör A/B ekranının verisi. Tarayıcıya giden hiçbir yanıtta kolun adı veya sonucu bulunmaz."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from blindlab.core.comparisons import State
from blindlab.core.descriptions import read_brief
from blindlab.core.exhibits import Opened, exhibit, exhibit_file, source_code
from blindlab.core.experiment import Experiment, load_experiment
from blindlab.core.records import CURRENT, read_current
from blindlab.core.results import load_result
from blindlab.core.reviews import Review, decide, load_reviews
from blindlab.errors import EvalError
from blindlab.studio.monitor import outdated

_CHANGED = (
    "Deney son çalıştırmadan sonra değişti. Çalıştır ekranından yeniden çalıştırınca"
    " karşılaştırma açılır, ayarı değişmeyen koşular yeniden yapılmaz."
)


def progress(root: Path) -> dict:
    """Kaç çift var, kaçına karar verildi? Açılamıyorsa nedeni `problem` içindedir."""
    try:
        reviews = _askable(_open(root)[1])
    except EvalError as exc:
        return {"problem": str(exc), "total": 0, "decided": 0}
    decided = sum(review.state is State.DECIDED for review in reviews)
    problem = "" if reviews else "Karşılaştırılacak çift yok: iki teslimi de testi geçen çift yok."
    return {"problem": problem, "total": len(reviews), "decided": decided}


def show_pair(root: Path, pair: str | None = None) -> dict:
    """İstenen çift, yazılmadıysa sıradaki kararsız çift. Hepsi bittiyse `pair` None olur."""
    found = progress(root) | {"pair": None, "first": None}
    if found["problem"]:
        return found
    experiment, reviews = _open(root)
    order = _askable(reviews)
    found["first"] = order[0].id
    waiting = (review for review in order if review.state is State.WAITING)
    review = _find(reviews, pair) if pair else next(waiting, None)
    if review:
        ids = [None, *(known.id for known in order), None]
        place = ids.index(review.id)
        choice = review.record and review.record["choice"]
        found["pair"] = exhibit(experiment, review) | {
            "brief": read_brief(root, review.task),
            "number": place,
            "previous": ids[place - 1],
            "next": ids[place + 1],
            "decision": {"choice": choice, "note": review.note, "seen": review.decided_at},
        }
    return found


def choose(root: Path, pair: str, choice: str, note: str, seen: str | None) -> dict:
    """Kararı yazar. Aynı çift ekranda kalır, sıradakine kullanıcı geçer."""
    experiment, reviews = _open(root)
    decide(experiment.results, _find(reviews, pair), choice, note, seen)
    return show_pair(root, pair)


def code(root: Path, pair: str) -> dict:
    experiment, reviews = _open(root)
    return source_code(experiment, _find(reviews, pair))


def file(root: Path, query: dict[str, str]) -> tuple[Opened, str | None]:
    """Dosya ve indirilecekse adı. Ad yalnızca A veya B'yi söyler."""
    experiment, reviews = _open(root)
    review, side = _find(reviews, query["pair"]), query["side"]
    opened = exhibit_file(experiment, review, side, query["place"], query["name"])
    return opened, f"{side}-{PurePosixPath(query['name']).name}" if opened.saved else None


def _open(root: Path) -> tuple[Experiment, tuple[Review, ...]]:
    results = root / "results"
    if not (results / CURRENT).is_file():
        raise EvalError("Bu deney henüz çalıştırılmadı.")
    current = read_current(results)
    # Kolun hangi dosyaları getirdiği deneyin şimdiki halinden okunur. O değiştiyse körlük bozulur.
    if outdated(root, current):
        raise EvalError(_CHANGED)
    runs = tuple(load_result(results, run) for run in current["runs"])
    return load_experiment(root), load_reviews(results, current, runs)


def _askable(reviews: tuple[Review, ...]) -> list[Review]:
    """Görev görev, her görevin içinde kimliğe göre. Kolların deneydeki sırası belli olmaz."""
    order = list(dict.fromkeys(review.task for review in reviews))
    found = [review for review in reviews if review.folder]
    return sorted(found, key=lambda review: (order.index(review.task), review.id))


def _find(reviews: tuple[Review, ...], pair: str) -> Review:
    for review in _askable(reviews):
        if review.id == pair:
            return review
    raise EvalError("Bu çift artık yok, sayfayı yenile")
