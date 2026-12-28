"""Komut satırı."""

from __future__ import annotations

import argparse
import signal
import sys
from pathlib import Path

from blindlab import PACKAGE_NAME, PRODUCT_NAME, __version__
from blindlab.core.audits import Audit, AuditState
from blindlab.core.comparisons import Comparison, State
from blindlab.core.engine import Progress, run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.jev import describe as describe_jev
from blindlab.core.judging import describe
from blindlab.core.login import login_agent
from blindlab.core.results import Results, load_results
from blindlab.errors import EvalError
from blindlab.report import jev, judge, page
from blindlab.report.prices import load_prices
from blindlab.report.terminal import describe_run, render
from blindlab.report.text import clean
from blindlab.studio.library import FORMER_HOME, HOME
from blindlab.studio.server import serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PACKAGE_NAME, description=f"{PRODUCT_NAME} {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="deneyi çalıştırır, yarıda kaldıysa devam eder")
    run.add_argument("folder", type=Path, help="deney klasörü")
    report = commands.add_parser("report", help="kayıtlardan raporu çıkarır, koşu başlatmaz")
    report.add_argument("folder", type=Path, help="deney klasörü")
    login = commands.add_parser("login", help="ajanın kendi resmî girişini kap içinde açar")
    login.add_argument("folder", type=Path, help="deney klasörü")
    login.add_argument("agent", help="ajanın adı")
    studio = commands.add_parser("studio", help="deneyleri tarayıcıdan kurar, çalıştırır, izler")
    studio.add_argument(
        "folder",
        type=Path,
        nargs="?",
        default=Path(HOME),
        help=f"yeni deneylerin kurulacağı klasör (yazılmazsa {HOME})",
    )
    args = parser.parse_args(argv)

    # Kapatılma isteği Ctrl+C gibi ele alınır ki açık kap silinsin. Arka planda başlatılan
    # programda Ctrl+C sinyali kapalı gelebilir, bu yüzden ikisi de açıkça kurulur.
    for request in (signal.SIGINT, signal.SIGTERM):
        signal.signal(request, signal.default_int_handler)
    try:
        if args.command == "login":
            return _login(args.folder, args.agent)
        if args.command == "studio":
            return _studio(args.folder)
        return _report(args.folder) if args.command == "report" else _run(args.folder)
    except EvalError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"Hata: Dosya işlemi yapılamadı: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nDurduruldu. Aynı komutla kaldığı yerden devam eder.", file=sys.stderr)
        return 130


def _login(folder: Path, agent: str) -> int:
    if not sys.stdin.isatty():
        raise EvalError("Giriş için bu komutu bir terminal penceresinde çalıştır")
    login_agent(load_experiment(folder), agent)
    print(f"\n'{agent}' girişi hazır.")
    return 0


def _studio(folder: Path) -> int:
    # Bulunulan klasördeki deneyler de listelenir. Ev klasörünün tamamı taranmaz.
    here = Path.cwd()
    others = () if here in (Path.home(), Path(here.anchor)) else (here,)
    if folder == Path(HOME):
        others += (Path(FORMER_HOME).expanduser(),)
    try:
        serve(folder, *others)
    except KeyboardInterrupt:
        pass
    return 0


def _run(folder: Path) -> int:
    experiment = load_experiment(folder)
    prices = load_prices(experiment.root)  # bozuk liste koşulardan önce söylensin
    total = len(experiment.tasks) * len(experiment.arms) * experiment.repeats
    print(f"{experiment.root.name}: {total} koşu", flush=True)
    if chosen := describe(experiment):
        print(judge.announce(chosen), flush=True)
    if chosen := describe_jev(experiment):
        print("\n".join([jev.plan(chosen), *jev.warnings(chosen)]), flush=True)

    def show(progress: Progress) -> None:
        note = " (önceden yapılmış)" if progress.reused else ""
        place, result = f"[{progress.index}/{progress.total}]", progress.result
        if isinstance(result, Comparison):
            print(f"{place} hakem: {judge.describe(result)}{note}", flush=True)
        elif isinstance(result, Audit):
            print(f"{place} Jev: {clean(jev.describe(result))}{note}", flush=True)
        else:
            print(f"{place} {result.label}: {describe_run(result, prices)}{note}", flush=True)

    run_experiment(experiment, show)
    print()
    results = _report_results(experiment.root)
    print(f"\nKayıtlar: {experiment.results}")
    undecided = any(comparison.state is State.UNDECIDED for comparison in results.comparisons)
    undecided |= any(audit.state is AuditState.UNDECIDED for audit in results.audits)
    return 1 if undecided or not all(result.valid for result in results.runs) else 0


def _report(folder: Path) -> int:
    _report_results(folder.resolve())
    return 0


def _report_results(root: Path) -> Results:
    folder = root / "results"
    results, prices = load_results(folder), load_prices(root)
    print(render(root.name, results, prices))
    print(f"\nHTML raporu: {page.save(folder, root.name, results, prices)}")
    return results
