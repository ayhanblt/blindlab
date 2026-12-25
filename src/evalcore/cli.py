"""Komut satırı."""

from __future__ import annotations

import argparse
import signal
import sys
from pathlib import Path

from evalcore import PRODUCT_NAME, __version__
from evalcore.core.engine import Progress, run_experiment
from evalcore.core.experiment import load_experiment
from evalcore.core.failures import Failure
from evalcore.errors import EvalError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="evalcore", description=f"{PRODUCT_NAME} {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="deneyi çalıştırır, yarıda kaldıysa devam eder")
    run.add_argument("folder", type=Path, help="deney klasörü")
    args = parser.parse_args(argv)

    # Kapatılma isteği Ctrl+C gibi ele alınır ki açık kap silinsin. Arka planda başlatılan
    # programda Ctrl+C sinyali kapalı gelebilir, bu yüzden ikisi de açıkça kurulur.
    for request in (signal.SIGINT, signal.SIGTERM):
        signal.signal(request, signal.default_int_handler)
    try:
        return _run(args.folder)
    except EvalError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Hata: Dosya işlemi yapılamadı: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nDurduruldu. Aynı komutla kaldığı yerden devam eder.", file=sys.stderr)
        return 130


def _run(folder: Path) -> int:
    experiment = load_experiment(folder)
    total = len(experiment.tasks) * len(experiment.arms) * experiment.repeats
    print(
        f"{experiment.root.name}: {len(experiment.tasks)} görev × {len(experiment.arms)} kol × "
        f"{experiment.repeats} tekrar = {total} koşu",
        flush=True,
    )
    records = run_experiment(experiment, _print_progress)
    failures = [Failure(r["failure"]["class"]) for r in records if r["failure"]]
    excluded = sum(not failure.counts for failure in failures)
    print(
        f"\nBitti. Tamamlanan {len(records) - len(failures)}, "
        f"hatalı {len(failures) - excluded}, dışarıda kalan {excluded}."
    )
    print(f"Kayıtlar: {experiment.results}")
    return 1 if excluded else 0


def _print_progress(progress: Progress) -> None:
    record = progress.record
    if failure := record["failure"]:
        status = f"{failure['class']}: {failure['detail']}"
    else:
        status = f"tamam, {sum(len(v) for v in record['changes'].values())} dosya değişti"
    seconds = f"{record['agent_seconds']:.1f} sn" if "agent_seconds" in record else "süre yok"
    note = " (önceden yapılmış)" if progress.reused else ""
    line = f"[{progress.index}/{progress.total}] {progress.run.label}: {status}, {seconds}{note}"
    print(line, flush=True)
