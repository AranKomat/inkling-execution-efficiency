"""Export public aggregate results and a report from the completed archive."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean, median


LABELS = {"stock": "Stock", "skill": "Work-humanizer", "tie": "Tie", "neither": "Neither"}
DIMS = ("overall", "writing", "analytical", "presentation")


def summarize(root):
    assessment = json.loads((root / "assessment.json").read_text())
    preferences = {k: Counter() for k in DIMS}
    public = {"model": "openai/gpt-6.2-sol", "effort": "medium", "tasks": {}}
    totals = {a: Counter() for a in ("stock", "skill")}
    costs = Counter()
    for task, row in assessment.items():
        result = public["tasks"][task] = {"runs": {}, "preferences": {}}
        pair = row.get("pair") or {}
        costs["pairwise"] += pair.get("cost") or 0
        for dimension in DIMS:
            value = pair.get("judgments", {}).get(dimension, {}).get("preference")
            arm = pair.get("key", {}).get(value, value)
            result["preferences"][dimension] = arm
            preferences[dimension][arm or "missing"] += 1
        for arm, run in row["runs"].items():
            run = result["runs"][arm] = {k: v for k, v in run.items()
                if k not in ("text", "markup", "page_files", "checker", "fidelity", "error")}
            original = row["runs"][arm]
            for kind in ("factual_errors", "calculation_errors", "material_omissions"):
                run[kind] = len((original.get("fidelity") or {}).get(kind) or [])
            checked = (original.get("fidelity") or {}).get("required_checks") or []
            run["required_checks"] = dict(Counter(item.get("status", "unknown") for item in checked if isinstance(item, dict)))
            run["pages_with_fewer_than_70_words"] = sum(p["words"] < 70 for p in original.get("pdf_checks", []))
            run["checker_flags"] = [line.partition(": ")[0] for line in original.get("checker", [])
                                    if line.partition(": ")[0] not in ("sentences", "words")]
            totals[arm].update({k: v for k, v in run.items() if type(v) in (int, float)})
            totals[arm]["delivered"] += bool(run.get("delivered"))
            totals[arm]["clean"] += run.get("exit_code") == 0
            costs["generation"] += run.get("reported_cost") or 0
            costs["fidelity"] += run.get("fidelity_cost") or 0
            costs["decider"] += run.get("decider_cost") or 0
    public["preference_counts"] = {k: dict(v) for k, v in preferences.items()}
    public["api_cost"] = dict(costs) | {"total": sum(costs.values())}
    public["execution"] = {a: dict(totals[a]) for a in totals}
    for arm, total in public["execution"].items():
        rows = [v["runs"][arm] for v in public["tasks"].values()]
        observed = [r["decider"] for r in rows if r.get("decider") is not None]
        if observed:
            total["decider_mean"] = mean(observed)
        total["median_wall_seconds"] = median(r["wall_seconds"] for r in rows if "wall_seconds" in r)
        total["uncached_input_tokens"] = total["input_tokens"] - total["cached_input_tokens"]
    return public


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    data = summarize(args.root)
    if args.out:
        args.out.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in data.items() if k != "tasks"}, indent=2))
