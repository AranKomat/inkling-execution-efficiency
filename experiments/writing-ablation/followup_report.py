"""Render side-by-side drafts and summarize the original and follow-up scores."""

import argparse
import json
from html import escape
from pathlib import Path
import re
from statistics import mean, median

from run import dump, load

LABELS = {
    "reference": "Prose",
    "sol--stock": "GPT-6.2 Sol · Stock",
    "sol--skill": "GPT-6.2 Sol · Work-humanizer",
    "sol--blader4": "GPT-6.2 Sol · Blader v4.0.0",
    "small--stock": "Inkling 2 Small · Stock",
    "small--skill": "Inkling 2 Small · Work-humanizer",
    "neon--stock": "Gemini 4 Neon · Stock",
    "neon--skill": "Gemini 4 Neon · Work-humanizer",
}
FORMATS = {"email": "Email", "social": "Social", "essay": "Essays", "slack": "Slack"}


def load_record(data, kind, key):
    if "--neon--" in key:
        root = "neon"
    elif "--small--" in key or "--blader4" in key:
        root = "followup"
    else:
        root = "run"
    path = data / root / kind / f"{key}.json"
    return load(path) if path.exists() else {}


def complete(row):
    return bool(row.get("text")) and row.get("finish_reason") in ("stop", None) and not row.get("error")


def scores(data, key):
    decider = load_record(data, "evaluation", key + "--decider")
    probability = decider.get("response", {}).get("answers", {}).get("human", {}).get("noul")
    fidelity = load_record(data, "evaluation", key + "--fidelity")
    choices = fidelity.get("response", {}).get("choices") or [{}]
    content = choices[0].get("message", {}).get("content") or ""
    content = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", content)
    try:
        findings = json.loads(content)
    except ValueError:
        findings = {}
    return probability, findings, (fidelity.get("response", {}).get("usage") or {}).get("cost")


def summarize(data, tasks, rows, variants):
    result = {}
    matched_variants = [v for v in variants if v != "reference" or
                        all(task.get("reference_type") == "Prose sample 0" for task in tasks)]
    matched = [task["id"] for task in tasks if all(
        complete(rows.get(f"{task['id']}--{variant}", {})) for variant in matched_variants)]
    for variant in variants:
        items = [(task["id"], rows.get(f"{task['id']}--{variant}", {})) for task in tasks
                 if variant != "reference" or task.get("reference_type") == "Prose sample 0"]
        valid = [(key, row) for key, row in items if complete(row)]
        graded = {key: scores(data, f"{key}--{variant}") for key, _ in valid}
        probabilities = [p for p, _, _ in graded.values() if isinstance(p, (int, float))]
        matched_probs = [v[0] for key, v in graded.items() if key in matched and isinstance(v[0], (int, float))]
        latency = [row["seconds"] for _, row in items if row.get("seconds") is not None]
        fidelity = [j for _, j, _ in graded.values()
                    if isinstance(j, dict) and isinstance(j.get("intent_preserved"), bool)]
        result[variant] = dict(
            attempted=len(items), completed=len(valid), scored_decider=len(probabilities),
            decider_mean=mean(probabilities) if probabilities else None,
            decider_matched_count=len(matched_probs),
            decider_matched_mean=mean(matched_probs) if matched_probs else None,
            fidelity_count=len(fidelity),
            omissions=sum(bool(j.get("omitted_material_facts")) for j in fidelity),
            unsupported=sum(bool(j.get("unsupported_claims")) for j in fidelity),
            intent_preserved=sum(j["intent_preserved"] for j in fidelity),
            generated_tokens=sum((row.get("usage") or {}).get("completion_tokens") or 0 for _, row in items),
            reasoning_tokens=sum(row.get("reasoning_tokens") or 0 for _, row in items),
            median_seconds=median(latency) if latency else None,
            generation_cost_usd=sum(row.get("provider_cost_usd") or 0 for _, row in items),
            fidelity_cost_usd=sum(cost or 0 for _, _, cost in graded.values()),
        )
    return result


def render(path, tasks, rows, variants, heading, *, description=None, decider=None, format_labels=None):
    columns = len(variants)
    page = ['''<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--ink:#252720;--muted:#545b50;--border:#dddcd2;--accent:#234c3b}
*{box-sizing:border-box}
body{margin:0;background:#f7f6f0;color:var(--ink);font:16px/1.55 system-ui,sans-serif}
main{max-width:1720px;margin:auto;padding:clamp(16px,3vw,42px)}
header{border-bottom:1px solid var(--border);padding-bottom:20px}
h1{font:650 clamp(32px,5vw,55px)/1.1 Georgia,serif;margin:0 0 10px}
header p,.status{color:var(--muted);margin:0}
nav{display:flex;flex-wrap:wrap;gap:12px 24px;margin-top:16px}
a{color:var(--accent);text-underline-offset:.2em}
h2{font:650 28px/1.2 Georgia,serif;margin:32px 0 14px}h3{margin:0;font-size:17px}
article{background:white;border:1px solid var(--border);border-radius:10px;padding:clamp(12px,2vw,20px);margin-bottom:18px}
details{margin:10px 0 15px;background:#f1f0e9;border-radius:6px;padding:8px 12px}
summary{cursor:pointer;font-weight:600;color:var(--accent)}
.columns{display:grid;grid-template-columns:repeat(var(--columns),minmax(0,1fr));gap:10px}
.draft{background:#faf9f4;border:1px solid var(--border);border-radius:7px;padding:12px;min-width:0}
h4{margin:0 0 10px;font-size:14px;color:var(--accent);border-bottom:1px solid var(--border);padding-bottom:7px}
.draft p,.brief{white-space:pre-wrap;overflow-wrap:anywhere;margin:0}
.brief{margin-top:8px}
@media(max-width:1050px){.columns{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:610px){.columns{grid-template-columns:1fr}}
</style>''']
    description = description or f"{len(tasks)} tasks. Expand a writing brief to see the original request."
    page.extend([f"<title>{escape(heading)}</title></head><body><main id='top'>",
                 f"<header><h1>{escape(heading)}</h1><p>{escape(description)}</p>",
                 '<nav aria-label="Jump to format">'])
    labels = FORMATS if format_labels is None else format_labels
    groups = {key: label for key, label in labels.items() if any(t["format"] == key for t in tasks)}
    for key, label in groups.items():
        page.append(f'<a href="#{key}">{label} ({sum(t["format"] == key for t in tasks)})</a>')
    page.append("</nav></header>")
    for key, label in groups.items():
        page.append(f'<h2 id="{key}">{label}</h2>')
        for task in tasks:
            if task["format"] != key:
                continue
            identifier = task["id"]
            title = task.get("display_title", identifier)
            page.append(f'<article><h3>{escape(title)}</h3><details><summary>Writing brief</summary>'
                        f'<p class="brief">{escape(task["user"])}</p></details>'
                        f'<div class="columns" style="--columns:{columns}">')
            for variant in variants:
                row = rows.get(f"{identifier}--{variant}", {})
                probability = decider.get((identifier, variant)) if decider is not None else None
                annotation = f" · {probability * 100:.1f}" if probability is not None else ""
                page.append(f'<section class="draft"><h4>{escape(LABELS[variant] + annotation)}</h4>')
                if row.get("display_note"):
                    page.append(f'<p class="status">{escape(row["display_note"])}</p>')
                if not complete(row):
                    status = row.get("finish_reason") or row.get("error") or "missing output"
                    page.append(f'<p class="status">Incomplete draft ({escape(str(status))})</p>')
                if row.get("text"):
                    page.append(f'<p>{escape(row["text"])}</p>')
                page.append("</section>")
            page.append('</div></article>')
        page.append('<p><a href="#top">Back to top</a></p>')
    page.append('</main></body></html>')
    path.write_text("\n".join(page) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path)
    data = parser.parse_args().data
    directory = data / "followup"
    tasks = load(data / "frozen.json")["tasks"]
    slopbench = [t for t in tasks if t.get("reference_type") == "Prose sample 0"]
    rows = load(directory / "local-metrics.json")
    four = list(LABELS)[:4]
    model_arms = list(LABELS)[1:6]
    dump(directory / "summary.json", {
        "all_32": summarize(data, tasks, rows, model_arms),
        "slopbench_16": summarize(data, slopbench, rows, list(LABELS)[:6]),
        "realistic_16": summarize(data, [t for t in tasks if t["dataset"] == "realistic"], rows, model_arms),
    })
    render(data / "run/prose-gpt-comparison.html", slopbench, rows, four, "Prose and GPT writing comparison")
    render(directory / "inkling-small-comparison.html", tasks, rows, model_arms[-2:], "Inkling 2 Small writing comparison")


if __name__ == "__main__":
    main()
