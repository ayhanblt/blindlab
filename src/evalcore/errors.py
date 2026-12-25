"""Kullanıcıya olduğu gibi gösterilen hatalar."""


class EvalError(Exception):
    """Deney tanımı veya kurulum yüzünden devam edilemiyor."""


class DockerError(EvalError):
    """Docker bir adımı yapamadı. Geçici olabilir."""


class DockerUnavailable(DockerError):
    """Docker'a hiç ulaşılamıyor. Tekrar denemek işe yaramaz."""
