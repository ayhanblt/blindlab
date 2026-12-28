"""Bir koşunun teslimi ve kanıtları kayıtların neresinde? Yalnızca kayıtları okur."""

from __future__ import annotations

import hashlib
from pathlib import Path

from blindlab.core.records import RECORD, Attempts, read_record


def locate(results: Path, run: dict) -> tuple[Path, dict[Path, dict]]:
    """Teslimin klasörü ve kanıt adımlarının klasörleri. `run`, plandaki bir koşudur."""
    attempt = Attempts(results / run["folder"]).latest()
    tested = Attempts(attempt / run["tests"]["folder"]).latest() if run["tests"] else None
    evidence = (read_record(tested) if tested else {}).get("evidence", {})
    return attempt, {tested / step: details for step, details in evidence.items()}


def fingerprint(results: Path, run: dict) -> dict:
    """Hakemin göreceklerinin özeti. Gizli testin değişmesi, kanıt aynıysa bunu değiştirmez."""
    attempt, steps = locate(results, run)
    evidence = {
        path.name: [_digest(path / "stdout.log"), _digest(path / "stderr.log"), details]
        for path, details in steps.items()
    }
    return {"record": _digest(attempt / RECORD), "evidence": evidence}


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
