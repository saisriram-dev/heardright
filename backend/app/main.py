"""All calls from contract/API_CONTRACT.md. The /listen pages are in listening_pages.py. Start it from backend/:

    python -m uvicorn app.main:app --port 8000
"""
import logging
import re
import secrets
from contextlib import asynccontextmanager

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db, listening, listening_pages, reports, runs, visitors
from app.ai import eyes, speech
from app.ai.cache import NotSaved, for_upload
from app.ai.common import AIError, ServiceBusy
from app.ai.languages import LANGUAGES
from app.ai.spend import BudgetReached
from app.models import HumanResult, Report, RetestRequest, RetestResult, Run, Stats
from app.pipeline.export import lesson_html
from app.pipeline.page_image import MAX_MB, PageError, uploaded_page
from app.retest import CannotRetest, keep, retest
from app.settings import settings
from app.stats import read_stats

log = logging.getLogger("heardright.api")


def keep_log_private(record: logging.LogRecord) -> bool:
    """The server writes one line for every request. Who asked, and what comes after the "?" (the admin key), stay out of it."""
    if isinstance(record.args, tuple) and len(record.args) == 5:
        _, method, path, version, status = record.args
        record.args = ("visitor", method, str(path).split("?")[0], version, status)
    return True


logging.getLogger("uvicorn.access").addFilter(keep_log_private)
CLASS_LEVELS = range(8, 11)
LONGEST_TITLE = 200
TOO_MANY_RUNS = f"You have started {visitors.uploads.most} runs in the last hour, which is the limit. Please try again later."
TOO_MANY_RETESTS = f"You have tried {visitors.retests.most} descriptions in the last hour, which is the limit. Please try again later."


@asynccontextmanager
async def lifespan(app: FastAPI):
    eyes.stop_if_not_allowed()
    await run_in_threadpool(runs.clean_up)
    yield


app = FastAPI(title="HeardRight", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(listening_pages.router)


# Errors. The contract says they always look like { "error": "plain words" }.

@app.exception_handler(StarletteHTTPException)
def plain_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.exception_handler(RequestValidationError)
def wrong_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    names = [str(problem["loc"][-1]) for problem in exc.errors() if problem["type"] != "json_invalid" and len(problem["loc"]) > 1]
    words = f"These fields are missing or not right: {', '.join(names)}." if names else "The request could not be read."
    return JSONResponse({"error": words}, status_code=400)


@app.exception_handler(AIError)
def ai_problem(request: Request, exc: AIError) -> JSONResponse:
    log.warning("An AI call failed: %s", exc)  # keys are already hidden in the message
    if isinstance(exc, NotSaved):
        words = "Only saved AI answers are switched on right now, so a new description cannot be tested. Nothing was changed."
    elif isinstance(exc, ServiceBusy):
        words = "The Listener is busy right now. Please try again in a minute. Nothing was changed."
    elif isinstance(exc, BudgetReached):
        words = "The AI credit for this website is used up, so a new description cannot be tested. Nothing was changed."
    else:
        words = "The Listener could not answer. Please try again in a few minutes. Nothing was changed."
    return JSONResponse({"error": words}, status_code=503)


@app.exception_handler(Exception)
def our_mistake(request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse({"error": "Something went wrong on our side. Please try again."}, status_code=500)


# Health and numbers

@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "gemini": settings.gemini_api_key is not None,
        "sarvam": settings.sarvam_api_key is not None,
        "cache_only": settings.cache_only,
        "missing_keys": settings.missing_keys,
    }


@app.get("/api/stats")
def stats() -> Stats:
    return read_stats()


# Reports

class ApproveRequest(BaseModel):
    block_id: str


@app.get("/api/reports")
def list_reports() -> list[dict]:
    db.delete_old()
    return [{
        "id": report.id, "title": report.source.title, "language": report.language, "class_level": report.class_level,
        "before": report.scores.before, "after": report.scores.after,
        "status_before": report.status_before, "status_after": report.status_after,
        "page_image_url": report.page_image_url, "is_sample": report.is_sample,
    } for report in reports.list_reports()]


@app.get("/api/reports/{id}")
def get_report(id: str) -> Report:
    return reports.for_screen(_find(id))


@app.get("/api/reports/{id}/lesson.html")
def get_lesson(id: str) -> HTMLResponse:
    return HTMLResponse(lesson_html(_find(id), _picture(id)))


@app.get("/api/listening/{report_id}")
def get_listening(report_id: str) -> HumanResult | None:
    return listening.result(_find(report_id))


@app.get("/admin/listening.csv")
def download_listening(key: str = "") -> Response:
    _check_admin_key(key, "The download is")
    return Response(listening.as_csv(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="listening.csv"', "Cache-Control": "no-store"})


@app.post("/api/reports/{id}/retest")
def try_description(id: str, wanted: RetestRequest, request: Request, x_admin_key: str = Header("")) -> RetestResult:
    if wanted.keep:
        _check_admin_key(x_admin_key, "Saving a description is")
        _stop_if_sample(id)
    report = _find(id)
    if not visitors.retests.has_turn(visitors.visitor(request), use_it=True):
        raise HTTPException(429, TOO_MANY_RETESTS)
    try:
        with for_upload(reports.is_upload(id)):
            result = retest(report, wanted.block_id, wanted.description)
        if wanted.keep:
            with reports.changing:  # load it again: somebody may have changed another figure while the Listener worked
                reports.save_change(keep(_find(id), wanted.block_id, wanted.description, result))
        return result
    except CannotRetest as error:
        raise HTTPException(400, str(error)) from None


@app.post("/api/reports/{id}/approve")
def approve(id: str, wanted: ApproveRequest, x_admin_key: str = Header("")) -> Report:
    _check_admin_key(x_admin_key, "Approving is")
    _stop_if_sample(id)
    with reports.changing:
        report = _find(id)
        if all(fix.block_id != wanted.block_id for fix in report.fixes):
            raise HTTPException(404, f"There is no description for {wanted.block_id} in this report.")
        report = report.model_copy(update={"fixes": [
            fix.model_copy(update={"state": "approved"}) if fix.block_id == wanted.block_id else fix for fix in report.fixes]})
        reports.save_change(report)
    return reports.for_screen(report)


def _check_admin_key(given: str, what: str) -> None:
    """Without an ADMIN_KEY on the server nobody gets in, not even with an empty key."""
    right = settings.admin_key.get_secret_value().strip() if settings.admin_key else ""
    if not right:
        raise HTTPException(403, f"{what} switched off, because ADMIN_KEY is empty on the server.")
    if not given.strip():
        raise HTTPException(403, "The admin key is missing. Please enter it and try again.")
    if not secrets.compare_digest(given.strip().encode(), right.encode()):
        raise HTTPException(403, "The admin key is wrong. Please check it and try again.")


def _stop_if_sample(id: str) -> None:
    if id == reports.SAMPLE_ID:
        raise HTTPException(400, "This is the sample report. It cannot be changed.")


def _find(id: str) -> Report:
    report = reports.load(id)
    if report is None:
        raise HTTPException(404, f"There is no report called {id}. Uploaded reports are deleted after {db.KEEP_DAYS} days.")
    return report


def _picture(id: str) -> bytes:
    picture = reports.page_picture(id)
    if picture is None:
        raise HTTPException(404, "There is no such file.")
    return picture


# Runs

@app.post("/api/runs")
async def start_run(request: Request) -> Run:
    # The form is read by hand, so that a refused upload is refused before the whole file is taken in.
    if not settings.uploads_enabled:
        raise HTTPException(503, "New uploads are paused right now. The demo reports still work.")
    visitor = visitors.visitor(request)
    if not visitors.uploads.has_turn(visitor):
        raise HTTPException(429, TOO_MANY_RUNS)
    size = request.headers.get("content-length", "")
    if not size.isdecimal():
        raise HTTPException(411, "The size of the upload is missing. Please try again with another browser.")
    if int(size) > MAX_MB * 1_000_000 + 100_000:  # a little room for the other fields
        raise HTTPException(413, f"This file is too big. The limit is {MAX_MB} MB. Please upload a smaller file, or just the page you need.")

    async with request.form(max_files=1, max_fields=20) as form:
        fields = {name: value.strip() for name, value in form.items() if isinstance(value, str)}
        file = form.get("file")
        data = await file.read() if isinstance(file, UploadFile) else b""
    return await run_in_threadpool(_accept, data, fields, visitor)


def _accept(data: bytes, fields: dict[str, str], visitor: str) -> Run:
    if fields.get("i_may_use_this", "").lower() != "true":
        raise HTTPException(403, "Please confirm that you may use this page. Without that we cannot take it.")
    if not data:
        raise HTTPException(400, "Please choose a PDF, PNG or JPG file.")
    if fields.get("language") not in LANGUAGES:
        raise HTTPException(400, f"Please choose one of these languages: {', '.join(language.english_name for language in LANGUAGES.values())}.")
    class_level = _number(fields.get("class_level"))
    if class_level not in CLASS_LEVELS:
        raise HTTPException(400, f"Please choose a class from {CLASS_LEVELS[0]} to {CLASS_LEVELS[-1]}.")
    title = fields.get("title", "")
    if not 1 <= len(title) <= LONGEST_TITLE:
        raise HTTPException(400, f"Please give the lesson a title of at most {LONGEST_TITLE} letters.")
    page = _number(fields.get("page")) if data.startswith(b"%PDF") else 1
    if page is None:
        raise HTTPException(400, "Please say which page of the PDF to use, as a number.")
    try:
        image = uploaded_page(data, page)
    except PageError as error:
        raise HTTPException(400, str(error)) from None
    if not visitors.uploads.has_turn(visitor, use_it=True):
        raise HTTPException(429, TOO_MANY_RUNS)
    return runs.start(image, language=fields["language"], class_level=class_level, title=title, page=page)


def _number(words: str | None) -> int | None:
    return int(words) if words and re.fullmatch(r"[0-9]{1,6}", words) else None


@app.get("/api/runs/{id}")
def get_run(id: str) -> Run:
    run = db.load_run(id)
    if run is None:
        raise HTTPException(404, f"There is no run called {id}.")
    return run


# Files. Only these exact names are served, so no address can lead to another file.

@app.get("/files/{id}/page.png")
def get_page_picture(id: str) -> Response:
    return Response(_picture(id), media_type="image/png")


@app.get("/files/{id}/lesson.html")
def get_lesson_file(id: str) -> HTMLResponse:
    return get_lesson(id)


@app.get("/audio/{name}")
def get_audio(name: str) -> FileResponse:
    path = speech.find_sound(name) if re.fullmatch(r"[0-9a-f]{64}\.(mp3|wav)", name) else None
    if path is None:
        raise HTTPException(404, "There is no such sound.")
    return FileResponse(path, media_type="audio/mpeg" if path.suffix == ".mp3" else "audio/wav")
