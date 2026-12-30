"""Koşuları sırayla veya aynı anda (`--parallel`) yürütür.

İşçiler yalnızca kendi koşularının klasörüne yazar. current.json, arayüze giden haberler ve kota
beklemesi hep ana iş parçacığındadır. Ortak veriye tek yer yazdığı için ayrıca kilit gerekmez.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from concurrent import futures
from typing import Protocol

from blindlab.core.patience import Wait, latest, patiently
from blindlab.errors import EvalError, QuotaReached
from blindlab.runner import jobs, stopping

PARALLEL = (1, 2, 3, 4)
PARALLEL_ADVICE = (
    f"Her koşu en çok {jobs.MEMORY_LIMIT.removesuffix('g')} GB bellek ve {jobs.CPU_LIMIT} işlemci"
    " çekirdeği kullanabilir. Docker'a 8 GB ayrılmışsa en çok 2 önerilir."
)


class Work[T](Protocol):
    """`begin`'in döndürdüğü iş dışında hepsi ana iş parçacığında çağrılır."""

    def starting(self, index: int) -> None: ...

    def begin(self, index: int) -> Callable[[], T]: ...

    def end(self, index: int, result: T) -> None: ...

    def held(self, index: int, problem: Exception, running: int) -> None: ...


def require_parallel(count: object) -> int:
    if type(count) is not int or count not in PARALLEL:
        raise EvalError(f"Aynı anda en az {PARALLEL[0]}, en çok {PARALLEL[-1]} koşu yapılabilir")
    return count


def carry_out(work: Work, count: int, parallel: int, wait: Wait | None) -> None:
    """`count` işi yapar. Kota dolunca `wait` varsa bekleyip takılanları baştan yapar."""
    if parallel == 1:
        for index in range(count):
            work.starting(index)
            work.end(index, patiently(lambda index=index: work.begin(index)(), wait))
        return
    waiting = deque(range(count))
    while waiting:
        problems = _together(work, waiting, parallel)
        quotas = [found for found in problems.values() if isinstance(found, QuotaReached)]
        if len(quotas) < len(problems):  # beklemekle geçmeyecek sorun önce söylenir
            raise next(found for found in problems.values() if found not in quotas)
        if quotas:
            if wait is None:
                raise quotas[0]
            waiting.extendleft(sorted(problems, reverse=True))
            wait(latest(quotas))


def _together(work: Work, waiting: deque[int], parallel: int) -> dict[int, Exception]:
    """`waiting` bitene kadar en çok `parallel` işi birlikte yürütür.

    Bir iş hatayla durursa yenisi başlamaz ve süren işlerin bitmesi beklenir: harcanmış kota boşa
    gitmez, aynı dolu kotaya yeni koşu çarpmaz. Hatalar sıra numarasıyla döner.
    """
    stop = stopping.Stop()
    running: dict[futures.Future, int] = {}
    problems: dict[int, Exception] = {}

    def hold(index: int, problem: Exception) -> None:
        problems[index] = problem
        work.held(index, problem, len(running))

    with futures.ThreadPoolExecutor(parallel, "kosu", stopping.use, (stop,)) as pool:
        try:
            while running or (waiting and not problems):
                while waiting and not problems and len(running) < parallel:
                    index = waiting.popleft()
                    work.starting(index)
                    try:
                        task = work.begin(index)
                    except Exception as problem:
                        hold(index, problem)
                    else:
                        running[pool.submit(task)] = index
                done, _ = futures.wait(running, return_when=futures.FIRST_COMPLETED)
                for index, future in sorted((running.pop(future), future) for future in done):
                    try:
                        result = future.result()
                    except Exception as problem:
                        hold(index, problem)
                    else:
                        work.end(index, result)
        except BaseException:
            _stop_all(stop, running)
            raise
    return problems


def _stop_all(stop: stopping.Stop, running: dict[futures.Future, int]) -> None:
    """İşçiler kaplarını silene kadar bekler. Bu sırada yeniden basılan Ctrl+C silmeyi bölmez."""
    while True:
        try:
            stop.ask()
            futures.wait(running)
            return
        except KeyboardInterrupt:
            continue
