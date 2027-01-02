"""Starts the real server and uploads page 85 of the book to it, with pretend AI. To see it work, run this from backend/:

    python -m pytest tests/test_real_server.py -s -q

conftest.py makes sure that no real AI is called and that everything goes into a temporary folder and database.
"""
import json
import socket
import sys
import threading
import time

import httpx
import pytest
import uvicorn
from pydantic import SecretStr, TypeAdapter

from app import runs
from app.main import app
from app.models import HumanResult, Report, RetestResult, Run, Stats
from app.pipeline.books import get_book
from app.settings import settings
from tests.fakes import PAGES
from tests.test_ai import is_mp3
from tests.test_run import use  # noqa: F401

PAUSE = 0.3  # seconds for each pretend AI answer, so that the progress can be seen


@pytest.fixture
def address():
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    until = time.monotonic() + 20
    while not server.started:
        assert time.monotonic() < until and thread.is_alive(), "the server did not start"
        time.sleep(0.05)
    yield server.servers[0].sockets[0].getsockname()
    runs.waiting.join()
    server.should_exit = True
    thread.join(20)


def slow(ai, name):
    real = getattr(ai, name)

    def answer(*values, **named):
        time.sleep(PAUSE)
        return real(*values, **named)
    setattr(ai, name, answer)


def raw_status(address, path) -> int:
    """Sends the path exactly as written. Browsers and httpx tidy it up first."""
    with socket.create_connection(address, timeout=10) as line:
        line.sendall(f"GET {path} HTTP/1.1\r\nHost: localhost\r\nConnection: close\r\n\r\n".encode())
        return int(line.makefile("rb").readline().split()[1])


def test_upload_page_85_and_every_call(address, use, monkeypatch):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ai = use(first="weak")
    slow(ai, "create"), slow(ai, "post")
    monkeypatch.setattr(settings, "uploads_enabled", True)
    monkeypatch.setattr(settings, "admin_key", SecretStr("teacher"))
    table = []

    def call(name, method, path, shape=None, **more):
        answer = web.request(method, path, **more)
        good = answer.status_code == 200
        if good and shape:
            TypeAdapter(shape).validate_python(answer.json())
        table.append((name, "pass" if good else f"FAIL ({answer.status_code})"))
        return answer

    with httpx.Client(base_url="http://{}:{}".format(*address), timeout=30) as web:
        print("\nPRETEND AI. These scores are made up by the test and are not results.\n")
        assert call("GET /api/health", "GET", "/api/health").json()["ok"] is True
        call("GET /api/stats", "GET", "/api/stats", Stats)
        began = time.monotonic()
        run = Run.model_validate(call("POST /api/runs", "POST", "/api/runs", Run, files={"file": get_book("te").path.read_bytes()}, data={
            "page": "85", "language": "te", "class_level": "8", "title": "Page 85, pretend AI", "i_may_use_this": "true"}).json())
        print(f"The upload came back after {time.monotonic() - began:.1f} seconds with state {run.state!r}.\n\nProgress:")
        seen = None
        while run.state not in ("done", "failed"):
            assert time.monotonic() - began < 60
            time.sleep(0.1)
            run = Run.model_validate(web.get(f"/api/runs/{run.id}").json())
            lines = [f"{step.name}: {step.state}. {step.detail}".rstrip() for step in run.steps if step.state != "waiting"]
            if lines != seen:
                print("\n".join(f"  {time.monotonic() - began:4.1f}s  {line}" for line in lines if line not in (seen or [])))
                seen = lines
        call("GET /api/runs/{id}", "GET", f"/api/runs/{run.id}", Run)
        assert run.state == "done", run.error

        here = f"/api/reports/{run.report_id}"
        report = Report.model_validate(call("GET /api/reports/{id}", "GET", here, Report).json())
        assert report.source.page == 85
        print(f"\nState: {run.state}. Score before: {report.scores.before}. Score after: {report.scores.after}. (pretend)")
        listed = call("GET /api/reports", "GET", "/api/reports", list[dict]).json()
        assert [row["id"] for row in listed] == ["sample-hare-tortoise"]  # an upload is private
        broken = call("POST /api/reports/{id}/retest", "POST", f"{here}/retest", RetestResult,
                      json={"block_id": "b3", "description": PAGES["te"]["weak"]}).json()
        print(f"Retest with a worse description: score {broken['score']}, broken {broken['broken']}, repaired {broken['repaired']}")
        assert broken["broken"] == ["q3", "q4"]
        approved = call("POST /api/reports/{id}/approve", "POST", f"{here}/approve", Report, headers={"X-Admin-Key": "teacher"}, json={"block_id": "b3"}).json()
        assert approved["fixes"][0]["state"] == "approved"
        assert "<h1" in call("GET /api/reports/{id}/lesson.html", "GET", f"{here}/lesson.html").text
        call("GET /api/listening/{report_id}", "GET", f"/api/listening/{run.report_id}", HumanResult | None)
        assert web.get(report.page_image_url).content.startswith(b"\x89PNG")
        sound = web.get(report.heard_after.audio_url, headers={"Range": "bytes=0-3"})
        assert sound.status_code == 206 and is_mp3(sound.content)  # a player can jump to any place

        for path in ("/files/../../.env", "/files/../.env", "/audio/../../.env", "/files/..%2f..%2f.env", "/audio/..%5c..%5c.env"):
            assert raw_status(address, path) == 404, path

        print("\n| Call | Result |\n|---|---|")
        print("\n".join(f"| `{name}` | {result} |" for name, result in table))
        print(f"\n/api/stats: {json.dumps(web.get('/api/stats').json())}")
    assert len(table) == 10 and all(result == "pass" for _, result in table)
