"""Proves that the guard in conftest.py works. Never delete this file."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]

SNEAKY = '''
import socket
import httpx

def test_hides_the_error():
    try:
        httpx.get("https://example.invalid")
    except BaseException:
        pass

def test_uses_a_number_address():
    try:
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    except BaseException:
        pass

def test_hides_a_real_ai_client():
    from app.ai import gemini
    try:
        gemini.make_client()
    except BaseException:
        pass

def test_hides_a_real_claude_command():
    from app.ai import claude_code
    try:
        claude_code.command()
    except BaseException:
        pass

def test_stays_at_home():
    pass
'''


def test_any_test_that_uses_the_network_fails(tmp_path):
    """Runs a small test file that hides its network errors. Each of those tests must still fail."""
    (tmp_path / "conftest.py").write_text((BACKEND / "tests" / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "test_sneaky.py").write_text(SNEAKY, encoding="utf-8")
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(tmp_path / "t"),
                           "--rootdir", str(tmp_path), str(tmp_path / "test_sneaky.py")],
                          capture_output=True, text=True, encoding="utf-8", cwd=tmp_path,
                          env={**os.environ, "PYTHONPATH": str(BACKEND), "PYTHONIOENCODING": "utf-8"})
    # The guard speaks after the test body, so pytest counts "passed" and then an "error" that makes the whole run red.
    assert done.returncode == 1, done.stdout
    assert "5 passed, 4 errors" in done.stdout
    for address in ("example.invalid", "192.0.2.1", "a real AI"):
        assert f"tried to use the network: ['{address}']" in done.stdout


def test_an_open_try_is_stopped_at_once(tried):
    import socket
    with pytest.raises(AssertionError, match="tried to use the network"):
        socket.create_connection(("192.0.2.1", 443), timeout=1)
    tried.clear()  # this test did it on purpose
