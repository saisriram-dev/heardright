import base64
import inspect
import io
import json
import re
import threading
import wave
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from typing import Literal

import pytest
from pydantic import BaseModel, SecretStr, create_model

from app import db
from app.ai import cache, claude_code, gemini, sarvam, speech, spend
from app.ai.common import AIError
from app.ai.languages import LANGUAGES, Language
from app.ai.smoke import red_square
from app.settings import settings


class Pick(BaseModel):
    choice: int


GOOD, BAD = '{"choice": 2}', '{"choice": "banana"}'


class GeminiError(Exception):
    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code


class FakeGemini:
    """Gives back the prepared replies in order. An exception in the list is raised."""
    def __init__(self, *replies):
        self.replies, self.calls, self.interactions = list(replies), [], self

    def create(self, **call):
        self.calls.append(call)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(output_text=reply)


class FakeSarvam:
    def __init__(self, *replies):
        self.replies, self.calls = list(replies), []

    def post(self, path, json):
        self.calls.append((path, json))
        return self.replies.pop(0)


def reply(status, body):
    return SimpleNamespace(status_code=status, json=lambda: body, text=json.dumps(body))


def chat(content, finish_reason="stop"):
    return reply(200, {"choices": [{"message": {"content": content}, "finish_reason": finish_reason}],
                       "usage": {"prompt_tokens": 1000, "completion_tokens": 2000}})


def voice(seconds=1):
    data = io.BytesIO()
    with wave.open(data, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(2)
        sound.setframerate(22050)
        sound.writeframes(b"\0\0" * 22050 * seconds)
    return reply(200, {"audios": [base64.b64encode(data.getvalue()).decode()]})


@pytest.fixture
def use_gemini(monkeypatch):
    def use(*replies):
        fake = FakeGemini(*replies)
        monkeypatch.setattr(gemini, "make_client", lambda: fake)
        return fake
    return use


@pytest.fixture
def use_sarvam(monkeypatch):
    def use(*replies):
        fake = FakeSarvam(*replies)
        monkeypatch.setattr(sarvam, "make_client", lambda: fake)
        return fake
    return use


# The Listener never gets an image

def test_sarvam_ask_has_no_image_parameter():
    assert list(inspect.signature(sarvam.ask).parameters) == ["prompt", "schema", "vote"]


def test_sarvam_ask_refuses_anything_but_text():
    with pytest.raises(TypeError, match="plain text only"):
        sarvam.ask([{"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}], Pick)


def test_sarvam_request_is_what_we_agreed(use_sarvam):
    fake = use_sarvam(chat(GOOD))
    assert sarvam.ask("Which one?", Pick) == Pick(choice=2)
    path, sent = fake.calls[0]
    assert path == "/v1/chat/completions"
    assert sent["messages"] == [{"role": "user", "content": "Which one?" + sarvam.json_rule(Pick)}]
    assert sent["reasoning_effort"] == "medium"
    assert sent["max_tokens"] == 20_000
    assert "response_format" not in sent  # it turns thinking off


def test_sarvam_has_ten_minutes_to_think(monkeypatch):
    monkeypatch.undo()  # the real make_client. It opens no connection.
    monkeypatch.setattr(settings, "sarvam_api_key", SecretStr("sarvam-secret"))
    with sarvam.make_client.__wrapped__() as client:
        assert client.timeout.read == 600


def test_the_end_of_the_prompt_comes_from_the_schema():
    sheet = create_model("Sheet", q1=(Literal["A", "B", "E"], ...), q7=(Literal["A", "B", "E"], ...))
    rule = sarvam.json_rule(sheet)
    assert "only a JSON object, one allowed letter for each question, and no other words" in rule
    assert "Allowed letters: A, B, E\n" in rule and '{"q1": "<letter>", "q7": "<letter>"}' in rule
    assert json.loads(sarvam.json_rule(Pick).splitlines()[-1]) == Pick.model_json_schema()


@pytest.mark.parametrize("content", [f"```json\n{GOOD}\n```", f"```\n{GOOD}\n```", f"\n```JSON {GOOD}```\n", f" {GOOD}\n"])
def test_marks_around_the_json_are_fine(use_sarvam, content):
    fake = use_sarvam(chat(content))
    assert sarvam.ask("Q", Pick) == Pick(choice=2)
    assert len(fake.calls) == 1


def test_json_inside_marks_is_still_checked(use_sarvam):
    fake = use_sarvam(chat(f"```json\n{BAD}\n```"), chat(GOOD))
    assert sarvam.ask("Q", Pick) == Pick(choice=2)
    again = fake.calls[1][1]["messages"][0]["content"]
    assert "choice: Input should be a valid integer" in again and again.endswith(sarvam.json_rule(Pick))


def test_gemini_gets_the_image(use_gemini):
    fake = use_gemini(GOOD)
    image = red_square()
    assert gemini.ask("Look", image, schema=Pick) == Pick(choice=2)
    picture = fake.calls[0]["input"][1]
    assert picture["mime_type"] == "image/png"
    assert base64.b64decode(picture["data"]) == image


# Saved answers

def test_same_question_is_asked_once(use_gemini, use_sarvam):
    google, indian = use_gemini(GOOD), use_sarvam(chat(GOOD))
    for _ in range(2):
        gemini.ask("Q", schema=Pick)
        sarvam.ask("Q", Pick)
    assert len(google.calls) == len(indian.calls) == 1


def test_key_changes_with_every_part():
    same = ("m", "p", b"i", "S", 0)
    others = [("m2", "p", b"i", "S", 0), ("m", "p2", b"i", "S", 0), ("m", "p", b"i2", "S", 0),
              ("m", "p", None, "S", 0), ("m", "p", b"i", "S2", 0), ("m", "p", b"i", "S", 1)]
    assert len({cache.make_key(*parts) for parts in [same, *others]}) == 7


def test_a_different_effort_gives_a_different_key(use_sarvam, monkeypatch):
    fake = use_sarvam(chat('{"choice": 1}'), chat(GOOD))
    assert sarvam.ask("Q", Pick).choice == 1
    monkeypatch.setattr(sarvam, "REASONING_EFFORT", "high")
    assert sarvam.ask("Q", Pick).choice == 2
    assert len(fake.calls) == 2
    assert len(list(cache.CACHE_DIR.glob("*.json"))) == 2


def test_an_answer_saved_without_thinking_is_not_reused(use_sarvam):
    """The key is made from the whole prompt that is sent."""
    old_key = cache.make_key("sarvam-105b", "Q", None, "Pick", 0, effort="medium")
    cache.save(old_key, model="sarvam-105b", prompt="Q", schema_name="Pick", vote=0, answer={"choice": 1})
    fake = use_sarvam(chat(GOOD))
    assert sarvam.ask("Q", Pick).choice == 2
    sent = fake.calls[0][1]["messages"][0]["content"]
    assert cache.load(cache.make_key("sarvam-105b", sent, None, "Pick", 0, effort="medium"))["prompt"] == sent
    assert cache.load(old_key)["answer"] == {"choice": 1}  # still there


def test_an_answer_saved_with_the_old_key_is_not_reused(use_sarvam):
    old_key = "d495bff98ffd3f3a50b384249953c13779682e6c080ffe4bfadf73168e1199c8"  # made before effort was in the key
    assert cache.make_key("sarvam-105b", "Q", None, "Pick", 0) == old_key
    cache.save(old_key, model="sarvam-105b", prompt="Q", schema_name="Pick", vote=0, answer={"choice": 1})
    fake = use_sarvam(chat(GOOD))
    assert sarvam.ask("Q", Pick).choice == 2
    assert len(fake.calls) == 1
    assert cache.load(old_key)["answer"] == {"choice": 1}  # still there


# These keys were written down before effort became a part of Sarvam text keys.

@pytest.mark.parametrize("model, close_up, key", [
    ("claude-opus-5-6", None, "d9feb1dff63b331957d4b0703405976d01f8f978d09c70c7b206ddbb490c775d"),
    ("claude-opus-5-6", b"close", "0b1cbe3b64f74949fcaeb01ad8c902c1024a8f9fdddf1a7a50b2a11f3d01c3b6"),
    ("eyes-model", None, "02fafc8f61640780fedaa4dff7da8102857065ff818276fe8d9407f523e1fa3a"),
    ("eyes-model", b"close", "167db2ac76e715681097b37589bcbdd7c0bcd900caccf76992b52a053f2d27cc"),
])
def test_claude_and_gemini_keys_have_not_changed(monkeypatch, model, close_up, key):
    """Each client must find an answer that lies under its old key. No AI is called."""
    cache.save(key, model=model, prompt="Q", schema_name="Pick", vote=0, answer={"choice": 2})
    if model == "eyes-model":
        answer = gemini.ask("Q", b"page", schema=Pick, close_up=close_up)
    else:
        monkeypatch.setattr(claude_code, "MODEL", model)
        answer = claude_code.ask("Q", b"page", schema=Pick, close_up=close_up)
    assert answer == Pick(choice=2)


def test_sound_keys_have_not_changed(monkeypatch):
    monkeypatch.setattr(speech, "_voice_name", lambda language: "speech/te-IN/x")
    assert speech._key("Q", speech.get_language("te")) == "5dd19c9ad23eea4c7bf3be9d0824a12c1caf80bb696e03e9f5464413c26d2ec9"


@pytest.mark.parametrize("call", [
    lambda: gemini.ask("Q", schema=Pick), lambda: sarvam.ask("Q", Pick), lambda: speech.speak("Q", "te")])
def test_cache_only_never_calls_an_ai(monkeypatch, call):
    monkeypatch.setattr(settings, "cache_only", True)
    with pytest.raises(cache.NotSaved, match="CACHE_ONLY=1"):
        call()  # the client in conftest.py fails the test if it is ever used


def test_cache_only_uses_a_saved_answer(monkeypatch, use_sarvam):
    use_sarvam(chat(GOOD))
    sarvam.ask("Q", Pick)
    monkeypatch.setattr(settings, "cache_only", True)
    assert sarvam.ask("Q", Pick) == Pick(choice=2)


def test_saved_answer_is_not_used_after_the_schema_changes(use_sarvam):
    fake = use_sarvam(chat(GOOD), chat('{"number": 7}'))
    sarvam.ask("Q", Pick)

    class Changed(BaseModel):
        number: int
    Changed.__name__ = "Pick"
    assert sarvam.ask("Q", Changed).number == 7
    assert len(fake.calls) == 2


# Limits

def test_429_waits_longer_each_time(use_sarvam, waits):
    use_sarvam(*[reply(429, {})] * 4, chat(GOOD))
    assert sarvam.ask("Q", Pick) == Pick(choice=2)
    assert len(waits) == 4 and waits == sorted(set(waits))


def test_429_gives_up_after_four_retries(use_sarvam, waits):
    fake = use_sarvam(*[reply(429, {})] * 9)
    with pytest.raises(AIError, match="Sarvam limit reached"):
        sarvam.ask("Q", Pick)
    assert len(fake.calls) == 5


OVERLOADED = GeminiError(503, "service_unavailable")
DAY_USED_UP = GeminiError(429, "quotaId: GenerateRequestsPerDayPerProject")


def models_called(fake):
    return [call["model"] for call in fake.calls]


def saved_models():
    return sorted(json.loads(file.read_text(encoding="utf-8"))["model"] for file in cache.CACHE_DIR.glob("*.json"))


def test_503_uses_fast_for_one_call_only(use_gemini, waits, caplog):
    fake = use_gemini(*[OVERLOADED] * 3, GOOD, GOOD)
    gemini.ask("Q1", schema=Pick)
    assert models_called(fake) == ["eyes-model"] * 3 + ["fast-model"]
    assert len(waits) == 2
    assert "Using fast-model for this question" in caplog.text
    gemini.ask("Q2", schema=Pick)
    assert models_called(fake)[4:] == ["eyes-model"]


def test_no_answer_in_time_uses_fast_for_one_call_only(use_gemini, waits):
    class APITimeoutError(Exception):  # the same name as in Google's SDK
        pass

    fake = use_gemini(APITimeoutError("Request timed out."), GOOD, GOOD)
    gemini.ask("Q1", schema=Pick)
    gemini.ask("Q2", schema=Pick)
    assert models_called(fake) == ["eyes-model", "fast-model", "eyes-model"]
    assert waits == []
    assert saved_models() == ["eyes-model", "fast-model"]


def test_daily_limit_uses_fast_until_the_reset(use_gemini, waits, monkeypatch):
    fake = use_gemini(DAY_USED_UP, GOOD, GOOD, GOOD)
    gemini.ask("Q1", schema=Pick)
    gemini.ask("Q2", schema=Pick)
    assert models_called(fake) == ["eyes-model", "fast-model", "fast-model"]
    assert waits == []
    now = datetime.now(timezone.utc)
    assert now < gemini._eyes_back_at <= now + timedelta(days=1)
    monkeypatch.setattr(gemini, "_eyes_back_at", now - timedelta(seconds=1))
    gemini.ask("Q3", schema=Pick)
    assert models_called(fake)[3:] == ["eyes-model"]


@pytest.mark.parametrize("problem", [[OVERLOADED] * 3, [DAY_USED_UP]])
def test_fast_answer_is_never_saved_as_eyes(use_gemini, waits, monkeypatch, problem):
    use_gemini(*problem, '{"choice": 1}', GOOD)
    assert gemini.ask("Q", schema=Pick).choice == 1
    assert saved_models() == ["fast-model"]
    eyes_key, fast_key = (cache.make_key(name, "Q", None, "Pick", 0) for name in ("eyes-model", "fast-model"))
    assert cache.load(eyes_key) is None
    assert cache.load(fast_key)["model"] == "fast-model"
    # Once "eyes" is back, the same question goes to "eyes" and both answers are kept apart.
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    assert gemini.ask("Q", schema=Pick).choice == 2
    assert saved_models() == ["eyes-model", "fast-model"]


def test_saved_fast_answer_is_reused_while_eyes_is_busy(use_gemini, waits, monkeypatch, caplog):
    fake = use_gemini(*[OVERLOADED] * 3, GOOD, *[OVERLOADED] * 3)
    for _ in range(2):
        gemini.ask("Q", schema=Pick)
    assert models_called(fake).count("fast-model") == 1
    monkeypatch.setattr(settings, "cache_only", True)
    caplog.clear()
    assert gemini.ask("Q", schema=Pick) == Pick(choice=2)
    assert "eyes-model has no saved answer. Using fast-model" in caplog.text


def test_it_switches_only_once(use_gemini, waits):
    fake = use_gemini(*[GeminiError(429, "PerDay")] * 5)
    with pytest.raises(AIError, match="Gemini limit reached"):
        gemini.ask("Q", schema=Pick)
    assert len(fake.calls) == 2


def test_402_says_credits_are_finished(use_sarvam):
    fake = use_sarvam(reply(402, {"error": {"code": "insufficient_quota_error"}}))
    with pytest.raises(AIError, match="^Sarvam credits are finished$"):
        sarvam.ask("Q", Pick)
    assert len(fake.calls) == 1


def test_errors_never_show_a_key(use_gemini, use_sarvam):
    use_gemini(GeminiError(400, "bad key gemini-secret"))
    use_sarvam(reply(403, {"error": "bad key sarvam-secret"}))
    for call in (lambda: gemini.ask("Q", schema=Pick), lambda: sarvam.ask("Q", Pick)):
        with pytest.raises(AIError) as caught:
            call()
        assert "secret" not in str(caught.value) and "****" in str(caught.value)


# Answers in the wrong shape

def test_wrong_shape_is_retried_once_with_the_reason(use_gemini):
    fake = use_gemini(BAD, GOOD)
    assert gemini.ask("Q", schema=Pick) == Pick(choice=2)
    assert "choice: Input should be a valid integer" in fake.calls[1]["input"][0]["text"]


def test_wrong_shape_twice_fails_in_plain_words(use_sarvam):
    fake = use_sarvam(chat(BAD), chat(None))
    with pytest.raises(AIError, match="answered twice in the wrong shape"):
        sarvam.ask("Q", Pick)
    assert len(fake.calls) == 2
    assert not cache.CACHE_DIR.exists()
    assert spend.totals()["text_tokens_out"] == 4000  # wrong answers cost money too


@pytest.mark.parametrize("content", [None, '{"choice"', GOOD])
def test_hitting_max_tokens_is_a_clear_error(use_sarvam, content):
    fake = use_sarvam(chat(content, finish_reason="length"))
    with pytest.raises(AIError, match=r"used up all 20000 tokens \(max_tokens\) for Pick"):
        sarvam.ask("Q", Pick)
    assert len(fake.calls) == 1  # not asked again
    assert not cache.CACHE_DIR.exists()
    now = spend.totals()
    assert (now["text_tokens_in"], now["text_tokens_out"]) == (1000, 2000)  # it still cost money
    assert now["rupees"] > 0


# Spending

def test_spending_adds_up(use_sarvam):
    use_sarvam(chat(GOOD), voice())
    sarvam.ask("Q", Pick)
    speech.speak("x" * 100, "te")
    now = spend.totals()
    assert now["voice_characters"] == 100
    assert now["rupees"] == pytest.approx(0.01 + 0.05 + 0.30)
    assert "₹0.36 of ₹220.00" in spend.summary()


def test_budget_stops_before_the_call(use_sarvam):
    fake = use_sarvam()
    spend.add(219.99)
    for call in (lambda: sarvam.ask("Q", Pick), lambda: speech.speak("x" * 100, "te")):
        with pytest.raises(spend.BudgetReached, match="SARVAM_BUDGET_RUPEES"):
            call()
    assert fake.calls == []


def test_the_total_of_the_old_file_is_taken_over_once():
    old = {"text_tokens_in": 7, "text_tokens_out": 8, "voice_characters": 9, "rupees": 1.5}
    spend.OLD_FILE.write_text(json.dumps(old))
    assert spend.totals() == old
    spend.add(2, voice_characters=1)
    assert spend.totals() == {**old, "voice_characters": 10, "rupees": 3.5}
    assert json.loads(spend.OLD_FILE.read_text()) == old


@pytest.mark.parametrize("damaged", ["", "[]", '{"rupees": 1}'])
def test_a_damaged_old_file_never_means_zero(damaged):
    spend.OLD_FILE.write_text(damaged)
    with pytest.raises(AIError, match="damaged"):
        spend.totals()
    assert db.load_spend() is None


def test_no_call_when_the_spending_cannot_be_read(use_sarvam, monkeypatch):
    fake = use_sarvam()

    def broken():
        raise OSError("private address")
    monkeypatch.setattr(db, "load_spend", broken)
    for call in (lambda: sarvam.ask("Q", Pick), lambda: speech.speak("x", "te")):
        with pytest.raises(AIError, match="did not answer") as caught:
            call()
        assert "private" not in str(caught.value)
    assert fake.calls == []


def test_two_runs_at_once_lose_no_spending():
    threads = [threading.Thread(target=lambda: [spend.add(0.5, text_tokens_in=1) for _ in range(10)]) for _ in range(4)]
    [thread.start() for thread in threads], [thread.join() for thread in threads]
    assert (spend.totals()["text_tokens_in"], spend.totals()["rupees"]) == (40, 20)


# Speech

def is_mp3(data: bytes) -> bool:
    """Every MP3 frame starts with 11 bits that are 1."""
    return len(data) > 1 and data[0] == 0xFF and data[1] & 0xE0 == 0xE0


def test_sounds_are_small_mp3_files(use_sarvam):
    use_sarvam(voice(10))
    sound = speech.speak("Q", "te")
    data = sound.path.read_bytes()
    assert sound.path.suffix == ".mp3" and sound.seconds == 10 and is_mp3(data)
    assert 75_000 < len(data) < 90_000  # 64 kilobits a second. As WAV this is 441,000.
    assert speech.speak("Q", "te") == sound  # the second time it is a saved one


def test_split_keeps_every_word_and_cuts_at_sentence_ends():
    text = " ".join(f"वाक्य {n} में 3.5 मीटर है।" for n in range(400)) + "\n" + "long " * 1000
    pieces = speech.split_text(text)
    assert all(len(piece) < 2400 for piece in pieces)
    assert " ".join(pieces).split() == text.split()
    assert pieces[0].endswith("।")


def test_long_text_becomes_one_file(use_sarvam):
    fake = use_sarvam(voice(1), voice(2))
    sound = speech.speak("A short sentence here. " * 150, "te")
    assert len(fake.calls) == 2
    assert is_mp3(sound.path.read_bytes()) and sound.seconds == 3


# Languages

def test_a_new_language_needs_only_one_entry(monkeypatch, use_sarvam):
    made_up = Language(code="zz", english_name="Zedian", own_name="Zed", sarvam_code="zz-IN",
                       picture_word="zpic", lesson_doesnt_say="zno", voice="zara")
    monkeypatch.setitem(LANGUAGES, "zz", made_up)
    fake = use_sarvam(voice())
    assert speech.speak("Zed zed.", "zz").seconds == 1
    sent = fake.calls[0][1]
    assert (sent["language_code"], sent["speaker"]) == ("zz-IN", "zara")
    assert made_up.tested is False


def test_nothing_about_languages_is_written_elsewhere():
    names = "|".join(language.english_name for language in LANGUAGES.values())
    indian_scripts = r"\u0900-\u0963\u0966-\u0DFF"
    about_a_language = re.compile(rf"\b[a-z]{{2}}-IN\b|\b({names})\b|[{indian_scripts}]")
    app = Path(speech.__file__).parents[1]
    for file in app.rglob("*.py"):
        if file.name != "languages.py":
            assert not about_a_language.search(file.read_text(encoding="utf-8")), file


def test_no_language_is_called_tested_without_scores():
    results = Path(speech.__file__).parents[2] / "eval" / "results"
    for language in LANGUAGES.values():
        assert not language.tested or any(results.glob("*")), language.code
