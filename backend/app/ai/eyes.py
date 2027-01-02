"""The "eyes" jobs: Reader, Examiner, Sighted checker and Describer. EYES_PROVIDER in backend/.env says who does them.

There is no switching by itself: a run uses one provider from start to end, and stops if that one cannot answer.
"""
from app.ai import claude_code, gemini
from app.ai.common import Answer
from app.settings import settings


def ask(prompt: str, image: bytes, *, schema: type[Answer], close_up: bytes | None = None) -> Answer:
    """image = the page. close_up = a second picture, sent after the first."""
    more = {} if close_up is None else {"close_up": close_up}
    if _is_claude():
        return claude_code.ask(prompt, image, schema=schema, **more)
    return gemini.ask(prompt, image, schema=schema, eyes_only=True, **more)


def model_name() -> str:
    """The real name of the model. Answers and reports are saved under it."""
    return claude_code.MODEL if _is_claude() else settings.gemini_eyes_model or ""


def service() -> str:
    return "Claude" if _is_claude() else "Gemini"


def stop_if_not_allowed() -> None:
    """The online server calls this when it starts."""
    if _is_claude():
        claude_code.stop_if_online()


def _is_claude() -> bool:
    return settings.eyes_provider == "claude_code"
