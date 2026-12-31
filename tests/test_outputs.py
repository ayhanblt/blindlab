"""Ajan çıktısını okuma. Örnekler, gerçek CLI'ların sahte model sunucusuna verdiği çıktıdan."""

import json
from datetime import UTC, datetime

import pytest

from blindlab.agents.definition import _BUILTIN, find_agent
from blindlab.agents.outputs import Problem, Report, Tokens, read_output
from blindlab.errors import EvalError

CLAUDE_USAGE = {
    "claude-sonnet-5-6": {
        "inputTokens": 100,
        "outputTokens": 7,
        "cacheReadInputTokens": 30,
        "cacheCreationInputTokens": 20,
        "costUSD": 0.0003,
    }
}


def _claude(**changes):
    result = {"type": "result", "is_error": False, "total_cost_usd": 0.0003}
    return result | {"modelUsage": CLAUDE_USAGE} | changes


def _claude_error(text, status, **changes):
    error = {"is_error": True, "terminal_reason": "api_error", "modelUsage": {}}
    return _claude(**error, result=text, api_error_status=status, total_cost_usd=0, **changes)


def _codex_error(message):
    return {"type": "turn.failed", "error": {"message": message}}


def _gemini(status="success", models=("gemini-x",), message=""):
    used = {"total_tokens": 109}
    stats = {"total_tokens": 109, "input_tokens": 100, "output_tokens": 7, "cached": 30}
    return {
        "type": "result",
        "status": status,
        "error": {"type": "Error", "message": message},
        "stats": stats | {"models": {name: used for name in models}},
    }


def _agy(status="SUCCESS", error="", **usage):
    return {"event": "result", "result": {"status": status, "error": error, "usage": usage}}


def _read(output, *events):
    return read_output(output, [json.dumps(event) + "\n" for event in events])


def test_successful_output_of_each_agent():
    assert _read("claude", {"type": "system"}, _claude()) == Report(
        Tokens(input=150, cached_input=30, output=7), 0.0003, ("claude-sonnet-5-6",)
    )
    usage = {"input_tokens": 100, "cached_input_tokens": 30, "output_tokens": 7}
    assert _read("codex", {"type": "turn.completed", "usage": usage}) == Report(Tokens(100, 30, 7))
    assert _read("gemini", _gemini()) == Report(Tokens(100, 30, 9), None, ("gemini-x",))
    usage = {"input_tokens": 70, "cache_read_tokens": 30, "output_tokens": 9, "total_tokens": 79}
    start = {"event": "init", "init": {"model": "gemini-y"}}
    assert _read("agy", start, _agy(**usage)) == Report(Tokens(100, 30, 9), None, ("gemini-y",))


@pytest.mark.parametrize(
    ("output", "event", "problem"),
    [
        ("claude", _claude_error("Failed to authenticate. API Error: 401 x", 401), Problem.LOGIN),
        ("claude", _claude_error("Not logged in", None, api_error="no_credential"), Problem.LOGIN),
        ("claude", _claude_error("You've hit your limit · resets 7pm", 429), Problem.QUOTA),
        ("claude", _claude_error("You're out of extra usage", 429), Problem.QUOTA),
        ("claude", _claude_error("API Error: Request rejected (429)", 429), Problem.TEMPORARY),
        ("claude", _claude_error("API Error: 529 overloaded_error.", 529), Problem.TEMPORARY),
        ("claude", _claude_error("API Error: 404 model: yok", 404), None),
        ("claude", _claude(is_error=True, subtype="error_max_turns"), None),
        ("codex", _codex_error("unexpected status 401 Unauthorized: x"), Problem.LOGIN),
        ("codex", _codex_error("Quota exceeded. Check your plan."), Problem.QUOTA),
        ("codex", _codex_error("You hit your spend cap set in your workspace."), Problem.QUOTA),
        ("codex", _codex_error("To use Codex with your ChatGPT plan, upgrade"), Problem.LOGIN),
        ("codex", _codex_error("retry limit, last status: 429 Too Many"), Problem.TEMPORARY),
        ("codex", _codex_error("The 'yok' model is not supported"), None),
        ("gemini", _gemini("error", (), "[API Error: x UNAUTHENTICATED]"), Problem.LOGIN),
        ("gemini", _gemini("error", (), "[API Error: API key not valid.]"), Problem.LOGIN),
        ("agy", _agy("ERROR", "Error 401, Message: x"), Problem.LOGIN),
        ("agy", _agy("ERROR", "authentication failed or timed out"), Problem.LOGIN),
        ("agy", _agy("ERROR", "Error 500, Message: x"), Problem.TEMPORARY),
        ("agy", _agy("ERROR", "Error 429, Status: RESOURCE_EXHAUSTED"), Problem.QUOTA),
        ("agy", _agy("ERROR", "invalid model selection"), None),
    ],
)
def test_provider_problems_are_recognized(output, event, problem):
    report = _read(output, event)
    assert report.problem is problem
    assert report.tokens is None or problem is None


def test_reset_time_of_a_used_up_limit():
    limit = {"status": "rejected", "resetsAt": 1798486800}
    event = {"type": "rate_limit_event", "rate_limit_info": limit}
    report = _read("claude", event, _claude_error("yeni bir ifade", 429))
    assert (report.problem, report.resets_at.timestamp()) == (Problem.QUOTA, 1798486800)
    message = "You’ve hit your usage limit. Try again at Jan 3rd, 2027 3:05 PM."
    expected = datetime(2027, 1, 3, 15, 5, tzinfo=UTC)
    assert _read("codex", _codex_error(message)).resets_at == expected
    unfinished = _read("codex", {"type": "error", "message": message})
    assert (unfinished.waiting, unfinished.resets_at) == (Problem.QUOTA, expected)


GEMINI_RETRY = (
    'Attempt 1 failed with status 503. Retrying with backoff... _ApiError: {"x"\n'
    "    at y {\n  status: 503\n}\n[STARTUP] Cannot measure phase\n"
)


@pytest.mark.parametrize(
    ("output", "event", "errors", "waiting"),
    [
        ("claude", {"subtype": "api_retry", "error": "x", "error_status": 529}, "", "TEMPORARY"),
        ("claude", {"subtype": "api_retry", "error": "unknown"}, "", "TEMPORARY"),
        ("claude", {"subtype": "api_retry", "error_status": 401, "error": "x"}, "", "LOGIN"),
        ("claude", {"type": "assistant"}, "Attempt to read failed", None),
        ("codex", {"type": "error", "message": "Reconnecting... 2/5 (x)"}, "", "TEMPORARY"),
        ("codex", {"type": "item.started"}, "", None),
        ("agy", {"step_update": {"step_type": "error_message"}}, "", "TEMPORARY"),
        ("agy", {"step_update": {"step_type": "tool"}}, "", None),
        ("gemini", {"type": "tool_result"}, GEMINI_RETRY, "TEMPORARY"),
        ("gemini", {"type": "tool_result"}, "", None),
        ("gemini", {"type": "tool_result"}, GEMINI_RETRY + "Error executing tool x: y\n", None),
    ],
)
def test_unfinished_agent_waiting_for_the_provider(output, event, errors, waiting):
    report = read_output(output, [json.dumps(event)], errors)
    assert (report.waiting and report.waiting.name) == waiting
    assert report.problem is None


def test_recovered_errors_do_not_fail_the_run():
    retry = {"type": "system", "subtype": "api_retry", "error_status": 429}
    assert _read("claude", retry, _claude()).problem is None


@pytest.mark.parametrize("output", ["claude", "codex", "gemini", "agy"])
def test_unexpected_output_is_unknown_and_never_zero(output):
    empty = [
        {"type": "result"},
        {"type": "turn.completed"},
        {"event": "result", "result": {"a": 1}},
    ]
    for lines in ([], ["düz yazı\n"], ["[1]\n", "null\n"], [json.dumps(e) for e in empty]):
        report = read_output(output, lines)
        assert (report.tokens, report.cost_usd, report.models) == (None, None, ())
    assert read_output(output, ['{"type":"init"}\n', '{"type":"res']).cut
    assert read_output(None, ["serbest çıktı"]) == Report()


def test_builtin_agents_load_and_the_experiment_can_replace_them(folder):
    names = {path.stem for path in _BUILTIN.glob("*.toml")}
    assert names == {"claude", "codex", "agy", "gemini"}
    for name in names:
        agent = find_agent(folder.root / "agents", name)
        assert agent.output == name and agent.needs_model
        assert agent.login or agent.credentials
    folder.agent("true", "claude")
    assert find_agent(folder.root / "agents", "claude").command[0] == "sh"


@pytest.mark.parametrize("name", ["../kacak", "/etc/kural", "."])
def test_judge_settings_cannot_be_written_outside_the_home_folder(folder, name):
    folder.agent("true", "hakem", extra=f'[judge_home]\n"{name}" = "x"\n')
    with pytest.raises(EvalError, match="judge_home"):
        find_agent(folder.root / "agents", "hakem")


def test_last_message_of_each_agent_is_kept_for_the_judge():
    message = {"type": "item.completed", "item": {"type": "agent_message", "text": "ilk"}}
    last = {"type": "item.completed", "item": {"type": "agent_message", "text": "son"}}
    said = {"type": "message", "role": "assistant", "content": "so", "delta": True}
    asked = {"type": "message", "role": "user", "content": "istem"}
    assert _read("claude", _claude(result="son")).text == "son"
    assert _read("codex", message, last, {"type": "turn.completed", "usage": {}}).text == "son"
    assert _read("gemini", asked, said, said | {"content": "n"}, _gemini()).text == "son"
    agy = {"event": "result", "result": {"status": "SUCCESS", "response": "son"}}
    assert _read("agy", agy).text == "son"
