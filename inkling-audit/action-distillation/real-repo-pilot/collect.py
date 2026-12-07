"""Collect bounded, genuine Inkling Medium turns on separate licensed OpenCode worktrees."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.request import urlopen

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
AUDIT = HERE.parent.parent
sys.path.insert(0, str(AUDIT / "next-action-v3.1"))
import sample

V3 = ROOT / "product-surface/outputs/deepswe-opencode-prompt-v3-20261206/staging/stage/efficient-agent-execution.txt"
BROKER = ROOT / "product-surface/outputs/deepswe-opencode-effort-model-20261206/staging/stage/broker.py"
BIN = "/tmp/inkling-wire-audit/bin/package/bin/opencode"
MODEL = "thinkingmachines/inkling-2-small"
RUN = HERE / "captures"
TASKS = {
    "humanize": ("https://github.com/python-humanize/humanize.git", "MIT", "LICENCE",
        "Add an opt-in keyword-only strip_trailing_zeros=False to naturalsize. When enabled, strip trailing decimal zeros and then an unused decimal point from the scaled mantissa, while keeping suffixes, integer byte output and existing default formatting unchanged. Cover decimal and binary examples in the existing test suite."),
    "prettytable": ("https://github.com/prettytable/prettytable.git", "BSD-3-Clause", "LICENSE",
        "Add an optional null_value keyword to PrettyTable's CSV exporter so callers can distinguish None from an empty string. Default CSV output should be unchanged, and null_value must not reach csv.writer. Add focused coverage through get_csv_string and get_formatted_string."),
    "more-itertools": ("https://github.com/more-itertools/more-itertools.git", "MIT", "LICENSE",
        "Extend first, last and nth_or_last to accept a keyword-only default_factory. Call it only when the current default would have been returned, and reject passing both a default value and a factory. Preserve existing positional behavior and update public typing and focused tests. Keep the implementation local to these APIs."),
    "boltons": ("https://github.com/mahmoud/boltons.git", "BSD-3-Clause", "LICENSE",
        "In strutils, let bytes2human accept a keyword-only compact=False that omits the space before the size unit when true. Preserve default output and signed values. Document it on the function and add focused tests alongside the existing strutils tests."),
    "click": ("https://github.com/pallets/click.git", "BSD-3-Clause", "LICENSE.txt",
        "Extend click.style with an optional keyword-only overline argument, using SGR 53 and 55 for explicit on and off. Preserve behavior when omitted, and add focused coverage for explicit enable, disable and reset behavior."),
    "tabulate": ("https://github.com/astanin/python-tabulate.git", "MIT", "LICENSE",
        "Allow tabulate to accept tablefmt='markdown' as a documented alias of the existing 'pipe' output, and ensure the CLI format choice also accepts it. Include a targeted regression test for equivalent output with headers.")
}
LIMIT = 17


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def packed(path, data):
    path.write_bytes(gzip.compress(json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode(),
                                   compresslevel=4, mtime=0))


def git(work, *args):
    return subprocess.check_output(["git", *args], cwd=work, text=True)


def snapshot(work):
    return {"patch": git(work, "diff", "--binary", "HEAD"),
            "untracked": {p: (work / p).read_text() for p in
                          git(work, "ls-files", "--others", "--exclude-standard").splitlines()
                          if (work / p).is_file() and (work / p).stat().st_size < 100000}}


def collect(task, spec, key):
    url, license_id, license_file, description = spec
    folder = RUN / task
    folder.mkdir(exist_ok=False, parents=True)
    env_root = Path(tempfile.mkdtemp(prefix=f"inkling-open-repo-{task}-")).resolve()
    work = env_root / "worktree"
    subprocess.run(["git", "clone", "--quiet", "--no-local", f"/tmp/inkling-pilot-repo-{task}", str(work)],
                   check=True, timeout=45)
    dump(folder/"task.json", {"name": task, "source": url, "license": license_id, "license_path": license_file,
                              "commit": git(work, "rev-parse", "HEAD").strip(), "work": str(work), "task": description})
    (folder / "LICENSE.txt").write_bytes((work / license_file).read_bytes())
    spec_ = importlib.util.spec_from_file_location("pilot_broker", BROKER)
    broker = importlib.util.module_from_spec(spec_)
    spec_.loader.exec_module(broker)
    broker.MODEL = MODEL
    broker.MAX_OUTPUT = 6144
    broker.MAX_BYTES = 6_000_000
    broker.routing_policy = lambda _name: (
        {"only":["primeintellect/fp4"],"allow_fallbacks":False,"require_parameters":True},
        .00000015, .00000050)
    upstream = broker._request_completion
    turn = 0
    def bound_call(body, credential, hook):
        nonlocal turn
        if not body.get("tools") or turn >= LIMIT:
            return {"id": f"local-pilot-{task}-{turn}", "model": MODEL,
                    "choices":[{"index":0,"message":{"role":"assistant",
                        "content":"Local capture limit reached." if turn >= LIMIT else task},
                        "finish_reason":"stop"}],
                    "usage":{"cost":0,"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}}
        turn += 1
        messages = body["messages"]
        system = next(m for m in messages if m["role"] == "system")
        if isinstance(system["content"], str):
            system["content"] += "\n\n" + V3.read_text()
        else:
            system["content"][0]["text"] += "\n\n" + V3.read_text()
        t = folder / f"turn-{turn:02d}"
        t.mkdir()
        before = snapshot(work)
        dump(t/"before.json", before)
        packed(t/"request.json.gz", body)
        result = upstream(body, credential, hook)
        packed(t/"response.json.gz", result)
        return result
    broker._request_completion = bound_call
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port = s.getsockname()[1]
    threading.Thread(target=broker.serve, args=({
        "key": key,"token":"real-repo-local","cap":1.10,"ledger":str(folder/"ledger.json"),
        "routing":"flex-only","max_messages":250,
    },), kwargs={"address":("127.0.0.1",port)},daemon=True).start()
    for _ in range(50):
        try:
            with urlopen(f"http://127.0.0.1:{port}/health",timeout=1):break
        except OSError:time.sleep(.1)
    conf = {
        "enabled_providers":["openrouter"],"provider":{"openrouter":{"npm":"@openrouter/ai-sdk-provider",
            "options":{"baseURL":f"http://127.0.0.1:{port}/v1","apiKey":"real-repo-local"},
            "models":{MODEL:{"name":"Inkling 2 Small","limit":{"context":1048576,"output":6144}}}}},
        "permission":{"*":"deny","read":"allow","glob":"allow","grep":"allow","edit":"allow","write":"allow","todowrite":"allow"},
        "autoupdate":False,"share":"disabled",
    }
    env = {k:os.environ[k] for k in ("PATH","LANG","TMPDIR") if k in os.environ}
    env.update({"HOME":str(env_root/"home"),"OPENROUTER_API_KEY":"real-repo-local",
                "OPENCODE_CONFIG_CONTENT":json.dumps(conf),"XDG_CONFIG_HOME":str(env_root/"config"),
                "XDG_DATA_HOME":str(env_root/"data"),"XDG_STATE_HOME":str(env_root/"state"),
                "XDG_CACHE_HOME":str(env_root/"cache"),"OPENCODE_DISABLE_MODELS_FETCH":"1",
                "OPENCODE_DISABLE_AUTOUPDATE":"1","OPENCODE_DISABLE_DEFAULT_PLUGINS":"1"})
    cmd = [BIN,f"--model=openrouter/{MODEL}","run","--format=json","--",
           description+" Leave your changes in the worktree."]
    try:
        proc = subprocess.run(cmd,cwd=work,env=env,capture_output=True,text=True,timeout=350)
        stdout, stderr, status = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as exc:
        stdout = (exc.stdout or b"").decode(errors="replace")
        stderr = (exc.stderr or b"").decode(errors="replace")
        status = "local-timeout"
    (folder/"events.jsonl").write_text(stdout)
    (folder/"stderr.txt").write_text(stderr)
    dump(folder/"final.json", snapshot(work))
    print(task, turn, status, flush=True)


if __name__ == "__main__":
    key = sample.load_key(sample.CREDENTIAL)
    requested = sys.argv[1:] or list(TASKS)
    with ThreadPoolExecutor(max_workers=6) as worker:
        list(worker.map(lambda name: collect(name,TASKS[name],key), requested))
