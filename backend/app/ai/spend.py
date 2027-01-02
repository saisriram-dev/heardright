"""A running estimate of Sarvam spending, kept in the database, so a restart of the online server does not forget it.

The laptop and the online server have different databases, so each counts only its own spending.

Prices: https://docs.sarvam.ai/api/getting-started/pricing (pay as you go, before GST, read 1 January 2027).
"""
import json

from app import db
from app.ai.common import AIError
from app.settings import BACKEND_DIR, settings

OLD_FILE = BACKEND_DIR / "data" / "spend.json"  # where the total was until 2 January 2027. Read once, never written.
NAMES = ("text_tokens_in", "text_tokens_out", "voice_characters", "rupees")

# Rupees per 1 million tokens: (input, output). Thinking counts as output.
TEXT_PRICES = {"sarvam-105b": (10, 25), "sarvam-105b-conversations": (10, 25)}
# Rupees per 1,000 characters.
VOICE_PRICES = {"bulbul:v3": 3, "bulbul:v4-flash": 2}


class BudgetReached(AIError):
    pass


def text_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    price_in, price_out = _price(TEXT_PRICES, model)
    return (tokens_in * price_in + tokens_out * price_out) / 1_000_000


def voice_cost(model: str, characters: int) -> float:
    return characters * _price(VOICE_PRICES, model) / 1000


def totals() -> dict:
    """Before the first use of a new database, the total of the old file is taken over, if there is one."""
    row = _ask_database(db.load_spend)
    if row is None:
        _ask_database(db.start_spend, *_old_file())
        row = _ask_database(db.load_spend)
    return dict(zip(NAMES, row))


def _old_file() -> list:
    if not OLD_FILE.exists():
        return [0, 0, 0, 0.0]
    try:
        old = json.loads(OLD_FILE.read_text(encoding="utf-8"))
        return [old[name] for name in NAMES]
    except (ValueError, KeyError, TypeError):
        # Starting again from zero would hide real spending.
        raise AIError(f"{OLD_FILE} is damaged, so the spending so far is unknown. Fix it before calling Sarvam.") from None


def _ask_database(ask, *values):
    """If the total cannot be read or written, no more money may be spent."""
    try:
        return ask(*values)
    except Exception as error:
        raise AIError(f"The database with the Sarvam spending did not answer ({type(error).__name__}), so Sarvam is not called.") from None


def stop_if_over_budget(next_cost: float) -> None:
    """Call this before every Sarvam call, with the most that call could cost."""
    spent = totals()["rupees"]
    if spent + next_cost > settings.sarvam_budget_rupees:
        raise BudgetReached(
            f"Stopped before calling Sarvam: about ₹{spent:.2f} is spent, the next call could cost ₹{next_cost:.2f}, "
            f"and the limit is ₹{settings.sarvam_budget_rupees:.2f} (SARVAM_BUDGET_RUPEES in backend/.env)."
        )


def add(rupees: float, *, text_tokens_in: int = 0, text_tokens_out: int = 0, voice_characters: int = 0) -> None:
    totals()  # makes sure that there is a row to add to
    _ask_database(db.add_spend, text_tokens_in, text_tokens_out, voice_characters, rupees)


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
