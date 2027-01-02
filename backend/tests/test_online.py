"""What must be true on the online server: it works without keys, only people with the admin key change reports,
and tries are counted for each visitor. Pretend AI only."""
import logging

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import db, visitors
from app.main import app
from app.models import Report
from app.pipeline import run as pipeline
from app.settings import Settings, settings
from tests.test_ai import is_mp3
from tests.test_api import GOOD, SAMPLE, WEAK, listed, problem, upload
from tests.test_run import go, use  # noqa: F401

CHANGES = [("approve", {"block_id": "b3"}), ("retest", {"block_id": "b3", "description": WEAK, "keep": True})]


@pytest.fixture
def web():
    """A visitor without any key."""
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


@pytest.fixture
def online(monkeypatch):
    """The settings of docs/RENDER.md, but not even the names of the models."""
    for name in ("gemini_api_key", "sarvam_api_key", "admin_key", "gemini_eyes_model", "gemini_fast_model", "listener_model", "tts_model"):
        monkeypatch.setattr(settings, name, None)
    monkeypatch.setattr(settings, "cache_only", True)
    monkeypatch.setattr(settings, "render", True)


def test_ready_reports_open_with_no_keys_and_no_ai(web, use, online, monkeypatch):
    with monkeypatch.context() as while_making_it:
        for name, value in {"gemini_eyes_model": "eyes-model", "listener_model": "sarvam-105b", "tts_model": "bulbul:v3", "cache_only": False}.items():
            while_making_it.setattr(settings, name, value)
        ai = use()
        go()
    used = len(ai.eyes), len(ai.text), len(ai.voice)
    assert web.get("/api/health").json() == {"ok": True, "gemini": False, "sarvam": False, "cache_only": True,
                                             "missing_keys": ["GEMINI_API_KEY", "SARVAM_API_KEY", "ADMIN_KEY", "DATABASE_URL"]}
    assert listed(web) == ["fake-te", SAMPLE]
    for id in ("fake-te", SAMPLE):
        report = Report.model_validate(web.get(f"/api/reports/{id}").json())
        # the picture address of the sample starts with /mock/, which the website serves. The backend has the same picture here:
        assert report.is_sample and web.get(f"/files/{id}/page.png").content.startswith(b"\x89PNG")
        assert web.get(f"/api/reports/{id}/lesson.html").status_code == web.get(f"/api/listening/{id}").status_code == 200
    report = web.get("/api/reports/fake-te").json()
    assert all(is_mp3(web.get(report[name]["audio_url"]).content) for name in ("heard_before", "heard_after"))
    assert "paused" in problem(upload(web), 503)
    assert (len(ai.eyes), len(ai.text), len(ai.voice)) == used


def test_a_missing_database_is_only_reported_online():
    assert "DATABASE_URL" not in Settings(_env_file=None, render=False).missing_keys
    assert "DATABASE_URL" in Settings(_env_file=None, render=True).missing_keys
    assert "DATABASE_URL" not in Settings(_env_file=None, render=True, database_url="postgresql://x").missing_keys


# The admin key

@pytest.mark.parametrize("call, body", CHANGES)
@pytest.mark.parametrize("on_server, given, words", [
    ("teacher", None, "missing"), ("teacher", "", "missing"), ("teacher", "  ", "missing"), ("teacher", "Teacher", "wrong"),
    ("teacher", "teacher2", "wrong"), (None, None, "switched off"), (None, "", "switched off"), ("", "", "switched off"),
    (" ", " ", "switched off"), (None, "teacher", "switched off")])
def test_nothing_changes_without_the_right_key(web, use, monkeypatch, call, body, on_server, given, words):
    ai = use()
    go()
    before, used = pipeline.load_report("fake-te"), len(ai.text)
    monkeypatch.setattr(settings, "admin_key", None if on_server is None else SecretStr(on_server))
    headers = {} if given is None else {"X-Admin-Key": given}
    said = problem(web.post(f"/api/reports/fake-te/{call}", json=body, headers=headers), 403)
    assert words in said and "teacher" not in said
    assert pipeline.load_report("fake-te") == before and len(ai.text) == used and not visitors.retests._used


@pytest.mark.parametrize("call, body", CHANGES)
def test_the_right_key_opens(web, use, monkeypatch, call, body):
    use()
    go()
    monkeypatch.setattr(settings, "admin_key", SecretStr("teacher"))
    assert web.post(f"/api/reports/fake-te/{call}", json=body, headers={"X-Admin-Key": "teacher"}).status_code == 200
    assert pipeline.load_report("fake-te").fixes[0].state != "proposed"


def test_the_website_may_send_the_key(web):
    answer = web.options("/api/reports/x/approve", headers={
        "Origin": settings.origins[0], "Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,x-admin-key"})
    assert answer.status_code == 200 and "x-admin-key" in answer.headers["access-control-allow-headers"].lower()


# Visitors

def retest(web, **headers):
    return web.post("/api/reports/fake-te/retest", json={"block_id": "b3", "description": GOOD}, headers=headers)


def test_twenty_retests_an_hour_for_each_visitor(web, use, monkeypatch):
    use()
    go()
    monkeypatch.setattr(settings, "render", True)
    one, two = {"CF-Connecting-IP": "203.0.113.7"}, {"CF-Connecting-IP": "203.0.113.8"}
    for n in range(20):  # a made-up X-Forwarded-For does not make a new visitor
        assert retest(web, **one, **{"X-Forwarded-For": f"198.51.100.{n}"}).status_code == 200
    assert "20 descriptions in the last hour" in problem(retest(web, **one), 429)
    assert retest(web, **two).status_code == 200
    now = visitors.time.time()
    monkeypatch.setattr(visitors.time, "time", lambda: now + 3601)
    assert retest(web, **one).status_code == 200


def test_on_a_laptop_the_header_is_not_believed(web, use):
    use()
    go()
    for n in range(20):
        assert retest(web, **{"CF-Connecting-IP": f"203.0.113.{n}"}).status_code == 200
    problem(retest(web, **{"CF-Connecting-IP": "203.0.113.99"}), 429)


def test_one_home_with_many_ipv6_addresses_is_one_visitor(web, use, monkeypatch):
    use()
    go()
    monkeypatch.setattr(settings, "render", True)
    for address in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1"):
        retest(web, **{"CF-Connecting-IP": address})
    assert sorted(len(tries) for tries in visitors.retests._used.values()) == [1, 2]


def test_an_address_is_never_kept_or_logged(web, use, monkeypatch, caplog):
    use()
    go()
    monkeypatch.setattr(settings, "render", True)
    caplog.set_level(logging.DEBUG)
    assert retest(web, **{"CF-Connecting-IP": "203.0.113.77"}).status_code == 200
    assert "203.0.113.77" not in str(dict(visitors.retests._used)) + caplog.text
    assert b"203.0.113.77" not in db.DB_FILE.read_bytes()
