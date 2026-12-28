"""Docker'ın yerine geçen koşucunun döndürdüğü sonuçlar. Koşucunun kendisi `conftest.py` içinde."""

import json

from blindlab.runner import jobs


def outcome(**changes):
    values = {
        "exit_code": 0,
        "timed_out": False,
        "out_of_memory": False,
        "output_cut": False,
        "errors_last": False,
        "started_at": "2026-01-01T00:00:00+00:00",
        "finished_at": "2026-01-01T00:00:01+00:00",
        "seconds": 1.0,
        "delivery": {},
        "skipped": [],
    }
    return jobs.Outcome(**(values | changes))


def failed_turn(message):
    said = json.dumps({"type": "turn.failed", "error": {"message": message}})
    return said, outcome(exit_code=1)
