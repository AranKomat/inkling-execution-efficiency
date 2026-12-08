"""Run isolated OpenCode sessions through a credential-free capture boundary."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import random
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock, Thread
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
OR = "https://openrouter.ai/api/v1"
CONFIG = json.loads((HERE / "provenance.json").read_text())
TASKS = json.loads((HERE / "fixtures/tasks.json").read_text())
PROMPTS = ("upstream/SKILL.md", "upstream/tells.md", "AGENT-ADAPTER.md")


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def verify_sources():
    for name, expected in CONFIG["sha256"].items():
        actual = sha256((HERE / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Pinned file changed: {name}")


def credit_status(key):
    req = Request(OR + "/credits", headers={"Authorization": f"Bearer {key}"})
    with urlopen(req, timeout=15) as response:
        data = json.load(response)["data"]
    return float(data["total_credits"]) - float(data["total_usage"])


def materialize(task, workspace):
    workspace.mkdir(parents=True)
    sources = workspace / "sources"
    sources.mkdir()
    (workspace / "TASK.md").write_text(
        f"# {task['name']}\n\n{task['brief']}\n\nRead the files in sources/. "
        f"Save the finished deliverable to {task['target']} at the workspace root. "
        "Leave source files and TASK.md unchanged.\n", encoding="utf-8")
    for name, data in task["sources"].items():
        path = sources / name
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            write_json(path, data)
    if task["target"] == "index.html":
        shutil.copyfile(HERE / "fixtures/landing.html", workspace / "index.html")


def append_system(payload, arm):
    if arm == "stock" or not payload.get("tools"):
        return payload
    appendix = "\n\n" + "\n\n".join((HERE / name).read_bytes().decode("utf-8") for name in (*PROMPTS[:-1], "AGENT-ADAPTER-genre.md" if arm == "genre" else PROMPTS[-1]))
    instructions = payload.get("instructions")
    if isinstance(instructions, str) and instructions:
        return {**payload, "instructions": instructions + appendix}
    field = "messages" if "messages" in payload else "input"
    items = [dict(item) for item in payload.get(field, [])]
    candidates = [item for item in items if item.get("role") in ("system", "developer")]
    if not candidates:
        raise ValueError("No native OpenCode system instructions in the outgoing request")
    last = candidates[-1]
    content = last["content"]
    if isinstance(content, str):
        last["content"] = content + appendix
    elif isinstance(content, list) and content and isinstance(content[-1].get("text"), str):
        last["content"] = [*content[:-1], {**content[-1], "text": content[-1]["text"] + appendix}]
    else:
        raise ValueError("No appendable OpenCode system text")
    return {**payload, field: items}


def chat_events(completion):
    """Relay a completed Chat response through OpenCode's streaming adapter."""
    choice = completion["choices"][0]
    message = choice["message"]
    delta = {key: message[key] for key in ("role", "content", "reasoning", "reasoning_details", "tool_calls")
             if message.get(key) is not None}
    if "tool_calls" in delta:
        delta["tool_calls"] = [{"index": i, **call} for i, call in enumerate(delta["tool_calls"])]
    base = {"id": completion["id"], "object": "chat.completion.chunk",
            "created": completion["created"], "model": completion["model"]}
    events = [
        {**base, "choices": [{"index": 0, "delta": delta, "finish_reason": None}]},
        {**base, "choices": [{"index": 0, "delta": {}, "finish_reason": choice["finish_reason"]}],
         "usage": completion.get("usage", {})},
    ]
    return ("".join("data: " + json.dumps(event) + "\n\n" for event in events) +
            "data: [DONE]\n\n").encode()


@contextmanager
def gateway(record, arm, key, streaming=False):
    lock = Lock()
    count = 0

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"

        def log_message(self, *_):
            pass

        def do_POST(self):
            nonlocal count
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            with lock:
                count += 1
                turn = count
            if turn > CONFIG["request_cap"]:
                self.send_error(429, "Experiment request limit")
                return
            payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            folder = record / f"request-{turn:02}"
            folder.mkdir()
            write_json(folder / "opencode.json", payload)
            try:
                outgoing = append_system(payload, arm)
            except ValueError as error:
                (folder / "error.txt").write_text(str(error))
                self.send_error(400, str(error))
                return
            outbound = {**outgoing, "model": CONFIG["model"], "stream": streaming,
                        "max_tokens": CONFIG["output_cap"],
                        "provider": {"order": ["OpenAI"], "allow_fallbacks": False,
                                     "require_parameters": True}}
            if payload.get("tools"):
                outbound["reasoning"] = {"effort": CONFIG["reasoning"]}
            write_json(folder / "provider.json", outbound)
            if not key:
                body = json.dumps({"error": {"message": "Local prompt capture complete"}}).encode()
                self.send_response(400)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)
                return
            request = Request(OR + "/chat/completions", json.dumps(outbound).encode(),
                              {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            started = time.monotonic()
            status = 0
            try:
                try:
                    response = urlopen(request, timeout=150)
                except HTTPError as error:
                    response = error
                with response:
                    status = response.code
                    if streaming and status == 200 and "text/event-stream" in response.headers.get("Content-Type", ""):
                        self.send_response(status)
                        self.send_header("Content-Type", "text/event-stream")
                        self.end_headers()
                        with (folder / "response.raw").open("wb") as capture:
                            for line in response:
                                capture.write(line)
                                self.wfile.write(line)
                        return
                    body = response.read()
                    (folder / "response.raw").write_bytes(body)
                if status == 200 and json.loads(body).get("choices"):
                    body = chat_events(json.loads(body))
                    content_type = "text/event-stream"
                else:
                    content_type = "application/json"
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, TimeoutError) as error:
                (folder / "transport-error.txt").write_text(str(error), encoding="utf-8")
            finally:
                write_json(folder / "timing.json", {"seconds": time.monotonic() - started, "http_status": status})

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            thread.join()


def trial(binary, root, task, arm, key, streaming=False):
    record = root / task["id"] / arm
    record.mkdir(parents=True)
    workspace = record / "workspace"
    materialize(task, workspace)
    subprocess.run(["git", "init", "-q", str(workspace)], check=True)
    temporary_home = TemporaryDirectory(prefix="enterprise-opencode-", dir="/tmp")
    home = Path(temporary_home.name)
    write_json(record / "task.json", task)
    env = {k: os.environ[k] for k in ("PATH", "LANG", "TMPDIR") if k in os.environ}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / "config"), XDG_DATA_HOME=str(home / "data"),
               XDG_CACHE_HOME=str(home / "cache"), XDG_STATE_HOME=str(home / "state"),
               OPENROUTER_API_KEY="loopback-only", OPENCODE_DISABLE_AUTOUPDATE="true",
               OPENCODE_DISABLE_DEFAULT_PLUGINS="true", OPENCODE_DISABLE_LSP_DOWNLOAD="true",
               OPENCODE_DISABLE_CLAUDE_CODE="true", OPENCODE_DISABLE_EXTERNAL_SKILLS="true",
               BUN_JSC_useJIT="false", OPENCODE_DISABLE_FFF="true", OPENCODE_EXPERIMENTAL_DISABLE_FILEWATCHER="true")
    with gateway(record, arm, key, streaming) as endpoint:
        config = {
            "$schema": "https://opencode.ai/config.json",
            "autoupdate": False, "share": "disabled", "enabled_providers": ["openrouter"],
            "provider": {"openrouter": {"options": {"baseURL": endpoint}, "models": {
                CONFIG["model"]: {"name": "GPT-6.2 Sol", "reasoning": True, "tool_call": True,
                                  "limit": {"context": 128000, "output": CONFIG["output_cap"]}}}}},
            "permission": {"bash": "deny", "external_directory": "deny", "webfetch": "deny",
                           "websearch": "deny", "task": "deny", "skill": "deny", "question": "deny"},
            "lsp": False, "snapshot": False,
        }
        write_json(record / "opencode.json", config)
        env["OPENCODE_CONFIG"] = str(record / "opencode.json")
        started = time.monotonic()
        with (record / "events.jsonl").open("wb") as stdout, (record / "stderr.log").open("wb") as stderr:
            command = [binary, "run", "--format", "json", "--model", f"openrouter/{CONFIG['model']}", "Read TASK.md and complete the requested artifact."]
            try:
                process = subprocess.run(command, env=env, cwd=workspace, stdout=stdout, stderr=stderr,
                                         timeout=CONFIG["run_timeout_seconds"])
                exitcode = process.returncode
            except subprocess.TimeoutExpired:
                exitcode = None
        result = {"wall_seconds": time.monotonic() - started, "exit_code": exitcode, "arm": arm,
                  "task_id": task["id"], "fixture_only": key is None,
                  "streaming": streaming}
    shutil.copytree(home, record / "home", ignore=shutil.ignore_patterns("cache", ".npm", "node_modules"))
    temporary_home.cleanup()
    write_json(record / "run.json", result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=lambda p: str(Path(p).resolve()))
    parser.add_argument("output", type=lambda p: Path(p).resolve())
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--streaming", action="store_true")
    parser.add_argument("--seed", type=int)
    parser.add_argument("--task", action="append", required=True, choices=[t["id"] for t in TASKS])
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    verify_sources()
    version = subprocess.check_output([args.binary, "--version"], text=True).strip()
    if version != CONFIG["opencode"]:
        parser.error(f"Expected OpenCode {CONFIG['opencode']}, got {version}")
    key = os.environ["OPENROUTER_API_KEY"] if args.live else None
    if key and credit_status(key) <= 0:
        parser.error("OpenRouter account has no available credits")
    selected = [(task, arm) for task in TASKS if task["id"] in args.task for arm in ("stock", "skill")]
    if any((args.output / t["id"] / a).exists() for t, a in selected):
        parser.error("Output already exists. Use a separate directory for retries.")
    if args.seed is not None:
        random.Random(args.seed).shuffle(selected)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.seed is not None:
        write_json(args.output / "order.json", [[task["id"], arm] for task, arm in selected])
    with ThreadPoolExecutor(max_workers=min(len(selected), args.workers)) as pool:
        futures = [pool.submit(trial, args.binary, args.output, task, arm, key, args.streaming) for task, arm in selected]
        for result in futures:
            print(json.dumps(result.result()), flush=True)


if __name__ == "__main__":
    main()
