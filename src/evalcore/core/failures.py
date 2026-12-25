"""Beş hata sınıfı ve anlamları. Dayanağı: docs/product/rules.md, "Hata ayrımı"."""

from enum import StrEnum

RETRIES = 2  # geçici hatada


class Failure(StrEnum):
    INFRA = "infra"
    PROVIDER = "provider"
    TOOL = "tool"
    TIMEOUT = "timeout"
    TASK = "task"

    @property
    def counts(self) -> bool:
        """Koşu geçerli sayılır ve başarı paydasına girer mi?"""
        return self not in (Failure.INFRA, Failure.PROVIDER)
