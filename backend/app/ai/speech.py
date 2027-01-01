"""Turn text into one sound file with Sarvam text-to-speech.

Docs: https://docs.sarvam.ai/api-reference/text-to-speech/convert
"""
import base64
import io
import re
import wave
from pathlib import Path
from typing import NamedTuple

from app.ai import cache, sarvam, spend
from app.ai.common import AIError
from app.ai.languages import SENTENCE_ENDS, Language, get_language
from app.settings import BACKEND_DIR, settings

AUDIO_DIR = BACKEND_DIR / "data" / "audio"
MAX_CHARACTERS = 2399  # every piece stays under 2,400. Sarvam itself allows 2,500.


class Sound(NamedTuple):
    path: Path
    seconds: float


def speak(text: str, language: str) -> Sound:
    """language is a code from languages.py. Gives back the path of one WAV file and its length in seconds."""
    chosen = get_language(language)
    pieces = split_text(text)
    if not pieces:
        raise AIError("There is no text to speak.")
    sounds = [_speak_piece(piece, chosen) for piece in pieces]
    if len(sounds) == 1:
        return sounds[0]
    path = AUDIO_DIR / f"{_key(text, chosen)}.wav"
    _join([sound.path for sound in sounds], path)
    return Sound(path, _seconds(path))


def pieces_to_pay(text: str, language: str) -> int:
    """How many pieces of this text have no saved sound yet. Makes no sound and costs nothing."""
    keys = {_key(piece, get_language(language)) for piece in split_text(text)}
    return sum(not (cache.load(key) and (AUDIO_DIR / f"{key}.wav").exists()) for key in keys)


def split_text(text: str, limit: int = MAX_CHARACTERS) -> list[str]:
    """Cut at sentence ends. A sentence that is too long by itself is cut between words."""
    sentences = re.split(rf"(?<=[{re.escape(SENTENCE_ENDS)}])\s+|\n+", text.strip())
    pieces: list[str] = []
    current = ""
    for sentence in sentences:
        for part in _cut_long(sentence.strip(), limit):
            if current and len(current) + 1 + len(part) > limit:
                pieces.append(current)
                current = part
            else:
                current = f"{current} {part}".strip()
    return pieces + [current] if current else pieces


def _cut_long(sentence: str, limit: int) -> list[str]:
    parts = []
    while len(sentence) > limit:
        cut = sentence.rfind(" ", 1, limit + 1)
        cut = cut if cut > 0 else limit
        parts.append(sentence[:cut].strip())
        sentence = sentence[cut:].strip()
    return parts + [sentence]


def _speak_piece(text: str, language: Language) -> Sound:
    """Each piece is saved on its own, so if piece 3 fails we do not pay for 1 and 2 again."""
    key = _key(text, language)
    path = AUDIO_DIR / f"{key}.wav"
    saved = cache.load(key)
    if saved and path.exists():
        return Sound(path, saved["answer"]["seconds"])
    cache.stop_if_cache_only(f"{settings.tts_model} ({language.english_name} voice)")

    cost = spend.voice_cost(settings.tts_model, len(text))
    spend.stop_if_over_budget(cost)
    result = sarvam.post("/text-to-speech", {
        "text": text,
        "language_code": language.sarvam_code,
        "speaker": language.voice,
        "model": settings.tts_model,
        "output_audio_codec": "wav",
    })
    spend.add(cost, voice_characters=len(text))
    path.parent.mkdir(parents=True, exist_ok=True)
    _join([io.BytesIO(base64.b64decode(audio)) for audio in result["audios"]], path)
    sound = Sound(path, _seconds(path))
    cache.save(key, model=settings.tts_model, prompt=text,
               schema_name=_voice_name(language), vote=0, answer={"file": path.name, "seconds": sound.seconds})
    return sound


def _key(text: str, language: Language) -> str:
    if not settings.tts_model:
        raise AIError("TTS_MODEL is missing. Add it to backend/.env.")
    return cache.make_key(settings.tts_model, text, None, _voice_name(language), 0)


def _voice_name(language: Language) -> str:
    return f"speech/{language.sarvam_code}/{language.voice}"


def _join(sources: list, path: Path) -> None:
    with wave.open(str(path), "wb") as joined:
        for number, source in enumerate(sources):
            with wave.open(str(source) if isinstance(source, Path) else source, "rb") as piece:
                if number == 0:
                    joined.setparams(piece.getparams())
                joined.writeframes(piece.readframes(piece.getnframes()))


def _seconds(path: Path) -> float:
    with wave.open(str(path), "rb") as sound:
        return round(sound.getnframes() / sound.getframerate(), 2)
