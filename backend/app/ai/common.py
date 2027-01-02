"""Shared by gemini.py, claude_code.py, sarvam.py and speech.py: plain errors, waiting when a service is busy, checking answers."""
import logging
import re
import time
from collections.abc import Callable, Iterable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.settings import settings

log = logging.getLogger("heardright.ai")
Answer = TypeVar("Answer", bound=BaseModel)

# 75 seconds in total, so a "too many this minute" limit has time to clear.
RETRY_WAITS = (5, 10, 20, 40)
# "eyes" has a small limit, so one call is sent again at most 2 times, whatever went wrong. Also 75 seconds in total.
EYES_RETRY_WAITS = (20, 55)


class AIError(Exception):
    """Something went wrong with an AI call. The message is in plain words and safe to show."""


class ServiceBusy(AIError):
    """A 429 (too many requests), a 503 (overloaded) or no answer in time.

    daily = today's allowance is used up. try_again = a short wait could help.
    status and reason = what the service itself said, for the screen.
    """

    def __init__(self, message: str, daily: bool = False, try_again: bool = True,
                 status: int | None = None, reason: str = ""):
        super().__init__(message)
        self.short = ": ".join(str(part) for part in (status, reason) if part)
        self.daily = daily
        self.try_again = try_again and not daily


class EyesUnavailable(AIError):
    """"eyes" cannot answer now, and no other model may do this job."""


def hide_keys(text: str) -> str:
    """Services sometimes repeat the key inside an error message. Never pass that on."""
    for secret in (settings.gemini_api_key, settings.sarvam_api_key, settings.admin_key):
        if secret and secret.get_secret_value():
            text = text.replace(secret.get_secret_value(), "****")
    return re.sub(r"AIza[\w-]{20,}|sk-ant-[\w-]+", "****", text)  # keys of Google and Anthropic that are not in our settings


def shorten(text: str, most: int = 200) -> str:
    """One line for the screen. Hide the keys first: half a key would not be found any more."""
    text = " ".join(text.split())
    return text if len(text) <= most else text[:most].rstrip() + "..."


def mime_type(image: bytes) -> str:
    if image.startswith(b"\x89PNG"):
        return "image/png"
    if image.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if image[:4] == b"RIFF" and image[8:12] == b"WEBP":
        return "image/webp"
    raise AIError("The image must be a PNG, JPEG or WebP file.")


def wait_and_retry(call: Callable, service: str, waits: Iterable[int] = RETRY_WAITS):
    """Run call(). If the service is busy, wait and try again, once for each wait, unless waiting cannot help."""
    waits = iter(waits)
    while True:
        try:
            return call()
        except ServiceBusy as error:
            wait = next(waits, None) if error.try_again else None
            if wait is None:
                raise
            log.warning("%s is busy%s. Trying again in %s seconds.", service, f" ({error.short})" if error.short else "", wait)
            time.sleep(wait)


def ask_until_it_fits(send: Callable[[str], str], prompt: str, schema: type[Answer], service: str) -> Answer:
    """send(prompt) returns JSON text. If it does not fit the schema, ask once more and say why."""
    try:
        return schema.model_validate_json(send(prompt))
    except ValidationError as error:
        problem = _explain(error)
    log.warning("%s gave an answer in the wrong shape. Asking once more.", service)
    retry = f"{prompt}\n\nYour last answer did not fit the JSON schema:\n{problem}\nAnswer again with JSON that fits."
    try:
        return schema.model_validate_json(send(retry))
    except ValidationError as error:
        problem = _explain(error)
    raise AIError(f"{service} answered twice in the wrong shape for {schema.__name__}. Last problem: {problem}")


def ask_with_few_retries(call: Callable[[str], str], prompt: str, schema: type[Answer], service: str) -> Answer:
    """Like ask_until_it_fits, but a busy service and a wrong shape together still give at most 2 retries."""
    waits = iter(EYES_RETRY_WAITS)
    sent = False

    def send(text: str) -> str:
        nonlocal sent
        if sent and next(waits, None) is None:
            raise AIError(f"{service} answered in the wrong shape, and this call was already sent {len(EYES_RETRY_WAITS) + 1} times.")
        sent = True
        return wait_and_retry(lambda: call(text), service, waits)
    return ask_until_it_fits(send, prompt, schema, service)


def _explain(error: ValidationError) -> str:
    problems = error.errors(include_url=False, include_input=False, include_context=False)
    return "; ".join(f"{'.'.join(map(str, p['loc'])) or 'answer'}: {p['msg']}" for p in problems[:5])
