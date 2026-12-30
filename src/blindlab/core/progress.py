"""Motorun deney sürerken arayüze (terminal, Studio) verdiği haberler."""

from __future__ import annotations

from dataclasses import dataclass

from blindlab.core.audits import Audit
from blindlab.core.comparisons import Comparison
from blindlab.core.plan import Step
from blindlab.core.results import Result


@dataclass(frozen=True)
class Progress:
    """Biten veya önceden bitmiş bulunan bir koşu, kıyas ya da denetim."""

    index: int  # şu ana kadar kaçı bitti
    total: int
    result: Result | Comparison | Audit
    reused: bool


@dataclass(frozen=True)
class Held:
    """Paralel koşuda bir iş sonuç vermeden durdu (ör. kota). Yeni koşu başlamaz, sürenler biter."""

    step: Step
    reason: str
    running: int  # hâlâ süren koşu sayısı
