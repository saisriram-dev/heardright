"""The whole run from page to offline lesson, with pretend AI only. Everything is written into pytest's temporary folder."""
import json
import re
from html.parser import HTMLParser

import pytest

from app.ai import cache, calls, gemini, sarvam, speech
from app.models import Report, Run, Source
from app.pipeline import describe, plan, run, work
from eval import kill_test
from tests.fakes import PAGE_PICTURE, PAGES, FakeAI

SOURCE = Source(title="Pretend lesson", credit="HeardRight test", licence="Made for this test", url="", page=7)


@pytest.fixture
def use(monkeypatch):
    def make(language="te", **settings):
        fake = FakeAI(language)
        for name, value in settings.items():
            setattr(fake, name, value)
        monkeypatch.setattr(gemini, "make_client", lambda: fake)
        monkeypatch.setattr(sarvam, "make_client", lambda: fake)
        calls.reset()
        return fake
    return make


def go(language="te", **more) -> Run:
    return run.run_page(PAGE_PICTURE, **{"id": f"fake-{language}", "language": language, "class_level": 8, "source": SOURCE,
                                         "is_sample": True, **more})


def file(language, name):
    return run.REPORTS_DIR / f"fake-{language}" / name


def details(done):
    return {step.name: step.detail for step in done.steps}


def jobs(sent):
    return [job for job, *_ in sent]


# A good page, in two languages

@pytest.mark.parametrize("language", PAGES)
def test_a_good_page_goes_all_the_way(use, language):
    ai = use(language)
    done = go(language)
    assert done.state == "done" and done.report_id == f"fake-{language}" and done.error is None
    assert [step.state for step in done.steps] == ["done"] * 7
    assert details(done) == {
        "read_page": "Read the page: 3 blocks, 1 of them a figure.",
        "write_exam": "Wrote 10 questions.",
        "check_exam": "Kept 10 of 10 questions. Dropped none.",
        "listen_before": "Without descriptions, the Listener got 1 of 10 questions right.",
        "describe": "Described 1 figure.",
        "listen_after": "With descriptions, the Listener got 10 of 10 questions right.",
        "speak": "Made audio of the lesson before and after.",
    }
    report = Report.model_validate_json(file(language, "report.json").read_text(encoding="utf-8"))
    assert report.is_sample and report.language == language
    assert (report.scores.before, report.scores.after) == (10, 100)
    fix, = report.fixes
    assert (fix.description.text, fix.tries, fix.state) == (PAGES[language]["good"], 1, "proposed")
    for heard in (report.heard_before, report.heard_after):
        assert heard.seconds == 1 and (speech.AUDIO_DIR / heard.audio_url.rsplit("/", 1)[1]).exists()
    assert PAGES[language]["good"] in ai.voice[1] and PAGES[language]["good"] not in ai.voice[0]
    assert jobs(ai.eyes) == ["ReaderAnswer", "ExaminerAnswer", "SightedCheckerAnswer", "DescriberAnswer"]
    assert Run.model_validate_json(file(language, "run.json").read_text(encoding="utf-8")) == done


def test_the_run_is_saved_after_every_change(use, monkeypatch):
    use()
    seen, save = [], run._save_run

    def note(folder, now):
        save(folder, now)
        seen.append([step["state"] for step in json.loads((folder / "run.json").read_text(encoding="utf-8"))["steps"]])
    monkeypatch.setattr(run, "_save_run", note)
    go()
    for place in range(7):
        assert ["done"] * place + ["running"] + ["waiting"] * (6 - place) in seen


# The Describer

@pytest.mark.parametrize("first", ["good", "weak"])
def test_the_exam_never_reaches_the_describer(use, first):
    """Rule 2, for the whole run and for the retry too. Never delete this test."""
    ai = use(first=first)
    go()
    sent = [(prompt, pictures) for job, prompt, pictures in ai.eyes if job == "DescriberAnswer"]
    assert len(sent) == (1 if first == "good" else 2)
    for prompt, pictures in sent:
        for secret in ("SECRET", "WRONG", "q1", "q3", "q4", "Right", "answer key", "option"):
            assert secret not in prompt, secret
        assert PAGES["te"]["text"] in prompt and "Class 8" in prompt and "Telugu" in prompt
        assert len(pictures) == 2 and pictures[0] == PAGE_PICTURE != pictures[1]  # the page and the close-up


def test_a_weak_description_gets_one_retry(use):
    ai = use(first="weak")
    done = go()
    retry = ai.eyes[-1][1]
    assert describe.MISSING["number"] in retry and describe.MISSING["shape"] not in retry
    report = run.load_report("fake-te")
    assert (report.fixes[0].tries, report.fixes[0].description.text) == (2, PAGES["te"]["good"])
    assert report.scores.after == 100
    assert details(done)["listen_after"] == ("With descriptions, the Listener got 10 of 10 questions right. "
                                             "The first description gave 8, so the Describer tried once more.")


def test_there_is_never_a_third_try_and_a_useless_retry_is_not_used(use):
    ai = use(first="weak", second="weak")
    done = go()
    assert jobs(ai.eyes).count("DescriberAnswer") == 2
    report = run.load_report("fake-te")
    assert report.fixes[0].tries == 2 and report.scores.after == 80
    assert "that did not help" in details(done)["listen_after"]


def test_without_eyes_the_run_stops_and_fast_is_never_used(use):
    ai = use(eyes_stop_at=3)  # the Describer is the fourth call. The fake refuses every model but "eyes"
    done = go()
    assert done.state == "failed" and [step.state for step in done.steps][4] == "failed"
    assert '"eyes" (eyes-model) has used up its daily limit' in done.error and '"fast" model was not used' in done.error
    assert not file("te", "report.json").exists() and ai.voice == []


# When something goes wrong

def test_a_weak_exam_stops_the_run(use):
    ai = use(same_fact=True)
    done = go()
    assert done.state == "failed" and done.report_id is None
    assert done.error.startswith("This page was not scored: exam too weak. Different facts kept: 1")
    assert [step.state for step in done.steps] == ["done", "done", "failed"] + ["waiting"] * 4
    assert "DescriberAnswer" not in jobs(ai.eyes) and set(jobs(ai.text)) == {"GuesserAnswer"} and ai.voice == []
    assert not file("te", "report.json").exists() and not file("te", "lesson.html").exists()
    assert plan.most_calls(work.Work(PAGE_PICTURE, "te", 8)) == (0, 0, 0)


def test_without_a_voice_the_run_still_finishes(use):
    ai = use(voice_broken=True)
    done = go()
    report = run.load_report("fake-te")
    assert done.state == "done" and done.steps[-1].state == "done"
    assert "audio could not be made" in details(done)["speak"]
    for heard in (report.heard_before, report.heard_after):
        assert heard.audio_url is None and heard.seconds is None and heard.content.text
    ai.voice_broken, used = False, len(ai.eyes) + len(ai.text)
    go()  # the same run again only makes the audio
    assert run.load_report("fake-te").heard_after.audio_url and len(ai.eyes) + len(ai.text) == used


def test_a_strange_sound_file_does_not_stop_the_run(use, monkeypatch):
    use()
    monkeypatch.setattr("tests.fakes.beep", lambda: "bm90IGEgc291bmQ=")
    done = go()
    assert done.state == "done" and run.load_report("fake-te").heard_before.audio_url is None


# With one retry this run has 5 "eyes" calls and 12 Sarvam text calls. Stop at each of them once.
EVERY_CALL = [("eyes_stop_at", place) for place in range(5)] + [("text_stops_at", place) for place in range(12)]


@pytest.mark.parametrize("limit, stop_at", EVERY_CALL)
def test_a_run_that_stops_anywhere_carries_on_without_paying_again(use, limit, stop_at, monkeypatch):
    ai = use(first="weak", **{limit: stop_at})
    done = go()
    assert done.state == "failed" and done.error.endswith(run.CARRY_ON)
    assert not file("te", "report.json").exists()
    setattr(ai, limit, None)
    monkeypatch.setattr(gemini, "_eyes_back_at", None)  # the next day
    done = go()
    assert done.state == "done"
    assert (len(ai.eyes), len(ai.text), len(ai.voice)) == (5, 12, 2)


def test_finished_steps_are_kept_even_without_the_saved_answers(use, monkeypatch, tmp_path):
    ai = use(eyes_stop_at=3)
    go()
    ai.eyes_stop_at = None
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "empty")
    assert go().state == "done"
    assert jobs(ai.eyes) == ["ReaderAnswer", "ExaminerAnswer", "SightedCheckerAnswer", "DescriberAnswer"]


def test_steps_of_another_page_are_never_used(use, monkeypatch):
    use(eyes_stop_at=3)
    go()
    assert go("te", class_level=9).state == "failed"
    steps = json.loads(file("te", "steps.json").read_text(encoding="utf-8"))
    assert steps["first_fixes"] is None
    ai = use("hi")
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    assert go("hi", id="fake-te").state == "done" and len(ai.eyes) == 4


def new_rules(monkeypatch):
    monkeypatch.setattr(describe, "PROMPT", describe.PROMPT + "\nA new rule.")
    monkeypatch.setattr(run, "RULES", "new rules")


def test_new_describer_rules_make_new_descriptions_and_keep_the_exam(use, monkeypatch):
    ai = use(first="weak", second="weak")
    go()
    old, used = run.load_report("fake-te"), len(ai.eyes)
    new_rules(monkeypatch)
    ai.first = "good"
    assert go().state == "done"
    new = run.load_report("fake-te")
    assert jobs(ai.eyes[used:]) == ["DescriberAnswer"] and "A new rule." in ai.eyes[-1][1]
    assert [q.model_copy(update={"after": None}) for q in new.exam] == [q.model_copy(update={"after": None}) for q in old.exam]
    assert (old.scores.after, new.scores.after) == (80, 100)
    assert new.fixes[0].description != old.fixes[0].description and new.heard_after.audio_url != old.heard_after.audio_url


def test_a_failed_start_never_brings_old_descriptions_back(use, monkeypatch):
    """A run with the wrong "eyes" model fails at once, and leaves the old steps.json next to a failed run.json."""
    ai = use()
    go()
    monkeypatch.setattr(run.settings, "gemini_eyes_model", "another-model")
    monkeypatch.setattr(run.settings, "cache_only", True)
    assert go().state == "failed"
    monkeypatch.setattr(run.settings, "gemini_eyes_model", "eyes-model")
    monkeypatch.setattr(run.settings, "cache_only", False)
    assert json.loads(file("te", "steps.json").read_text(encoding="utf-8"))["first_fixes"]
    used = len(ai.eyes)
    new_rules(monkeypatch)
    assert go().state == "done" and jobs(ai.eyes[used:]) == ["DescriberAnswer"]


def test_a_new_run_keeps_the_links_to_other_languages(use):
    use()
    go()
    assert run.load_report("fake-te").same_page_in == {}
    path = file("te", "report.json")
    report = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**report, "same_page_in": {"hi": "fake-hi"}}), encoding="utf-8")
    go()
    assert run.load_report("fake-te").same_page_in == {"hi": "fake-hi"}
    go(source=SOURCE.model_copy(update={"page": 8}))  # another page is not the same page in Hindi
    assert run.load_report("fake-te").same_page_in == {}


def test_work_that_a_person_approved_is_never_written_over(use):
    ai = use()
    go()
    path = file("te", "report.json")
    path.write_text(path.read_text(encoding="utf-8").replace('"proposed"', '"approved"'), encoding="utf-8")
    used = len(ai.eyes)
    with pytest.raises(run.Stopped, match="already approved"):
        go()
    assert len(ai.eyes) == used and '"approved"' in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("bad", ["../evil", "A", "", "a/b"])
def test_an_id_can_never_leave_the_folder(use, bad):
    use()
    with pytest.raises(run.Stopped, match="small letters"):
        go(id=bad)


# Shared with the kill test

@pytest.mark.parametrize("kill_test_first", [True, False])
def test_the_kill_test_and_the_run_pay_for_one_description(use, kill_test_first):
    ai = use(first="weak")
    level = kill_test.get_book("te").class_level
    steps = [lambda: kill_test.run_page(PAGE_PICTURE, 83, "te"), lambda: go(class_level=level)]
    result = [step() for step in (steps if kill_test_first else reversed(steps))][0 if kill_test_first else 1]
    # One first try and one retry. The kill test never uses the retry: its score is the one of the first try.
    assert jobs(ai.eyes).count("DescriberAnswer") == 2 and len(ai.eyes) == 5 and len(ai.text) == 12
    assert result.fixes[0].tries == 1 and result.scores.after == 80


# The most calls, and "go"

def most():
    return plan.most_calls(work.Work(PAGE_PICTURE, "te", 8))


@pytest.mark.parametrize("limit, stop_at", EVERY_CALL)
def test_the_most_calls_are_never_too_few(use, monkeypatch, limit, stop_at):
    """Stops a run at one call and compares the promise with what was really still used."""
    ai = use(first="weak", **{limit: stop_at})
    go()
    setattr(ai, limit, None)
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    used = len(ai.eyes), len(ai.text), len(ai.voice)
    promised = most()
    assert (len(ai.eyes), len(ai.text), len(ai.voice)) == used  # counting calls nothing
    go()
    really = [now - then for now, then in zip((len(ai.eyes), len(ai.text), len(ai.voice)), used)]
    assert all(r <= p for r, p in zip(really, promised)), (really, promised)


def test_a_new_page_and_a_finished_page(use):
    use(first="weak")
    assert most() == (11, 15, 15)
    go()
    assert most() == (0, 0, 0)


def test_a_page_with_more_figures_than_agreed_stops_after_the_reader(use):
    ai = use(figures=4)
    agreed = most()
    done = go(agreed=agreed)
    assert done.state == "failed" and "more AI calls than you agreed to" in done.error
    assert jobs(ai.eyes) == ["ReaderAnswer"] and ai.text == []
    assert most().eyes == 4 + 2 * 4
    assert go(agreed=most()).state == "done"


@pytest.fixture
def command(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
    monkeypatch.setattr(run, "book_page", lambda path, page: PAGE_PICTURE)

    def start(typed, language="te"):
        monkeypatch.setattr("builtins.input", lambda question: typed)
        monkeypatch.setattr("sys.argv", ["run", "--book", language, "--page", "7", "--id", "typed"])
        return run.main(), capsys.readouterr().out
    return start


def test_the_command_shows_the_most_calls_and_waits_for_go(use, command):
    ai = use()
    code, shown = command("yes")
    assert code == 0 and "Stopped. No AI was called." in shown and (ai.eyes, ai.text, ai.voice) == ([], [], [])
    assert 'Gemini "eyes" (eyes-model): 11' in shown and "Gemini 12, Sarvam text 150, Sarvam voice 75" in shown
    assert not (run.REPORTS_DIR / "typed").exists()


@pytest.mark.parametrize("language", PAGES)
def test_the_command_shows_the_whole_result(use, command, language):
    use(language)
    code, shown = command("go", language)
    assert code == 0 and "Score before: 10. Score after: 100." in shown
    assert PAGES[language]["good"] in shown and "In English: A good pretend description." in shown
    assert "lesson.html" in shown and " KB)" in shown and '"Eyes" requests sent: 4' in shown and "Sarvam spend so far" in shown


def test_cache_only_is_said_and_obeyed(use, command, monkeypatch):
    ai = use()
    monkeypatch.setattr(run.settings, "cache_only", True)
    code, shown = command("go")
    assert code == 1 and "CACHE_ONLY is on" in shown and "no saved answer" in shown
    assert ai.eyes == [] and run.settings.cache_only is True


# The offline lesson

class Page(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.feed(html)

    def all(self, name):
        return [dict(attributes) for tag, attributes in self.tags if tag == name]

    def handle_starttag(self, tag, attributes):
        self.tags.append((tag, attributes))


@pytest.mark.parametrize("language", PAGES)
def test_the_lesson_is_one_offline_file_for_a_screen_reader(use, language):
    use(language)
    go(language)
    html, words = file(language, "lesson.html").read_text(encoding="utf-8"), PAGES[language]
    page = Page(html)
    assert page.all("html") == [{"lang": language}]
    assert page.all("h1") == [{"lang": "en"}] and f"<h2>{words['heading']}</h2>" in html
    assert f"<p>{words['text']}</p>" in html
    image, = page.all("img")
    assert len(page.all("figure")) == 1 and image["alt"] == words["figure"] and image["src"].startswith("data:image/png;base64,")
    assert f'<p id="{image["aria-describedby"]}">{words["good"]}</p>' in html
    assert not page.all("script") and not page.all("link") and not page.all("iframe")
    assert not re.search(r"""(?:src|href)=["'](?!data:)|url\(|@import|\son\w+=""", html)
    assert "Sample data" in html
    assert "Source: Pretend lesson. PDF page 7. HeardRight test. Made for this test" in html
    assert "A teacher has not approved" in html


def test_printed_text_can_never_become_code(use):
    ai = use()
    ai.words = {**PAGES["te"], "text": "<script>alert(1)</script> 3 < 5", "figure": '"><script>x</script>', "good": "<b>a & b</b>"}
    go()
    html = file("te", "lesson.html").read_text(encoding="utf-8")
    assert "<script" not in html and "<b>" not in html and "3 &lt; 5" in html
