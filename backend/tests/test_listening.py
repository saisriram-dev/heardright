"""The human listening test, with made-up answers, fake lessons, a temporary folder and a temporary database only."""
import csv
import io
import logging
import re
import sqlite3
import time
from html.parser import HTMLParser

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import db, listening, main
from app.ai import speech
from app.ai.languages import LANGUAGES
from app.main import app
from app.models import HumanResult
from app.pipeline import run as pipeline
from app.settings import settings
from tests.fake_lessons import make_lesson

IDS = {"te": {"A": "clix-hare-tortoise", "B": "clix-motorcycle"}, "hi": {"A": "clix-hare-tortoise-hi", "B": "clix-motorcycle-hi"}}
ORDER = {"green": [("A", "before"), ("B", "after")], "blue": [("A", "after"), ("B", "before")]}
AGREED = {"adult": "yes", "agree": "yes"}
BOTH = [(group, language) for group in ORDER for language in IDS]


@pytest.fixture
def web():
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def lessons():
    return {language: {lesson: make_lesson(id, language, lesson, is_sample=False) for lesson, id in ids.items()} for language, ids in IDS.items()}


def start(web, group="green", language="te", **more):
    return web.post(f"/listen/{group}", data={"lang": language, **AGREED, **more})


def names(page) -> list[str]:
    return list(dict.fromkeys(re.findall(r'type="radio" name="(q\d+)"', page.text)))


def send(web, player, choice, **changes):
    """From the player page: answers every question with the same made-up choice."""
    address = f"{player.url.path}/questions"
    asked = names(web.get(address))
    return web.post(address, data={**{id: str(choice) for id in asked}, **changes})


def whole_test(web, group, language, first, second, **more):
    page = send(web, send(web, start(web, group, language, **more), first), second)
    assert page.url.path.endswith("/done") and page.status_code == 200
    return page


def saved() -> list[tuple]:
    return db.all_listening()


# The pages

@pytest.mark.parametrize("group, language", BOTH)
def test_the_whole_test_in_both_groups_and_languages(web, lessons, group, language):
    first = web.get(f"/listen/{group}", params={"lang": language} if language != "te" else {})  # Telugu is the normal link
    assert first.status_code == 200 and f'<html lang="{language}">' in first.text
    words = LANGUAGES[language].listening
    for shown in (words.minutes, words.adult, words.agree, words.reader_question, "about 10 minutes", "I am 18 or older", "stop any time"):
        assert shown in first.text

    page, heard, asked = start(web, group, language), [], []
    for number, (lesson, version) in enumerate(ORDER[group], 1):
        report = lessons[language][lesson]
        sound, = set(re.findall(r'src="(/audio/[^"]+)"', page.text))
        assert sound == getattr(report, f"heard_{version}").audio_url and web.get(sound).content[:4] == b"RIFF"
        assert words.close_eyes in page.text and "Close your eyes while it plays" in page.text
        questions = web.get(f"{page.url.path}/questions")
        for shown in (page, questions):  # nothing gives the lesson or the version away
            assert not re.search(r"LESSONWORDS|LESSONTITLE|ENGLISHTWIN|Sample data", shown.text)
            assert report.id not in shown.text and "before" not in shown.text and "after" not in shown.text.lower().replace("after that", "")
        assert len(names(questions)) == 6 and questions.text.count('type="radio"') == 30
        assert questions.text.count(LANGUAGES[language].lesson_doesnt_say) == 6
        heard.append((lesson, version)), asked.append(names(questions))
        page = send(web, page, 4)
    assert heard == ORDER[group]
    assert words.thanks in page.text and not re.search(r"\d+\s*%|score|correct", page.text.split("</style>")[1], re.I)
    assert {row[:4] for row in saved()} == {(group, language, IDS[language][lesson], version) for lesson, version in ORDER[group]}
    assert len(saved()) == 12


def test_both_versions_get_the_same_questions(web, lessons):
    asked = {}
    for group in ORDER:
        page = start(web, group)
        for lesson, version in ORDER[group]:
            asked[lesson, version] = names(web.get(f"{page.url.path}/questions"))
            page = send(web, page, 0)
    assert asked["A", "before"] == asked["A", "after"] and asked["B", "before"] == asked["B", "after"]


def test_the_questions_have_as_many_kinds_as_possible(lessons):
    chosen = listening.pick_questions(lessons["te"]["A"].exam)
    assert [question.id for question in chosen] == ["q2", "q3", "q5", "q6", "q7", "q9"]  # all 5 kinds, then a second "number"
    assert {question.kind for question in chosen} == {"number", "comparison", "shape", "label", "position"}


def test_fewer_than_six_kept_questions_means_all_of_them(web, lessons):
    make_lesson(IDS["te"]["A"], "te", "A", is_sample=False, kinds=("number", "number", "shape"))
    page = start(web)
    assert names(web.get(f"{page.url.path}/questions")) == ["q2", "q3", "q4"]
    send(web, page, 1)
    assert len(saved()) == 3


@pytest.mark.parametrize("ticks", [{}, {"adult": "yes"}, {"agree": "yes"}, {"adult": "no", "agree": "yes"}])
def test_both_boxes_are_needed(web, lessons, ticks):
    page = web.post("/listen/green", data={"lang": "hi", "screen_reader": "no", **ticks})
    assert page.status_code == 400 and 'role="alert"' in page.text and LANGUAGES["hi"].listening.tick_both in page.text
    assert 'value="no" checked' in page.text and "<audio" not in page.text  # what was chosen stays chosen
    assert db._do("SELECT * FROM listening_visits") == []


def test_every_question_needs_an_answer(web, lessons):
    player = start(web)
    page = send(web, player, 2, q5="", q6="9")
    assert page.status_code == 400 and saved() == []
    assert re.findall(r'href="#question-(\d)"', page.text) == ["3", "4"]
    assert page.text.count(" checked") == 4
    assert send(web, player, 2).url.path.endswith("/2")


def test_sending_twice_counts_once(web, lessons):
    page = start(web)
    address, answers = f"{page.url.path}/questions", {id: "1" for id in names(web.get(f"{page.url.path}/questions"))}
    for _ in range(2):  # the back button, and then sending again
        assert web.post(address, data=answers).url.path.endswith("/2")
    assert len(saved()) == 6
    visit = db.load_visit(page.url.path.split("/")[3])
    old = visit._replace(sent=0)  # two clicks at the same moment: both saw the lesson as not sent
    part = listening.parts("green", "te")[0]
    assert listening.save_answers(old, part, {question.id: 1 for question in part.questions}) is False and len(saved()) == 6


def test_no_page_can_be_skipped(web, lessons):
    page = start(web)
    here = page.url.path.rsplit("/", 1)[0]
    for path in ("2", "2/questions", "done"):
        assert web.get(f"{here}/{path}").url.path == f"{here}/1"
    assert web.get(here.replace("green", "blue") + "/1").status_code == 404
    assert web.get("/listen/green/" + "0" * 32 + "/1").status_code == 404
    send(web, page, 1)
    assert web.get(f"{here}/1").url.path == f"{here}/2"


def test_a_visit_ends_after_a_day(web, lessons):
    page = start(web)
    db._do("UPDATE listening_visits SET created = created - 86401")
    assert web.get(page.url.path).status_code == 404
    start(web)
    assert len(db._do("SELECT * FROM listening_visits")) == 1


class Checker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.open, self.loose, self.legends, self.fieldsets, self.headings, self.scripts = [], [], 0, 0, 0, []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "input" and attributes["type"] != "hidden" and "label" not in self.open:
            self.loose.append(attributes)
        self.legends += tag == "legend"
        self.fieldsets += tag == "fieldset"
        self.headings += tag == "h1"
        if tag in ("script", "link", "img", "iframe"):
            self.scripts.append(attributes)
        if tag not in ("input", "meta", "br"):
            self.open.append(tag)

    def handle_endtag(self, tag):
        assert self.open.pop() == tag, f"{tag} is not closed in order"


def test_the_pages_suit_a_screen_reader(web, lessons):
    player = start(web)
    for page in (web.get("/listen/green"), player, web.get(f"{player.url.path}/questions")):
        checker = Checker()
        checker.feed(page.text)
        assert checker.open == [] and checker.loose == [] and checker.headings == 1 and checker.legends == checker.fieldsets
        assert all("src" not in script for script in checker.scripts)  # nothing is loaded from elsewhere
        assert 'name="viewport"' in page.text and page.headers["cache-control"] == "no-store"


# Not ready

def not_ready(web, language, group="green") -> bool:
    page, sent = web.get(f"/listen/{group}?lang={language}"), start(web, group, language)
    assert page.status_code == sent.status_code
    if page.status_code == 200:
        return False
    assert page.status_code == 503 and "not ready yet" in page.text and "<form" not in page.text and "<audio" not in page.text
    return True


def test_nothing_is_ready_without_reports(web):
    assert not_ready(web, "te") and not_ready(web, "hi", "blue")


def test_one_language_can_be_ready_alone(web):
    for lesson, id in IDS["hi"].items():
        make_lesson(id, "hi", lesson, is_sample=False)
    assert not_ready(web, "te") and not not_ready(web, "hi")


@pytest.mark.parametrize("language", ["ta", "xx", "<script>"])
def test_a_language_without_lessons(web, lessons, language):
    assert not_ready(web, language) and "<script>" not in web.get("/listen/green", params={"lang": language}).text


@pytest.mark.parametrize("group", ORDER)
@pytest.mark.parametrize("broken", [{"is_sample": True}, {"sounds": ("before",)}, {"sounds": ("after",)}, {"kinds": ()}])
def test_a_lesson_that_is_not_good_enough(web, lessons, group, broken):
    make_lesson(IDS["te"]["B"], "te", "B", **{"is_sample": False, **broken})
    assert not_ready(web, "te", group) and not not_ready(web, "hi", group)


def test_a_sound_file_that_is_gone(web, lessons):
    page = start(web)
    (speech.AUDIO_DIR / lessons["te"]["B"].heard_before.audio_url.rsplit("/", 1)[1]).unlink()
    assert not_ready(web, "te") and web.get(page.url.path).status_code == 503


def test_an_upload_is_never_used(web, lessons, monkeypatch):
    report = lessons["te"]["A"].model_copy(update={"id": "up-" + "a" * 32})
    db.save_new_report(report, b"")
    monkeypatch.setattr(listening, "_config", lambda: {"normal_language": "te", "lessons": {"te": {"A": report.id, "B": IDS["te"]["B"]}}})
    assert not_ready(web, "te")


def test_sample_data_is_off_and_has_a_banner_when_a_test_allows_it(web, monkeypatch):
    for lesson, id in IDS["te"].items():
        make_lesson(id, "te", lesson, is_sample=True)
    assert listening.allow_sample is False and not_ready(web, "te")
    monkeypatch.setattr(listening, "allow_sample", True)
    player = start(web)
    for page in (web.get("/listen/green"), player, web.get(f"{player.url.path}/questions")):
        assert "Sample data" in page.text


def test_only_green_and_blue(web, lessons):
    page = web.get("/listen/red")
    assert page.status_code == 404 and page.headers["content-type"].startswith("text/html")
    assert web.post("/listen/red", data=AGREED).status_code == 404


# The scores

def human(web, id) -> HumanResult | None:
    answer = web.get(f"/api/listening/{id}")
    assert answer.status_code == 200
    return HumanResult.model_validate(answer.json()) if answer.json() else None


def test_the_scores_add_up_for_each_lesson_and_language(web, lessons):
    a, b = IDS["te"].values()
    assert human(web, a) is None
    whole_test(web, "green", "te", 4, 1)             # A before: 0 of 6. B after: 6 of 6.
    assert human(web, a) is None                     # nobody heard A "after" yet, and that is not a score of 0
    whole_test(web, "green", "te", 1, 1)             # A before: 6 of 6. B after: 6 of 6.
    send(web, start(web, "blue", "te"), 1, q9="0")   # A after: 5 of 6. Stops before lesson B.
    result = human(web, a)
    assert (result.before.people, result.before.correct, result.before.total, result.before.score) == (2, 6, 12, 50)
    assert (result.after.people, result.after.correct, result.after.total, result.after.score) == (1, 5, 6, 83)
    assert human(web, b) is None

    whole_test(web, "blue", "hi", 0, 1)              # Hindi changes nothing in Telugu
    assert human(web, a) == result and human(web, IDS["hi"]["A"]) is None
    whole_test(web, "green", "hi", 1, 1)
    assert human(web, IDS["hi"]["A"]).before.score == 100 and human(web, IDS["hi"]["A"]).after.score == 0
    assert human(web, a) == result


def test_answers_to_an_older_exam_do_not_count(web, lessons):
    for group in ORDER:
        whole_test(web, group, "te", 1, 1)
    assert human(web, IDS["te"]["A"])
    db._do('UPDATE listening_answers SET "time" = "time" - 3600')
    assert human(web, IDS["te"]["A"]) is None and len(saved()) == 24


# What is saved

def test_exactly_these_columns_are_saved(web, lessons):
    began = time.time()
    whole_test(web, "green", "te", 4, 1, screen_reader="yes")
    send(web, start(web, "blue", "hi", screen_reader="<my name>"), 0)
    with sqlite3.connect(db.DB_FILE) as connection:
        columns = [row[1] for row in connection.execute("PRAGMA table_info(listening_answers)")]
        everything = "\n".join(connection.iterdump())
    connection.close()
    assert columns == list(listening.COLUMNS) == ["group", "language", "lesson", "version", "question_id", "choice", "time", "screen_reader"]
    assert saved()[0][:6] == ("green", "te", "clix-hare-tortoise", "before", "q2", 4)
    assert all(began <= row[6] <= time.time() for row in saved())
    assert [row[7] for row in saved()] == ["yes"] * 12 + [""] * 6
    assert "testclient" not in everything and "my name" not in everything  # "testclient" is the visitor's address here


def test_the_download(web, lessons, monkeypatch):
    whole_test(web, "green", "te", 4, 1)
    monkeypatch.setattr(settings, "admin_key", SecretStr("open sesame"))
    for address in ("/admin/listening.csv", "/admin/listening.csv?key=", "/admin/listening.csv?key=wrong", "/admin/listening.csv?key=తప్పు"):
        answer = web.get(address)
        assert answer.status_code == 403 and "sesame" not in answer.text and "clix" not in answer.text
    answer = web.get("/admin/listening.csv", params={"key": "open sesame"})
    assert answer.headers["content-type"].startswith("text/csv") and "attachment" in answer.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(answer.text)))
    assert len(rows) == 12 and tuple(rows[0]) == listening.COLUMNS
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00", rows[0]["time"])


@pytest.mark.parametrize("empty", [None, SecretStr(""), SecretStr("  ")])
def test_no_download_without_an_admin_key(web, monkeypatch, empty):
    monkeypatch.setattr(settings, "admin_key", empty)
    for key in ("", "  ", "None"):
        answer = web.get("/admin/listening.csv", params={"key": key})
        assert answer.status_code == 403 and "ADMIN_KEY is empty" in answer.json()["error"]


def test_the_server_log_has_no_address_and_no_key():
    record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, '%s - "%s %s HTTP/%s" %d',
                               ("203.0.113.9:5000", "GET", "/admin/listening.csv?key=TOPSECRET", "1.1", 200), None)
    assert main.keep_log_private in logging.getLogger("uvicorn.access").filters and main.keep_log_private(record)
    assert record.getMessage() == 'visitor - "GET /admin/listening.csv HTTP/1.1" 200'


def test_the_real_config_has_both_lessons():
    config = listening._config()
    assert config == {"normal_language": "te", "lessons": IDS} and not pipeline.REPORTS_DIR.exists()
