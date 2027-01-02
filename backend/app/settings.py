"""Settings come from backend/.env. The names are explained in env.example.txt."""
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8-sig",  # Notepad and PowerShell can add a hidden mark at the start
        env_ignore_empty=True,          # "SARVAM_API_KEY=" counts as missing
        extra="ignore",
    )

    # SecretStr prints as ****, so a key cannot leak into a log by accident.
    gemini_api_key: SecretStr | None = None
    sarvam_api_key: SecretStr | None = None
    admin_key: SecretStr | None = None

    # Who does the "eyes" jobs. "claude_code" works only on a laptop, and its one fixed model is in ai/claude_code.py.
    eyes_provider: Literal["gemini", "claude_code"] = "gemini"

    # No default names here: models are chosen in .env, never in code.
    gemini_eyes_model: str | None = None
    gemini_fast_model: str | None = None
    listener_model: str | None = None
    tts_model: str | None = None
    tts_speaker: str | None = None

    sarvam_budget_rupees: float = 220
    database_url: SecretStr | None = None  # can contain a password
    allowed_origins: str = "http://localhost:5173"  # split with commas for more than one
    cache_only: bool = False
    uploads_enabled: bool = False  # off = nobody can start a new run on the website
    render: bool = False  # Render sets RENDER=true by itself. Never set it on a laptop.

    @property
    def origins(self) -> list[str]:
        parts = (part.strip().rstrip("/") for part in self.allowed_origins.split(","))
        return [part for part in parts if part]

    @property
    def missing_keys(self) -> list[str]:
        """Names only, never values."""
        names = ("gemini_api_key", "sarvam_api_key", "admin_key")
        if self.render:  # there the disk is emptied at every restart, so without Postgres all answers would be lost
            names += ("database_url",)
        return [name.upper() for name in names if getattr(self, name) is None]


settings = Settings()
