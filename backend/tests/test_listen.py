"""The screen reader text, the Listener, the Describer and the scores. Fake AI only."""
import inspect
import re
from datetime import datetime, timezone

import pymupdf
import pytest

from app.ai import gemini, sarvam
from app.ai.common import AIError
from app.models import Attempt, Bilingual, Block, Heard, Question, Report, Source
from app.pipeline import describe, grade, heard, listen

PICTURE_WORDS = {"te": "చిత్రం", "hi": "चित्र", "ta": "படம்"}
DOESNT_SAY = {"te": "పాఠంలో చెప్పలేదు", "hi": "पाठ में नहीं बताया गया है", "ta": "பாடத்தில் சொல்லப்படவில்லை"}


def block(number, type="text", box=(0, 0, 1, .2), **more):
    return Block(id=f"b{number}", type=type, order=number, box=box,
                 content=Bilingual(text=f"words{number}", en=f"english{number}"), **more)


def question(number, answer=0, **more):
    return Question(id=f"q{number}", ask=Bilingual(text=f"ask{number}", en=f"SECRET-EN{number}"),
                    options=[Bilingual(text=f"opt{place}-{number}", en=f"SECRET-EN{place}") for place in range(4)],
                    answer=answer, about="b2", kind="shape", written_by="ai", **{"kept": True, **more})


# What a screen reader says

@pytest.mark.parametrize("language", PICTURE_WORDS)
def test_a_figure_with_no_description_is_only_the_picture_word(language):
    said = heard.build_heard([block(1), block(2, "figure"), block(3)], {}, language).content
    assert said.text == f"words1\n{PICTURE_WORDS[language]}\nwords3"
    assert said.en == "english1\nImage\nenglish3"


def test_everything_else_is_read_out_in_reading_order():
    blocks = [block(3, "question"), block(2, "table"), block(4, "figure"), block(1)]
    said = heard.build_heard(blocks, {"b4": Bilingual(text="described", en="described-en")}, "te").content
    assert said == Bilingual(text="words1\nwords2\nwords3\ndescribed", en="english1\nenglish2\nenglish3\ndescribed-en")


def test_an_empty_description_counts_as_none():
    assert heard.build_heard([block(1, "figure")], {"b1": Bilingual(text=" ")}, "hi").content.text == PICTURE_WORDS["hi"]


def test_a_description_already_in_the_file_is_read_out():
    figure = block(1, "figure", existing_alt="from the file")
    assert heard.build_heard([figure], {}, "te").content.text == "from the file"
    assert heard.build_heard([figure], {"b1": Bilingual(text="ours")}, "te").content.text == "ours"


# Listener

@pytest.fixture
def listener(monkeypatch):
    """pick(number, vote) = the place of the option in the original order. 4 = the lesson doesn't say."""
    def use(pick):
        seen = []

        def ask(prompt, schema, vote=0):
            seen.append(prompt)
            answers = {}
            for part in prompt.split("\n\n"):
                if found := re.match(r"(q\d+)\. ask(\d+)\n", part):
                    place = pick(int(found[2]), vote)
                    answers[found[1]] = "E" if place == 4 else re.search(rf"([A-D])\. opt{place}-", part)[1]
            return schema.model_validate(answers)

        monkeypatch.setattr(sarvam, "ask", ask)
        return seen
    return use


def test_shuffled_answers_map_back_to_the_original_order(listener):
    table = {1: [0, 1, 2], 2: [3, 3, 4], 3: [4, 4, 4], 4: [2, 0, 2]}
    seen = listener(lambda number, vote: table[number][vote])
    result = listen.listen("lesson", [question(1), question(2, 3), question(3), question(4, 0)], "te")
    assert {id: attempt.choices for id, attempt in result.items()} == {f"q{n}": votes for n, votes in table.items()}
    assert {id: attempt.passed for id, attempt in result.items()} == {"q1": False, "q2": True, "q3": False, "q4": False}
    for number in table:  # a new place in every vote
        assert len({re.search(rf"([A-D])\. opt0-{number}$", prompt, re.M)[1] for prompt in seen}) == 3


@pytest.mark.parametrize("language", DOESNT_SAY)
def test_the_fifth_option_is_always_last(listener, language):
    seen = listener(lambda number, vote: 4)
    listen.listen("lesson", [question(1), question(2)], language)
    assert len(seen) == 3
    for prompt in seen:
        assert prompt.count(f"\nE. {DOESNT_SAY[language]}") == 2
        for part in prompt.split("\n\n")[-2:]:
            assert part.splitlines()[-1] == f"E. {DOESNT_SAY[language]}"


def test_the_listener_never_gets_what_it_must_not_see(listener):
    """Rule 1. Never delete this test."""
    assert list(inspect.signature(listen.listen).parameters) == ["heard_text", "questions", "language"]
    seen = listener(lambda number, vote: 4)
    blocks = [block(1), block(2, "figure", box=(.123, .234, .345, .456))]
    said = heard.build_heard(blocks, {}, "te").content.text
    exam = [question(1), question(2, kept=False, dropped_because="guessable")]
    listen.listen(said, exam, "te")
    for prompt in seen:
        assert type(prompt) is str and "words1" in prompt
        # English twins, our own note about the figure, its box and id, the verdicts, and any kind of image data
        for secret in ("SECRET-EN", "english", "words2", "0.123", "b2", "shape", "kept", "dropped", "guessable",
                       "unclear", "image", "base64", "PNG"):
            assert secret not in prompt, secret
    other_key = [q.model_copy(update={"answer": 2, "kept": True, "dropped_because": None}) for q in exam]
    listen.listen(said, other_key, "te")
    assert seen[:3] == seen[3:]  # another answer key and other verdicts change nothing, so they are not in there


def test_the_listener_may_work_things_out_but_not_guess(listener):
    seen = listener(lambda number, vote: 4)
    listen.listen("lesson", [question(1)], "te")
    for prompt in seen:
        assert "- Do not use general knowledge, and do not guess.\n- You may work out an answer from what the lesson says: " in prompt
        assert "- If the answer is not said and cannot be worked out from the words, choose E.\n" in prompt


def test_sarvam_refuses_anything_but_text():
    with pytest.raises(TypeError):
        sarvam.ask([{"type": "image_url"}], Attempt)


# Describer

def page_picture():
    picture = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 100), False)
    picture.clear_with(0)
    return picture.tobytes("png")


@pytest.fixture
def describer(monkeypatch):
    seen = []

    def ask(prompt, image=None, *, schema, eyes_only=False, close_up=None):
        seen.append((prompt, image, eyes_only, close_up))
        return schema.model_validate({"text": "one two three", "en": "en"})

    monkeypatch.setattr(gemini, "ask", ask)
    return seen


def test_the_describer_never_gets_questions_or_answers(describer):
    """Rule 2. Never delete this test."""
    assert list(inspect.signature(describe.describe_figures).parameters) == ["image", "blocks", "language", "class_level"]
    assert list(inspect.signature(describe.describe_again).parameters) == [
        "image", "blocks", "language", "class_level", "last", "missing"]
    blocks = [block(1, "question", box=(0, .5, 1, 1)), block(2, "figure", box=(0, 0, 1, .5)), block(3, box=(0, .9, 1, 1))]
    first, = describe.describe_figures(page_picture(), blocks, "te", 8)
    describe.describe_again(page_picture(), blocks, "te", 8, first, {"number", "shape"})
    assert len(describer) == 2
    for prompt, image, _, close_up in describer:
        assert "english2" in prompt and "words3" in prompt
        assert "words1" not in prompt and "english1" not in prompt
        picture = pymupdf.Pixmap(image)
        assert picture.pixel(50, 75) == (255, 255, 255)  # the printed question is painted white
        assert picture.pixel(50, 25) == (0, 0, 0)        # the figure is not
        near = pymupdf.Pixmap(close_up)
        assert (near.width, near.height) != (picture.width, picture.height) and near.pixel(50, 50) == (0, 0, 0)


@pytest.mark.parametrize("language, name", [("te", "Telugu"), ("hi", "Hindi")])
def test_the_describer_is_told_to_use_everyday_words(describer, language, name):
    describe.describe_figures(page_picture(), [block(1, "figure")], language, 9)
    prompt = " ".join(describer[0][0].split())
    assert f"talks to a Class 9 student today: everyday spoken {name}, never old or bookish words." in prompt
    assert f"use that word, written in the script of {name}." in prompt
    assert "say that word once next to the everyday word." in prompt
    assert "Fewer than 120 words in all." in prompt  # answers of up to 130 words are accepted, but the prompt never says so


def test_the_retry_only_learns_the_kind_of_thing_that_is_missing(describer):
    blocks = [block(1, "figure")]
    first, = describe.describe_figures(page_picture(), blocks, "te", 8)
    again = describe.describe_again(page_picture(), blocks, "te", 8, first, {"number"})
    assert (again.tries, again.state) == (2, "proposed")
    plain, retry = describer[0][0], describer[1][0]
    added = retry.removeprefix(plain)
    assert retry.startswith(plain) and describe.MISSING["number"] in added and "one two three" in added
    assert not any(words in added for kind, words in describe.MISSING.items() if kind != "number")


@pytest.mark.parametrize("text, words", [("word " * 131, "131 words"), (" ", "empty"), ("a" * 1201, "1200")])
def test_a_description_that_breaks_the_limits_is_sent_back(text, words):
    with pytest.raises(ValueError, match=words):
        describe.DescriberAnswer(text=text, en="en")
    assert describe.DescriberAnswer(text="word " * 130, en="en")


def test_every_figure_costs_one_eyes_call_and_starts_as_proposed(describer):
    fixes = describe.describe_figures(page_picture(), [block(1), block(2, "figure"), block(3, "figure")], "te", 8)
    assert [(fix.block_id, fix.words, fix.state) for fix in fixes] == [("b2", 3, "proposed"), ("b3", 3, "proposed")]
    assert len(describer) == 2 and all(eyes_only is True for _, _, eyes_only, _ in describer)


def test_a_page_without_figures_costs_nothing(describer):
    assert describe.describe_figures(page_picture(), [block(1)], "te", 8) == [] and describer == []


def test_a_question_on_top_of_a_figure_stops_the_describer(describer):
    with pytest.raises(AIError, match="lies on top of figure b2"):
        describe.describe_figures(page_picture(), [block(1, "question"), block(2, "figure")], "te", 8)
    assert describer == []


def test_the_describer_never_uses_fast(monkeypatch, waits):
    models = []

    class Busy:
        def create(self, model, **_):
            models.append(model)
            error = Exception("too busy")
            error.status_code = 503
            raise error

    client = type("Client", (), {"interactions": Busy()})
    monkeypatch.setattr(gemini, "make_client", lambda: client)
    with pytest.raises(gemini.EyesUnavailable):
        describe.describe_figures(page_picture(), [block(1, "figure")], "te", 8)
    assert set(models) == {"eyes-model"}


# Scores

def tried(passed):
    return Attempt(choices=[0, 0, 0] if passed else [4, 4, 4], passed=passed)


def by_hand():
    """3 kept. Before: 1 of 3 right. After: 2 of 3 right."""
    return [question(1, before=tried(True), after=tried(True)), question(2, before=tried(False), after=tried(True)),
            question(3, before=tried(False), after=tried(False)),
            question(4, kept=False, dropped_because="guessable"), question(5, kept=False, dropped_because="unclear"),
            question(6, kept=False, dropped_because="unclear")]


def test_scores_for_a_hand_made_example():
    scores = grade.grade(by_hand())
    assert scores.model_dump() == {"asked": 6, "kept": 3, "dropped_guessable": 1, "dropped_unclear": 2,
                                   "before": 33, "after": 67}
    Report(id="r", created_at=datetime.now(timezone.utc), language="te", class_level=8, source=Source(title="t"),
           page_image_url="/p.png", blocks=[block(2, "figure")], exam=by_hand(),
           heard_before=Heard(content=Bilingual(text="x")), scores=scores)  # the validator does the maths again


def test_half_a_test_is_not_a_score():
    exam = by_hand()
    exam[0].after = None
    assert grade.grade(exam).after is None
    exam[0].before = None
    with pytest.raises(ValueError, match="no answer from before"):
        grade.grade(exam)


def test_no_questions_means_no_score():
    with pytest.raises(ValueError, match="no score"):
        grade.grade([question(1, kept=False, dropped_because="unclear")])
