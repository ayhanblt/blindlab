"""Rapordaki sayı ve metinlerin ortak yazımı."""

from __future__ import annotations

from fractions import Fraction

from evalcore.report.summary import Ratio

ESTIMATE = "API karşılığı tahmin"


class Share(str):
    """Oranın yazısı. HTML raporu yanına çubuğunu da çizebilsin diye değerini taşır."""

    value: Fraction
    harm: bool  # yüksek olması kötü mü?


def share(value: Fraction | None, counts: str, *, harm: bool = False) -> str:
    if value is None:
        return "hesaplanamaz"
    text = Share(f"{percent(value)} ({counts})")
    text.value, text.harm = value, harm
    return text


def percent(value: Fraction) -> str:
    return f"%{float(value * 100):.1f}"


def pair(ratio: Ratio) -> str:
    return f"{ratio.part}/{ratio.whole}"


def dollars(value: float) -> str:
    return f"${value:.4f}"


def details(title: str, lines: list[str]) -> str:
    return "\n".join([f"{title}:", *(f"  {clean(line)}" for line in lines)]) if lines else ""


def clean(text: str) -> str:
    """Açıklamayı ajan etkileyebilir: tek satıra iner, terminali değiştiren karakterler atılır."""
    return "".join(c for c in " ".join(text.split()) if c.isprintable())
