"""Kör A/B ekranının verisi. Tarayıcıya giden hiçbir yanıtta kolun adı veya sonucu bulunmaz."""

from __future__ import annotations

from pathlib import Path, PurePosixPath

from evalcore.core.comparisons import State
from evalcore.core.exhibits import exhibit, exhibit_file, source_code
from evalcore.core.experiment import Experiment, load_experiment
from evalcore.core.records import CURRENT, read_current
from evalcore.core.results import load_result
from evalcore.core.reviews import Review, decide, load_reviews
from evalcore.errors import EvalError
from evalcore.studio.monitor import outdated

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


def next_pair(root: Path) -> dict:
    """Sıradaki kararsız çift. Hepsi bittiyse `pair` None olur."""
    found = progress(root) | {"pair": None}
    if not found["problem"]:
        experiment, reviews = _open(root)
        waiting = [review for review in _askable(reviews) if review.state is State.WAITING]
        found["pair"] = exhibit(experiment, waiting[0]) if waiting else None
    return found


def choose(root: Path, pair: str, choice: str, note: str) -> dict:
    experiment, reviews = _open(root)
    decide(experiment.results, _find(reviews, pair), choice, note)
    return next_pair(root)


def code(root: Path, pair: str) -> dict:
    experiment, reviews = _open(root)
    return source_code(experiment, _find(reviews, pair))


def file(root: Path, query: dict[str, str]) -> tuple[str, bytes, str | None]:
    """Türü, içeriği ve indirilecekse adı. Ad yalnızca A veya B'yi söyler."""
    experiment, reviews = _open(root)
    review, side = _find(reviews, query["pair"]), query["side"]
    kind, content, saved = exhibit_file(experiment, review, side, query["place"], query["name"])
    return kind, content, f"{side}-{PurePosixPath(query['name']).name}" if saved else None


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
