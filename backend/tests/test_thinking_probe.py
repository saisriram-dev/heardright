"""The thinking probe, with a pretend Sarvam. Nothing here is a real result."""
import pytest

from app.ai import cache, sarvam, spend
from app.settings import settings
from eval import thinking_probe as probe
from tests.test_ai import FakeSarvam, chat, reply

RIGHT = '{"q1": "C", "q2": "B", "q3": "C"}'
ONE_WRONG = '{"q1": "C", "q2": "A", "q3": "C"}'


def thinking(content, thoughts, finish_reason="stop"):
    return reply(200, {"choices": [{"message": {"content": content, "reasoning_content": thoughts}, "finish_reason": finish_reason}],
                       "usage": {"prompt_tokens": 1000, "completion_tokens": 2000}})


@pytest.fixture
def run(monkeypatch, capsys):
    def go(*replies):
        fake = FakeSarvam(*replies)
        monkeypatch.setattr(sarvam, "make_client", lambda: fake)
        monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
        code = probe.main()
        out = capsys.readouterr().out
        assert "sarvam-secret" not in out
        return code, out, fake.calls
    return go


def rows(out):
    return [line for line in out.splitlines() if line.startswith(("A |", "B |"))]


def test_four_calls_and_what_is_printed(run):
    code, out, sent = run(chat(RIGHT), thinking(f"```json\n{RIGHT}\n```", "hmm" * 10),
                          chat(ONE_WRONG), thinking(None, "x" * 50, "length"))
    assert code == 0 and len(sent) == 4
    start = "finish_reason: stop | completion_tokens: 2000 | reasoning_content length:"
    assert rows(out) == [
        f"A | {start} 0 | JSON fits: yes | right: 3 of 3",
        f"B | {start} 30 | JSON fits: only without the ``` marks | right: 3 of 3",
        f"A | {start} 0 | JSON fits: yes | right: 2 of 3",
        "B | finish_reason: length | completion_tokens: 2000 | reasoning_content length: 50 | JSON fits: no | right: Not measured",
    ]
    assert spend.totals()["rupees"] == pytest.approx(4 * spend.text_cost("sarvam-105b", 1000, 2000))


def test_only_response_format_is_different(run, monkeypatch):
    _, _, sent = run(*[chat(RIGHT)] * 4)
    (path, a), (_, b) = sent[:2]
    assert sent[2:] == sent[:2] and path == "/v1/chat/completions"
    assert a["reasoning_effort"] == sarvam.REASONING_EFFORT and a["max_tokens"] == sarvam.MAX_TOKENS
    assert a.pop("response_format")["json_schema"]["name"] == "ListenerAnswer"
    assert a == b

    fake = FakeSarvam(chat(RIGHT))   # way A is what sarvam.ask really sends
    monkeypatch.setattr(sarvam, "make_client", lambda: fake)
    sarvam.ask(probe.make_prompt(), probe.SHEET)
    assert fake.calls[0] == sent[2]


def test_saved_answers_are_not_used_and_not_written(run):
    key = cache.make_key("sarvam-105b", probe.make_prompt(), None, "ListenerAnswer", 0, effort=sarvam.REASONING_EFFORT)
    cache.save(key, model="sarvam-105b", prompt="", schema_name="ListenerAnswer", vote=0, answer={"q1": "A", "q2": "A", "q3": "A"})
    before = list(cache.CACHE_DIR.iterdir())
    _, out, sent = run(*[chat(RIGHT)] * 4)
    assert len(sent) == 4 and out.count("3 of 3") == 4
    assert list(cache.CACHE_DIR.iterdir()) == before


def test_cache_only_stops_it(run, monkeypatch):
    monkeypatch.setattr(settings, "cache_only", True)
    code, out, sent = run()
    assert code == 1 and not sent and "CACHE_ONLY=1" in out


def test_the_budget_is_checked_before_each_call(run, monkeypatch):
    most = spend.text_cost("sarvam-105b", len(probe.make_prompt().encode()), sarvam.MAX_TOKENS)
    monkeypatch.setattr(settings, "sarvam_budget_rupees", most + 0.01)   # enough for the first call only
    code, out, sent = run(*[chat(RIGHT)] * 4)
    assert code == 1 and len(sent) == 1 and "Stopped before calling Sarvam" in out


def test_a_busy_service_is_not_asked_again(run, waits):
    code, out, sent = run(reply(429, {"error": "busy, key sarvam-secret"}))
    assert code == 1 and len(sent) == 1 and not waits and "Sarvam limit reached" in out
