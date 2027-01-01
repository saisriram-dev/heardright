"""Shared by gemini.py, sarvam.py and speech.py: plain errors, waiting when a service is busy, checking answers."""
import logging
import time
from collections.abc import Callable, Iterable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from app.settings import settings

log = logging.getLogger("heardright.ai")
Answer = TypeVar("Answer", bound=BaseModel)

# 75 seconds in total, so a "too many this minute" limit has time to clear.
RETRY_WAITS = (5, 10, 20, 40)


class AIError(Exception):
    """Something went wrong with an AI call. The message is in plain words and safe to show."""


class ServiceBusy(AIError):
    """A 429 (too many requests), a 503 (overloaded) or no answer in time.

    daily = today's allowance is used up. try_again = a short wait could help.
    """

    def __init__(self, message: str, daily: bool = False, try_again: bool = True):
        super().__init__(message)
        self.daily = daily
        self.try_again = try_again and not daily


def hide_keys(text: str) -> str:
    """Services sometimes repeat the key inside an error message. Never pass that on."""
    for secret in (settings.gemini_api_key, settings.sarvam_api_key, settings.admin_key):
        if secret and secret.get_secret_value():
            text = text.replace(secret.get_secret_value(), "****")
    return text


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
            log.warning("%s is busy. Trying again in %s seconds.", service, wait)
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


def _explain(error: ValidationError) -> str:
    problems = error.errors(include_url=False, include_input=False, include_context=False)
    return "; ".join(f"{'.'.join(map(str, p['loc'])) or 'answer'}: {p['msg']}" for p in problems[:5])
