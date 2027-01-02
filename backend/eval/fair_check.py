"""Does Sarvam also say no to the right descriptions? The fair check for eval/planted_mistakes.py. Run it from backend/:

    python -m eval.fair_check

One call for each of the 10 real descriptions, with the same question as for the wrong ones. Saved answers are used again.
"""
import sys
from concurrent.futures import ThreadPoolExecutor

from app import stats
from app.ai import spend
from app.ai.common import AIError
from eval.pages import start, write
from eval.planted_mistakes import ask_sarvam, load_lessons, page_of


def main() -> int:
    start()
    lessons = load_lessons()

    def ask(lesson) -> dict:
        try:
            return {"lesson": lesson.lesson, "figure": lesson.figure, "good": ask_sarvam(page_of(lesson), lesson.description).good}
        except AIError as error:
            return {"lesson": lesson.lesson, "figure": lesson.figure, "good": None, "why": str(error)}

    with ThreadPoolExecutor(5) as pool:
        rows = list(pool.map(ask, lessons))
    done = [row for row in rows if row["good"]]
    wrong = sum(row["good"] == "no" for row in done)
    write(stats.RESULTS_DIR / "fair_check.json", {"asked": len(done), "said_no_to_a_right_description": wrong, "rows": rows})
    for row in rows:
        print(row)
    print(f"Sarvam said no to {wrong} of {len(done)} right descriptions.\n{spend.summary()}")
    return 0 if len(done) == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
