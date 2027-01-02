"""Every AI answer is saved in backend/data/cache/ as JSON. Same question again = no new call.

What is made for an uploaded page goes to backend/data/uploads/ instead, which git ignores.
"""
import hashlib
import json
import os
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path

from pydantic import ValidationError

from app.ai.common import AIError, Answer, log
from app.settings import BACKEND_DIR, settings

CACHE_DIR = BACKEND_DIR / "data" / "cache"
UPLOADS_CACHE_DIR = BACKEND_DIR / "data" / "uploads" / "cache"

_for_upload: ContextVar[bool] = ContextVar("for_upload", default=False)


@contextmanager
def for_upload(yes: bool = True):
    """Inside this, new answers and sounds are saved in the folder for uploads."""
    token = _for_upload.set(yes)
    try:
        yield
    finally:
        _for_upload.reset(token)


def folders(usual: Path, uploads: Path) -> list[Path]:
    """Where to look, the first one is where new files go. Work on a book page never uses a file from an upload."""
    return [uploads, usual] if _for_upload.get() else [usual]


class NotSaved(AIError):
    """CACHE_ONLY=1 and there is no saved answer."""


def make_key(model: str, prompt: str, image: bytes | None, schema_name: str, vote: int,
             close_up: bytes | None = None, effort: str | None = None) -> str:
    """effort = the thinking level. Only Sarvam text answers give one."""
    image_hash = hashlib.sha256(image).hexdigest() if image is not None else None
    parts = [model, prompt, image_hash, schema_name, vote]
    if close_up is not None:  # only then, so that all older saved answers keep their keys
        parts.append(hashlib.sha256(close_up).hexdigest())
    if effort is not None:  # the same here
        parts.append(f"effort={effort}")
    parts = json.dumps(parts, ensure_ascii=False)
    return hashlib.sha256(parts.encode("utf-8")).hexdigest()


def load(key: str) -> dict | None:
    for folder in folders(CACHE_DIR, UPLOADS_CACHE_DIR):
        path = folder / f"{key}.json"
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    return None


def load_answer(key: str, schema: type[Answer]) -> Answer | None:
    """The saved answer, or None if there is none or the schema has changed since it was saved."""
    saved = load(key)
    if saved is None:
        return None
    try:
        return schema.model_validate(saved["answer"])
    except ValidationError:
        log.warning("A saved %s answer no longer fits the schema, so it is not used.", schema.__name__)
        return None


def save(key: str, *, model: str, prompt: str, schema_name: str, vote: int, answer: dict) -> None:
    """model = the model that really answered. The key must be made from that same name."""
    record = {
        "model": model, "schema": schema_name, "vote": vote,
        "saved_at": datetime.now(timezone.utc).isoformat(), "prompt": prompt, "answer": answer,
    }
    write_json(folders(CACHE_DIR, UPLOADS_CACHE_DIR)[0] / f"{key}.json", record)


def stop_if_cache_only(what: str) -> None:
    """Call this after a miss and before any AI call."""
    if settings.cache_only:
        raise NotSaved(f"CACHE_ONLY=1 and there is no saved answer for {what}. "
                       "Run it once with CACHE_ONLY=0 to save one.")


def write_json(path: Path, data: dict) -> None:
    """Write to a side file first, so a crash cannot leave half a file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    side_file = path.with_suffix(f".{os.getpid()}-{threading.get_ident()}.tmp")  # two runs can save at once
    side_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    side_file.replace(path)
