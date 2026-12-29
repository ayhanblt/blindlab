"""Biten koşunun teslimini gizli testlerden geçirir ve kararı ajanın kaydının yanına yazar."""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict

from blindlab import PRODUCT_NAME, __version__
from blindlab.core.failures import RETRIES, Failure
from blindlab.core.hidden_tests import HiddenTests
from blindlab.core.records import Attempts, read_record, write_record
from blindlab.errors import DeliveryTooLarge, DockerError
from blindlab.runner import docker, tester


def tests_folder(tests: HiddenTests, image_id: str, timeout_seconds: int) -> str:
    """Testlerin sonucunu etkileyen her şeyin özeti klasör adındadır."""
    inputs = {
        "image_id": image_id,
        "files": tests.manifest,
        "timeout_seconds": timeout_seconds,
    }
    digest = hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest()
    return f"tests-{digest[:12]}"


def examine(tests: HiddenTests, folder: str, bench: tester.Bench) -> bool:
    """Karar verilmişse yeniden test etmez. Test çalıştıysa True döndürür.

    Hata veren veya süresi dolan ajan zaten başarısızdır, onda yalnızca kurallar denetlenir.
    """
    failed = read_record(bench.attempt)["failure"] is not None
    checks = [check for check in tests.checks if check.rule or not failed]
    attempts = Attempts(bench.attempt / folder)
    if not (checks or tests.evidence) or attempts.finished():
        return False
    for left in range(RETRIES, -1, -1):
        attempt = attempts.new_attempt()
        verdicts: dict[str, dict] = {}
        evidence: dict[str, dict] = {}
        broken = None
        try:
            for check in checks:
                verdicts[check.id] = asdict(tester.run_check(check, bench, attempt / check.id))
            for step in tests.evidence:
                evidence[step.id] = tester.collect_evidence(step, bench, attempt / step.id)
        except (DockerError, OSError, DeliveryTooLarge) as exc:
            broken = exc
        detail = str(broken) if broken else _undecided(verdicts)
        record = {
            "schema": 1,
            "engine": {"name": PRODUCT_NAME, "version": __version__},
            "image_id": bench.image_id,
            "verdicts": verdicts,
            "evidence": evidence,
            "failure": {"class": Failure.INFRA, "detail": detail} if detail else None,
        }
        write_record(attempt, record)
        if not isinstance(broken, DockerError):
            break  # bozuk test, dolu disk veya aşırı büyük kanıt kendiliğinden düzelmez
        if left:
            docker.resolve_image(bench.image_id)  # Docker kapandıysa burada durur
    return True


def _undecided(verdicts: dict[str, dict]) -> str:
    found = (f"{i}: {v['detail']}" for i, v in verdicts.items() if v["passed"] is None)
    return "; ".join(found)
