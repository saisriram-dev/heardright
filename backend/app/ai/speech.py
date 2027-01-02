"""Turn text into one MP3 file with Sarvam text-to-speech.

Docs: https://docs.sarvam.ai/api-reference/text-to-speech/convert
"""
import base64
import io
import re
import wave
from pathlib import Path
from typing import NamedTuple

import lameenc

from app.ai import cache, sarvam, spend
from app.ai.common import AIError
from app.ai.languages import SENTENCE_ENDS, Language, get_language
from app.settings import BACKEND_DIR, settings

AUDIO_DIR = BACKEND_DIR / "data" / "audio"
UPLOADS_AUDIO_DIR = BACKEND_DIR / "data" / "uploads" / "audio"  # git ignores this one
MAX_CHARACTERS = 2399  # every piece stays under 2,400. Sarvam itself allows 2,500.
MP3_KILOBITS = 64       # a second. Plenty for one voice.


class Sound(NamedTuple):
    path: Path
    seconds: float


def speak(text: str, language: str) -> Sound:
    """language is a code from languages.py. Gives back the path of one MP3 file and its length in seconds."""
    chosen = get_language(language)
    pieces = split_text(text)
    if not pieces:
        raise AIError("There is no text to speak.")
    sounds = [_speak_piece(piece, chosen) for piece in pieces]
    if len(sounds) == 1:
        return sounds[0]
    path = _new_path(_key(text, chosen))
    # An MP3 file is a row of small frames, so files made with the same settings can simply be put one after the other.
    path.write_bytes(b"".join(sound.path.read_bytes() for sound in sounds))
    return Sound(path, round(sum(sound.seconds for sound in sounds), 2))


def pieces_to_pay(text: str, language: str) -> int:
    """How many pieces of this text have no saved sound yet. Makes no sound and costs nothing."""
    keys = {_key(piece, get_language(language)) for piece in split_text(text)}
    return sum(not (cache.load(key) and _saved_path(key)) for key in keys)


def find_sound(name: str) -> Path | None:
    """The file behind an address like /audio/<name>, for a book page or an upload."""
    return next((folder / name for folder in (AUDIO_DIR, UPLOADS_AUDIO_DIR) if (folder / name).is_file()), None)


def _saved_path(key: str) -> Path | None:
    paths = (folder / f"{key}.mp3" for folder in cache.folders(AUDIO_DIR, UPLOADS_AUDIO_DIR))
    return next((path for path in paths if path.exists()), None)


def _new_path(key: str) -> Path:
    return cache.folders(AUDIO_DIR, UPLOADS_AUDIO_DIR)[0] / f"{key}.mp3"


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
    saved, path = cache.load(key), _saved_path(key)
    if saved and path:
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
    path = _new_path(key)
    sound = Sound(path, _save_mp3([base64.b64decode(audio) for audio in result["audios"]], path))
    cache.save(key, model=settings.tts_model, prompt=text,
               schema_name=_voice_name(language), vote=0, answer={"file": path.name, "seconds": sound.seconds})
    return sound


def _key(text: str, language: Language) -> str:
    if not settings.tts_model:
        raise AIError("TTS_MODEL is missing. Add it to backend/.env.")
    return cache.make_key(settings.tts_model, text, None, _voice_name(language), 0)


def _voice_name(language: Language) -> str:
    return f"speech/{language.sarvam_code}/{language.voice}"


def _save_mp3(recordings: list[bytes], path: Path) -> float:
    """WAV recordings in, one MP3 file out, about 6 times smaller. Gives back its length in seconds."""
    samples, rate, channels = b"", 0, 0
    for recording in recordings:
        with wave.open(io.BytesIO(recording), "rb") as sound:
            if sound.getsampwidth() != 2 or (rate and (rate, channels) != (sound.getframerate(), sound.getnchannels())):
                raise AIError("The voice sent a kind of sound that we cannot save as MP3.")
            rate, channels = sound.getframerate(), sound.getnchannels()
            samples += sound.readframes(sound.getnframes())
    encoder = lameenc.Encoder()
    encoder.silence()
    encoder.set_in_sample_rate(rate)
    encoder.set_channels(channels)
    encoder.set_bit_rate(MP3_KILOBITS)
    encoder.set_quality(2)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(bytes(encoder.encode(samples) + encoder.flush()))
    return round(len(samples) / (2 * channels * rate), 2)
