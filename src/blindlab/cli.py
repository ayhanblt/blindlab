"""Komut satırı."""

from __future__ import annotations

import argparse
import signal
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from blindlab import PACKAGE_NAME, PRODUCT_NAME, __version__
from blindlab.core.audits import Audit, AuditState
from blindlab.core.clips import FOLDER as CLIPS
from blindlab.core.comparisons import Comparison, State
from blindlab.core.crew import PARALLEL, PARALLEL_ADVICE
from blindlab.core.engine import retest_experiment, run_experiment
from blindlab.core.experiment import load_experiment
from blindlab.core.jev import describe as describe_jev
from blindlab.core.judging import describe
from blindlab.core.login import login_agent
from blindlab.core.patience import Pause, wait_for_quota
from blindlab.core.progress import Held, Progress
from blindlab.core.results import Results, load_results
from blindlab.errors import EvalError, QuotaReached
from blindlab.report import jev, judge, page
from blindlab.report.prices import Prices, load_prices
from blindlab.report.terminal import describe_run, render
from blindlab.report.text import clean, holding, waiting
from blindlab.studio.library import FORMER_HOME, HOME
from blindlab.studio.server import serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog=PACKAGE_NAME, description=f"{PRODUCT_NAME} {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="deneyi çalıştırır, yarıda kaldıysa devam eder")
    run.add_argument("folder", type=Path, help="deney klasörü")
    run.add_argument(
        "--auto-wait",
        action="store_true",
        help="kota dolunca durmaz, yenilenmesini bekleyip kaldığı koşudan sürer",
    )
    run.add_argument(
        "--parallel",
        type=int,
        default=1,
        metavar="N",
        help=f"aynı anda yapılacak koşu ({PARALLEL[0]}-{PARALLEL[-1]}, yazılmazsa 1)."
        f" {PARALLEL_ADVICE}",
    )
    report = commands.add_parser("report", help="kayıtlardan raporu çıkarır, koşu başlatmaz")
    report.add_argument("folder", type=Path, help="deney klasörü")
    retest = commands.add_parser(
        "retest", help="bitmiş koşuları şimdiki gizli testlerle yeniden test eder, ajan çalıştırmaz"
    )
    retest.add_argument("folder", type=Path, help="deney klasörü")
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
        if args.command == "report":
            return _report(args.folder)
        if args.command == "retest":
            return _retest(args.folder)
        return _run(args.folder, args.auto_wait, args.parallel)
    except QuotaReached as exc:
        print(f"Hata: {exc}\nBeklemesi için: run --auto-wait", file=sys.stderr)
        return 2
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


def _run(folder: Path, auto_wait: bool, parallel: int) -> int:
    experiment = load_experiment(folder)
    prices = load_prices(experiment.root)  # bozuk liste koşulardan önce söylensin
    total = len(experiment.tasks) * len(experiment.arms) * experiment.repeats
    together = f", aynı anda en çok {parallel}" if parallel > 1 else ""
    print(f"{experiment.root.name}: {total} koşu{together}", flush=True)
    if chosen := describe(experiment):
        print(judge.announce(chosen), flush=True)
    if chosen := describe_jev(experiment):
        print("\n".join([jev.plan(chosen), *jev.warnings(chosen)]), flush=True)

    run_experiment(
        experiment,
        _printer(prices),
        wait=_wait if auto_wait else None,
        parallel=parallel,
        holding=_hold,
    )
    print()
    results = _report_results(experiment.root)
    print(f"\nKayıtlar: {experiment.results}")
    undecided = any(comparison.state is State.UNDECIDED for comparison in results.comparisons)
    undecided |= any(audit.state is AuditState.UNDECIDED for audit in results.audits)
    return 1 if undecided or not all(result.valid for result in results.runs) else 0


def _retest(folder: Path) -> int:
    experiment = load_experiment(folder)
    prices = load_prices(experiment.root)
    print(f"{experiment.root.name}: yalnızca gizli testler çalışır, kota harcanmaz", flush=True)
    results = retest_experiment(experiment, _printer(prices))
    print()
    _report_results(experiment.root)
    return 0 if all(result.valid for result in results) else 1


def _printer(prices: Prices) -> Callable[[Progress], None]:
    def show(progress: Progress) -> None:
        note = " (önceden yapılmış)" if progress.reused else ""
        place, result = f"[{progress.index}/{progress.total}]", progress.result
        if isinstance(result, Comparison):
            print(f"{place} hakem: {judge.describe(result)}{note}", flush=True)
        elif isinstance(result, Audit):
            print(f"{place} Jev: {clean(jev.describe(result))}{note}", flush=True)
        else:
            print(f"{place} {result.label}: {describe_run(result, prices)}{note}", flush=True)

    return show


def _hold(held: Held) -> None:
    if held.running:
        line = f"{holding(held.running)} Hemen durdurmak için Ctrl+C."
        print(f"{clean(held.reason)}\n{line}", flush=True)


def _wait(stop: QuotaReached) -> None:
    def show(pause: Pause) -> None:
        line = f"{waiting(pause, datetime.now(UTC))} Durdurmak için Ctrl+C."
        print(f"{clean(pause.reason)}\n{line}", flush=True)

    wait_for_quota(stop, show)
    print("Bekleme bitti, kotaya takılan iş yeniden deneniyor.", flush=True)


def _report(folder: Path) -> int:
    _report_results(folder.resolve())
    return 0


def _report_results(root: Path) -> Results:
    folder = root / "results"
    results, prices = load_results(folder), load_prices(root)
    print(render(root.name, results, prices))
    print(f"\nHTML raporu: {page.save(folder, root.name, results, prices)}")
    if results.clips:
        print(f"Videolar bu dosyanın içinde değil, klasörüyle birlikte paylaş: {folder / CLIPS}")
    return results
