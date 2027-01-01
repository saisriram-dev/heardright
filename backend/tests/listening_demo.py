"""Try the listening test on your own laptop with fake lessons. Run it from backend/ and stop it with Ctrl+C:

    python -m tests.listening_demo

It uses beeps and made-up questions, a temporary folder and a temporary database. All of it is deleted when you stop.
"""
import argparse
import tempfile
import threading
import webbrowser
from pathlib import Path

import uvicorn
from pydantic import SecretStr

from app import db, listening, runs, stats
from app.ai import cache, speech, spend
from app.pipeline import run
from app.settings import settings
from tests.fake_lessons import make_lesson

KEY = "try"


def use_only(folder: Path) -> None:
    """Nothing may reach the real data, the real database or an AI."""
    cache.CACHE_DIR, cache.UPLOADS_CACHE_DIR = folder / "cache", folder / "uploads-cache"
    speech.AUDIO_DIR, speech.UPLOADS_AUDIO_DIR = folder / "audio", folder / "uploads-audio"
    spend.SPEND_FILE, run.REPORTS_DIR = folder / "spend.json", folder / "reports"
    db.DB_FILE, runs.UPLOADS_DIR, stats.RESULTS_DIR = folder / "demo.db", folder / "uploads", folder / "results"
    settings.database_url = settings.gemini_api_key = settings.sarvam_api_key = None
    settings.cache_only, settings.uploads_enabled, settings.admin_key = True, False, SecretStr(KEY)
    listening.allow_sample = True  # so the pages carry the "Sample data" banner


def main() -> None:
    parser = argparse.ArgumentParser(description="Try the listening test with fake lessons.")
    parser.add_argument("--port", type=int, default=8010)
    parser.add_argument("--no-browser", action="store_true", help="only print the links")
    chosen = parser.parse_args()
    here = f"http://localhost:{chosen.port}"
    links = [("Telugu green", "/listen/green"), ("Telugu blue", "/listen/blue"),
             ("Hindi green", "/listen/green?lang=hi"), ("Hindi blue", "/listen/blue?lang=hi")]
    with tempfile.TemporaryDirectory(prefix="heardright-demo-", ignore_cleanup_errors=True) as folder:
        use_only(Path(folder))
        for language, lessons in listening._config()["lessons"].items():
            for lesson, id in lessons.items():
                make_lesson(id, language, lesson, is_sample=True)
        print("\nFAKE LESSONS. Low beeps = lesson A, high beeps = lesson B. 2 beeps = before, 4 beeps = after.\n")
        for name, path in links:
            print(f"  {name:13} {here}{path}")
        print(f"  {'All answers':13} {here}/admin/listening.csv?key={KEY}\n\nStop with Ctrl+C.\n", flush=True)
        if not chosen.no_browser:
            threading.Timer(2, lambda: [webbrowser.open(here + path) for _, path in links]).start()
        from app.main import app  # after use_only, so that nothing starts with the real folders
        uvicorn.run(app, host="127.0.0.1", port=chosen.port, log_level="warning")


if __name__ == "__main__":
    main()
