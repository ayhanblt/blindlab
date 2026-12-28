"""Koşunun maliyeti: ajan bildirdiyse o, yoksa token sayısı × fiyat listesi, o da yoksa bilinmiyor.

Hepsi API karşılığı tahmindir, faturanın kendisi değildir.
"""

from __future__ import annotations

import math
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from blindlab.errors import EvalError

FILE = "prices.toml"
_BUILTIN = Path(__file__).parent / FILE
_FIELDS = ("input", "cached_input", "output")
_EFFORT = re.compile(r"-(low|medium|high|xhigh)$")


@dataclass(frozen=True)
class Price:
    """1 milyon token için dolar. `input`, önbellekten okunmayan girdidir."""

    input: float
    cached_input: float
    output: float


Prices = dict[str, Price]


def load_prices(experiment: Path) -> Prices:
    """Yerleşik liste. Deney klasöründeki listede aynı model varsa o geçerlidir."""
    own = experiment / FILE
    return _read(_BUILTIN) | (_read(own) if own.exists() else {})


def run_cost(record: dict, prices: Prices) -> float | None:
    if (reported := record.get("cost_usd")) is not None:
        return reported
    # Ajan çalışan modeli bildirmiyorsa istenen model, birden çok bildirdiyse token ayrılamaz.
    models = record.get("models") or [record.get("requested_model")]
    tokens = record.get("tokens")
    if tokens is None or len(models) != 1 or models[0] is None:
        return None
    # Jev'de istenen ad değişen bir takma ad (jev-latest) olabilir, yanıtta asıl sürüm yazar.
    price = prices.get(record.get("answered_model")) or prices.get(models[0])
    price = price or prices.get(_EFFORT.sub("", models[0]))
    if price is None:
        return None
    fresh = tokens["input"] - tokens["cached_input"]
    dollars = (
        fresh * price.input
        + tokens["cached_input"] * price.cached_input
        + tokens["output"] * price.output
    )
    return dollars / 1_000_000


def _read(path: Path) -> Prices:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise EvalError(f"Fiyat listesi okunamadı: {path}: {exc}") from None
    return {model: _price(model, value, path) for model, value in data.items()}


def _price(model: str, value: object, path: Path) -> Price:
    if (
        not isinstance(value, dict)
        or set(value) != set(_FIELDS)
        or not all(type(v) in (int, float) and math.isfinite(v) and v >= 0 for v in value.values())
    ):
        raise EvalError(
            f'{path}: "{model}" şu biçimde olmalı: '
            f'"{model}" = {{ {", ".join(f"{name} = 1.0" for name in _FIELDS)} }}'
        )
    return Price(**value)
