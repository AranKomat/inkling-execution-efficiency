"""Regrade existing pairs with their text and render order reversed."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path

from assess_docs import cached, OPENROUTER
from experiment import write_json


def reverse(root, task, pair, key):
    source = root / task / "pair.json"
    if not source.exists():
        return {}
    payload = json.loads(source.read_text())["request"]
    message = payload["messages"][1]
    text, *images = message["content"]
    data = json.loads(text["text"])
    left_count = data["left"]["pages"]
    data["left"], data["right"] = data["right"], data["left"]
    message["content"] = [{"type": "text", "text": json.dumps(data, ensure_ascii=False)},
                          *images[left_count:], *images[:left_count]]
    record = cached(root / task / "pair-reversed.json", OPENROUTER + "/chat/completions", payload, key)
    response = record.get("response", {})
    choice = (response.get("choices") or [{}])[0]
    try:
        judgments = json.loads(choice.get("message", {}).get("content") or "{}")
    except ValueError:
        judgments = {}
    return {"judgments": judgments, "key": {"left": pair["key"]["right"], "right": pair["key"]["left"]},
            "cost": (response.get("usage") or {}).get("cost", 0), "error": record.get("error")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    assessment = json.loads((args.root / "assessment.json").read_text())
    key = os.environ["OPENROUTER_API_KEY"] if args.live else None
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {task: pool.submit(reverse, args.root, task, row["pair"], key)
                   for task, row in assessment.items()}
        results = {task: future.result() for task, future in futures.items()}
    write_json(args.root / "position-check.json", results)


if __name__ == "__main__":
    main()
