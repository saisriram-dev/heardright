"""A pretend `claude` command. The tests start it as a real, separate program. It calls no AI.

Its folder is in HEARDRIGHT_FAKE_CLAUDE. plan.json there says what to do at each call, and call-N.json keeps what it was given.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

home = Path(os.environ["HEARDRIGHT_FAKE_CLAUDE"])
plan = json.loads((home / "plan.json").read_text(encoding="utf-8"))
number = len(list(home.glob("call-*.json")))
prompt, options = sys.stdin.buffer.read().decode("utf-8"), sys.argv[1:]
files = sorted(Path.cwd().iterdir())
schema = json.loads(options[options.index("--json-schema") + 1])
(home / f"call-{number}.json").write_text(json.dumps({
    "prompt": prompt, "options": options, "folder": str(Path.cwd()), "job": schema["title"], "environment": dict(os.environ),
    "files": {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files}}), encoding="utf-8")
(home / f"pictures-{number}").mkdir()
for file in files:
    (home / f"pictures-{number}" / file.name).write_bytes(file.read_bytes())

do = plan["do"][number] if number < len(plan["do"]) else {}
model = do.get("model", options[options.index("--model") + 1])


def say(**step):
    print(json.dumps(step))


def use(id, tool, refused=False, **given):
    say(type="assistant", message={"model": model, "content": [{"type": "tool_use", "id": id, "name": tool, "input": given}]})
    say(type="user", message={"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": id, "content": "...", **({"is_error": True} if refused else {})}]})


if "crash" in do:
    print(do["crash"], file=sys.stderr)
    sys.exit(1)
say(type="system", subtype="init", tools=["Read", "StructuredOutput"], mcp_servers=[], model=model)
if "error" in do:
    say(type="assistant", error=do["error"], message={"model": "<synthetic>", "content": [{"type": "text", "text": do["says"]}]})
    say(type="result", subtype="success", is_error=True, api_error_status=do.get("status"), result=do["says"])
    sys.exit(1)
for place, file in enumerate(files[:do.get("opens", 9)]):
    use(f"r{place}", "Read", file_path=str(file))
if "also" in do:
    use("x", do["also"], do.get("refused", False), file_path=str(home / "plan.json"))
if "answer" in do:
    answer = do["answer"]
else:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tests.fakes import FakeAI
    answer = getattr(FakeAI(plan["language"]), "_" + schema["title"])(prompt)
if answer is None:
    say(type="result", subtype="error_max_structured_output_retries", is_error=True, errors=[])
    sys.exit(1)
use("s", "StructuredOutput")
say(type="result", subtype="success", is_error=False, result="done", structured_output=answer)
