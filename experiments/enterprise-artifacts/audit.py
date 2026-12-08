"""Classify archived terminal states using provider, tool, and workspace evidence."""
import argparse
import json
from pathlib import Path

from experiment import write_json


def read(path):
    return json.loads(path.read_text()) if path.is_file() else {}


def terminal(path):
    if not path.exists():
        return {}
    text = path.read_text(errors="replace")
    try:
        return json.loads(text)
    except ValueError:
        finish, tools, last_usage = None, {}, {}
        for line in text.splitlines():
            if line.startswith("data: {"):
                try:
                    event = json.loads(line[6:])
                except ValueError:
                    continue
                if "choices" in event:
                    last_usage = event.get("usage") or last_usage
                    for choice in event["choices"]:
                        finish = choice.get("finish_reason") or finish
                        for call in choice.get("delta", {}).get("tool_calls") or []:
                            previous = tools.setdefault(call["index"], {"function": {}})
                            if call.get("id"):
                                previous["id"] = call["id"]
                            function = call.get("function", {})
                            if function.get("name"):
                                previous["function"]["name"] = function["name"]
                    continue
                if event.get("type") in ("response.completed", "response.incomplete", "response.failed"):
                    response = event["response"]
                    calls = [x for x in response.get("output", []) if x["type"] == "function_call"]
                    return {"choices": [{"finish_reason": "tool_calls" if calls else
                                         "stop" if response.get("status") == "completed" else "incomplete",
                                         "message": {"tool_calls": [{"function": x} for x in calls]}}]}
        if finish:
            return {"choices": [{"finish_reason": finish, "message": {"tool_calls": list(tools.values())}}],
                    "usage": last_usage}
    return {}


def audit(root):
    rows = []
    for record in sorted(root.rglob("task.json")):
        run = record.parent
        task = read(record)
        if "target" not in task:
            continue
        requests = sorted(run.glob("request-*/provider.json"))
        if not requests:
            continue
        last = requests[-1].parent
        response = terminal(last / "response.raw")
        choices = response.get("choices") or [{}]
        finish = choices[0].get("finish_reason")
        calls = [call["function"].get("name", "unknown") for call in choices[0].get("message", {}).get("tool_calls") or []]
        event_path = run / "events.jsonl"
        events = []
        if event_path.exists():
            for line in event_path.read_text().splitlines():
                try:
                    events.append(json.loads(line))
                except ValueError:
                    continue
        tool_events = [e.get("part", {}) for e in events if e["type"] == "tool_use"]
        artifact = run / "workspace" / task["target"]
        delivered = artifact.is_file() and "[COPY:" not in artifact.read_text()
        result = read(run / "run.json")
        if result.get("exit_code") == 0 and delivered:
            phase = "clean"
        elif finish == "stop":
            phase = "process termination" if delivered else "artifact delivery"
        elif calls:
            # Match call IDs where Chat has them, rather than attributing old tool acknowledgements.
            call_ids = {call.get("id") for call in choices[0]["message"]["tool_calls"]} - {None}
            observed = [e for e in tool_events if e.get("callID") in call_ids]
            phase = "tool execution" if any(e.get("state", {}).get("status") == "error" for e in observed) else (
                "post-tool progression" if observed else "tool parsing or dispatch")
        elif response.get("error") or not finish:
            phase = "provider or transport" if response.get("error") or not (last / "response.raw").exists() else "unresolved"
        else:
            phase = "artifact delivery"
        rows.append({"run": str(run.relative_to(root)), "task": task["id"], "phase": phase,
                     "last_request": last.name, "finish": finish, "calls": calls, "artifact": delivered,
                     "exit": result.get("exit_code"), "watchdog": read(run / "delivery-watchdog.json"),
                     "tool_events": len(tool_events), "terminal_event": events[-1]["type"] if events else None,
                     "http_status": read(last / "timing.json").get("http_status")})
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    write_json(args.output, audit(args.root))
