"""The human listening test: which lessons, which questions, saving the answers and counting them.

Everyone hears both versions, but never the same lesson twice. The pages are in listening_pages.py.
"""
import csv
import io
import json
import secrets
from collections import Counter
from datetime import datetime, timezone
from typing import NamedTuple

from app import db, reports
from app.ai import speech
from app.ai.languages import LANGUAGES
from app.models import HumanArm, HumanResult, Question, Report
from app.settings import BACKEND_DIR

CONFIG = BACKEND_DIR / "data" / "listening.json"  # the report ids of lesson A and B for each language
GROUPS = {"green": (("A", "before"), ("B", "after")), "blue": (("A", "after"), ("B", "before"))}
QUESTIONS = 6
CHOICES = range(5)  # 0-3 = option, 4 = "the lesson doesn't say", like Attempt.choices
SCREEN_READER = ("yes", "no", "prefer not to say")  # "" = the question was skipped
COLUMNS = ("group", "language", "lesson", "version", "question_id", "choice", "time", "screen_reader")

# Only tests and tests/listening_demo.py switch this on. A real listener never gets sample data.
allow_sample = False


class Part(NamedTuple):
    """One lesson of the test, as one group hears it."""
    report: Report
    version: str
    audio_url: str
    questions: list[Question]


def normal_language() -> str:
    return _config()["normal_language"]


def parts(group: str, language: str) -> list[Part] | None:
    """The two lessons in the order of this group. None = this language is not ready."""
    ids = _config()["lessons"].get(language)
    if not ids or language not in LANGUAGES or LANGUAGES[language].listening is None:
        return None
    lessons = {name: _ready_report(id, language) for name, id in ids.items()}
    if None in lessons.values():
        return None
    return [Part(lessons[name], version, _heard(lessons[name], version).audio_url, pick_questions(lessons[name].exam))
            for name, version in GROUPS[group]]


def pick_questions(exam: list[Question]) -> list[Question]:
    """At most 6 kept questions with as many different kinds as possible. Does not know the version, so both get the same."""
    seen: Counter[str] = Counter()
    ranked = []
    for place, question in enumerate(question for question in exam if question.kept):
        ranked.append((seen[question.kind], place, question))  # first one of every kind, then a second of every kind, ...
        seen[question.kind] += 1
    chosen = sorted(ranked, key=lambda one: one[:2])[:QUESTIONS]
    return [question for _, _, question in sorted(chosen, key=lambda one: one[1])]


def _config() -> dict:
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def _ready_report(id: str, language: str) -> Report | None:
    """Only a finished book page with both sounds. Never an upload, and never sample data."""
    if reports.is_upload(id):
        return None
    report = reports.load(id)
    if report.language != language or (report.is_sample and not allow_sample) or not pick_questions(report.exam):
        return None
    for version in ("before", "after"):
        heard = _heard(report, version)
        if not (heard and heard.audio_url and speech.find_sound(heard.audio_url.rsplit("/", 1)[-1])):
            return None
    return report


def _heard(report: Report, version: str):
    return report.heard_before if version == "before" else report.heard_after


# One visit. It only remembers which page comes next. The answers do not say which visit they came from.

def start(group: str, language: str, screen_reader: str) -> str:
    code = secrets.token_hex(16)
    db.start_visit(code, group, language, screen_reader)
    return code


def save_answers(visit: db.Visit, part: Part, choices: dict[str, int]) -> bool:
    """All answers of one lesson at once. False = this lesson was already sent, so nothing is counted twice."""
    if set(choices) != {question.id for question in part.questions} or any(choice not in CHOICES for choice in choices.values()):
        raise ValueError("every question needs one choice")
    return db.save_listening(visit, [(visit.group, visit.language, part.report.id, part.version, id, choice)
                                     for id, choice in choices.items()])


# Results. Each report has one language, so languages can never be added together here.

def result(report: Report) -> HumanResult | None:
    """None until people have answered both versions. Answers from before the report was made belong to an older exam."""
    right = {question.id: question.answer for question in report.exam}
    rows = [(version, id, choice) for version, id, choice in db.listening_answers(
        report.id, report.language, report.created_at.timestamp()) if id in right]
    arms = {}
    for version in ("before", "after"):
        answers = [(id, choice) for name, id, choice in rows if name == version]
        people = max(Counter(id for id, _ in answers).values(), default=0)  # everyone answers every question once
        arms[version] = HumanArm(people=people, correct=sum(choice == right[id] for id, choice in answers), total=len(answers))
    return HumanResult(**arms) if all(arm.total for arm in arms.values()) else None


def as_csv() -> str:
    file = io.StringIO()
    table = csv.writer(file, lineterminator="\r\n")
    table.writerow(COLUMNS)
    for *first, when, screen_reader in db.all_listening():
        table.writerow([*first, datetime.fromtimestamp(when, timezone.utc).isoformat(timespec="seconds"), screen_reader])
    return file.getvalue()
