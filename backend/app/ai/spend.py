"""A running estimate of Sarvam spending, kept in backend/data/spend.json.

Prices: https://docs.sarvam.ai/api/getting-started/pricing (pay as you go, before GST, read 1 January 2027).
"""
import json
import threading

from app.ai.cache import write_json
from app.ai.common import AIError
from app.settings import BACKEND_DIR, settings

SPEND_FILE = BACKEND_DIR / "data" / "spend.json"

# Rupees per 1 million tokens: (input, output). Thinking counts as output.
TEXT_PRICES = {"sarvam-105b": (10, 25), "sarvam-105b-conversations": (10, 25)}
# Rupees per 1,000 characters.
VOICE_PRICES = {"bulbul:v3": 3, "bulbul:v4-flash": 2}

_lock = threading.RLock()  # Windows cannot replace a file while another run reads it


class BudgetReached(AIError):
    pass


def text_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    price_in, price_out = _price(TEXT_PRICES, model)
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def voice_cost(model: str, characters: int) -> float:
    return characters * _price(VOICE_PRICES, model) / 1000


def totals() -> dict:
    try:
        with _lock:
            if not SPEND_FILE.exists():
                return {"text_tokens_in": 0, "text_tokens_out": 0, "voice_characters": 0, "rupees": 0.0}
            return json.loads(SPEND_FILE.read_text(encoding="utf-8"))
    except ValueError:
        # Starting again from zero would hide real spending.
        raise AIError(f"{SPEND_FILE} is damaged, so the spending so far is unknown. Fix it before calling Sarvam.")


def stop_if_over_budget(next_cost: float) -> None:
    """Call this before every Sarvam call, with the most that call could cost."""
    spent = totals()["rupees"]
    if spent + next_cost > settings.sarvam_budget_rupees:
        raise BudgetReached(
            f"Stopped before calling Sarvam: about ₹{spent:.2f} is spent, the next call could cost ₹{next_cost:.2f}, "
            f"and the limit is ₹{settings.sarvam_budget_rupees:.2f} (SARVAM_BUDGET_RUPEES in backend/.env)."
        )


def add(rupees: float, *, text_tokens_in: int = 0, text_tokens_out: int = 0, voice_characters: int = 0) -> None:
    with _lock:
        now = totals()
        now["text_tokens_in"] += text_tokens_in
        now["text_tokens_out"] += text_tokens_out
        now["voice_characters"] += voice_characters
        now["rupees"] = round(now["rupees"] + rupees, 6)
        write_json(SPEND_FILE, now)


def summary() -> str:
    """Every script prints this at the end."""
    now = totals()
    return (f"Sarvam spend so far (estimate, before GST): ₹{now['rupees']:.2f} of ₹{settings.sarvam_budget_rupees:.2f}. "
            f"Text tokens: {now['text_tokens_in']} in, {now['text_tokens_out']} out. "
            f"Voice characters: {now['voice_characters']}.")


def _price(prices: dict, model: str):
    if model not in prices:
        raise AIError(f"No price is known for the Sarvam model {model}. Add it to backend/app/ai/spend.py first.")
    return prices[model]
