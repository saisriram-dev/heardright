"""Claude, the second choice for the "eyes" jobs. Runs `claude -p` on the laptop, with the login of the person who uses it.

Docs: https://code.claude.com/docs/en/headless and https://code.claude.com/docs/en/cli-reference

Every call is a new session in an empty temporary folder that holds only the pictures of that call.
Our prompt is sent unchanged. Where the pictures are is said apart from it, in the system prompt.
"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.ai import cache, calls
from app.ai.common import AIError, Answer, EyesUnavailable, ServiceBusy, ask_with_few_retries, hide_keys, log, mime_type, shorten
from app.settings import settings

# One fixed model, by its full name. A short name like "opus" would change to a newer model by itself.
MODEL = "claude-opus-5-6"
TIMEOUT = 600   # seconds
MOST_TURNS = 6  # opening two pictures and answering needs 3 or 4

SYSTEM_PROMPT = """Before you answer, open {these} with the Read tool:
{pictures}
Then do what the message says. Use only the message and what you see. Open nothing else."""

OPTIONS = [
    "--output-format", "stream-json", "--verbose",   # JSON for every step, so we can check what was opened and who answered
    "--model", MODEL, "--max-turns", str(MOST_TURNS),
    "--tools", "Read",                               # no other tool exists: no web, no commands, no writing
    "--restricted",                                  # Read works only inside the folder, and the person's settings are not used
    "--permission-mode", "dontAsk",                  # whatever would need a yes is refused
    "--safe-mode", "--disable-slash-commands",       # no CLAUDE.md, skills, plugins or hooks
    "--strict-mcp-config", "--disallowedTools", "mcp__*",
    "--no-chrome", "--no-session-persistence",
]
SWITCHES = {
    "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "CLAUDE_CODE_DISABLE_ARTIFACT": "1",
    # We retry ourselves, so Claude Code must not do it too. The second one counts tries, so 1 means no retry.
    "CLAUDE_CODE_MAX_RETRIES": "0", "MAX_STRUCTURED_OUTPUT_RETRIES": "1",
    # Never another model
    "CLAUDE_CODE_DISABLE_MODEL_ACCESS_FALLBACK": "1", "CLAUDE_CODE_DISABLE_REFUSAL_FALLBACK": "1",
}
# Where the login is, and where Git is. Everything else with these beginnings is left out: a key, another address, another model.
KEEP = {"CLAUDE_CONFIG_DIR", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_GIT_BASH_PATH"}
OUR_SECRETS = {"GEMINI_API_KEY", "GOOGLE_API_KEY", "SARVAM_API_KEY", "ADMIN_KEY", "DATABASE_URL"}


def stop_if_online() -> None:
    if settings.render:
        raise AIError("EYES_PROVIDER=claude_code works only on a laptop, never on the online server. Remove it there.")


def command() -> list[str]:
    """Tests replace this with a fake."""
    path = shutil.which("claude")
    if path is None:
        raise AIError("The claude command was not found. Install Claude Code, open a new PowerShell window and try again.")
    if path.lower().endswith((".cmd", ".bat")):  # Windows would damage the JSON schema on its way through such a file
        raise AIError("This is the npm version of Claude Code, which cannot be used here. Run: claude install")
    return [path]


def ask(prompt: str, image: bytes, *, schema: type[Answer], close_up: bytes | None = None) -> Answer:
    """Ask Claude and get back a checked schema object. Never uses another model or Gemini: it stops with EyesUnavailable."""
    stop_if_online()
    key = cache.make_key(MODEL, prompt, image, schema.__name__, 0, close_up)
    saved = cache.load_answer(key, schema)
    if saved is not None:
        calls.answers.append(calls.Answered(schema.__name__, MODEL, saved=True))
        return saved
    cache.stop_if_cache_only(f"{MODEL} ({schema.__name__})")
    pictures = [picture for picture in (image, close_up) if picture is not None]
    try:
        answer = ask_with_few_retries(lambda text: _call(text, pictures, schema), prompt, schema, "Claude")
    except ServiceBusy as error:
        raise EyesUnavailable(f'Stopped: "eyes" ({MODEL}) is too busy right now ({error.short}). Try again in a few minutes. '
                              "No other model was used.") from None
    cache.save(key, model=MODEL, prompt=prompt, schema_name=schema.__name__, vote=0, answer=answer.model_dump(mode="json"))
    calls.answers.append(calls.Answered(schema.__name__, MODEL, saved=False))
    return answer


def _call(prompt: str, pictures: list[bytes], schema: type[Answer]) -> str:
    program = command()
    with tempfile.TemporaryDirectory(prefix="heardright-eyes-", ignore_cleanup_errors=True) as name:
        folder = Path(name).resolve()
        paths = []
        for number, picture in enumerate(pictures, start=1):
            path = folder / f"picture-{number}.{mime_type(picture).removeprefix('image/')}"
            path.write_bytes(picture)
            paths.append(path)
        system = SYSTEM_PROMPT.format(these="this picture" if len(paths) == 1 else "these pictures, in this order",
                                      pictures="\n".join(f"{number}. {path}" for number, path in enumerate(paths, start=1)))
        calls.count_eyes(MODEL)
        calls.requests[MODEL] += 1
        try:
            done = subprocess.run(
                [*program, "-p", *OPTIONS, "--system-prompt", system, "--json-schema", json.dumps(schema.model_json_schema())],
                input=prompt.encode("utf-8"), capture_output=True, cwd=folder,  # bytes, or Windows would change our line ends
                env=_environment(), timeout=TIMEOUT)
        except subprocess.TimeoutExpired:
            # We already waited for the full timeout, so do not wait again.
            raise ServiceBusy("Claude did not answer in time", try_again=False, reason="no answer in time") from None
        except OSError as error:
            raise AIError(f"The claude command could not be started ({type(error).__name__}).") from None
        return _read(done.stdout.decode("utf-8", "replace"), done.stderr.decode("utf-8", "replace"), paths)


def _environment() -> dict[str, str]:
    """What the claude command gets to know from Windows. With an API key in there it would not use the login."""
    def belongs(name: str) -> bool:
        name = name.upper()
        return name in KEEP or not (name.startswith(("ANTHROPIC_", "CLAUDE")) or name in OUR_SECRETS)
    return {name: value for name, value in os.environ.items() if belongs(name)} | SWITCHES


def _read(output: str, problems: str, pictures: list[Path]) -> str:
    """The answer as JSON text, but only if Claude opened every picture and nothing else, and the right model answered."""
    steps = [step for step in map(_json, output.splitlines()) if isinstance(step, dict)]
    result = next((step for step in reversed(steps) if step.get("type") == "result"), None)
    if result is None:
        raise AIError(f"The claude command stopped without an answer: {shorten(hide_keys(problems or output)) or 'it said nothing'}")
    if result.get("is_error") and result.get("subtype") == "success":
        _raise_problem(result, steps)
    if result.get("subtype") not in ("success", "error_max_structured_output_retries"):
        raise AIError(f"Claude stopped before it had an answer ({result.get('subtype')}).")

    messages = [step["message"] for step in steps if step.get("type") == "assistant"]
    others = {message.get("model", "unknown") for message in messages} - {"<synthetic>"}
    others = sorted(name for name in others if not re.fullmatch(rf"{re.escape(MODEL)}(-\d{{8}})?", name))
    if others:
        raise AIError(f"Another model answered ({', '.join(others)}) and not {MODEL}, so this answer is not used.")
    if again := sum(step.get("subtype") == "api_retry" for step in steps):
        log.warning("Claude Code sent something again by itself, %s times. Our limit does not count that.", again)

    refused = {part.get("tool_use_id") for step in steps if step.get("type") == "user"
               for part in _parts(step.get("message", {})) if part.get("type") == "tool_result" and part.get("is_error")}
    used = [part for message in messages for part in _parts(message)
            if part.get("type") == "tool_use" and part["name"] != "StructuredOutput" and part["id"] not in refused]
    opened = {Path(part["input"].get("file_path", "")).resolve() if part["name"] == "Read" else part["name"] for part in used}
    if opened - set(pictures):
        raise AIError("Claude used something other than the pictures of this call, so this answer is not used.")
    if set(pictures) - opened:
        raise AIError("Claude answered without opening every picture, so this answer is not used. Start the same run again.")

    answer = result.get("structured_output")
    return "" if answer is None else json.dumps(answer, ensure_ascii=False)  # "" counts as a wrong shape


def _raise_problem(result: dict, steps: list[dict]) -> None:
    status = result.get("api_error_status")
    kind = next((step["error"] for step in reversed(steps) if step.get("error")), "")
    reason = shorten(hide_keys(str(result.get("result") or kind)))
    if kind == "authentication_failed" or status == 401 or "logged in" in reason.lower() or "/login" in reason:
        raise AIError("Claude Code is not logged in. Open PowerShell, type claude, then /login. After that, start the same run again.")
    if re.search(r"(hit|reached) your|usage limit", reason, re.I):  # the limit of the plan. A short wait cannot help
        raise EyesUnavailable(f'Stopped: "eyes" ({MODEL}) has reached the limit of your Claude plan: {reason}. No other model was used.')
    if status == 429 or (status or 0) >= 500 or kind in ("rate_limit", "overloaded", "server_error"):
        raise ServiceBusy(f"Claude is busy: {reason}", status=status, reason=reason)
    raise AIError(f"Claude call to {MODEL} failed ({status or kind or 'no status'}): {reason}")


def _parts(message: dict) -> list[dict]:
    content = message.get("content")
    return [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []


def _json(line: str):
    try:
        return json.loads(line)
    except ValueError:
        return None
