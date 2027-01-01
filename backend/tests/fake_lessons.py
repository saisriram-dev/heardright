"""Fake lessons with fake beeps for the listening test. Used by test_listening.py and listening_demo.py only. No AI, nothing real."""
import hashlib
import math
import struct
import wave
from datetime import datetime, timedelta, timezone

from app.ai import speech
from app.models import Attempt, Bilingual, Block, Heard, Question, Report, Scores, Source
from app.pipeline import run
from tests.fakes import PAGE_PICTURE

WORDS = {"te": ("నకిలీ ప్రశ్న", "ఎంపిక"), "hi": ("नकली सवाल", "विकल्प")}
KINDS = ("number", "number", "number", "comparison", "shape", "label", "label", "position")
PITCH = {"A": 330, "B": 660}          # lesson A is low, lesson B is high
BEEPS = {"before": 2, "after": 4}     # so you can hear which version is playing


def make_lesson(id: str, language: str, lesson: str, *, is_sample: bool, kinds=KINDS, sounds=("before", "after")) -> Report:
    """Question q1 is dropped. The right answer of every other question is option 2 (choice 1)."""
    ask, option = WORDS[language]
    wrong, right = Attempt(choices=[4, 4, 4], passed=False), Attempt(choices=[1, 1, 1], passed=True)
    exam = [Question(id=f"q{n}", ask=Bilingual(text=f"{ask} {n}", en=f"ENGLISHTWIN {n}"), answer=1, about="b1", kind=kind, written_by="ai",
                     options=[Bilingual(text=f"{option} {n}.{place}") for place in range(1, 5)],
                     kept=n > 1, dropped_because=None if n > 1 else "guessable",
                     before=wrong if n > 1 else None, after=right if n > 1 else None)
            for n, kind in enumerate(("text", *kinds), 1)]
    heard = {version: Heard(content=Bilingual(text=f"LESSONWORDS {version}"), seconds=BEEPS[version],
                            audio_url=f"/audio/{beeps(id, lesson, version)}" if version in sounds else None) for version in BEEPS}
    report = Report(
        id=id, is_sample=is_sample, created_at=datetime.now(timezone.utc) - timedelta(minutes=1), language=language, class_level=8,
        source=Source(title="LESSONTITLE"), page_image_url=f"/files/{id}/page.png",
        blocks=[Block(id="b1", type="text", order=1, box=(0, 0, 1, 1), content=Bilingual(text="LESSONWORDS"))], exam=exam,
        heard_before=heard["before"], heard_after=heard["after"],
        scores=Scores(asked=len(exam), kept=len(kinds), dropped_guessable=1, dropped_unclear=0, before=0, after=100 if kinds else 0))
    folder = run.REPORTS_DIR / id
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "page.png").write_bytes(PAGE_PICTURE)
    run.save_report(folder, report, PAGE_PICTURE)
    return report


def beeps(id: str, lesson: str, version: str) -> str:
    """Saves the sound and gives back its name."""
    rate, name = 8000, hashlib.sha256(f"{id} {version}".encode()).hexdigest() + ".wav"
    tone = b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * PITCH[lesson] * n / rate)) if n < rate // 2 else 0) for n in range(rate))
    speech.AUDIO_DIR.mkdir(parents=True, exist_ok=True)
    with wave.open(str(speech.AUDIO_DIR / name), "wb") as sound:
        sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(rate)
        sound.writeframes(tone * BEEPS[version])
    return name
