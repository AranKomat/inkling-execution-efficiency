"""Replay authored actions through pinned OpenCode; the upstream is an in-process fixture."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import socket
import shutil
import subprocess
import tempfile
import threading
import time
from urllib.request import urlopen

from fixtures import FIXTURES

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BROKER_SOURCE = ROOT / "product-surface/outputs/deepswe-opencode-effort-model-20261206/staging/stage/broker.py"
PINNED = HERE / "tool-schemas.json"
BIN = os.environ.get("FEW_SHOT_OPENCODE_BIN") or shutil.which("opencode") or "opencode"
MODEL = "thinkingmachines/inkling-2-small"
SETUP = "Archived demonstration in a separate repository at {path}."
NOTE = "Archived demonstrations use separate repositories. The active task begins after the demonstrations."


def compact(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def digest(text):
    return sha256(text.encode()).hexdigest()


def tool_schema():
    return json.loads(PINNED.read_text())


def replace_root(value, old, new):
    if isinstance(value, str):
        return value.replace(old, new)
    if isinstance(value, dict):
        return {key: replace_root(item, old, new) for key, item in value.items()}
    if isinstance(value, list):
        return [replace_root(item, old, new) for item in value]
    return value


def build_calls(actions, case, step, root):
    calls = []
    for i, (name, args) in enumerate(actions, 1):
        args = dict(args)
        if "filePath" in args:
            args["filePath"] = str(root / args["filePath"])
        if "workdir" in args:
            args["workdir"] = str(root / args["workdir"])
        calls.append({"id": f"call_demo{case}_{step}_{i}", "type": "function",
                      "function": {"name": name, "arguments": compact(args)}})
    return calls


def git(work, *args):
    return subprocess.check_output(["git", *args], cwd=work, text=True).strip()


def contract(work, command):
    if command is None:
        return None
    proc = subprocess.run(command.split(), cwd=work, text=True, capture_output=True, timeout=15,
                          env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    return {"exit_code": proc.returncode, "output": proc.stdout + proc.stderr}


def broker_instance():
    spec = importlib.util.spec_from_file_location("few_shot_broker", BROKER_SOURCE)
    broker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(broker)
    broker.MODEL = MODEL
    broker.MAX_OUTPUT = 16384
    broker.MAX_BYTES = 6_000_000
    return broker


def replay(case, fixture):
    slug = fixture["name"]
    display_root = f"/examples/{slug}"
    with tempfile.TemporaryDirectory(prefix=f"inkling-demo-{slug}-") as directory:
        base = Path(directory).resolve()
        work = base / slug
        work.mkdir()
        for path, content in fixture["files"].items():
            file = work / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        git(work, "init", "-q")
        git(work, "add", ".")
        git(work, "-c", "user.name=Fixture Replay", "-c", "user.email=fixture@localhost", "commit", "-qm", "Fixture")
        before = contract(work, fixture["test"])
        if before is not None:
            assert before["exit_code"] != 0

        broker = broker_instance()
        configured = fixture["turns"]
        captured = []
        planned = []

        def fake_upstream(payload, _key, _archive):
            if not payload.get("tools"):
                message = {"role": "assistant", "content": slug}
                number = 0
            else:
                number = len(captured) + 1
                if number > len(configured):
                    raise RuntimeError("Unexpected replay request")
                action = configured[number - 1]
                message = {"role": "assistant", "content": action if isinstance(action, str) else None}
                if not isinstance(action, str):
                    message["tool_calls"] = build_calls(action, case, number, work)
                captured.append(payload)
                planned.append(message)
            return {
                "id": f"fixture-{slug}-{number}", "model": MODEL,
                "choices": [{"index": 0, "message": message,
                             "finish_reason": "tool_calls" if message.get("tool_calls") else "stop"}],
                "usage": {"cost": 0, "prompt_tokens": 10, "completion_tokens": 10, "total_tokens": 20},
            }

        broker._request_completion = fake_upstream
        with socket.socket() as port_socket:
            port_socket.bind(("127.0.0.1", 0))
            port = port_socket.getsockname()[1]
        server = threading.Thread(target=broker.serve, args=({
            "token": "loopback-fixture", "key": "no-provider-key", "cap": 1,
            "ledger": str(base / "ledger.json"),
        },), kwargs={"address": ("127.0.0.1", port)}, daemon=True)
        server.start()
        for _ in range(50):
            try:
                with urlopen(f"http://127.0.0.1:{port}/health", timeout=1):
                    break
            except OSError:
                time.sleep(0.1)
        else:
            raise RuntimeError("Loopback broker did not become ready")
        conf = {
            "enabled_providers": ["openrouter"],
            "provider": {"openrouter": {"npm": "@openrouter/ai-sdk-provider",
                "options": {"baseURL": f"http://127.0.0.1:{port}/v1", "apiKey": "loopback-fixture"},
                "models": {MODEL: {"name": "Inkling 2 Small", "limit": {"context": 1048576, "output": 16384}}}}},
            "permission": {"*": "deny", "read": "allow", "edit": "allow", "bash": "allow"},
            "autoupdate": False, "share": "disabled",
        }
        env = {key: os.environ[key] for key in ("PATH", "LANG", "TMPDIR") if key in os.environ}
        env.update({
            "HOME": str(base / "home"), "OPENROUTER_API_KEY": "loopback-fixture",
            "OPENCODE_CONFIG_CONTENT": compact(conf), "XDG_CONFIG_HOME": str(base / "config"),
            "XDG_DATA_HOME": str(base / "data"), "XDG_STATE_HOME": str(base / "state"),
            "XDG_CACHE_HOME": str(base / "cache"), "OPENCODE_DISABLE_MODELS_FETCH": "1",
            "OPENCODE_DISABLE_AUTOUPDATE": "1", "OPENCODE_DISABLE_DEFAULT_PLUGINS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        })
        actual_task = SETUP.format(path=work) + "\n\n" + fixture["task"]
        cmd = [BIN, f"--model=openrouter/{MODEL}", "run", "--format=json", "--", actual_task]
        proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True, text=True, timeout=65)
        assert proc.returncode == 0 and len(captured) == len(configured), (slug, proc.stdout[-2500:], proc.stderr[-1200:])
        events = [json.loads(line) for line in proc.stdout.splitlines() if line.startswith("{")]
        states = {item["part"]["callID"]: item["part"]["state"] for item in events if item["type"] == "tool_use"}
        full = [{"role": "user", "content": actual_task}]
        affected = set()
        seen_reads = set()
        state_files = dict(fixture["files"])
        declared_reference = {t["function"]["name"]: t["function"]["parameters"] for t in tool_schema()}
        action_totals = []
        for step, planned_message in enumerate(planned[:-1]):
            calls = planned_message["tool_calls"]
            ids = {call["id"] for call in calls}
            carried = captured[step + 1]["messages"]
            actual_message, = [
                m for m in carried if ids and {c["id"] for c in m.get("tool_calls", [])} == ids
            ]
            observations = [m for m in carried if m.get("tool_call_id") in ids]
            assert {m["tool_call_id"] for m in observations} == ids and len(observations) == len(ids)
            by_id = {m["tool_call_id"]: m for m in observations}
            write_paths = []
            for call in calls:
                name = call["function"]["name"]
                args = json.loads(call["function"]["arguments"])
                schema = declared_reference[name]
                assert set(schema["required"]) <= args.keys() <= schema["properties"].keys()
                for key, value in args.items():
                    assert schema["properties"][key]["type"] == "string" and isinstance(value, str)
                actual_call, = [c for c in actual_message["tool_calls"] if c["id"] == call["id"]]
                assert json.loads(actual_call["function"]["arguments"]) == args
                assert states[call["id"]]["status"] == "completed", (slug, states[call["id"]])
                assert states[call["id"]].get("metadata", {}).get("exit", 0) == 0, (slug, states[call["id"]])
                if name == "edit":
                    p = str(Path(args["filePath"]).relative_to(work))
                    assert p in seen_reads and p not in write_paths, (slug, p)
                    assert state_files[p].count(args["oldString"]) == 1, (slug, p, args["oldString"])
                    state_files[p] = state_files[p].replace(args["oldString"], args["newString"], 1)
                    write_paths.append(p)
                if name == "read":
                    p = str(Path(args["filePath"]).relative_to(work))
                    assert p in state_files, (slug, p)
            affected.update(write_paths)
            for name, args in configured[step]:
                if name == "read":
                    seen_reads.add(args["filePath"])
            # Provider-compatible history retains exact arguments and genuine observation text.
            full.append(planned_message)
            full.extend({"role": "tool", "tool_call_id": c["id"], "content": by_id[c["id"]]["content"]} for c in calls)
            action_totals.append({"step": step, "tools": [c["function"]["name"] for c in calls],
                                  "writes": write_paths,
                                  "overlap_observed": any(
                                      max(states[a["id"]]["time"]["start"], states[b["id"]]["time"]["start"])
                                      < min(states[a["id"]]["time"]["end"], states[b["id"]]["time"]["end"])
                                      for i, a in enumerate(calls) for b in calls[i+1:])})
        full.append(planned[-1])
        assert all((work / p).read_text() == text for p, text in state_files.items())
        after = contract(work, fixture["test"])
        omitted_edit_tests = {}
        if after is not None:
            assert after["exit_code"] == 0
            for path in sorted(affected):
                file = work / path
                try:
                    file.write_text(fixture["files"][path])
                    result = contract(work, fixture["test"])
                    assert result["exit_code"] != 0, (slug, path)
                    omitted_edit_tests[path] = result["exit_code"]
                finally:
                    file.write_text(state_files[path])
        assert set(git(work, "diff", "--name-only").splitlines()) == affected
        return {
            "name": slug,
            "focus_step": fixture["focus"],
            "messages": replace_root(full, str(work), display_root),
            "replay": {
                "steps": action_totals,
                "test_before": replace_root(before, str(work), display_root),
                "test_after": replace_root(after, str(work), display_root),
                "test_exit_when_one_edit_is_omitted": omitted_edit_tests,
                "changed_paths": sorted(affected),
                "post_replay_files_sha256": {p: digest(text) for p, text in sorted(state_files.items())},
            },
        }


if __name__ == "__main__":
    assert subprocess.check_output([BIN, "--version"], text=True).strip() == "1.19.6"
    with ThreadPoolExecutor(max_workers=4) as pool:
        result = list(pool.map(lambda pair: replay(*pair), enumerate(FIXTURES, 1)))
    output = os.environ.get("FEW_SHOT_REPLAY_OUTPUT")
    if output:
        Path(output).write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print([(r["name"], len(r["messages"])) for r in result])
