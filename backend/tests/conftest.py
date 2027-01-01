import pytest
from pydantic import SecretStr

from app.ai import cache, common, gemini, sarvam, speech, spend
from app.settings import settings


@pytest.fixture(autouse=True)
def safe_ai(monkeypatch, tmp_path):
    """No internet, no real keys, no real waiting, and nothing written into backend/data."""
    def no_internet():
        raise AssertionError("This test tried to call a real AI")

    monkeypatch.setattr(gemini, "make_client", no_internet)
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    monkeypatch.setattr(sarvam, "make_client", no_internet)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(speech, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(spend, "SPEND_FILE", tmp_path / "spend.json")
    for name, value in {
        "gemini_api_key": SecretStr("gemini-secret"), "sarvam_api_key": SecretStr("sarvam-secret"),
        "gemini_eyes_model": "eyes-model", "gemini_fast_model": "fast-model",
        "listener_model": "sarvam-105b", "tts_model": "bulbul:v3",
        "sarvam_budget_rupees": 220, "cache_only": False,
    }.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture
def waits(monkeypatch) -> list:
    """The waits that would have happened."""
    seen = []
    monkeypatch.setattr(common.time, "sleep", seen.append)
    return seen
