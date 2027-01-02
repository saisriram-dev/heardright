import socket

import pytest
from pydantic import SecretStr

from app import db, listening, runs, stats, visitors
from app.ai import cache, calls, claude_code, common, gemini, sarvam, speech, spend
from app.pipeline import run
from app.settings import BACKEND_DIR, settings

THIS_COMPUTER = ("127.0.0.1", "::1", "localhost")  # Windows itself needs this for the test web server
REAL_FOLDERS = [BACKEND_DIR / "data" / name for name in ("cache", "demo", "audio", "uploads")] + [BACKEND_DIR / "eval" / "results", runs.UPLOADS_DIR]


REAL_DATABASE = db.DB_FILE


@pytest.fixture
def tried() -> list[str]:
    """Every try to reach the internet or a real AI in this test."""
    return []


@pytest.fixture(autouse=True)
def no_network(monkeypatch, tried):
    """Any try to leave this computer is stopped. The test also fails if its own code hides the error."""
    def stop(host):
        tried.append(str(host))
        raise AssertionError(f"This test tried to use the network: {host}")

    def guard(real):
        def connect(self, address):
            if isinstance(address, tuple) and address[0] not in THIS_COMPUTER:
                stop(address[0])
            return real(self, address)
        return connect

    real_lookup = socket.getaddrinfo

    def lookup(host, *more, **named):
        if host is not None and host not in THIS_COMPUTER:
            stop(host)
        return real_lookup(host, *more, **named)

    monkeypatch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))
    monkeypatch.setattr(socket, "getaddrinfo", lookup)
    yield
    assert not tried, f"This test tried to use the network: {tried}"


@pytest.fixture(autouse=True)
def safe_ai(monkeypatch, tmp_path, tried):
    """No internet, no real keys, no real waiting, and nothing written into backend/data."""
    calls.reset()

    def no_internet():
        tried.append("a real AI")
        raise AssertionError("This test tried to call a real AI")

    monkeypatch.setattr(gemini, "make_client", no_internet)
    monkeypatch.setattr(gemini, "_eyes_back_at", None)
    monkeypatch.setattr(claude_code, "command", no_internet)
    monkeypatch.setattr(sarvam, "make_client", no_internet)
    monkeypatch.setattr(cache, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(speech, "AUDIO_DIR", tmp_path / "audio")
    monkeypatch.setattr(cache, "UPLOADS_CACHE_DIR", tmp_path / "upload-files" / "cache")
    monkeypatch.setattr(speech, "UPLOADS_AUDIO_DIR", tmp_path / "upload-files" / "audio")
    monkeypatch.setattr(spend, "OLD_FILE", tmp_path / "spend.json")
    monkeypatch.setattr(run, "REPORTS_DIR", tmp_path / "reports")
    monkeypatch.setattr(db, "DB_FILE", tmp_path / "test.db")
    monkeypatch.setattr(runs, "UPLOADS_DIR", tmp_path / "uploads")
    monkeypatch.setattr(stats, "RESULTS_DIR", tmp_path / "results")
    monkeypatch.setattr(listening, "allow_sample", False)
    visitors.uploads.clear(), visitors.retests.clear()
    for name, value in {
        "gemini_api_key": SecretStr("gemini-secret"), "sarvam_api_key": SecretStr("sarvam-secret"), "admin_key": None,
        "eyes_provider": "gemini", "gemini_eyes_model": "eyes-model", "gemini_fast_model": "fast-model",
        "listener_model": "sarvam-105b", "tts_model": "bulbul:v3",
        "sarvam_budget_rupees": 220, "cache_only": False, "database_url": None, "uploads_enabled": False, "render": False,
    }.items():
        monkeypatch.setattr(settings, name, value)


@pytest.fixture(autouse=True, scope="session")
def real_folders_stay_the_same():
    """Fake answers, audio and reports must never land in the real folders."""
    def look():
        files = [file for folder in REAL_FOLDERS for file in folder.rglob("*") if file.is_file()]
        return {file: file.stat().st_mtime_ns for file in [*files, BACKEND_DIR / "data" / "spend.json", REAL_DATABASE] if file.exists()}
    before = look()
    yield
    assert look() == before, "a test changed a real data folder"


@pytest.fixture
def waits(monkeypatch) -> list:
    """The waits that would have happened."""
    seen = []
    monkeypatch.setattr(common.time, "sleep", seen.append)
    return seen
