"""pages.py, planted_mistakes.py and repeat.py with pretend AI. Nothing here is a real result."""
import json
from types import SimpleNamespace

import pytest

from app import stats
from app.ai import cache, calls, gemini, sarvam
from app.models import Block, Source
from app.pipeline import run
from eval import pages, planted_mistakes, repeat
from tests.fakes import PAGE_PICTURE, PAGES, FakeAI

KINDS = planted_mistakes.KINDS


class Fake(FakeAI):
    """Also answers the simple yes-or-no check. covering = a printed question lies on the figure."""
    simple, covering = "yes", False

    def post(self, path, json):
        prompt = json["messages"][0]["content"]
        if "Is this description good?" not in prompt or self.text_stops_at == len(self.text):
            return super().post(path, json)
        self.text.append(("DescriptionCheck", prompt))
        return SimpleNamespace(status_code=200, json=lambda: {
            "usage": {"prompt_tokens": 1, "completion_tokens": 1},
            "choices": [{"message": {"content": f'{{"good": "{self.simple}"}}'}}]})

    def _ReaderAnswer(self, prompt):
        answer = super()._ReaderAnswer(prompt)
        if self.covering:
            answer["blocks"].append({"type": "question", "text": "1?", "en": "1?", "box_2d": [220, 150, 660, 850]})
        return answer


@pytest.fixture
def ai(monkeypatch, tmp_path):
    fake = Fake("te")
    monkeypatch.setattr(gemini, "make_client", lambda: fake)
    monkeypatch.setattr(sarvam, "make_client", lambda: fake)
    for module in (pages, repeat):
        monkeypatch.setattr(module, "book_page", lambda path, page: PAGE_PICTURE)
    monkeypatch.setattr(planted_mistakes, "FILE", tmp_path / "planted_mistakes.json")
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
    return fake


@pytest.fixture
def command(monkeypatch, capsys):
    def go(module, *words, typed="go"):
        monkeypatch.setattr("builtins.input", lambda question: typed)
        monkeypatch.setattr("sys.argv", ["script", *map(str, words)])
        calls.reset()
        code = module.main()
        return code, capsys.readouterr().out
    return go


def choose(monkeypatch, te=(83,), hi=()):
    book = lambda numbers: {"pages": list(numbers), "traps": {"86": "Two lines have no names."}}
    monkeypatch.setattr(pages, "CHOSEN", {"te": book(te), "hi": book(hi)})


def result(name):
    return json.loads((stats.RESULTS_DIR / name).read_text(encoding="utf-8"))


def used(ai):
    return len(ai.eyes), len(ai.text)


# pages.py

def test_a_page_is_scored_saved_and_never_done_twice(ai, command):
    code, shown = command(pages, "--book", "te", "--page", 82)
    assert code == 0 and "| Telugu | 82 | 10 of 10 | 10 | 100 |" in shown and "| Telugu | 81 | Not measured yet |" in shown
    assert used(ai) == (4, 9) and ai.voice == []
    saved = result("te-82.json")
    assert saved["state"] == "scored" and saved["date"] and saved["models"] == {
        "eyes": "eyes-model", "listener": "sarvam-105b", "thinking": "medium"}
    assert len(saved["answers"]) == 13 and saved["steps"]["first_after"]["q2"]["passed"]
    assert result("pages.json") == {"pages": [{"page": 82, "language": "te", "before": 10, "after": 100}]}
    assert (stats.read_stats().pages_tested, stats.read_stats().avg_after) == (1, 100)
    _, shown = command(pages, "--book", "te", "--page", 82)
    assert "already finished" in shown and used(ai) == (4, 9)


def test_the_one_retry_is_the_same_as_in_the_real_run(ai, command):
    ai.first = "weak"
    _, shown = command(pages, "--book", "te", "--page", 82)
    assert used(ai) == (5, 12) and "| 82 | 10 of 10 | 10 | 100 |" in shown


def test_languages_are_never_mixed(ai, command):
    command(pages, "--book", "te", "--page", 82)
    ai.words = PAGES["hi"]
    command(pages, "--book", "hi", "--page", 159)
    assert [page["language"] for page in result("pages.json")["pages"]] == ["te"]
    assert [page["page"] for page in result("pages_hi.json")["pages"]] == [159]


@pytest.mark.parametrize("setting, why, most", [("same_fact", "exam too weak", (5, 6)), ("covering", "lies on top of figure", (1, 0))])
def test_a_page_that_cannot_be_scored_is_saved_with_the_reason(ai, command, setting, why, most):
    setattr(ai, setting, True)
    code, shown = command(pages, "--book", "te", "--page", 82)
    saved = result("te-82.json")
    assert code == 0 and saved["state"] == "not scored" and why in saved["why"] and why in shown
    assert used(ai) == most and saved["scores"] is None and result("pages.json") == {"pages": []}
    command(pages, "--book", "te", "--page", 82)
    assert used(ai) == most


@pytest.mark.parametrize("stop", [dict(eyes_stop_at=at) for at in range(4)] + [dict(text_stops_at=at) for at in range(9)])
def test_a_stopped_page_carries_on_without_paying_again(ai, command, monkeypatch, stop):
    for name, at in stop.items():
        setattr(ai, name, at)
    code, shown = command(pages, "--book", "te", "--page", 82)
    assert code == 1 and "PROBLEM" in shown and result("te-82.json")["state"] == "not finished"
    ai.eyes_stop_at = ai.text_stops_at = None
    monkeypatch.setattr(gemini, "_eyes_back_at", None)  # a new terminal does not remember the daily limit
    code, _ = command(pages, "--book", "te", "--page", 82)
    assert code == 0 and used(ai) == (4, 9) and len(result("te-82.json")["answers"]) == 13


def test_nothing_is_called_without_go_or_for_a_page_that_was_not_chosen(ai, command):
    _, shown = command(pages, "--book", "te", "--page", 82, typed="no")
    assert '"eyes" (eyes-model): 11' in shown and "Sarvam text (sarvam-105b): 15" in shown and "No AI was called" in shown
    with pytest.raises(SystemExit):
        command(pages, "--book", "te", "--page", 84)
    assert used(ai) == (0, 0)


def test_two_models_never_stand_in_one_table(ai, command, monkeypatch):
    command(pages, "--book", "te", "--page", 83)
    before = used(ai)
    monkeypatch.setattr(pages.settings, "gemini_eyes_model", "other-model")
    for shown in (command(pages, "--book", "te", "--page", 82)[1], command(repeat)[1]):
        assert "te-83 was made with other models" in shown and "eyes: eyes-model, now other-model" in shown
    assert used(ai) == before


def test_a_page_in_another_terminal_is_left_alone(ai, command):
    with pages.locked("te-82"):
        code, shown = command(pages, "--book", "te", "--page", 82)
    assert code == 1 and "Another terminal is already working on te-82" in shown and used(ai) == (0, 0)


def test_finished_reports_are_taken_over_without_any_ai(ai, command, monkeypatch):
    choose(monkeypatch)
    for id, page, sample in (("fake-te", 83, False), ("fake-sample", 83, True), ("fake-other", 84, False)):
        run.run_page(PAGE_PICTURE, id=id, language="te", class_level=8, source=Source(title="Pretend", page=page), is_sample=sample)
    before = used(ai)
    code, shown = command(pages, "--from-reports")
    assert code == 0 and "te-83: taken from fake-te." in shown and "| 83 | 10 of 10 | 10 | 100 |" in shown
    assert used(ai) == before and result("te-83.json")["report"] == "fake-te" and len(result("pages.json")["pages"]) == 1
    (stats.RESULTS_DIR / "te-83.json").unlink()
    for file in cache.CACHE_DIR.glob("*.json"):
        file.unlink()
    code, shown = command(pages, "--from-reports")
    assert code == 1 and "PROBLEM, not added" in shown and used(ai) == before and result("pages.json") == {"pages": []}


def test_the_trap_page_shows_what_was_dropped(ai, command, monkeypatch):
    choose(monkeypatch, te=(86,))
    real = ai._SightedCheckerAnswer
    ai._SightedCheckerAnswer = lambda prompt: {id: found | ({"answer": "unclear"} if id == "q4" else {}) for id, found in real(prompt).items()}
    _, shown = command(pages, "--book", "te", "--page", 86)
    assert "TRAP PAGE: Two lines have no names. Dropped as unclear: 1." in shown
    assert "q4 dropped, unclear: SECRETASK-en4" in shown and "q5 KEPT" in shown


# planted_mistakes.py

def plant(ai, command, monkeypatch, te=(83,), hi=()):
    """Scores the pages and writes the mistakes. "weak" = two questions fail now, "harmless" = nothing changes."""
    choose(monkeypatch, te, hi)
    for language, numbers in (("te", te), ("hi", hi)):
        for page in numbers:
            ai.words = PAGES[language]
            command(pages, "--book", language, "--page", page)
    code, shown = command(planted_mistakes, "--prepare")
    assert code == 0, shown
    made = json.loads(planted_mistakes.FILE.read_text(encoding="utf-8"))
    for lesson in made["lessons"]:
        words = PAGES[lesson["lesson"][:2]]
        for kind, text in zip(KINDS, (words["weak"], words["weak"] + "!", words["good"] + " harmless")):
            lesson["mistakes"][kind] = {"text": text, "what": f"WHAT {kind}"}
    planted_mistakes.FILE.write_text(json.dumps(made), encoding="utf-8")
    ai.eyes.clear(), ai.text.clear()
    return made["lessons"], shown


def test_the_three_checks_are_compared(ai, command, monkeypatch):
    _, shown = plant(ai, command, monkeypatch)
    assert "Only 1 lessons" in shown
    assert "SECRET" not in planted_mistakes.FILE.read_text(encoding="utf-8")  # whoever writes the mistakes never sees the exam
    code, shown = command(planted_mistakes, "--report", 83)
    assert code == 0 and "Sarvam text (sarvam-105b): 12" in shown
    assert "| All | 0 of 3 | 0 of 3 | 2 of 3 |" in shown and "| te-83 | number | WHAT number | missed | missed | caught | q3, q4 |" in shown
    assert used(ai) == (0, 12)
    assert result("planted.json") == {"planted": 3, "caught": 2}
    assert (stats.read_stats().planted_mistakes, stats.read_stats().planted_caught) == (3, 2)
    saved = result("planted/te-83-number.json")
    assert saved["failed"] == saved["about_figure"] == ["q3", "q4"] and len(saved["answers"]) == 4 and saved["date"]
    assert command(planted_mistakes)[0] == 0 and used(ai) == (0, 12)


def test_the_simple_check_gets_the_words_but_not_the_exam(ai, command, monkeypatch):
    plant(ai, command, monkeypatch)
    ai.simple = "no"
    _, shown = command(planted_mistakes)
    assert "| All | 0 of 3 | 3 of 3 | 2 of 3 |" in shown
    prompt = next(prompt for job, prompt in ai.text if job == "DescriptionCheck")
    assert PAGES["te"]["text"] in prompt and PAGES["te"]["weak"] in prompt
    assert "SECRET" not in prompt and PAGES["te"]["figure"] not in prompt


@pytest.mark.parametrize("stop_at", [0, 2, 3, 5, 11])
def test_stopped_mistakes_carry_on(ai, command, monkeypatch, stop_at):
    plant(ai, command, monkeypatch)
    ai.text_stops_at = stop_at
    code, _ = command(planted_mistakes)
    assert code == 1 and stats.read_stats().planted_mistakes == (stop_at // 4 or None)
    ai.text_stops_at = None
    assert command(planted_mistakes)[0] == 0 and used(ai) == (0, 12) and result("planted.json")["planted"] == 3


def test_lessons_come_in_page_order_with_the_main_book_first(ai, command, monkeypatch):
    lessons, _ = plant(ai, command, monkeypatch, te=(83, 85), hi=(157,))
    assert [lesson["lesson"] for lesson in lessons] == ["te-83", "te-85", "hi-157"]
    assert command(planted_mistakes, "--prepare")[0] == 1  # never written over


def test_prepare_waits_for_all_pages_and_empty_mistakes_are_refused(ai, command, monkeypatch):
    choose(monkeypatch, te=(83, 85))
    command(pages, "--book", "te", "--page", 83)
    code, shown = command(planted_mistakes, "--prepare")
    assert code == 1 and "not finished yet: te-85" in shown and not planted_mistakes.FILE.exists()
    command(pages, "--book", "te", "--page", 85)
    command(planted_mistakes, "--prepare")
    before = used(ai)
    code, shown = command(planted_mistakes)
    assert code == 1 and "needs 3 different wrong descriptions" in shown and used(ai) == before


def test_the_main_graph_is_the_biggest_graph():
    def figure(id, name, size):
        return Block(id=id, type="figure", order=1, box=(0, 0, size, size), content={"text": "a", "en": name})
    blocks = [figure("b1", "distance-time graph", 0.3), figure("b2", "speed-time Graph", 0.4), figure("b3", "photograph", 0.9)]
    assert planted_mistakes.main_graph(blocks).id == "b2"
    assert planted_mistakes.main_graph(blocks[2:]).id == "b3"


# repeat.py

def test_five_runs_from_nothing_kept_apart(ai, command):
    command(pages, "--book", "te", "--page", 83)
    usual = {file.name for file in cache.CACHE_DIR.iterdir()}
    ai.eyes.clear(), ai.text.clear()
    code, shown = command(repeat)
    assert code == 0 and '"eyes" (eyes-model): 55' in shown and "Sarvam text (sarvam-105b): 75" in shown
    assert used(ai) == (20, 45)  # the saved answers of page 83 were not used
    assert shown.count("| 10 of 10 | 10 | 100 |") == 5 and "After: lowest 100, highest 100, from 5 scored runs" in shown
    assert {file.name for file in cache.CACHE_DIR.iterdir()} == usual
    assert len(result("repeat/run-5/te-83.json")["answers"]) == 13 and len(result("pages.json")["pages"]) == 1
    assert command(repeat)[0] == 0 and used(ai) == (20, 45)


def test_a_stopped_repeat_carries_on_with_its_own_answers(ai, command):
    ai.text_stops_at = 13
    code, shown = command(repeat)
    assert code == 1 and "Lowest and highest: Not measured yet" in shown
    ai.text_stops_at = None
    with pages.locked("repeat-3"):  # another terminal is doing run 3
        _, shown = command(repeat)
    assert "already working on repeat-3" in shown and shown.count("| 10 of 10 | 10 | 100 |") == 4 and used(ai) == (16, 36)
    assert command(repeat)[0] == 0 and used(ai) == (20, 45)
