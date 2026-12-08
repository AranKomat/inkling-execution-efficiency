"""Produce a paired quantitative report from scored enterprise artifacts."""

import argparse
import json
from pathlib import Path
from statistics import mean, median

from experiment import TASKS, write_json


def evaluation(row):
    scores = row.get("scores", {})
    decider = scores.get("decider", {}).get("response", {}).get("answers", {}).get("human", {}).get("noul")
    result = scores.get("fidelity", {}).get("response", {})
    choices = result.get("choices") or []
    findings = None
    if choices:
        content = (choices[0].get("message", {}).get("content") or "").strip()
        if content.startswith("```") and content.endswith("```"):
            content = content.partition("\n")[2][:-3].strip()
        try:
            decoded = json.loads(content)
        except ValueError:
            decoded = None
        if isinstance(decoded, dict):
            findings = decoded
    return decider, findings, (result.get("usage") or {}).get("cost")


def summarize(root):
    rows = json.loads((root / "assessments.json").read_text())
    trials = {}
    for key, row in rows.items():
        if row.get("fixture_only"):
            continue
        decider, findings, cost = evaluation(row)
        trials[key] = {k: row[k] for k in (
            "wall_seconds", "exit_code", "word_count", "requests", "tool_calls", "input_tokens",
            "cached_input_tokens", "output_tokens", "visible_output_tokens", "reasoning_tokens",
            "reported_cost", "requests_with_usage", "requests_with_cost", "source_checks")}
        task_id, arm = key.split("/")
        request_dir = root / task_id / arm
        provider_seconds = sum(json.loads(path.read_text())["seconds"]
                               for path in request_dir.glob("request-*/timing.json"))
        trials[key].update(decider=decider, fidelity=findings, fidelity_cost=cost,
                           harness=row.get("harness", "opencode"), provider_seconds=provider_seconds,
                           delivery_watchdog=bool(row.get("delivery_watchdog")), recovered=bool(row.get("recovery")))
    task_rows = []
    for task in TASKS:
        identifier = task["id"]
        pair = [trials.get(f"{identifier}/{arm}") for arm in ("stock", "skill")]
        if not all(pair):
            continue
        stock, skill = pair
        scores = [row["decider"] if not row["recovered"] else None for row in (stock, skill)]
        task_rows.append(dict(id=identifier, name=task["name"], stock=stock, skill=skill,
                              decider_delta=scores[1] - scores[0] if None not in scores else None))
    write_json(root / "paired-summary.json", task_rows)
    return task_rows


def markdown(task_rows):
    runners = {pair[arm].get("harness", "opencode") for pair in task_rows for arm in ("stock", "skill")}
    runner = "the synchronous artifact runner" if runners == {"serial-artifact-agent"} else "OpenCode 1.19.6"
    lines = ["# Enterprise artifact results", "",
             f"GPT-6.2 Sol Medium ran through {runner}. The treatment appended the "
             "pinned full Work-humanizer skill, tells file, and supplied adapter. "
             "The same GPT model performed source-grounded fidelity scoring.",
             "", "## Per-task results", "",
             "| Task | Decider, stock → skill | Seconds, stock → skill | Requests, stock → skill | Tool calls, stock → skill |",
             "|---|---:|---:|---:|---:|"]
    for pair in task_rows:
        s, w = pair["stock"], pair["skill"]
        ds = " → ".join(f"{row['decider']*100:.1f}" if row["decider"] is not None else "—" for row in (s, w))
        lines.append(f"| {pair['name']} | {ds} | {s['wall_seconds']:.1f} → {w['wall_seconds']:.1f} "
                     f"| {s['requests']} → {w['requests']} | {s['tool_calls']} → {w['tool_calls']} |")
    lines += ["", "## Per-arm usage", "",
              "| Arm | Artifacts | Clean exits | Mean Decider | Median seconds | Requests | Tool calls | Input | Cached input | Reasoning | Other output | Generation USD | Fidelity USD |",
              "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for arm in ("stock", "skill"):
        group = [p[arm] for p in task_rows]
        if not group:
            continue
        valid = sum(row["word_count"] > 0 and not row["recovered"] for row in group)
        clean = sum(row["exit_code"] == 0 for row in group)
        probabilities = [row["decider"] for row in group if row["decider"] is not None and not row["recovered"]]
        ds = f"{mean(probabilities)*100:.1f}" if probabilities else "—"
        totals = [sum(row[field] for row in group) for field in
                  ("requests", "tool_calls", "input_tokens", "cached_input_tokens", "reasoning_tokens", "visible_output_tokens")]
        gen = sum(row["reported_cost"] for row in group)
        fidelity = sum(row["fidelity_cost"] or 0 for row in group)
        lines.append(f"| {arm} | {valid}/{len(group)} | {clean}/{len(group)} | {ds} | {median(r['wall_seconds'] for r in group):.1f} "
                     f"| {' | '.join(map(str, totals))} | {gen:.4f} | {fidelity:.4f} |")
    paired = [p["decider_delta"] for p in task_rows if p["decider_delta"] is not None]
    if paired:
        lines += ["", f"Mean paired Decider change over {len(paired)} matched tasks: "
                  f"{100*mean(paired):+.1f} points."]
    lines += ["", "The authorship detector is a secondary diagnostic. Each task had a single "
              "generation per condition. Human preference ratings are pending. "
              "Pangram and the optional checker-feedback experiment were left for separate evaluation.", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    (args.root / "report.md").write_text(markdown(summarize(args.root)), encoding="utf-8")
