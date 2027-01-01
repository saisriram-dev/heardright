import inspect
import json
import re
from types import SimpleNamespace

import pymupdf
import pytest

from app.ai import calls, gemini, sarvam
from app.ai.common import AIError
from app.models import Bilingual, Block
from app.pipeline import check_exam, page_image, read_page, write_exam
from eval import exam_preview

IMAGE = b"\x89PNG fake page"
BLOCKS = [
    Block(id="b1", type="text", order=1, box=(0, 0, 1, .2), content=Bilingual(text="LESSON-WORDS", en="LESSON-ENGLISH")),
    Block(id="b2", type="figure", order=2, box=(0, .2, 1, 1), content=Bilingual(text="graph", en="graph")),
]


def written(number, about="b2", **changes):
    return {"ask": {"text": f"ask{number}", "en": f"english{number}"},
            "options": [{"text": f"{word}{number}", "en": f"en-{word}{number}"} for word in ("right", "x", "y", "z")],
            "answer": "A", "about": about, "kind": "label", "written_by": "ai", **changes}


def exam(count=10, start=1):
    return {"questions": [written(n, "b1" if n == 1 else "b2") for n in range(start, start + count)]}


def seen(answers, needs=None, repeats=None):
    """Turn plain letters into the Sighted checker's full answer. needs and repeats: only the questions that differ."""
    return {id: {"answer": letter, "needs": (needs or {}).get(id, "figure"), "repeats": (repeats or {}).get(id, "none")}
            for id, letter in answers.items()}


def sheet(prompt, pick):
    """Fill in an exam. pick(number) = the word of the option to choose, or None for "unclear"."""
    answers = {}
    for part in prompt.split("\n\n"):
        if found := re.match(r"(q\d+)\. ask(\d+)\n", part):
            id, number = found.groups()
            word = pick(int(number))
            answers[id] = re.search(rf"([A-D])\. {word}{number}$", part, re.M)[1] if word else "unclear"
    return answers


@pytest.fixture
def fake_ai(monkeypatch):
    """exams = what the Examiner writes, in order. sees and guesses choose the answers."""
    def use(*exams, sees=lambda n: "right", guesses=lambda n, vote: "x", needs=None, repeats=None):
        log, exams = SimpleNamespace(gemini=[], sarvam=[]), list(exams)

        def ask_gemini(prompt, image=None, *, schema, eyes_only=False):
            assert eyes_only, "a real exam must never use the fast model"
            log.gemini.append((schema.__name__, prompt, image))
            reply = exams.pop(0) if schema.__name__ == "ExaminerAnswer" else seen(sheet(prompt, sees), needs, repeats)
            return schema.model_validate(reply)

        def ask_sarvam(prompt, schema, vote=0):
            log.sarvam.append(prompt)
            return schema.model_validate(sheet(prompt, lambda n: guesses(n, vote)))

        monkeypatch.setattr(gemini, "ask", ask_gemini)
        monkeypatch.setattr(sarvam, "ask", ask_sarvam)
        return log
    return use


def run():
    return check_exam.check_exam(IMAGE, BLOCKS, write_exam.write_exam(IMAGE, BLOCKS, "te"), "te")


# Page picture

def pdf(pages=2, **save):
    document = pymupdf.open()
    for _ in range(pages):
        document.new_page()
    return document.tobytes(**save)


def test_a_pdf_page_becomes_a_png_1600_tall():
    picture = pymupdf.Pixmap(page_image.uploaded_page(pdf(), 2))
    assert abs(picture.height - 1600) <= 1 and not picture.alpha


@pytest.mark.parametrize("kind", ["png", "jpeg"])
def test_an_uploaded_picture_works(kind):
    small = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 400), False)
    small.clear_with(200)
    picture = page_image.uploaded_page(small.tobytes(kind))
    assert picture.startswith(b"\x89PNG") and abs(pymupdf.Pixmap(picture).height - 1600) <= 4


@pytest.mark.parametrize("data, page, words", [
    (b"%PDF" + b"x" * 10_000_000, 1, "limit is 10 MB"),
    (pdf(), 3, "Page 3 does not exist. This file has 2 pages"),
    (pdf(), 0, "Page 0 does not exist"),
    (b"hello", 1, "not a PDF, PNG or JPG"),
    (b"\x89PNG broken", 1, "damaged"),
    (pdf(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b"), 1, "password"),
])
def test_bad_files_are_refused_in_plain_words(data, page, words):
    with pytest.raises(page_image.PageError, match=words):
        page_image.uploaded_page(data, page)


# Reader

def test_reader_numbers_the_blocks_and_turns_the_boxes(monkeypatch):
    answer = {"blocks": [{"type": "figure", "text": "a", "en": "b", "box_2d": [100, 200, 300, 1010]},
                         {"type": "text", "text": "c", "en": "d", "box_2d": [400, 0, 500, 1000]}]}
    monkeypatch.setattr(gemini, "ask", lambda prompt, image, schema, **_: schema.model_validate(answer))
    blocks = read_page.read_page(IMAGE, "hi")
    assert [(b.id, b.order, b.box) for b in blocks] == [("b1", 1, (.2, .1, 1, .3)), ("b2", 2, (0, .4, 1, .5))]


# Examiner

@pytest.mark.parametrize("bad, words", [
    (exam(9), "there are 9 questions"),
    ({"questions": [written(n, "b1") for n in range(10)]}, "only 0 questions are about a figure"),
    ({"questions": [written(n) for n in range(10)]}, "at least 1 question must be about a block that is not"),
    ({"questions": exam(9)["questions"] + [written(10, "b7")]}, "do not exist: b7"),
    ({"questions": exam(9)["questions"] + [written(10, options=[{"text": "same", "en": "same"}] * 4)]}, "the same"),
])
def test_an_exam_that_breaks_the_rules_is_refused(fake_ai, bad, words):
    fake_ai(bad)
    with pytest.raises(ValueError, match=words):
        write_exam.write_exam(IMAGE, BLOCKS, "te")


def test_right_answer_moves_around_but_stays_right(fake_ai):
    fake_ai(exam())
    questions = write_exam.write_exam(IMAGE, BLOCKS, "te")
    assert all(q.options[q.answer].text.startswith("right") for q in questions)
    assert len({q.answer for q in questions}) > 1


def test_book_questions_keep_their_printed_order(fake_ai):
    changed = exam()
    changed["questions"][1:] = [q | {"written_by": "book"} for q in changed["questions"][1:]]
    fake_ai(changed)
    assert all(q.answer == 0 for q in write_exam.write_exam(IMAGE, BLOCKS, "te")[1:])


def test_a_page_without_a_figure_is_refused(fake_ai):
    fake_ai()
    with pytest.raises(AIError, match="no figure"):
        write_exam.write_exam(IMAGE, BLOCKS[:1], "te")


def test_the_examiner_is_told_how_to_write_a_fair_exam(fake_ai):
    log = fake_ai(exam(), exam(6, start=11))
    write_exam.write_exam(IMAGE, BLOCKS, "te", earlier=write_exam.write_exam(IMAGE, BLOCKS, "te"))
    (_, first, _), (_, extra, _) = log.gemini
    assert "Write 12 multiple-choice questions." in first and "never fewer than 10." in first
    assert "Write 8 multiple-choice questions." in extra and "never fewer than 6." in extra
    for prompt in (first, extra):
        for rule in ("something that only this figure can tell", "which of two parts is steeper", "what an axis shows",
                     "a story that many people know", "may give away the answer to another question",
                     "close in size", "The right option must not stand out", "is hard to read, skip it", write_exam.MAIN_RESULT):
            assert rule in prompt, rule


def test_the_examiner_instructions_name_nothing_from_a_book_page():
    words = (write_exam.PROMPT + write_exam.EARLIER + write_exam.MAIN_RESULT).lower()
    assert not re.search(r"\b(rabbit|hare|tortoise|race|abcd|aed|minutes?|met(?:er|re)s?)\b", words)
    assert set(re.findall(r"\d+", words)) == {"4", "8"}  # 4 options, Class 8


# Sighted checker and Guesser

def test_bad_questions_are_dropped_for_the_right_reason(fake_ai):
    log = fake_ai(exam(), sees=lambda n: {2: "x", 3: None}.get(n, "right"),
                  guesses=lambda n, vote: "right" if n == 4 and vote < 2 or n == 5 and vote < 1 else "y")
    result = {q.id: q.dropped_because for q in run()}
    assert {id: why for id, why in result.items() if why} == {"q2": "unclear", "q3": "unclear", "q4": "guessable"}
    assert len(log.sarvam) == 3


def test_right_option_has_a_new_place_in_every_guess(fake_ai):
    log = fake_ai(exam())
    run()
    for n in range(1, 11):
        assert len({re.search(rf"([A-D])\. right{n}$", prompt, re.M)[1] for prompt in log.sarvam}) == 3


def test_guesser_never_gets_the_lesson(fake_ai):
    assert list(inspect.signature(check_exam.guesses_right).parameters) == ["questions", "language"]
    log = fake_ai(exam())
    run()
    for prompt in log.sarvam:
        for secret in ("LESSON", "english", "en-", "b1", "b2", "label"):
            assert secret not in prompt


def test_sighted_checker_gets_the_page_but_no_answer_key(fake_ai):
    log = fake_ai(exam())
    questions = write_exam.write_exam(IMAGE, BLOCKS, "te")
    check_exam.sighted_answers(IMAGE, BLOCKS, questions, "te")
    other_key = [q.model_copy(update={"answer": (q.answer + 1) % 4}) for q in questions]
    check_exam.sighted_answers(IMAGE, BLOCKS, other_key, "te")
    (_, first, image), (_, second, _) = log.gemini[1:]
    assert image == IMAGE
    assert first == second  # a different key changes nothing, so the key is not in there


def test_examiner_is_asked_for_more_only_once(fake_ai):
    log = fake_ai(exam(), {"questions": [written(n) for n in range(11, 17)]}, guesses=lambda n, vote: "right")
    result = run()
    assert [name for name, *_ in log.gemini] == ["ExaminerAnswer", "SightedCheckerAnswer"] * 2
    assert [q.id for q in result] == [f"q{n}" for n in range(1, 17)]
    assert json.dumps({"question": "english2", "answer": "en-right2", "dropped": "guessable"}) in log.gemini[2][1]


# Counting

def test_calls_are_counted(monkeypatch):
    calls.reset()
    reply = SimpleNamespace(output_text='{"blocks": [{"type": "text", "text": "a", "en": "b", "box_2d": [0, 0, 9, 9]}]}')
    client = SimpleNamespace(interactions=SimpleNamespace(create=lambda **_: reply))
    monkeypatch.setattr(gemini, "make_client", lambda: client)
    for _ in range(2):
        read_page.read_page(IMAGE, "te")
    assert calls.requests == {"eyes-model": 1}
    assert calls.answers == [("ReaderAnswer", "eyes-model", False), ("ReaderAnswer", "eyes-model", True)]


# "eyes" only

class BusyGemini:
    def __init__(self, status, message):
        self.status, self.message, self.models, self.interactions = status, message, [], self

    def create(self, model, **_):
        self.models.append(model)
        error = Exception(self.message)
        error.status_code = self.status
        raise error


BUSY = [(503, "service_unavailable", "too busy right now"),
        (429, "limit: 20 requests per day on Free Tier", "used up its daily limit")]


@pytest.mark.parametrize("status, message, words", BUSY)
@pytest.mark.parametrize("job", [
    lambda: read_page.read_page(IMAGE, "te"),
    lambda: write_exam.write_exam(IMAGE, BLOCKS, "te"),
    lambda: check_exam.sighted_answers(IMAGE, BLOCKS, [], "te"),
], ids=["reader", "examiner", "sighted checker"])
def test_no_seeing_job_ever_uses_fast(monkeypatch, waits, job, status, message, words):
    fake = BusyGemini(status, message)
    monkeypatch.setattr(gemini, "make_client", lambda: fake)
    with pytest.raises(gemini.EyesUnavailable, match=words):
        job()
    assert set(fake.models) == {"eyes-model"}


def test_after_the_daily_limit_no_more_calls_are_sent(monkeypatch, waits):
    fake = BusyGemini(*BUSY[1][:2])
    monkeypatch.setattr(gemini, "make_client", lambda: fake)
    for _ in range(2):
        with pytest.raises(gemini.EyesUnavailable, match="daily limit"):
            read_page.read_page(IMAGE, "te")
    assert len(fake.models) == 1


def test_a_saved_fast_answer_is_not_used_for_an_exam(monkeypatch, waits):
    reply = SimpleNamespace(output_text='{"blocks": []}')

    def only_fast(model, **_):
        if model == "fast-model":
            return reply
        error = Exception("service_unavailable")
        error.status_code = 503
        raise error

    client = SimpleNamespace(interactions=SimpleNamespace(create=only_fast))
    monkeypatch.setattr(gemini, "make_client", lambda: client)
    gemini.ask("Q", schema=read_page.ReaderAnswer)  # saved under "fast"
    with pytest.raises(gemini.EyesUnavailable):
        gemini.ask("Q", schema=read_page.ReaderAnswer, eyes_only=True)


def test_the_preview_stops_with_a_clear_message(monkeypatch, waits, capsys):
    calls.reset()
    fake = BusyGemini(*BUSY[1][:2])
    monkeypatch.setattr(gemini, "make_client", lambda: fake)
    monkeypatch.setattr(exam_preview, "book_page", lambda path, page: IMAGE)
    monkeypatch.setattr("sys.argv", ["exam_preview", "--book", "te", "--page", "83"])
    monkeypatch.setattr("sys.stdout.reconfigure", lambda **_: None, raising=False)
    assert exam_preview.main() == 1
    shown = capsys.readouterr().out
    assert "PROBLEM: Stopped:" in shown and '"fast" model was not used' in shown
    assert fake.models == ["eyes-model"]
