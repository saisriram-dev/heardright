"""Sarvam text model, used by the Listener. TEXT ONLY: there is no way to pass an image in here.

Docs: https://docs.sarvam.ai/api-reference/chat/chat-completions-v1
"""
import json
import re
from functools import lru_cache

import httpx

from app.ai import cache, calls, spend
from app.ai.common import AIError, Answer, ServiceBusy, ask_until_it_fits, hide_keys, wait_and_retry
from app.settings import settings

MAX_TOKENS = 20_000  # thinking uses these up too
REASONING_EFFORT = "medium"  # the same for the Listener and the Guesser, before and after. It is part of the saved-answer key.


@lru_cache
def make_client() -> httpx.Client:
    """Tests replace this with a fake."""
    if settings.sarvam_api_key is None:
        raise AIError("SARVAM_API_KEY is missing. Add it to backend/.env.")
    return httpx.Client(
        base_url="https://api.sarvam.ai",
        headers={"api-subscription-key": settings.sarvam_api_key.get_secret_value()},
        timeout=600,  # thinking takes long
    )


def ask(prompt: str, schema: type[Answer], vote: int = 0) -> Answer:
    """Ask the Listener model and get back a checked schema object."""
    if not isinstance(prompt, str):
        # Sarvam also accepts a list of parts, and a part can be an image. Only plain text may pass.
        raise TypeError("sarvam.ask takes plain text only.")
    model_name = settings.listener_model
    if not model_name:
        raise AIError("LISTENER_MODEL is missing. Add it to backend/.env.")
    rule = json_rule(schema)
    full_prompt = prompt + rule  # what is really sent, so it is also what the key is made from
    key = cache.make_key(model_name, full_prompt, None, schema.__name__, vote, effort=REASONING_EFFORT)
    saved = cache.load_answer(key, schema)
    if saved is not None:
        calls.answers.append(calls.Answered(schema.__name__, model_name, saved=True))
        return saved
    cache.stop_if_cache_only(f"{model_name} ({schema.__name__})")

    answer = ask_until_it_fits(lambda text: without_marks(_chat(model_name, text + rule, schema)), prompt, schema, "Sarvam")
    cache.save(key, model=model_name, prompt=full_prompt,
               schema_name=schema.__name__, vote=vote, answer=answer.model_dump(mode="json"))
    calls.answers.append(calls.Answered(schema.__name__, model_name, saved=False))
    return answer


def json_rule(schema: type[Answer]) -> str:
    """The end of every prompt. We ask for JSON in words, because response_format turns the model's thinking off."""
    whole = schema.model_json_schema()
    boxes = whole.get("properties", {})
    allowed = [box.get("enum") for box in boxes.values()]
    if allowed and allowed[0] and all(same == allowed[0] for same in allowed) and all(len(str(one)) == 1 for one in allowed[0]):
        example = ", ".join(f'"{name}": "<letter>"' for name in boxes)
        return ("\n\nAnswer with only a JSON object, one allowed letter for each question, and no other words.\n"
                f"Allowed letters: {', '.join(allowed[0])}\nWrite it like this: {{{example}}}")
    return ("\n\nAnswer with only a JSON object that fits this JSON schema, and no other words:\n"
            + json.dumps(whole, ensure_ascii=False))


def without_marks(text: str) -> str:
    """Some answers have ``` marks around the JSON. The schema still checks what is inside."""
    found = re.fullmatch(r"\s*```(?:json)?(.*?)```\s*", text, re.DOTALL | re.IGNORECASE)
    return found[1].strip() if found else text


def _chat(model_name: str, prompt: str, schema: type[Answer]) -> str:
    # A token is at least one byte, so this is the most the call can cost.
    spend.stop_if_over_budget(spend.text_cost(model_name, len(prompt.encode("utf-8")), MAX_TOKENS))
    result = post("/v1/chat/completions", {
        "model": model_name,
        "messages": [{"role": "user", "content": prompt}],
        "reasoning_effort": REASONING_EFFORT,
        "max_tokens": MAX_TOKENS,
    })
    usage = result["usage"]
    tokens_in, tokens_out = usage["prompt_tokens"], usage["completion_tokens"]
    spend.add(spend.text_cost(model_name, tokens_in, tokens_out), text_tokens_in=tokens_in, text_tokens_out=tokens_out)
    choice = result["choices"][0]
    if choice.get("finish_reason") == "length":  # checked after the cost is counted
        raise AIError(f"Sarvam stopped before it finished: it used up all {MAX_TOKENS} tokens (max_tokens) for {schema.__name__}.")
    return choice["message"]["content"] or ""


def post(path: str, payload: dict) -> dict:
    """One Sarvam request, with plain errors. speech.py uses this too."""
    return wait_and_retry(lambda: _post_once(path, payload), "Sarvam")


def _post_once(path: str, payload: dict) -> dict:
    client = make_client()
    try:
        response = client.post(path, json=payload)
    except httpx.HTTPError as error:
        raise AIError(f"Could not reach Sarvam ({type(error).__name__}). Check the internet connection.") from None
    if response.status_code == 200:
        return response.json()
    if response.status_code == 402:
        raise AIError("Sarvam credits are finished")
    message = hide_keys(response.text[:500])
    if response.status_code == 429:
        raise ServiceBusy(f"Sarvam limit reached: {message}")
    raise AIError(f"Sarvam said no ({response.status_code}): {message}")
