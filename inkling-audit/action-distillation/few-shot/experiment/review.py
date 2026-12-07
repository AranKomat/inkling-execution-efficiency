"""Arm-blind, prefix-local review cards for tool arguments returned as data."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
EARLIER = HERE.parents[3] / "inkling-audit/next-action-v3.1"
sys.path.insert(0, str(EARLIER))
from review_cards import response, simple_call, describe


def load(path):
    return json.loads(path.read_text())


def save(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def specs():
    prior = [i for i in load(EARLIER / "reviewed-targets.json") if i["source_arm"] == "im"]
    fresh = HERE / "fresh-targets.json"
    return {i["case"]: i for i in prior + (load(fresh) if fresh.exists() else [])}


def tag(call):
    return sha256(json.dumps(call, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:8]


def blind_id(row):
    return sha256(("contrast-" + row["blind_id"]).encode()).hexdigest()[:10]


def cards():
    archive = {}
    for item in load(HERE / "sampling-plan.json"):
        folder = HERE / "samples" / item["blind_id"]
        if not (folder / "result.json").is_file():
            continue
        result = load(folder / "result.json")
        if result["status"] != "ok":
            continue
        calls = [simple_call(c) for c in response(result, folder).get("tool_calls") or []]
        data = archive.setdefault(item["case"], {"calls": {}, "responses": {}})
        for call in calls:
            t = tag(call)
            assert t not in data["calls"] or data["calls"][t] == call
            data["calls"][t] = call
        data["responses"][blind_id(item)] = [tag(call) for call in calls]
    return {k: {"calls": dict(sorted(v["calls"].items())), "responses": dict(sorted(v["responses"].items()))}
            for k, v in sorted(archive.items())}


def earlier_labels():
    scored = load(EARLIER / "review-labels.json")
    result = {}
    for item in load(EARLIER / "sampling-plan.json"):
        folder = EARLIER / "samples" / item["blind_id"]
        if "-gpt-" in item["case"]:
            continue
        previous = folder / "result.json"
        if not previous.is_file():
            continue
        key = sha256(("blind-batch" + item["blind_id"]).encode()).hexdigest()[:9]
        if key not in scored:
            continue
        labeled = scored[key]["labels"]
        calls = [simple_call(c) for c in response(load(previous), folder).get("tool_calls") or []]
        assert len(labeled) == len(calls)
        for call, label in zip(calls, labeled):
            result.setdefault(item["case"], {}).setdefault(tag(call), []).append(label)
    return {case: {k: ls[0] for k, ls in v.items() if all(x == ls[0] for x in ls)}
            for case, v in result.items()}


def compact_label(label):
    if label["label"] == "target":
        return "".join(map(str, label["units"]))
    return {"alternative": "a", "uncertain": "?", "invalid": "i", "unnecessary": "n"}[label["label"]]


def show(archive, cases, start):
    old = earlier_labels()
    for case, contents in archive.items():
        if not case.startswith(start):
            continue
        print(case, "|", cases[case]["available_evidence"])
        print("  target:", " | ".join(f"{i}:{t['unit']}" for i, t in enumerate(cases[case]["reviewed_target"], 1)))
        example = old.get(case, {})
        for k, c in contents["calls"].items():
            print(k, compact_label(example[k]) if k in example else "-", describe(c))
        print(" arrays:", " | ".join(" ".join(seq) or "(none)" for seq in sorted(set(map(tuple, contents["responses"].values())))))


if __name__ == "__main__":
    archive = cards()
    save(HERE / "arm-blind-review-cards.json", archive)
    show(archive, specs(), sys.argv[1] if len(sys.argv) > 1 else "")
