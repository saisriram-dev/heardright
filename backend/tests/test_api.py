"""Every call in API_CONTRACT.md. The listening test has its own file, test_listening.py. Pretend AI, a temporary folder and a temporary database only."""
import json
import re
import subprocess
import threading
import time

import pymupdf
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app import db, reports, runs, stats, visitors
from app.ai import cache, sarvam, speech
from app.main import app
from app.models import Report, RetestResult, Run
from app.pipeline import run as pipeline
from app.pipeline import work
from app.settings import BACKEND_DIR, REPO_DIR, settings
from tests.fakes import PAGE_PICTURE, PAGES
from tests.test_ai import is_mp3
from tests.test_run import go, use  # noqa: F401

SAMPLE = "sample-hare-tortoise"
GOOD, WEAK = PAGES["te"]["good"], PAGES["te"]["weak"]
FORM = {"language": "te", "class_level": "8", "title": "Pretend upload", "i_may_use_this": "true"}


@pytest.fixture
def web(monkeypatch):
    """A teacher who has typed in the right admin key. Who has not is in test_online.py."""
    monkeypatch.setattr(settings, "admin_key", SecretStr("teacher"))
    with TestClient(app, raise_server_exceptions=False, headers={"X-Admin-Key": "teacher"}) as client:
        yield client
        runs.waiting.join()  # no run may live longer than its test


@pytest.fixture
def uploads_on(monkeypatch):
    monkeypatch.setattr(settings, "uploads_enabled", True)


def upload(web, data=PAGE_PICTURE, **changes):
    fields = {name: value for name, value in {**FORM, **changes}.items() if value is not None}
    return web.post("/api/runs", data=fields, files={"file": ("page", data)} if data is not None else {"other": ("", b"")})


def finished(web, answer) -> Run:
    assert answer.status_code == 200, answer.text
    runs.waiting.join()
    return Run.model_validate(web.get(f"/api/runs/{answer.json()['id']}").json())


def problem(answer, status) -> str:
    """Every error has exactly the shape from the contract."""
    assert answer.status_code == status, answer.text
    assert list(answer.json()) == ["error"] and isinstance(answer.json()["error"], str)
    return answer.json()["error"]


def pdf(pages) -> bytes:
    with pymupdf.open() as document:
        for _ in range(pages):
            document.new_page()
        return document.tobytes()


def test_every_call_in_the_contract_is_built():
    contract = (REPO_DIR / "contract" / "API_CONTRACT.md").read_text(encoding="utf-8")
    wanted = {(method, re.sub(r"{\w+}", "{}", path)) for method, path in re.findall(r"^\| `(GET|POST) (\S+)`", contract, re.M)}
    built = {(method.upper(), re.sub(r"{\w+}", "{}", path)) for path, calls in app.openapi()["paths"].items() for method in calls}
    assert len(wanted) == 11 and wanted <= built


# Health and numbers

def test_health(web):
    answer = web.get("/api/health").json()
    assert answer["ok"] is True and set(answer) == {"ok", "gemini", "sarvam", "cache_only", "missing_keys"}
    assert "secret" not in json.dumps(answer)


def test_stats_are_null_until_they_are_measured(web):
    nothing = {"pages_tested": 0, "avg_before": None, "avg_after": None, "planted_mistakes": None, "planted_caught": None, "human": None}
    assert web.get("/api/stats").json() == nothing
    stats.RESULTS_DIR.mkdir()
    (stats.RESULTS_DIR / "pages.json").write_text('{"pages": []}')
    (stats.RESULTS_DIR / "planted.json").write_text("damaged")
    assert web.get("/api/stats").json() == nothing


def test_each_stats_file_fills_only_its_own_numbers(web):
    stats.RESULTS_DIR.mkdir()
    (stats.RESULTS_DIR / "pages.json").write_text(json.dumps({"pages": [
        {"page": 1, "language": "te", "before": 10, "after": 90}, {"page": 2, "language": "te", "before": 20, "after": 100}]}))
    answer = web.get("/api/stats").json()
    assert (answer["pages_tested"], answer["avg_before"], answer["avg_after"]) == (2, 15, 95)
    assert answer["planted_mistakes"] is answer["planted_caught"] is answer["human"] is None
    (stats.RESULTS_DIR / "planted.json").write_text('{"planted": 4, "caught": 3}')
    (stats.RESULTS_DIR / "human.json").write_text('{"before": {"people": 1, "correct": 1, "total": 4}, "after": {"people": 1, "correct": 3, "total": 4}}')
    answer = web.get("/api/stats").json()
    assert (answer["planted_mistakes"], answer["planted_caught"]) == (4, 3) and answer["human"]["after"]["score"] == 75


# Reports

def listed(web) -> list[str]:
    return [row["id"] for row in web.get("/api/reports").json()]


def test_the_sample_is_listed_until_there_is_a_real_demo_report(web, use):
    row, = web.get("/api/reports").json()
    assert (row["id"], row["is_sample"]) == (SAMPLE, True)
    use()
    go()  # a pretend report is also only a sample
    assert listed(web) == ["fake-te", SAMPLE]
    go(id="real-te", is_sample=False)
    assert listed(web) == ["fake-te", "real-te"]
    assert web.get(f"/api/reports/{SAMPLE}").status_code == 200  # its own address always works


def test_the_sample_opens_but_cannot_be_changed(web, use):
    ai = use()
    files = [REPO_DIR / "contract" / name for name in ("sample_report.json", "sample-page.png")]
    before = [file.read_bytes() for file in files]
    report = Report.model_validate(web.get(f"/api/reports/{SAMPLE}").json())
    assert report.id == SAMPLE and report.is_sample is True
    assert "Sample data" in web.get(f"/api/reports/{SAMPLE}/lesson.html").text
    assert "cannot be changed" in problem(web.post(f"/api/reports/{SAMPLE}/approve", json={"block_id": "b2"}), 400)
    assert "cannot be changed" in problem(web.post(f"/api/reports/{SAMPLE}/retest", json={
        "block_id": "b2", "description": "x", "keep": True}), 400)
    assert ai.text == [] and [file.read_bytes() for file in files] == before


def test_demo_reports_come_from_the_folder_of_step_5(web, use):
    use()
    go()
    row = web.get("/api/reports").json()[0]
    assert row == {"id": "fake-te", "title": "Pretend lesson", "language": "te", "class_level": 8, "before": 10, "after": 100,
                   "status_before": "fail", "status_after": "pass", "page_image_url": "/files/fake-te/page.png", "is_sample": True}
    answer = web.get("/api/reports/fake-te").json()
    assert Report.model_validate(answer) == pipeline.load_report("fake-te") and answer["status_after"] == "pass"


def test_a_damaged_demo_report_does_not_hide_the_others(web, use):
    use()
    go()
    (pipeline.REPORTS_DIR / "broken").mkdir()
    (pipeline.REPORTS_DIR / "broken" / "report.json").write_text("{}")
    (pipeline.REPORTS_DIR / "broken" / "page.png").write_bytes(b"")
    assert listed(web) == ["fake-te", SAMPLE]


def test_the_addresses_in_a_report_work(web, use):
    use()
    go()
    report = web.get("/api/reports/fake-te").json()
    picture = web.get(report["page_image_url"])
    assert picture.content == PAGE_PICTURE and picture.headers["content-type"] == "image/png"
    for heard in (report["heard_before"], report["heard_after"]):
        sound = web.get(heard["audio_url"])
        assert sound.status_code == 200 and is_mp3(sound.content) and sound.headers["content-type"] == "audio/mpeg"
    for address in ("/api/reports/fake-te/lesson.html", "/files/fake-te/lesson.html"):
        lesson = web.get(address)
        assert lesson.headers["content-type"].startswith("text/html") and GOOD in lesson.text


def test_a_sound_that_is_gone_becomes_null(web, use):
    use()
    go()
    for file in speech.AUDIO_DIR.glob("*.mp3"):
        file.unlink()
    report = web.get("/api/reports/fake-te").json()
    assert report["heard_after"]["audio_url"] is None and report["heard_after"]["content"]["text"]
    web.post("/api/reports/fake-te/approve", json={"block_id": "b3"})
    assert pipeline.load_report("fake-te").heard_after.audio_url  # the saved report keeps its address


@pytest.mark.parametrize("path", [
    "/files/../.env", "/files/../../.env", "/files/%2e%2e/.env", "/files/%2e%2e%2f%2e%2e%2f.env", "/files/fake-te/../../.env",
    "/files/fake-te/%2e%2e%2f%2e%2e%2f.env", "/files/fake-te/..%5c..%5c.env", "/files/..%5cpage/page.png", "/files/%2e%2e/page.png",
    "/files/fake-te/.env", "/files/fake-te/report.json", "/files/fake-te/steps.json", "/files/fake-te/run.json",
    "/audio/.env", "/audio/../.env", "/audio/%2e%2e%2f.env", "/audio/..%5c.env", "/audio/%2e%2e%5c.env", "/audio/note.txt",
    "/audio/C:%5csecret.wav", "/audio/" + "a" * 64 + ".wav", "/audio/" + "a" * 64 + ".wav%00.env", "/files/fake-te/page.png%00",
    "/api/reports/%2e%2e", "/api/reports/..%5c..", "/api/reports/%2e%2e%2f%2e%2e/lesson.html", "/.env", "/data/cache/x.json"])
def test_no_address_leads_to_another_file(web, use, tmp_path, path):
    use()
    go()
    for folder in (tmp_path, tmp_path / "reports", tmp_path / "reports" / "fake-te", tmp_path / "audio"):
        (folder / ".env").write_text("KEY=TOPSECRET")
    (tmp_path / "page.png").write_text("TOPSECRET")
    (tmp_path / "audio" / "note.txt").write_text("TOPSECRET")
    answer = web.get(path)
    assert problem(answer, 404) and "TOPSECRET" not in answer.text


@pytest.mark.parametrize("method, path, body", [
    ("GET", "/api/reports/nobody", None), ("GET", "/api/reports/nobody/lesson.html", None), ("GET", "/api/runs/nobody", None),
    ("GET", "/api/listening/nobody", None), ("GET", "/files/nobody/page.png", None),
    ("POST", "/api/reports/nobody/approve", {"block_id": "b3"}), ("POST", "/api/reports/nobody/retest", {"block_id": "b3", "description": "x"})])
def test_something_that_does_not_exist(web, method, path, body):
    problem(web.request(method, path, json=body), 404)


def test_listening_is_null_until_people_have_listened(web, use):
    use()
    go()
    answer = web.get("/api/listening/fake-te")
    assert answer.status_code == 200 and answer.json() is None


def test_approve(web, use):
    use()
    go()
    answer = web.post("/api/reports/fake-te/approve", json={"block_id": "b3"})
    assert Report.model_validate(answer.json()).fixes[0].state == "approved"
    assert pipeline.load_report("fake-te").fixes[0].state == "approved"
    assert "has not approved" not in web.get("/api/reports/fake-te/lesson.html").text
    assert "has not approved" not in (pipeline.REPORTS_DIR / "fake-te" / "lesson.html").read_text(encoding="utf-8")
    problem(web.post("/api/reports/fake-te/approve", json={"block_id": "b1"}), 404)
    assert "block_id" in problem(web.post("/api/reports/fake-te/approve", json={}), 400)
    problem(web.post("/api/reports/fake-te/approve", content="{oops"), 400)


# Retest

def retest(web, description, id="fake-te", **more):
    return web.post(f"/api/reports/{id}/retest", json={"block_id": "b3", "description": description, **more})


def test_a_bad_edit_breaks_questions_and_nothing_is_saved(web, use):
    ai = use()
    go()
    before, used = pipeline.load_report("fake-te"), (len(ai.eyes), len(ai.voice), len(ai.text))
    answer = RetestResult.model_validate(retest(web, WEAK).json())
    assert (answer.score, answer.broken, answer.repaired) == (80, ["q3", "q4"], [])
    assert set(answer.attempts) == {f"q{n}" for n in range(2, 11)} and not answer.attempts["q3"].passed
    assert pipeline.load_report("fake-te") == before
    assert (len(ai.eyes), len(ai.voice)) == used[:2]  # only the Listener was used
    sent = ai.text[used[2]:]
    assert [job for job, _ in sent] == ["ListenerAnswer"] * 3
    for _, prompt in sent:
        assert WEAK in prompt and GOOD not in prompt
        assert not re.search(r"SECRETASK1\b", prompt) and "-en" not in prompt  # q1 is not about the figure


def test_a_good_edit_repairs_questions_and_can_be_kept(web, use):
    ai = use(first="weak", second="weak")
    go()
    answer = retest(web, f"  {GOOD} ", keep=True).json()
    assert (answer["score"], answer["broken"], answer["repaired"]) == (100, [], ["q3", "q4"])
    report = Report.model_validate(web.get("/api/reports/fake-te").json())
    fix, = report.fixes
    assert (fix.description.text, fix.description.en, fix.words, fix.state) == (GOOD, "", len(GOOD.split()), "edited")
    assert report.scores.after == 100 and GOOD in report.heard_after.content.text and report.heard_after.audio_url is None
    assert GOOD in web.get("/api/reports/fake-te/lesson.html").text and len(ai.voice) == 2
    assert web.post("/api/reports/fake-te/approve", json={"block_id": "b3"}).json()["fixes"][0]["state"] == "approved"


def test_keeping_the_same_words_changes_nothing(web, use):
    use()
    go()
    before = pipeline.load_report("fake-te")
    assert retest(web, GOOD, keep=True).json()["broken"] == []
    assert pipeline.load_report("fake-te") == before


def test_retest_says_what_is_wrong(web, use):
    use()
    go()
    assert "empty" in problem(retest(web, "  "), 400)
    assert "1200" in problem(retest(web, "x" * 1201), 400)
    assert "no figure called b1" in problem(web.post("/api/reports/fake-te/retest", json={"block_id": "b1", "description": "x"}), 400)
    assert "description" in problem(web.post("/api/reports/fake-te/retest", json={"block_id": "b3"}), 400)


def test_a_retest_that_cannot_reach_the_listener(web, use, monkeypatch, waits):
    ai = use()
    go()
    before = pipeline.load_report("fake-te")
    monkeypatch.setattr(settings, "cache_only", True)
    assert "Only saved AI answers" in problem(retest(web, "new words", keep=True), 503)
    monkeypatch.setattr(settings, "cache_only", False)
    ai.text_stops_at = len(ai.text)
    assert "could not answer" in problem(retest(web, "new words", keep=True), 503)
    assert pipeline.load_report("fake-te") == before


# Uploads

def test_uploads_are_off_by_default(web, use):
    ai = use()
    assert type(settings).model_fields["uploads_enabled"].default is False
    go()
    used = len(ai.eyes)
    words = problem(upload(web), 503)
    assert "paused" in words and "demo reports still work" in words
    assert len(ai.eyes) == used and listed(web) == ["fake-te", SAMPLE]


def test_an_upload_becomes_a_report(web, use, uploads_on):
    use()
    done = finished(web, upload(web, pdf(3), page="2"))
    assert done.state == "done" and done.error is None and [step.state for step in done.steps] == ["done"] * 7
    report = Report.model_validate(web.get(f"/api/reports/{done.report_id}").json())
    assert (report.scores.before, report.scores.after, report.source.page, report.is_sample) == (10, 100, 2, False)
    assert report.fixes[0].state == "proposed"
    assert re.fullmatch(r"up-[0-9a-f]{32}", done.report_id)  # long and random: the only way to open it
    assert listed(web) == [SAMPLE]
    assert web.get(report.page_image_url).content.startswith(b"\x89PNG")
    assert GOOD in web.get(f"/api/reports/{done.report_id}/lesson.html").text
    assert list(runs.UPLOADS_DIR.iterdir()) == []  # nothing stays on the disk
    assert not pipeline.REPORTS_DIR.exists()

    retest(web, WEAK, id=done.report_id, keep=True)
    web.post(f"/api/reports/{done.report_id}/approve", json={"block_id": "b3"})
    report = Report.model_validate(web.get(f"/api/reports/{done.report_id}").json())
    assert (report.scores.after, report.fixes[0].state, report.fixes[0].description.text) == (80, "approved", WEAK)


def test_answers_and_audio_of_an_upload_stay_out_of_git(web, use, uploads_on):
    ai = use()
    done = finished(web, upload(web))
    assert not cache.CACHE_DIR.exists() and not speech.AUDIO_DIR.exists()
    saved = len(list(cache.UPLOADS_CACHE_DIR.glob("*.json")))
    assert saved and len(list(speech.UPLOADS_AUDIO_DIR.glob("*.mp3"))) == 2
    retest(web, WEAK, id=done.report_id)
    assert not cache.CACHE_DIR.exists() and len(list(cache.UPLOADS_CACHE_DIR.glob("*.json"))) == saved + 3
    sound = web.get(f"/api/reports/{done.report_id}").json()["heard_after"]["audio_url"]
    assert is_mp3(web.get(sound).content)

    used = len(ai.eyes)
    go()  # the same page as a book page: nothing is borrowed from the upload
    assert len(ai.eyes) == 2 * used
    assert list(cache.CACHE_DIR.glob("*.json")) and len(list(speech.AUDIO_DIR.glob("*.mp3"))) == 2
    used = len(ai.eyes)
    finished(web, upload(web))  # but an upload may use the answers for a book page
    assert len(ai.eyes) == used


def test_git_ignores_everything_from_uploads():
    real = BACKEND_DIR / "data" / "uploads"
    for path in (real / "cache" / "x.json", real / "audio" / "x.wav", BACKEND_DIR / "uploads" / "up-1" / "page.png"):
        assert subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=REPO_DIR).returncode == 0, path
    for path in (BACKEND_DIR / "data" / "cache" / "x.json", BACKEND_DIR / "data" / "audio" / "x.wav"):
        assert subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=REPO_DIR).returncode == 1, path


@pytest.mark.parametrize("data, changes, status, words", [
    (b"hello, not a page", {}, 400, "not a PDF, PNG or JPG"),
    (b"%PDF-1.7 damaged", {"page": "1"}, 400, "damaged"),
    (b"", {}, 400, "choose a PDF"),
    (None, {}, 400, "choose a PDF"),
    (b"\x89PNG" + b"x" * 10_000_001, {}, 400, "limit is 10 MB"),
    (b"\x89PNG" + b"x" * 10_200_000, {}, 413, "limit is 10 MB"),
    ("pdf", {"page": "200"}, 400, "Page 200 does not exist. This file has 3 pages."),
    ("pdf", {"page": "0"}, 400, "Page 0 does not exist"),
    ("pdf", {}, 400, "which page"),
    ("pdf", {"page": "two"}, 400, "which page"),
    (PAGE_PICTURE, {"i_may_use_this": "false"}, 403, "you may use this page"),
    (PAGE_PICTURE, {"i_may_use_this": None}, 403, "you may use this page"),
    (PAGE_PICTURE, {"language": "xx"}, 400, "languages"),
    (PAGE_PICTURE, {"class_level": "7"}, 400, "class from 8 to 10"),
    (PAGE_PICTURE, {"class_level": None}, 400, "class from 8 to 10"),
    (PAGE_PICTURE, {"title": " "}, 400, "title"),
    (PAGE_PICTURE, {"title": "x" * 201}, 400, "title"),
])
def test_a_bad_upload_is_refused_in_plain_words(web, use, uploads_on, data, changes, status, words):
    ai = use()
    assert words in problem(upload(web, pdf(3) if data == "pdf" else data, **changes), status)
    assert not runs.UPLOADS_DIR.exists() and ai.eyes == [] and not visitors.uploads._used


def test_a_weak_exam_is_a_failed_run(web, use, uploads_on):
    use(same_fact=True)
    done = finished(web, upload(web))
    assert done.state == "failed" and done.report_id is None and "This page was not scored: exam too weak" in done.error
    assert db._do("SELECT id FROM reports") == [] and list(runs.UPLOADS_DIR.iterdir()) == []


def test_a_failed_run_can_be_uploaded_again_without_paying_twice(web, use, uploads_on, monkeypatch):
    ai = use(eyes_stop_at=3)
    done = finished(web, upload(web))
    assert done.state == "failed" and "daily limit" in done.error and done.report_id is None
    assert done.error.endswith(" Nothing was kept from this run. Please upload the page again.")
    assert "same run" not in done.error and "is saved" not in done.error
    assert [step.state for step in done.steps][3:6] == ["done", "failed", "waiting"]
    assert list(runs.UPLOADS_DIR.iterdir()) == []
    ai.eyes_stop_at = None
    monkeypatch.setattr("app.ai.gemini._eyes_back_at", None)
    assert finished(web, upload(web)).state == "done" and len(ai.eyes) == 4


def test_a_mistake_in_our_own_code_is_a_failed_run(web, use, uploads_on, monkeypatch):
    use()
    said, save = [], db.save_run
    monkeypatch.setattr(db, "save_run", lambda run: (said.append(run.error), save(run)))

    def broken(*_):
        raise RuntimeError("private detail C:/secret")
    monkeypatch.setattr(work, "listen", broken)
    done = finished(web, upload(web))
    assert done.state == "failed" and "on our side" in done.error and "secret" not in done.error
    assert not any("same run" in error or "is saved" in error for error in said if error)  # the screen can see these for a moment
    assert done.steps[3].state == "failed" and list(runs.UPLOADS_DIR.iterdir()) == []
    monkeypatch.undo()


def test_two_runs_at_once_and_the_third_waits(web, use, uploads_on, monkeypatch):
    ai, go_on, both = use(), threading.Event(), threading.Barrier(3)
    read = ai._ReaderAnswer

    def slow(prompt):
        if not go_on.is_set():
            both.wait(10)
            go_on.wait(10)
        return read(prompt)
    monkeypatch.setattr(ai, "_ReaderAnswer", slow)
    try:
        started = time.monotonic()
        # Three different pages, or the saved answers would be shared.
        sent = [upload(web, pdf(1), page="1", language=language).json()["id"] for language in ("te", "hi", "ta")]
        assert time.monotonic() - started < 5  # it comes back at once
        both.wait(10)
        assert [web.get(f"/api/runs/{id}").json()["state"] for id in sent] == ["running", "running", "queued"]
    finally:
        go_on.set()
    runs.waiting.join()
    assert [web.get(f"/api/runs/{id}").json()["state"] for id in sent] == ["done"] * 3


def test_six_runs_an_hour(web, use, uploads_on, monkeypatch):
    use()
    for _ in range(6):
        assert upload(web).status_code == 200
    assert "6 runs in the last hour" in problem(upload(web), 429)
    assert visitors.uploads.has_turn("somebody else")
    runs.waiting.join()
    now = time.time()
    monkeypatch.setattr(visitors.time, "time", lambda: now + 3601)
    assert upload(web).status_code == 200


def test_old_uploads_are_deleted_but_demos_stay(web, use, uploads_on):
    use()
    go()
    old = finished(web, upload(web)).report_id
    young = finished(web, upload(web)).report_id
    for table in ("reports", "runs"):
        db._do(f"UPDATE {table} SET created = ? WHERE id = ?", time.time() - 7 * 86400 - 1, old)
    problem(web.get(f"/api/reports/{old}"), 404)
    problem(web.get(f"/files/{old}/page.png"), 404)
    assert listed(web) == ["fake-te", SAMPLE] and web.get(f"/api/reports/{young}").status_code == 200
    assert db._do("SELECT id FROM reports") == [(young,)] and db._do("SELECT id FROM runs") == [(young,)]


def test_a_restart_fails_the_unfinished_runs_and_deletes_their_files():
    run = pipeline.start_run("up-0123456789abcdef")
    run.state = run.steps[0].state = "running"
    db.save_run(run)
    for name in (run.id, "somebody-elses-folder"):
        (runs.UPLOADS_DIR / name).mkdir(parents=True)
        (runs.UPLOADS_DIR / name / "page.png").write_bytes(PAGE_PICTURE)
    with TestClient(app) as web:
        now = web.get(f"/api/runs/{run.id}").json()
    assert now["state"] == "failed" and "restarted" in now["error"] and now["steps"][0]["state"] == "failed"
    assert [folder.name for folder in runs.UPLOADS_DIR.iterdir()] == ["somebody-elses-folder"]


def test_an_unexpected_problem_never_shows_details(web, monkeypatch):
    def broken():
        raise RuntimeError("private detail")
    monkeypatch.setattr(reports, "list_reports", broken)
    assert "private" not in problem(web.get("/api/reports"), 500)
