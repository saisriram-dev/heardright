"""One tiny real request to each AI service. Run it from backend/:  python -m app.ai.smoke

It ignores saved answers, because a saved answer would not prove the service works today.
Cost: a few paise of Sarvam credit each time.
"""
import json
import logging
import struct
import sys
import tempfile
import zlib
from pathlib import Path

from pydantic import BaseModel

from app.ai import cache, gemini, sarvam, speech, spend
from app.ai.common import hide_keys
from app.ai.languages import SMOKE_TEST, get_language
from app.settings import BACKEND_DIR, settings


class Colour(BaseModel):
    colour: str


class Sum(BaseModel):
    answer: int


def red_square(size: int = 64) -> bytes:
    """A tiny PNG, so the picture path is tested too."""
    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    rows = (b"\x00" + b"\xff\x00\x00" * size) * size
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b"")


def check_gemini() -> str:
    answer = gemini.ask("What colour is this square? One English word.", red_square(), schema=Colour)
    # The cache folder is empty at the start, so the only file in it says which model really answered.
    record = json.loads(next(cache.CACHE_DIR.glob("*.json")).read_text(encoding="utf-8"))
    return f"{record['model']} saw a red square and said {answer.colour!r}"


def check_sarvam() -> str:
    answer = sarvam.ask("What is 2 + 3?", Sum)
    return f"was asked 2 + 3 and said {answer.answer}"


def check_speech(code: str) -> str:
    language = get_language(code)
    sound = speech.speak(f"{language.own_name}. {language.lesson_doesnt_say}.", code)
    return f"{sound.seconds} seconds, saved in {sound.path}"


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    logging.basicConfig(level=logging.WARNING, format="  note: %(message)s", stream=sys.stdout)
    checks = [("Gemini", check_gemini),
              (f"Sarvam text ({settings.listener_model})", check_sarvam)]
    for code in SMOKE_TEST:
        checks.append((f"Sarvam voice, {get_language(code).english_name} ({settings.tts_model})",
                       lambda code=code: check_speech(code)))
    failed = 0
    speech.AUDIO_DIR = BACKEND_DIR / "data" / "smoke"
    with tempfile.TemporaryDirectory() as empty_cache:
        cache.CACHE_DIR = Path(empty_cache)
        for name, check in checks:
            try:
                print(f"OK       {name}: {check()}")
            except Exception as error:
                failed += 1
                print(f"PROBLEM  {name}: {hide_keys(str(error) or type(error).__name__)}")
    print(spend.summary())
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
