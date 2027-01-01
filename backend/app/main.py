from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.models import Report
from app.settings import REPO_DIR, settings

SAMPLE_REPORT = REPO_DIR / "contract" / "sample_report.json"

app = FastAPI(title="HeardRight")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
def plain_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    """The contract says errors always look like { "error": "plain words" }."""
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)


@app.get("/api/health")
def health() -> dict:
    return {
        "ok": True,
        "gemini": settings.gemini_api_key is not None,
        "sarvam": settings.sarvam_api_key is not None,
        "cache_only": settings.cache_only,
        "missing_keys": settings.missing_keys,
    }


@app.get("/api/reports/{id}")
def get_report(id: str) -> Report:
    # For now the hand-made sample is the only report.
    report = Report.model_validate_json(SAMPLE_REPORT.read_text(encoding="utf-8"))
    if id != report.id:
        raise HTTPException(404, f"There is no report called {id}.")
    return report
