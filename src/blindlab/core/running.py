"""Bir ajanı sonuç alana kadar çalıştırır, her denemeyi kaydeder. Kol da hakem de kullanır."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path

from blindlab.agents.outputs import Problem, Report, read_output
from blindlab.core.failures import RETRIES, Failure
from blindlab.core.records import Attempts, write_record
from blindlab.errors import DeliveryTooLarge, DockerError, EvalError, QuotaReached
from blindlab.runner import docker, jobs
from blindlab.runner.masking import mask_text


@dataclass(frozen=True)
class Call:
    job: jobs.Job
    label: str
    owner: str
    output: str | None  # ajanın çıktı biçimi
    head: dict  # kaydın çalışmadan önce bilinen alanları
    # Çalışma bitince kayda eklenecekler. `failure` verirse o geçerli olur.
    finish: Callable[[dict, jobs.Outcome, str], dict]


def run_call(call: Call, attempts: Attempts) -> Path:
    """Yalnızca Docker'ın ve sağlayıcının geçici hatasını yeniden dener. Her kayıt kalır.

    Bilgisayardaki dosya hatası (ör. dolu disk) ve sınırı aşan teslim kendiliğinden geçmez,
    ajanı boşuna çalıştırmamak için yeniden denenmez. Giriş sorunu bütün deneyi durdurur, kota
    dolunca beklenip beklenmeyeceğine çağıran karar verir (`core/patience.py`).
    """
    job = call.job
    for left in range(RETRIES, -1, -1):
        attempt = attempts.new_attempt()
        record = call.head | {"attempt": int(attempt.name.removeprefix("attempt-"))}
        try:
            outcome = jobs.run_job(job, attempt, call.owner)
            report = _read_report(call.output, attempt, outcome.errors_last)
        except DockerError as exc:
            record["failure"] = {"class": Failure.INFRA, "detail": mask_text(str(exc), job.secrets)}
            write_record(attempt, record)
            if left:
                docker.resolve_image(job.image_id)  # Docker kapandıysa burada durur
            continue
        except (OSError, DeliveryTooLarge) as exc:
            detail = f"Dosya hatası: {exc}" if isinstance(exc, OSError) else str(exc)
            record["failure"] = {"class": Failure.INFRA, "detail": detail}
            write_record(attempt, record)
            break
        record |= _observe(job, outcome, report)
        text = report.text
        if call.output is None:  # biçimi bilinmeyen ajanın son mesajı bütün çıktısıdır
            text = (attempt / "stdout.log").read_text(encoding="utf-8", errors="replace")
        record |= call.finish(record, outcome, text)
        write_record(attempt, record)
        failure = record["failure"]
        if failure is None or Failure(failure["class"]).counts:
            break
        if failure["class"] != Failure.PROVIDER:
            continue
        problem, reason = report.problem or report.waiting, f"{call.label}: {failure['detail']}"
        if problem is Problem.QUOTA:
            raise QuotaReached(reason, report.resets_at)
        if problem is Problem.LOGIN:
            raise EvalError(
                f"{reason}\nDeney durdu. Sorun çözülünce aynı komutla kaldığı yerden devam eder."
            )
    return attempt


def _read_report(output: str | None, attempt: Path, errors_last: bool) -> Report:
    errors = (attempt / "stderr.log").read_text(errors="replace") if errors_last else ""
    with (attempt / "stdout.log").open(encoding="utf-8", errors="replace") as lines:
        return read_output(output, lines, errors)


def _observe(job: jobs.Job, outcome: jobs.Outcome, report: Report) -> dict:
    return {
        "started_at": outcome.started_at,
        "finished_at": outcome.finished_at,
        "agent_seconds": outcome.seconds,
        "exit_code": outcome.exit_code,
        # Ajanın kendi bildirdiği değerler. Bilinmiyorsa null, sıfır değil.
        "models": list(report.models) or None,
        "tokens": asdict(report.tokens) if report.tokens else None,
        "cost_usd": report.cost_usd,
        "failure": _failure(job, outcome, report),
    }


def _failure(job: jobs.Job, outcome: jobs.Outcome, report: Report) -> dict | None:
    if outcome.timed_out:
        limit = f"{job.timeout_seconds} saniye sınırı aşıldı"
        if problem := report.problem or report.waiting:
            detail = f"{problem.value}, {limit}: {report.detail}"
            return {"class": Failure.PROVIDER, "detail": detail}
        return {"class": Failure.TIMEOUT, "detail": limit}
    if outcome.output_cut or (report.cut and outcome.exit_code == 0):
        return {"class": Failure.INFRA, "detail": "Ajanın ekran çıktısı yarıda koptu"}
    if report.problem:
        return {"class": Failure.PROVIDER, "detail": f"{report.problem.value}: {report.detail}"}
    if outcome.exit_code != 0:
        reason = "bellek bitti" if outcome.out_of_memory else "ajan hata koduyla kapandı"
        said = f": {report.detail}" if report.detail else ""
        return {"class": Failure.TOOL, "detail": f"{reason} ({outcome.exit_code}){said}"}
    return None
