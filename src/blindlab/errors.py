"""Kullanıcıya olduğu gibi gösterilen hatalar."""

from datetime import datetime


class EvalError(Exception):
    """Deney tanımı veya kurulum yüzünden devam edilemiyor."""


class DockerError(EvalError):
    """Docker bir adımı yapamadı. Geçici olabilir."""


class DockerUnavailable(DockerError):
    """Docker'a hiç ulaşılamıyor. Tekrar denemek işe yaramaz."""


class DeliveryTooLarge(EvalError):
    """Teslim veya kanıt paketi sınırı aştı. Aynı iş tekrarlanırsa yine aşar."""


class QuotaReached(EvalError):
    """Sağlayıcının kotası doldu. Kendiliğinden yenilenebilir."""

    def __init__(self, reason: str, resets_at: datetime | None) -> None:
        super().__init__(
            f"{reason}\nDeney durdu. Kota yenilenince aynı komutla kaldığı yerden devam eder."
        )
        self.reason = reason
        self.resets_at = resets_at  # sağlayıcı yazmadıysa None
