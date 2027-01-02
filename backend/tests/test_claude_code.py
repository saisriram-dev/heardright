"""EYES_PROVIDER=claude_code, with the pretend claude command of fake_claude.py. No real AI is called."""
import hashlib
import json
import sys
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.ai import cache, calls, claude_code, eyes, gemini
from app.ai.common import AIError, EyesUnavailable
from app.main import app
from app.pipeline import describe, run
from app.settings import REPO_DIR, Settings, settings
from eval import kill_test
from tests.fakes import PAGE_PICTURE, PAGES
from tests.test_ai import Pick
from tests.test_listen import block, page_picture
from tests.test_run import details, go, use  # noqa: F401

REAL_COMMAND = claude_code.command  # conftest.py replaces it in every test
GOOD, BAD = {"answer": {"choice": 2}}, {"answer": {"choice": "banana"}}
OVERLOADED = {"error": "server_error", "status": 529, "says": "API Error: 529 Overloaded sk-ant-secret123"}
CLOSE_UP = b"\x89PNG close-up"


class FakeClaude:
    def __init__(self, home):
        self.home = home
        self.plan()

    def plan(self, *do, language="te"):
        (self.home / "plan.json").write_text(json.dumps({"do": do, "language": language}), encoding="utf-8")

    @property
    def calls(self):
        files = sorted(self.home.glob("call-*.json"), key=lambda file: int(file.stem[5:]))
        return [json.loads(file.read_text(encoding="utf-8")) for file in files]

    def pictures(self, number):
        return [file.read_bytes() for file in sorted((self.home / f"pictures-{number}").iterdir())]

    @property
    def jobs(self):
        return [call["job"] for call in self.calls]


@pytest.fixture
def claude(monkeypatch, tmp_path):
    home = tmp_path / "fake-claude"
    home.mkdir()
    monkeypatch.setenv("HEARDRIGHT_FAKE_CLAUDE", str(home))
    monkeypatch.setattr(claude_code, "command", lambda: [sys.executable, str(Path(__file__).with_name("fake_claude.py"))])
    monkeypatch.setattr(settings, "eyes_provider", "claude_code")
    return FakeClaude(home)


def ask(prompt="Q", close_up=None):
    return eyes.ask(prompt, PAGE_PICTURE, schema=Pick, close_up=close_up)


def saved():
    return [json.loads(file.read_text(encoding="utf-8")) for file in cache.CACHE_DIR.glob("*.json")]


# What one call gets

def test_every_call_is_a_new_session_that_has_only_its_pictures(claude, monkeypatch):
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "ANTHROPIC_BASE_URL", "CLAUDE_CODE_USE_BEDROCK", "CLAUDECODE",
                 "GEMINI_API_KEY", "SARVAM_API_KEY", "ADMIN_KEY", "DATABASE_URL"):
        monkeypatch.setenv(name, "SECRET-VALUE")
    claude.plan(GOOD, GOOD)
    words = 'తెలుగు "quotes" %PATH% & @notes.md\n/second line'
    ask(words, CLOSE_UP), ask("Q2")
    first, second = claude.calls
    assert first["prompt"] == words  # our prompt arrives unchanged
    assert list(first["files"]) == ["picture-1.png", "picture-2.png"] and list(second["files"]) == ["picture-1.png"]
    assert claude.pictures(0) == [PAGE_PICTURE, CLOSE_UP] and claude.pictures(1) == [PAGE_PICTURE]
    assert first["folder"] != second["folder"]
    for call in (first, second):
        folder, options = Path(call["folder"]), call["options"]
        assert not folder.exists() and REPO_DIR not in folder.parents
        assert "SECRET-VALUE" not in call["environment"].values()
        assert claude_code.SWITCHES.items() <= call["environment"].items()
        assert options[0] == "-p" and not {"-c", "--continue", "-r", "--resume", "--add-dir", "--mcp-config", "--fallback-model",
                                           "--settings", "--dangerously-skip-permissions"} & set(options)
        for name, value in (("--tools", "Read"), ("--disallowedTools", "mcp__*"), ("--permission-mode", "dontAsk"),
                            ("--model", claude_code.MODEL), ("--output-format", "stream-json")):
            assert options[options.index(name) + 1] == value and options.count(name) == 1
        assert {"--restricted", "--safe-mode", "--strict-mcp-config", "--disable-slash-commands", "--no-session-persistence"} <= set(options)
        assert json.loads(options[options.index("--json-schema") + 1]) == Pick.model_json_schema()
        system = options[options.index("--system-prompt") + 1]
        assert all(str(folder / name) in system for name in call["files"])


def test_answers_are_saved_under_the_real_name_and_used_again(claude):
    claude.plan(GOOD)
    assert ask() == ask() == Pick(choice=2)
    record, = saved()
    assert record["model"] == claude_code.MODEL and len(claude.calls) == 1
    assert calls.requests == {claude_code.MODEL: 1}
    assert calls.answers == [("Pick", claude_code.MODEL, False), ("Pick", claude_code.MODEL, True)]


def test_a_saved_gemini_answer_is_never_used_for_claude(claude):
    key = cache.make_key("eyes-model", "Q", PAGE_PICTURE, "Pick", 0)
    cache.save(key, model="eyes-model", prompt="Q", schema_name="Pick", vote=0, answer={"choice": 1})
    claude.plan(GOOD)
    assert ask().choice == 2 and len(claude.calls) == 1


def test_the_model_is_one_fixed_full_name():
    assert claude_code.MODEL.count("-") >= 3 and claude_code.MODEL.startswith("claude-")


# Answers that may not be used

@pytest.mark.parametrize("do, words", [
    ({"opens": 1}, "without opening every picture"),
    ({"opens": 0}, "without opening every picture"),
    ({"also": "Read"}, "something other than the pictures"),
    ({"also": "WebSearch"}, "something other than the pictures"),
    ({"model": "claude-haiku-5-5"}, "Another model answered"),
    ({"crash": "error: unknown option sk-ant-secret123"}, "stopped without an answer: error: unknown option"),
])
def test_an_answer_we_cannot_trust_is_not_saved(claude, do, words):
    claude.plan({**GOOD, **do})
    with pytest.raises(AIError, match=words) as caught:
        ask(close_up=CLOSE_UP)
    assert saved() == [] and len(claude.calls) == 1 and "secret123" not in str(caught.value)


def test_a_refused_look_at_another_file_does_no_harm(claude):
    claude.plan({**GOOD, "also": "Read", "refused": True})
    assert ask() == Pick(choice=2)


# Limits

@pytest.mark.parametrize("do, sent, words", [
    ([OVERLOADED] * 9, 3, r"too busy right now \(529: API Error: 529 Overloaded \*\*\*\*\)"),
    ([BAD] * 9, 2, "answered twice in the wrong shape"),
    ([{"answer": None}] * 9, 2, "answered twice in the wrong shape"),
    ([OVERLOADED, BAD, OVERLOADED, GOOD], 3, "too busy"),
    ([{"error": "rate_limit", "status": 429, "says": "You've hit your session limit"}] * 9, 1, "limit of your Claude plan: You've hit"),
    ([{"error": "authentication_failed", "says": "Not logged in · Please run /login"}] * 9, 1, "not logged in"),
])
def test_one_call_is_retried_at_most_twice(claude, waits, do, sent, words):
    claude.plan(*do)
    with pytest.raises(AIError, match=words):
        ask()
    assert len(claude.calls) == sent and saved() == []


def test_the_reason_for_a_wrong_shape_is_sent_back(claude):
    claude.plan(BAD, GOOD)
    assert ask() == Pick(choice=2)
    assert "choice: Input should be a valid integer" in claude.calls[1]["prompt"]


def test_no_answer_in_time_is_not_tried_again(claude, monkeypatch, waits):
    def too_slow(*_, **__):
        raise claude_code.subprocess.TimeoutExpired("claude", 1)
    monkeypatch.setattr(claude_code.subprocess, "run", too_slow)
    with pytest.raises(EyesUnavailable, match="no answer in time"):
        ask()
    assert waits == [] and calls.requests[claude_code.MODEL] == 1


def test_a_run_sends_at_most_12(claude, monkeypatch):
    monkeypatch.setattr(claude_code, "_read", lambda *_: '{"choice": 2}')
    monkeypatch.setattr(claude_code.subprocess, "run", lambda *_, **__: claude_code.subprocess.CompletedProcess([], 0, b"", b""))
    with pytest.raises(calls.TooManyRequests, match="at most 12"):
        for number in range(20):
            ask(str(number))
    assert calls.requests[claude_code.MODEL] == 12


def test_cache_only_never_starts_claude(claude, monkeypatch):
    monkeypatch.setattr(settings, "cache_only", True)
    with pytest.raises(cache.NotSaved):
        ask()
    assert claude.calls == []


# Laptop only

def test_the_online_server_refuses_it(claude, monkeypatch):
    monkeypatch.setattr(settings, "render", True)
    with pytest.raises(AIError, match="only on a laptop"):
        ask()
    with pytest.raises(AIError, match="only on a laptop"), TestClient(app):
        pass
    assert claude.calls == []
    monkeypatch.setattr(settings, "eyes_provider", "gemini")
    with TestClient(app) as web:
        assert web.get("/api/health").json()["ok"] is True


def test_gemini_is_the_default_and_other_names_are_refused(monkeypatch):
    monkeypatch.delenv("EYES_PROVIDER", raising=False)
    assert Settings(_env_file=None).eyes_provider == "gemini"
    with pytest.raises(ValidationError):
        Settings(_env_file=None, eyes_provider="openai")


def test_a_missing_or_wrong_command_is_said_in_plain_words(monkeypatch):
    for found, words in ((None, "was not found"), (r"C:\npm\claude.CMD", "npm version")):
        monkeypatch.setattr(claude_code.shutil, "which", lambda name: found)
        with pytest.raises(AIError, match=words):
            REAL_COMMAND()


# Who may see what

@pytest.mark.parametrize("language", PAGES)
def test_the_exam_never_reaches_the_describer_and_no_picture_reaches_the_listener(claude, use, language):
    """Rules 1 and 2 with claude_code. Never delete this test."""
    claude.plan(language=language)
    ai = use(language)
    done = go(language)
    assert done.state == "done" and ai.eyes == []  # Gemini was never asked
    assert claude.jobs == ["ReaderAnswer", "ExaminerAnswer", "SightedCheckerAnswer", "DescriberAnswer"]

    describer = claude.calls[3]
    everything = json.dumps([describer["prompt"], describer["options"]], ensure_ascii=False)
    for secret in ("SECRET", "WRONG", "q1", "q3", "Right", "answer key", '"about"'):
        assert secret not in everything, secret
    page, close_up = claude.pictures(3)
    assert page == PAGE_PICTURE != close_up

    pictures = {digest for call in claude.calls for digest in call["files"].values()}
    assert hashlib.sha256(PAGE_PICTURE).hexdigest() in pictures
    assert {job for job, _ in ai.text} == {"GuesserAnswer", "ListenerAnswer"}  # both stay with Sarvam, which takes only text
    for job, prompt in ai.text:
        assert type(prompt) is str
        for secret in ("picture-", "heardright-eyes", "base64", "PNG", "box", "SECRETASK-en", "A good pretend description", *pictures):
            assert secret not in prompt, (job, secret)


def test_the_describer_never_sees_a_printed_question(claude):
    """Rule 2 with claude_code, for the pictures and the retry too. Never delete this test."""
    claude.plan(*[{"answer": {"text": "one two three", "en": "en"}}] * 2)
    blocks = [block(1, "question", box=(0, .5, 1, 1)), block(2, "figure", box=(0, 0, 1, .5)), block(3, box=(0, .9, 1, 1))]
    first, = describe.describe_figures(page_picture(), blocks, "te", 8)
    describe.describe_again(page_picture(), blocks, "te", 8, first, {"number", "shape"})
    assert len(claude.calls) == 2
    for number, call in enumerate(claude.calls):
        assert "english2" in call["prompt"] and "words3" in call["prompt"]
        assert "words1" not in json.dumps(call) and "english1" not in json.dumps(call)
        page, close_up = map(pymupdf.Pixmap, claude.pictures(number))
        assert page.pixel(50, 75) == (255, 255, 255) and page.pixel(50, 25) == (0, 0, 0)
        assert close_up.pixel(50, 50) == (0, 0, 0)


# Reports and the kill test

def test_one_report_never_mixes_gemini_and_claude(claude, use, monkeypatch):
    monkeypatch.setattr(settings, "eyes_provider", "gemini")
    ai = use(eyes_stop_at=3)
    assert go().state == "failed" and len(ai.eyes) == 3  # Gemini did everything but the Describer
    monkeypatch.setattr(settings, "eyes_provider", "claude_code")
    assert go().state == "done"
    assert claude.jobs == ["ReaderAnswer", "ExaminerAnswer", "SightedCheckerAnswer", "DescriberAnswer"] and len(ai.eyes) == 3
    assert run.load_report("fake-te").models_used["eyes"] == claude_code.MODEL
    monkeypatch.setattr(settings, "eyes_provider", "gemini")
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    ai.eyes_stop_at = None
    assert go().state == "done" and len(claude.calls) == 4  # back to Gemini: nothing of Claude is used
    assert run.load_report("fake-te").models_used["eyes"] == "eyes-model"


def test_a_busy_claude_never_falls_back_to_gemini(claude, use, waits):
    claude.plan(*[OVERLOADED] * 3)
    ai = use()
    done = go()
    assert done.state == "failed" and "529" in done.error and "No other model was used" in done.error
    assert ai.eyes == [] and "read_page" in details(done)


def test_the_kill_test_shows_the_calls_and_waits_for_go(claude, use, monkeypatch, capsys):
    ai = use()
    monkeypatch.setattr(kill_test, "book_page", lambda path, page: PAGE_PICTURE)
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
    monkeypatch.setattr("sys.argv", ["kill_test", "--book", "te", "--pages", "83"])
    monkeypatch.setattr("builtins.input", lambda question: "no")
    assert kill_test.main() == 0
    shown = capsys.readouterr().out
    assert f'"Eyes" calls this run needs ({claude_code.MODEL})' in shown and "page 83: 4 to 6" in shown
    assert "If Claude is busy" in shown and "stops at 12 calls" in shown and "No AI was called" in shown
    assert claude.calls == [] and ai.text == []
    monkeypatch.setattr("builtins.input", lambda question: "go")
    assert kill_test.main() == 0
    shown = capsys.readouterr().out
    assert "| 83 | 10 of 10 | 10 | 100 | +90 |" in shown and f'"Eyes" calls used ({claude_code.MODEL}): 4' in shown
    assert len(claude.calls) == 4 and ai.eyes == []
