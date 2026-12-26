"""Docker açmadan kurulan, sonucu önceden bilinen koşu ve hakem kayıtları."""

from evalcore.core.comparisons import Comparison, State
from evalcore.core.results import Result

LIMIT = 60
OK, WRONG, BROKEN = (
    {"passed": True, "detail": ""},
    {"passed": False, "detail": "yanlış"},
    {"passed": None, "detail": "test hata verdi"},
)


JUDGE = {
    "agent": "h",
    "model": "m",
    "compare_failed": False,
    "family": "F",
    "related_arms": ["a"],
}


def run(task, repeat, *, arm="a", failure=None, test=OK, rule=OK, seconds=1.0, cost=None):
    record = {
        "failure": failure and {"class": failure, "detail": "neden"},
        "agent_seconds": seconds,
        "timeout_seconds": LIMIT,
        "cost_usd": cost,
    }
    excluded = failure in ("infra", "provider")
    verdicts = None if excluded else {"kural": rule} | ({} if failure else {"test": test})
    return Result(task, arm, repeat, record, ("test",), ("kural",), verdicts)


def ask(winner, cost, reason="neden", failure=None, unseen=()):
    return {
        "answer": winner and {"winner": winner, "reason": reason},
        "failure": failure and {"class": failure, "detail": "yanıt okunamadı"},
        "unseen": {"A": list(unseen), "B": []},
        "cost_usd": cost,
    }


def compare(repeat, first, second, state=State.DECIDED):
    return Comparison("g1", repeat, ("a", "b"), state, (first, second), (first, second))
