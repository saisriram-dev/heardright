"""Gemini: the model that can see the page. Uses the Interactions API.

Docs: https://ai.google.dev/gemini-api/docs/structured-output
"""
import base64
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Literal

from google import genai
from google.genai import types

from app.ai import cache, calls
from app.ai.common import AIError, Answer, EyesUnavailable, ServiceBusy, ask_with_few_retries, hide_keys, log, mime_type, shorten
from app.settings import settings


@lru_cache
def make_client():
    """Tests replace this with a fake."""
    if settings.gemini_api_key is None:
        raise AIError("GEMINI_API_KEY is missing. Add it to backend/.env.")
    return genai.Client(
        api_key=settings.gemini_api_key.get_secret_value(),
        http_options=types.HttpOptions(
            timeout=180_000,  # milliseconds
            # The SDK retries a 429 by itself. Turned off, or its retries would multiply ours.
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )


# When "eyes" has used up its daily limit: the moment we may try it again. None = not used up.
_eyes_back_at: datetime | None = None


def ask(prompt: str, image: bytes | None = None, *, schema: type[Answer],
        model: Literal["eyes", "fast"] = "eyes", vote: int = 0, eyes_only: bool = False,
        close_up: bytes | None = None) -> Answer:
    """Ask Gemini and get back a checked schema object. image = the bytes of a PNG, JPEG or WebP file.
    close_up = a second picture, sent after the first.

    If "eyes" stays busy, "fast" answers this one call. If the daily limit of "eyes" is used up,
    "fast" answers until the limit resets.
    eyes_only = never use "fast": stop with EyesUnavailable instead. Every job that makes a real exam needs this.
    """
    global _eyes_back_at
    question = (prompt, image, schema, vote, close_up)
    model_name = _model_name(model)
    saved = _saved(model_name, *question)
    if saved is not None:
        return saved
    if model == "fast":
        return _ask_and_save(model_name, *question)

    if eyes_only:
        return _ask_eyes_or_stop(model_name, *question)

    fast_name = _model_name("fast")
    if settings.cache_only:
        reason = "has no saved answer"
    elif _eyes_back_at and datetime.now(timezone.utc) < _eyes_back_at:
        reason = "has used up its daily limit"
    else:
        try:
            return _ask_and_save(model_name, *question)
        except ServiceBusy as error:
            if error.daily:
                _eyes_back_at = _next_daily_reset()
            reason = f"could not answer ({error})"
    saved = _saved(fast_name, *question)
    if saved is None:
        cache.stop_if_cache_only(f"{model_name} or {fast_name} ({schema.__name__})")
    log.warning("%s %s. Using %s for this question.", model_name, reason, fast_name)
    return saved if saved is not None else _ask_and_save(fast_name, *question)


def _ask_eyes_or_stop(model_name: str, *question) -> Answer:
    global _eyes_back_at
    why = ""
    if not (_eyes_back_at and datetime.now(timezone.utc) < _eyes_back_at):
        try:
            return _ask_and_save(model_name, *question)
        except ServiceBusy as error:
            if not error.daily:
                raise EyesUnavailable(f'Stopped: "eyes" ({model_name}) is too busy right now ({error.short}). Try again in a few minutes. '
                                      'The weaker "fast" model was not used.') from None
            _eyes_back_at, why = _next_daily_reset(), f" ({error.short})"
    raise EyesUnavailable(f'Stopped: "eyes" ({model_name}) has used up its daily limit{why}. Try again after '
                          f'{_eyes_back_at.astimezone():%d %B, %H:%M} (this computer\'s time). '
                          'The weaker "fast" model was not used.')


def _saved(model_name: str, prompt: str, image: bytes | None, schema: type[Answer], vote: int,
           close_up: bytes | None) -> Answer | None:
    answer = cache.load_answer(cache.make_key(model_name, prompt, image, schema.__name__, vote, close_up), schema)
    if answer is not None:
        calls.answers.append(calls.Answered(schema.__name__, model_name, saved=True))
    return answer


def _ask_and_save(model_name: str, prompt: str, image: bytes | None, schema: type[Answer], vote: int,
                  close_up: bytes | None) -> Answer:
    """The answer is always saved under the model that gave it."""
    cache.stop_if_cache_only(f"{model_name} ({schema.__name__})")
    answer = ask_with_few_retries(lambda text: _call(model_name, text, image, schema, close_up), prompt, schema, "Gemini")
    cache.save(cache.make_key(model_name, prompt, image, schema.__name__, vote, close_up), model=model_name, prompt=prompt,
               schema_name=schema.__name__, vote=vote, answer=answer.model_dump(mode="json"))
    calls.answers.append(calls.Answered(schema.__name__, model_name, saved=False))
    return answer


def _next_daily_reset() -> datetime:
    """Google resets at midnight Pacific time: 08:00 UTC in winter. In summer this is one hour late, which is safe."""
    now = datetime.now(timezone.utc)
    reset = now.replace(hour=8, minute=0, second=0, microsecond=0)
    return reset if now < reset else reset + timedelta(days=1)


def _model_name(model: str) -> str:
    names = {"eyes": settings.gemini_eyes_model, "fast": settings.gemini_fast_model}
    if model not in names:
        raise AIError(f'model must be "eyes" or "fast", not {model!r}.')
    if not names[model]:
        raise AIError(f"GEMINI_{model.upper()}_MODEL is missing. Add it to backend/.env.")
    return names[model]


def _call(model_name: str, prompt: str, image: bytes | None, schema: type[Answer], close_up: bytes | None) -> str:
    parts = [{"type": "text", "text": prompt}]
    for picture in (image, close_up):
        if picture is not None:
            parts.append({"type": "image", "data": base64.b64encode(picture).decode("ascii"), "mime_type": mime_type(picture)})
    client = make_client()
    if model_name == settings.gemini_eyes_model:
        calls.count_eyes(model_name)
    calls.requests[model_name] += 1
    try:
        result = client.interactions.create(
            model=model_name,
            input=parts,
            response_format={"type": "text", "mime_type": "application/json", "schema": schema.model_json_schema()},
            store=False,  # do not keep our pages on Google's side
        )
    except Exception as error:
        status = getattr(error, "status_code", None)
        message = hide_keys(str(error))
        said = {"status": status, "reason": _short_reason(error)}
        if status == 429:
            # Google's docs do not say how a daily limit looks. Its quota names contain "PerDay".
            squashed = message.lower().replace(" ", "").replace("_", "")
            raise ServiceBusy(f"Gemini limit reached (429): {message}", daily="perday" in squashed or "daily" in squashed, **said) from None
        if status == 503:
            raise ServiceBusy(f"Gemini is overloaded (503): {message}", **said) from None
        if type(error).__name__ == "APITimeoutError":
            # We already waited for the full timeout, so do not wait again.
            raise ServiceBusy("Gemini did not answer in time", try_again=False, reason="no answer in time") from None
        raise AIError(f"Gemini call to {model_name} failed ({status or type(error).__name__}): {message}") from None
    return result.output_text or ""


def _short_reason(error: Exception) -> str:
    """Only Google's own sentence, without the details around it."""
    body = getattr(error, "body", None)
    if isinstance(body, list) and body:
        body = body[0]
    if isinstance(body, dict):
        inner = body.get("error", body)
        said = inner.get("message") if isinstance(inner, dict) else inner
        if said:
            return shorten(hide_keys(str(said)))
    return shorten(hide_keys(str(error)))
