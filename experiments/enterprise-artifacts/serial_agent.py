"""Separate synchronous artifact agent using captured OpenCode prompts and tool schemas."""
import argparse
import concurrent.futures
import fnmatch
import json
import os
from pathlib import Path
import random
import re
from threading import Condition
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from experiment import CONFIG, OR, TASKS, append_system, materialize, verify_sources, write_json

PRICE_IN = 3e-6
PRICE_OUT = 12e-6


class Budget:
    def __init__(self, total):
        self.remaining = total
        self.held = 0.0
        self.lock = Condition()

    def reserve(self, amount):
        with self.lock:
            while amount > self.remaining - self.held and self.held > 0.000001:
                self.lock.wait()
            if amount > self.remaining:
                return False
            self.held += amount
            return True

    def settle(self, amount, cost):
        with self.lock:
            self.held -= amount
            self.remaining -= cost
            self.lock.notify_all()


def safe(root, path):
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root):
        raise ValueError("Path is outside the isolated workspace")
    return candidate


def apply_patch(root, patch, target):
    lines = patch.strip("\n").splitlines()
    if lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        raise ValueError("Invalid patch delimiters")
    write_target = safe(root, target)
    if lines[1] not in (f"*** Add File: {target}", f"*** Update File: {target}", f"*** Add File: {write_target}", f"*** Update File: {write_target}"):
        raise ValueError("Patch must write the requested artifact only")
    if lines[1].startswith("*** Add"):
        if write_target.exists() or any(not line.startswith("+") for line in lines[2:-1]):
            raise ValueError("Invalid Add File patch or file already exists")
        draft = [line[1:] for line in lines[2:-1]]
    else:
        draft = write_target.read_text().splitlines()
        cursor = 0
        hunks = []
        for line in lines[2:-1]:
            if line.startswith("@@"):
                hunks.append([])
            elif hunks and (line.startswith((" ", "+", "-")) or not line):
                hunks[-1].append(line or " ")
            elif line != "*** End of File":
                raise ValueError("Unsupported patch line")
        for hunk in hunks:
            old = [x[1:] for x in hunk if x[0] != "+"]
            new = [x[1:] for x in hunk if x[0] != "-"]
            matches = [i for i in range(cursor, len(draft) - len(old) + 1) if draft[i:i + len(old)] == old]
            if len(matches) != 1:
                raise ValueError(f"Patch context matched {len(matches)} places")
            start = matches[0]
            draft[start:start + len(old)] = new
            cursor = start + len(new)
    write_target.write_text("\n".join(draft) + "\n")
    return f"Updated {target}"


def dispatch(root, name, args, target):
    if name == "read":
        path = safe(root, args["filePath"])
        if path.is_dir():
            return "\n".join(p.name + ("/" if p.is_dir() else "") for p in sorted(path.iterdir()) if not p.name.startswith("."))
        start = max(1, args.get("offset", 1))
        lines = path.read_text().splitlines()[start - 1:start - 1 + args.get("limit", 2000)]
        return "\n".join(f"{i}: {line}" for i, line in enumerate(lines, start))
    if name in ("glob", "grep"):
        directory = safe(root, args.get("path") or ".")
        candidates = sorted(directory.rglob("*")) if directory.is_dir() else [directory]
        pattern = args["pattern"]
        if name == "glob":
            return "\n".join(str(p) for p in candidates if p.is_file() and (
                fnmatch.fnmatch(str(p.relative_to(directory)), pattern) or
                (pattern.startswith("**/") and fnmatch.fnmatch(p.name, pattern[3:]))))[:16000]
        include = args.get("include") or "*"
        regex = re.compile(pattern)
        return "\n".join(f"{p}:{i}: {line}" for p in candidates if p.is_file() and fnmatch.fnmatch(p.name, include)
                         for i, line in enumerate(p.read_text().splitlines(), 1) if regex.search(line))[:16000]
    if name == "todowrite":
        return json.dumps(args["todos"])
    if name == "apply_patch":
        return apply_patch(root, args["patchText"], target)
    raise ValueError(f"Unrecognized tool {name}")


def load_template(path):
    payload = json.loads(path.read_text())
    system = [message for message in payload["messages"] if message["role"] in ("system", "developer")]
    user = next(message for message in payload["messages"] if message["role"] == "user")
    return {"messages": [*system, user], "tools": payload["tools"]}


def perform(output, task, arm, template, key, budget, cap, draw=None, *,
            prepare=materialize, assemble=append_system, execute=dispatch,
            request_limit=CONFIG["request_cap"], run_timeout=CONFIG["run_timeout_seconds"],
            audit_arguments=False):
    record = (output / f"draw-{draw}" if draw is not None else output) / task["id"] / arm
    record.mkdir(parents=True)
    workspace = record / "workspace"
    prepare(task, workspace)
    write_json(record / "task.json", task)
    payload = assemble(template, arm)
    history = json.loads(json.dumps(payload["messages"]).replace("WORKSPACE_PATH", str(workspace)))
    start = time.monotonic()
    status = "request_limit"
    cost = 0.0
    with (record / "events.jsonl").open("w") as events:
        for turn in range(1, request_limit + 1):
            if time.monotonic() - start > run_timeout:
                status = "time_limit"
                break
            estimate = ((sum(len(json.dumps(m)) for m in history) + len(json.dumps(payload["tools"])))
                        * PRICE_IN / 3 + cap * PRICE_OUT)
            if not budget.reserve(estimate):
                status = "budget_guard"
                break
            folder = record / f"request-{turn:02}"
            folder.mkdir()
            outbound = {"model": CONFIG["model"], "messages": history, "tools": payload["tools"],
                        "reasoning": {"effort": CONFIG["reasoning"]}, "stream": False,
                        "max_tokens": cap, "provider": {"order": ["OpenAI"], "allow_fallbacks": False,
                                                          "require_parameters": True}}
            write_json(folder / "provider.json", outbound)
            call_start = time.monotonic()
            request = Request(OR + "/chat/completions", json.dumps(outbound).encode(),
                              {"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
            try:
                try:
                    answer = urlopen(request, timeout=150)
                except HTTPError as error:
                    answer = error
                with answer:
                    raw = answer.read()
                    (folder / "response.raw").write_bytes(raw)
                    reply = json.loads(raw)
                    http_status = answer.code
            except (OSError, ValueError) as error:
                write_json(folder / "error.json", {"error": str(error)})
                status = "transport_error"
                budget.settle(estimate, estimate)
                break
            write_json(folder / "timing.json", {"seconds": time.monotonic() - call_start, "http_status": http_status})
            usage = reply.get("usage") or {}
            actual = usage.get("cost") or 0
            budget.settle(estimate, actual if usage else estimate if http_status == 200 else 0)
            cost += actual
            if http_status != 200 or not reply.get("choices"):
                status = "provider_error"
                break
            choice = reply["choices"][0]
            assistant = {k: v for k, v in choice["message"].items()
                         if k in ("role", "content", "tool_calls", "reasoning_details") and v is not None}
            history.append(assistant)
            if choice["finish_reason"] == "stop":
                status = "stop"
                break
            if choice["finish_reason"] != "tool_calls" or not assistant.get("tool_calls"):
                status = choice["finish_reason"]
                break
            for call in assistant["tool_calls"]:
                name = call["function"]["name"]
                tool_start = time.monotonic()
                try:
                    result = execute(workspace, name, json.loads(call["function"]["arguments"]), task["target"])
                    outcome = "completed"
                except (ValueError, OSError, KeyError, IndexError, re.error) as error:
                    result, outcome = f"{type(error).__name__}: {error}", "error"
                history.append({"role": "tool", "tool_call_id": call["id"], "content": result})
                event = {"type": "tool_use", "tool": name, "status": outcome, "output": result}
                if audit_arguments:
                    event.update(request=turn, call_id=call["id"], arguments=call["function"]["arguments"],
                                 seconds=time.monotonic() - tool_start)
                events.write(json.dumps(event) + "\n")
    result = {"wall_seconds": time.monotonic() - start, "exit_code": 0 if status == "stop" else 1,
              "task_id": task["id"], "arm": arm, "status": status, "fixture_only": False,
              "harness": "serial-artifact-agent", "generation_cost": cost, "draw": draw}
    write_json(record / "run.json", result)
    print(json.dumps(result), flush=True)
    return cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("template", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=1208)
    parser.add_argument("--budget", type=float, required=True)
    parser.add_argument("--genre-ablation", action="store_true")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--cap", type=int, default=8192)
    parser.add_argument("--task", action="append", required=True)
    args = parser.parse_args()
    verify_sources()
    template = load_template(args.template)
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    pairs = [(task, arm) for task in TASKS if task["id"] in args.task for arm in ("stock", "skill")]
    random.Random(args.seed).shuffle(pairs)
    if args.genre_ablation:
        plan = [(task, arm, draw) for task in TASKS if task["id"] in args.task
                for arm in ("stock", "skill", "genre")
                for draw in range(1, (1 if args.smoke or task["id"] in ("01", "02") else 2) + 1)]
        rng = random.Random(args.seed)
        precision = [item for item in plan if item[0]["id"] not in ("01", "02")]
        marketing = [item for item in plan if item[0]["id"] in ("01", "02")]
        rng.shuffle(precision)
        rng.shuffle(marketing)
        plan = precision + marketing
        write_json(args.output / "order.json", [[t["id"], arm, draw] for t, arm, draw in plan])
        budget = Budget(args.budget)
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            for group in (precision, marketing):
                pending = [pool.submit(perform, args.output, t, arm, template, os.environ["OPENROUTER_API_KEY"],
                                       budget, args.cap, draw)
                           for t, arm, draw in group
                           if not (args.output / f"draw-{draw}" / t["id"] / arm / "run.json").exists()]
                for future in pending:
                    future.result()
        return
    write_json(args.output / "order.json", [[t["id"], arm] for t, arm in pairs])
    budget = Budget(args.budget)
    key = os.environ["OPENROUTER_API_KEY"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        pending = [pool.submit(perform, args.output, task, arm, template, key, budget, args.cap)
                   for task, arm in pairs]
        for future in pending:
            future.result()


if __name__ == "__main__":
    main()
