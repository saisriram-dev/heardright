"""Everything about a language lives here and nowhere else.

To add a language, add one entry to LANGUAGES. Nothing else needs to change.
"""
from dataclasses import dataclass

from app.ai.common import AIError


@dataclass(frozen=True)
class Language:
    code: str                # the code in Report.language
    english_name: str
    own_name: str
    sarvam_code: str         # what Sarvam calls it
    picture_word: str        # what a screen reader says when it meets a picture
    lesson_doesnt_say: str   # "the lesson doesn't say", the fifth choice in the exam
    voice: str               # must be a voice of TTS_MODEL (these are bulbul:v3 voices)
    tested: bool = False     # switched to True by hand, only after real scores exist in backend/eval/results/


LANGUAGES = {
    "te": Language(
        code="te", english_name="Telugu", own_name="తెలుగు", sarvam_code="te-IN",
        picture_word="చిత్రం", lesson_doesnt_say="పాఠంలో చెప్పలేదు", voice="priya",
    ),
    "hi": Language(
        code="hi", english_name="Hindi", own_name="हिन्दी", sarvam_code="hi-IN",
        picture_word="चित्र", lesson_doesnt_say="पाठ में नहीं बताया गया है", voice="priya",
    ),
    "ta": Language(
        code="ta", english_name="Tamil", own_name="தமிழ்", sarvam_code="ta-IN",
        picture_word="படம்", lesson_doesnt_say="பாடத்தில் சொல்லப்படவில்லை", voice="priya",
    ),
}

# The picture word in the English twin, which judges and teachers read.
PICTURE_WORD_IN_ENGLISH = "Image"

# The smoke script makes one short sound file in each of these.
SMOKE_TEST = ("te", "hi")

# Marks that end a sentence, in any script.
SENTENCE_ENDS = ".?!।॥"


def get_language(code: str) -> Language:
    if code not in LANGUAGES:
        raise AIError(f"There is no language called {code!r}. Known languages: {', '.join(LANGUAGES)}.")
    return LANGUAGES[code]
