"""Render the Neon comparison and the highest and lowest shared examples."""

import argparse
from pathlib import Path
from statistics import mean

from followup_report import render, scores, summarize
from run import dump, load

ORIGINAL = ["reference", "sol--stock", "sol--skill", "sol--blader4"]
NEON_COMPARE = ["reference", "neon--stock", "neon--skill", "sol--skill"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    parser.add_argument("--extremes-only", action="store_true")
    args = parser.parse_args()
    data = args.data
    output = data / "neon"
    tasks = load(data / "frozen.json")["tasks"]
    shared = [task for task in tasks if task.get("reference_type") == "Prose sample 0"]
    original_rows = load(data / "followup/local-metrics.json")
    output.mkdir(parents=True, exist_ok=True)
    original_scores = {(task["id"], arm): scores(data, f"{task['id']}--{arm}")[0]
                       for task in shared for arm in ORIGINAL}
    ranked = sorted((mean(original_scores[task["id"], arm] for arm in ORIGINAL), task["id"], task)
                    for task in shared)
    extremes = []
    for group, ordered in (("Highest", reversed(ranked[-2:])), ("Lowest", ranked[:2])):
        for score, identifier, task in ordered:
            extremes.append(dict(task, format=group.lower(),
                                 display_title=f"{group} · {identifier} · mean {score * 100:.1f}"))
    render(output / "decider-high-low.html", extremes, original_rows, ORIGINAL,
           "Highest and lowest Decider examples", description=(
               "The two highest and two lowest tasks among the 16 with a Prose reference. "
               "Ranked by the mean across the four displayed drafts. Individual Decider scores are out of 100."),
           decider=original_scores, format_labels={"highest": "Highest-scoring tasks", "lowest": "Lowest-scoring tasks"})
    if args.extremes_only:
        return

    rows = load(output / "local-metrics.json")
    variants = ["neon--stock", "neon--skill", "sol--stock", "sol--skill"]
    dump(output / "summary.json", {
        "all_32": summarize(data, tasks, rows, variants),
        "slopbench_16": summarize(data, shared, rows, NEON_COMPARE),
        "realistic_16": summarize(data, [t for t in tasks if t["dataset"] == "realistic"], rows, variants),
    })
    neon_scores = {(task["id"], arm): scores(data, f"{task['id']}--{arm}")[0]
                   for task in shared for arm in NEON_COMPARE}
    recovery = data / "neon-recovery"
    comparison_rows = dict(rows)
    if (recovery / "local-metrics.json").exists():
        recovered = load(recovery / "local-metrics.json")
        for identifier, row in recovered.items():
            if "--neon--" not in identifier or row.get("finish_reason") != "stop" or not row.get("text"):
                continue
            comparison_rows[identifier] = dict(row, display_note="8,192-token retry after the original draft reached its cap.")
            path = recovery / "evaluation" / f"{identifier}--decider.json"
            if path.exists():
                probability = load(path).get("response", {}).get("answers", {}).get("human", {}).get("noul")
                task, model, arm = identifier.split("--")
                neon_scores[task, f"{model}--{arm}"] = probability
    render(output / "prose-gemini-gpt-comparison.html", shared, comparison_rows, NEON_COMPARE,
           "Prose, Gemini Neon and GPT writing comparison", decider=neon_scores)


if __name__ == "__main__":
    main()
