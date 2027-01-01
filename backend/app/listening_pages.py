"""The pages of the human listening test. Plain HTML that works with a screen reader, a keyboard and a cheap phone.

The listener is never told which version they hear, and no page shows the words of the lesson.
"""
from html import escape
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from app import db, listening
from app.ai.languages import LANGUAGES, LISTENING_ENGLISH, ListeningWords

router = APIRouter()
BIGGEST_FORM = 10_000  # bytes
HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer", "X-Robots-Tag": "noindex"}

STYLE = """*{box-sizing:border-box}body{max-width:40rem;margin:0 auto;padding:1rem;font:1.2rem/1.7 sans-serif;color:#111;background:#fff}
h1{font-size:1.6rem;line-height:1.4}[lang=en]{font-size:.95em}.en{display:block;color:#444}
fieldset{margin:1.5rem 0;padding:.5rem 1rem 1rem;border:1px solid #666;border-radius:.5rem}legend{padding:0 .4rem;font-weight:bold}
label{display:flex;align-items:center;gap:.9rem;min-height:3.5rem;margin:.5rem 0;padding:.6rem .9rem;border:2px solid #666;border-radius:.5rem;cursor:pointer}
input{flex:none;width:1.6rem;height:1.6rem;margin:0}label:has(input:checked){border-color:#0b4f8a;background:#e8f2fb}
button,.button{display:block;width:100%;min-height:3.5rem;margin:1rem 0;padding:.8rem 1rem;border:2px solid #0b4f8a;border-radius:.5rem;font:inherit;
font-weight:bold;text-align:center;text-decoration:none;color:#fff;background:#0b4f8a;cursor:pointer}button .en,.button .en{color:#fff}
[hidden]{display:none!important}audio{width:100%}:focus-visible{outline:4px solid #b34700;outline-offset:3px}
.problem{padding:.5rem 1rem;border:3px solid #a30000;border-radius:.5rem}.note{padding:.5rem 1rem;border:2px solid #111;font-weight:bold}"""

# At most 2 plays. A pause is not a new play. The count stays when the page is loaded again.
# Without JavaScript the browser's own player is shown, and the words ask for at most 2 plays.
SCRIPT = """(function () {
  var sound = document.getElementById("sound"), button = document.getElementById("play"), next = document.getElementById("next");
  var status = document.getElementById("status"), key = "heardright" + location.pathname, plays = 0, heard = false, playing = false;
  try { var saved = JSON.parse(sessionStorage.getItem(key)); if (saved) { plays = saved[0]; heard = saved[1]; } } catch (e) {}
  function save() { try { sessionStorage.setItem(key, JSON.stringify([plays, heard])); } catch (e) {} }
  function words(name) { return document.getElementById("words-" + name).innerHTML; }
  function show() {
    button.hidden = plays >= 2 && !playing;
    next.hidden = !heard && !button.hidden;
    button.innerHTML = words(!sound.paused ? "pause" : playing ? "carry_on" : plays ? "play_again" : "play");
  }
  function problem() { status.innerHTML = words("sound_problem"); }
  button.addEventListener("click", function () {
    if (!sound.paused) { sound.pause(); return; }
    status.innerHTML = "";
    if (sound.error) { sound.load(); }
    var started = sound.play();
    if (started) { started.catch(function (e) { if (e.name !== "AbortError") { problem(); show(); } }); }
  });
  sound.addEventListener("play", function () { if (!playing && plays >= 2) { sound.pause(); } show(); });
  sound.addEventListener("playing", function () { if (!playing && plays < 2) { playing = true; plays += 1; save(); } show(); });
  sound.addEventListener("pause", show);
  sound.addEventListener("error", problem);
  sound.addEventListener("ended", function () {
    playing = false; heard = true; save(); show();
    status.innerHTML = words(plays >= 2 ? "heard_twice" : "heard_once");
    if (button.hidden) { next.focus(); }
  });
  if (plays >= 2) { status.innerHTML = words("heard_twice"); }
  show();
})();"""


class Page:
    """Our own words in the lesson's language, with English below."""

    def __init__(self, language: str | None):
        chosen = LANGUAGES.get(language)
        self.language = language if chosen and chosen.listening else "en"
        self.words: ListeningWords = chosen.listening if chosen and chosen.listening else LISTENING_ENGLISH

    def both(self, name: str, **values) -> str:
        own, english = (escape(getattr(words, name).format(**values)) for words in (self.words, LISTENING_ENGLISH))
        return own if self.language == "en" else f'{own} <span class="en" lang="en">{english}</span>'

    def html(self, heading: str, body: str, *, status: int = 200, sample: bool = False, **values) -> HTMLResponse:
        banner = '<p class="note" lang="en">Sample data. Nothing here is real.</p>\n' if sample else ""
        return HTMLResponse(f"""<!DOCTYPE html>
<html lang="{self.language}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(getattr(self.words, heading).format(**values))} - HeardRight</title>
<style>{STYLE}</style>
</head>
<body>
<main>
{banner}<h1>{self.both(heading, **values)}</h1>
{body}
</main>
</body>
</html>
""", status_code=status, headers=HEADERS)

    def choice(self, kind: str, name: str, value: str, words: str, chosen: bool, lang: str | None = None) -> str:
        in_language = f' lang="{lang}"' if lang else ""
        return (f'<label><input type="{kind}" name="{escape(name)}" value="{escape(value)}"{" checked" if chosen else ""}>'
                f"<span{in_language}>{words}</span></label>")


async def form_fields(request: Request) -> dict[str, str]:
    size = request.headers.get("content-length", "")
    if not size.isdecimal() or int(size) > BIGGEST_FORM:
        raise HTTPException(400, "The form could not be read. Please go back and try again.")
    async with request.form(max_files=0, max_fields=20) as form:
        return {name: value for name, value in form.items() if isinstance(value, str)}


# 1. Start

@router.get("/listen/{code}")
def start_page(code: str, lang: str | None = None) -> HTMLResponse:
    return _start(code, lang or listening.normal_language(), {})


@router.post("/listen/{code}")
def begin(code: str, fields: dict[str, str] = Depends(form_fields)) -> Response:
    language = fields.get("lang") or listening.normal_language()
    ready = code in listening.GROUPS and listening.parts(code, language)
    if not ready or fields.get("adult") != "yes" or fields.get("agree") != "yes":
        return _start(code, language, fields, asked=True)
    screen_reader = fields.get("screen_reader", "")
    visit = listening.start(code, language, screen_reader if screen_reader in listening.SCREEN_READER else "")
    return _go(f"/listen/{code}/{visit}/1")


def _start(code: str, language: str, fields: dict[str, str], asked: bool = False) -> HTMLResponse:
    page = Page(language)
    if code not in listening.GROUPS:
        return page.html("not_found", "", status=404)
    parts = listening.parts(code, language)
    if parts is None:
        return page.html("not_ready", "", status=503)
    problem = f'<p class="problem" role="alert" tabindex="-1" autofocus>{page.both("tick_both")}</p>' if asked else ""
    ticks = "\n".join(page.choice("checkbox", name, "yes", page.both(name), fields.get(name) == "yes") for name in ("adult", "agree"))
    answers = "\n".join(page.choice("radio", "screen_reader", value, page.both(name), fields.get("screen_reader") == value)
                        for value, name in zip(listening.SCREEN_READER, ("yes", "no", "prefer_not")))
    about = "\n".join(f"<p>{page.both(name)}</p>" for name in ("what", "minutes", "no_names", "stop"))
    return page.html("title", f"""{about}
{problem}
<form method="post" action="/listen/{code}?{urlencode({'lang': language})}">
<input type="hidden" name="lang" value="{escape(language)}">
{ticks}
<fieldset><legend>{page.both("reader_question")}</legend>
{answers}
</fieldset>
<button>{page.both("start")}</button>
</form>""", status=400 if asked else 200, sample=_sample(parts))


# 2. Listen

@router.get("/listen/{code}/{visit}/done")
def done_page(code: str, visit: str) -> Response:
    found, _, elsewhere = _open(code, visit, None)
    return elsewhere or Page(found.language).html("thanks", f"<p>{Page(found.language).both('finished')}</p>")


@router.get("/listen/{code}/{visit}/{number}")
def player_page(code: str, visit: str, number: int) -> Response:
    found, parts, elsewhere = _open(code, visit, number)
    if elsewhere:
        return elsewhere
    page, part = Page(found.language), parts[number - 1]
    words = "\n".join(f'<div id="words-{name}">{page.both(name)}</div>' for name in (
        "play", "pause", "carry_on", "play_again", "heard_once", "heard_twice", "sound_problem"))
    sound = escape(part.audio_url)
    return page.html("lesson", f"""<p>{page.both("close_eyes")}</p>
<p>{page.both("two_plays")}</p>
<audio id="sound" src="{sound}" preload="auto"></audio>
<noscript><audio controls src="{sound}" preload="none"></audio></noscript>
<button type="button" id="play" hidden></button>
<div id="status" role="status"></div>
<a class="button" id="next" href="/listen/{code}/{visit}/{number}/questions">{page.both("to_questions")}</a>
<div hidden>
{words}
</div>
<script>{SCRIPT}</script>""", sample=_sample(parts), number=number)


# 3. Questions

@router.get("/listen/{code}/{visit}/{number}/questions")
def questions_page(code: str, visit: str, number: int) -> Response:
    found, parts, elsewhere = _open(code, visit, number)
    return elsewhere or _questions(found, parts, number, {})


@router.post("/listen/{code}/{visit}/{number}/questions")
def send_answers(code: str, visit: str, number: int, fields: dict[str, str] = Depends(form_fields)) -> Response:
    found, parts, elsewhere = _open(code, visit, number)
    if elsewhere:
        return elsewhere
    part = parts[number - 1]
    allowed = {str(choice): choice for choice in listening.CHOICES}
    choices = {question.id: allowed[fields[question.id]] for question in part.questions if fields.get(question.id) in allowed}
    if len(choices) < len(part.questions):
        return _questions(found, parts, number, choices, asked=True)
    listening.save_answers(found, part, choices)  # if it was sent twice, only the first time counts
    return _go(_next(code, visit, number))


def _questions(visit: db.Visit, parts: list[listening.Part], number: int, choices: dict[str, int], asked: bool = False) -> HTMLResponse:
    page, questions = Page(visit.language), parts[number - 1].questions
    boxes, missing = [], []
    for place, question in enumerate(questions, 1):
        options = [option.text for option in question.options] + [LANGUAGES[visit.language].lesson_doesnt_say]
        radios = "\n".join(page.choice("radio", question.id, str(choice), escape(words), choices.get(question.id) == choice, visit.language)
                           for choice, words in enumerate(options))
        title = escape(page.words.question.format(number=place))
        boxes.append(f'<fieldset id="question-{place}" tabindex="-1"><legend>{title}. '
                     f'<span lang="{visit.language}">{escape(question.ask.text)}</span></legend>\n{radios}\n</fieldset>')
        if question.id not in choices:
            missing.append(f'<li><a href="#question-{place}">{title}</a></li>')
    problem = (f'<div class="problem" role="alert" tabindex="-1" autofocus><p>{page.both("missing")}</p>\n<ul>{"".join(missing)}</ul></div>'
               if asked else "")
    newline = "\n"
    return page.html("questions", f"""<p>{page.both("only_heard")}</p>
{problem}
<form method="post" action="/listen/{visit.group}/{visit.code}/{number}/questions">
{newline.join(boxes)}
<button>{page.both("send")}</button>
</form>""", status=400 if asked else 200, sample=_sample(parts), number=number)


# Which page comes next

def _open(code: str, visit: str, number: int | None):
    """The visit and its two lessons, or the page to show instead. number = the lesson of this page, None = the last page."""
    found = db.load_visit(visit)
    if found is None or found.group != code:
        return None, None, Page(None).html("not_found", "", status=404)
    now = found.sent + 1 if found.sent < 2 else None
    if number != now:  # the back button, or an address typed by hand
        return found, None, _go(_next(code, visit, found.sent))
    if now is None:
        return found, None, None
    parts = listening.parts(found.group, found.language)
    return found, parts, None if parts else Page(found.language).html("not_ready", "", status=503)


def _next(code: str, visit: str, sent: int) -> str:
    return f"/listen/{code}/{visit}/{sent + 1 if sent < 2 else 'done'}"


def _go(address: str) -> RedirectResponse:
    return RedirectResponse(address, status_code=303, headers=HEADERS)


def _sample(parts: list[listening.Part]) -> bool:
    return any(part.report.is_sample for part in parts)
