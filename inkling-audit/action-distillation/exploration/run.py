"""Reconstruct archived decisions and sample one turn per randomized request."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
sys.path.insert(0, str(AUDIT / "next-action-v3.1"))
from archive_source import ROOT, archived, calls
from sample import CREDENTIAL, ENDPOINT, load_key

PILOT = HERE.parent / "real-repo-pilot"
FREEZE = HERE.parent / "continuation/frozen-candidates.json"
MODEL = "thinkingmachines/inkling-2-small"
DEEP = {
    "true-im-005": ("true", 5, "retrieval"),
    "cattrs-im-006": ("cattrs", 6, "retrieval"),
    "textual-im-004": ("textual", 4, "retrieval"),
    "narwhals-im-010": ("narwhals", 10, "retrieval"),
    "narwhals-im-006": ("narwhals", 6, "adaptive"),
    "textual-im-007": ("textual", 7, "adaptive"),
}
LOCAL = {
    "humanize-native-04": ("humanize", "turn-04", "edit+retrieval"),
    "humanize-native-10": ("humanize", "turn-10", "consolidation"),
    "humanize-native-11": ("humanize", "turn-11", "integration"),
    "tabulate-continued-12": ("tabulate", "continued/turn-12", "integration"),
}
ROUTES = {"flex": "primeintellect/flex", "regular": "primeintellect/fp4"}
NARROW = {
    "narwhals-im-010": (
        "Investigate adding Expr.rolling_min for Arrow with the repository's existing rolling semantics, "
        "including the window-size and min_samples conventions. Establish how it would fit before implementing it. "
        "Leave the worktree unchanged for this step."
    ),
    "humanize-native-04": (
        "Implement the opt-in strip_trailing_zeros=False formatting behavior for naturalsize. "
        "When enabled, drop trailing fractional zeros and an unused decimal point. Preserve default "
        "formatting, integer byte output, and suffixes. Inspect existing decimal and binary test coverage before "
        "deciding which regression tests to add. Leave changes in the worktree."
    ),
}

def read(path):
    return json.loads(path.read_text())

def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)

def raw_save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(gzip.compress(data, mtime=0))
    tmp.replace(path)

def system_text(body):
    message = body["messages"][0]
    assert message["role"] == "system"
    return message["content"][0] if isinstance(message["content"], list) else message

def verify_frozen():
    manifest = read(FREEZE)["files"]
    for file in manifest:
        assert sha256((ROOT / file["path"]).read_bytes()).hexdigest() == file["sha256"]
    return (ROOT / manifest[0]["path"]).read_text()

def split_pair(messages, remove):
    for i in remove:
        assert messages[i]["role"] in ("assistant", "tool")
        m = messages[i]
        if m["role"] == "assistant":
            assert len(m.get("tool_calls", [])) == 1
            assert i+1 in remove and m["tool_calls"][0]["id"] == messages[i+1]["tool_call_id"]
        else:
            assert i-1 in remove
    return [m for i, m in enumerate(messages) if i not in remove]

def simplified(case, source):
    body = deepcopy(source)
    messages = body["messages"]
    remove = {
        "true-im-005": {2, 3},
        "cattrs-im-006": {2, 3},
        "textual-im-004": {2, 3},
        "narwhals-im-010": {7, 8},
        "narwhals-im-006": {7, 8},
        "textual-im-007": {2, 3},
        "humanize-native-04": set(),
        "humanize-native-10": {6, 7},
        "humanize-native-11": {6, 7},
        "tabulate-continued-12": set(),
    }[case]
    note = {"removed_message_indices": sorted(remove), "removed_observation_fragments": []}
    if case == "humanize-native-04":
        i = len(messages) - 1
        m = messages[i]
        assert m["role"] == "tool"
        raw = m["content"]
        # Keep the hits in the task's format-specific test module.
        lines = raw.splitlines()
        first = next(j for j, l in enumerate(lines) if "tests/test_filesize.py:" in l)
        omit = lines[:first]
        m["content"] = "\n".join(lines[first:])
        note["removed_observation_fragments"].append({"message_index": i, "removed": "\n".join(omit)})
    if case == "tabulate-continued-12":
        # Request 2 still lists the relevant paths and exact searches follow.
        m = messages[3]
        assert m["role"] == "tool" and "Results truncated" in m["content"]
        lines = m["content"].splitlines()
        # Preserve matching lines for the package and active docs/tests. Drop demo/vendor noise.
        kept = []
        dropped = []
        skip = False
        for line in lines:
            if "/worktree/" in line and not line.startswith("  "):
                skip = any("/worktree/" + p in line for p in ("benchmark/", "test/test_separating_lines.py"))
            if skip:
                dropped.append(line)
            else:
                kept.append(line)
        if not dropped:
            # This broad search was superseded. Retain its first listing and next focused search.
            cut = min(50, len(lines)-3)
            dropped = lines[cut:-3]
            kept = lines[:cut] + ["[Redundant broad matches omitted.]"] + lines[-3:]
        assert dropped
        m["content"] = "\n".join(kept)
        note["removed_observation_fragments"].append({"message_index": 3, "removed": "\n".join(dropped)})
    body["messages"] = split_pair(messages, remove)
    all_ids = [c["id"] for m in body["messages"] for c in m.get("tool_calls") or []]
    seen = [m["tool_call_id"] for m in body["messages"] if m["role"] == "tool"]
    assert sorted(all_ids) == sorted(seen) and len(seen) == len(set(seen))
    return body, note

def prepare():
    v3 = verify_frozen()
    plan = {}
    for case, (task, loc, kind) in {**DEEP, **LOCAL}.items():
        if case in DEEP:
            body, path, raw = archived(task, "im", loc, "request")
            original = [{"function": n, "arguments": a} for n, a in calls(task, "im", loc)]
            captured = archived(task, "im", loc, "response")[0]["usage"]["prompt_tokens"]
        else:
            full_path = PILOT / "captures" / task / loc / "request.json.gz"
            raw = gzip.decompress(full_path.read_bytes())
            body = json.loads(raw)
            path = full_path.relative_to(ROOT)
            reply = json.loads(gzip.decompress((full_path.parent / "response.json.gz").read_bytes()))
            original = [{"function": t["function"]["name"], "arguments": json.loads(t["function"]["arguments"])}
                        for t in reply["choices"][0]["message"].get("tool_calls") or []]
            captured = reply["usage"]["prompt_tokens"]
        body = deepcopy(body)
        message = system_text(body)
        key = "text" if "text" in message else "content"
        if not message[key].endswith(v3):
            message[key] += "\n\n" + v3
        assert message[key].endswith(v3)
        assert body["model"] == MODEL and body["tools"]
        body["reasoning"] = {"effort": "medium"}
        body["max_tokens"] = 4096
        body["temperature"] = .7
        body["stream"] = False
        body["usage"] = {"include": True}
        if "provider" in body:
            del body["provider"]
        other, changes = simplified(case, body)
        assert other["tools"] == body["tools"]
        assert [x for x in other["messages"] if x["role"] in ("system", "user")] == [
            x for x in body["messages"] if x["role"] in ("system", "user")]
        for suffix, data in zip(("A", "B"), (body, other), strict=True):
            raw_save(HERE / "prefixes" / f"{case}-{suffix}.json.gz",
                     json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode())
        plan[case] = {"task": task, "category": kind, "source": str(path), "source_request_sha256": sha256(raw).hexdigest(),
                      "historical_provider_input": captured, "historical_response": original,
                      "history_effort": "xhigh" if case in DEEP else "medium", "changes": changes}
    dump(HERE / "states.json", plan)

def prepare_narrow():
    verify_frozen()
    for case, user_text in NARROW.items():
        path = HERE / "prefixes" / f"{case}-B.json.gz"
        body = json.loads(gzip.decompress(path.read_bytes()))
        user = next(m for m in body["messages"] if m["role"] == "user")
        if isinstance(user["content"], str):
            user["content"] = user_text
        else:
            assert len(user["content"]) == 1 and user["content"][0]["type"] == "text"
            user["content"][0]["text"] = user_text
        raw_save(HERE / "prefixes" / f"{case}-C.json.gz",
                 json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode())
    dump(HERE / "narrow-requests.json", NARROW)

def draw(job, route, key):
    case, variant, repeat = job
    folder = HERE / "samples" / route / f"{case}-{variant}-{repeat:02}"
    result = folder / "result.json"
    if result.exists():
        return read(result)["ok"]
    body = json.loads(gzip.decompress((HERE / "prefixes" / f"{case}-{variant}.json.gz").read_bytes()))
    body["seed"] = int.from_bytes(sha256(f"inkling-exploration-v1:{case}:{repeat}".encode()).digest()[:4], "big") & 0x7FFFFFFF
    body["provider"] = {"only": [ROUTES[route]], "allow_fallbacks": False, "require_parameters": True}
    payload = json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode()
    raw_save(folder / "request.json.gz", payload)
    for attempt in range(4):
        start = time.monotonic()
        raw = b""
        try:
            req = Request(ENDPOINT, data=payload, headers={"Authorization": "Bearer " + key,
                          "Content-Type": "application/json", "X-Title": "Inkling batching exploration"})
            with urlopen(req, timeout=90) as response:
                status, raw = response.status, response.read()
        except HTTPError as error:
            status, raw = error.code, error.read()
        except OSError as error:
            status, raw = None, json.dumps({"transport_error": type(error).__name__}).encode()
        raw = raw.replace(key.encode(), b"[CREDENTIAL REDACTED]")
        raw_save(folder / f"response-{attempt}.json.gz", raw)
        try:
            response = json.loads(raw)
        except ValueError:
            response = {}
        choice = next(iter(response.get("choices") or []), {})
        usage = response.get("usage") or {}
        ok = status == 200 and bool(choice) and choice.get("finish_reason") != "error" and not choice.get("error")
        record = {"case": case, "condition": variant, "replicate": repeat, "route": ROUTES[route],
                  "status": status, "ok": ok, "response_file": f"response-{attempt}.json.gz", "attempt": attempt,
                  "seed": body["seed"], "seconds": time.monotonic()-start, "finish_reason": choice.get("finish_reason"),
                  "native_finish_reason": choice.get("native_finish_reason"), "usage": usage,
                  "provider": response.get("provider"), "model": response.get("model"), "generation_id": response.get("id")}
        dump(folder / f"attempt-{attempt}.json", record)
        if ok or status not in (429, 502, 503) or usage.get("cost"):
            break
        time.sleep(2 ** attempt)
    dump(result, record)
    if not ok:
        print(case, variant, repeat, "HTTP", status, flush=True)
    return ok

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--prepare-narrow", action="store_true")
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--route", choices=ROUTES, default="flex")
    parser.add_argument("--cases", nargs="+")
    parser.add_argument("--conditions", nargs="+", choices=["A","B","C"], default=["A","B"])
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--last", type=int, default=16)
    parser.add_argument("--workers", type=int, default=10)
    args = parser.parse_args()
    if args.prepare:
        prepare()
    if args.prepare_narrow:
        prepare_narrow()
    if args.sample:
        candidates = args.cases or list(read(HERE / "states.json"))
        order = [(case, arm, repeat) for case in candidates for arm in args.conditions
                 for repeat in range(args.first, args.last+1)]
        random.Random(83015+args.first).shuffle(order)
        key = load_key(CREDENTIAL)
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            results = list(pool.map(lambda job: draw(job, args.route, key), order))
        print(sum(results), "/", len(results), args.route, flush=True)
if __name__ == "__main__":
    main()
