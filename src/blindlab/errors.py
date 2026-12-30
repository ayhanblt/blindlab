"""Kullanıcıya olduğu gibi gösterilen hatalar."""

from datetime import UTC, datetime


class EvalError(Exception):
    """Deney tanımı veya kurulum yüzünden devam edilemiyor."""


class DockerError(EvalError):
    """Docker bir adımı yapamadı. Geçici olabilir."""


class DockerUnavailable(DockerError):
    """Docker'a hiç ulaşılamıyor. Tekrar denemek işe yaramaz."""


class DeliveryTooLarge(EvalError):
    """Teslim veya kanıt paketi sınırı aştı. Aynı iş tekrarlanırsa yine aşar."""


class Halted(EvalError):
    """Deney yarıda durdu, engel kalkınca kaldığı yerden sürer."""

    def __init__(self, reason: str, state: str) -> None:
        self.reason = reason
        self._state = state  # ne oldu, ne zaman sürebilir
        super().__init__(self.guide("aynı komutla"))

    def guide(self, way: str) -> str:
        """`way`: kullanıcı deneyi nasıl sürdürecek? Terminalde komutla, Studio'da düğmeyle."""
        return f"{self.reason}\n{self._state} {way} kaldığı yerden devam eder."


class QuotaReached(Halted):
    """Sağlayıcının kotası doldu. Kendiliğinden yenilenebilir."""

    def __init__(self, reason: str, resets_at: datetime | None) -> None:
        super().__init__(reason, "Deney durdu. Kota yenilenince")
        self.resets_at = resets_at  # sağlayıcı yazmadıysa None
        self.seen_at = datetime.now(UTC)
