"""Run additional writing arms on the frozen pilot tasks."""

import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import os
from pathlib import Path
import time

from run import (compose, dump, evaluate_input, evaluation_plan, generation,
                 load, post, read_skill)

BLADER_SHA = "b48c832f0f809c1b5658edbb838c2521b72f2413"
SMALL = "thinkingmachines/inkling-2-small"
NEON = "google/gemini-4-neon"


def neon_jobs(jobs, tasks):
    extension = {}
    for task in tasks:
        identifier = task["id"]
        for arm in ("stock", "skill"):
            payload = deepcopy(jobs[f"{identifier}--sol--{arm}"])
            payload["model"] = NEON
            extension[f"{identifier}--neon--{arm}"] = payload
    return extension


def new_jobs(jobs, tasks, blader_skill):
    extension = {}
    for task in tasks:
        identifier = task["id"]
        for arm in ("stock", "skill"):
            payload = deepcopy(jobs[f"{identifier}--mini--{arm}"])
            payload["model"] = SMALL
            extension[f"{identifier}--small--{arm}"] = payload
        payload = deepcopy(jobs[f"{identifier}--sol--skill"])
        old_system = payload["messages"][0]["content"]
        wrapper, separator, _ = old_system.partition("\n\n<skill>\n")
        if not separator:
            raise ValueError("Missing upstream skill wrapper")
        wrapper = wrapper.replace("Use the installed skill and its supporting file below.",
                                  "Use the installed skill below.")
        payload["messages"][0]["content"] = wrapper + separator + blader_skill + "\n</skill>"
        extension[f"{identifier}--sol--blader4"] = payload
    return extension


def score_missing(output, plan, workers):
    key = os.environ["OPENROUTER_API_KEY"]

    def score(pair):
        identifier, item = pair
        path = output / "evaluation" / f"{identifier}.json"
        if path.exists():
            record = load(path)
            if record.get("request") != item["payload"]:
                raise ValueError(f"Saved request differs for {identifier}")
            if not record.get("error") and not record.get("response", {}).get("error"):
                return
        for attempt in range(5):
            result = post(item["url"], item["payload"], key)
            if result.get("error") not in (429, 502, 503, 504) or attempt == 4:
                break
            time.sleep(2 ** (attempt + 1))
        dump(path, dict(request=item["payload"], **result))

    with ThreadPoolExecutor(max_workers=workers) as executor:
        list(executor.map(score, plan.items()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("plan", "generate", "evaluate"))
    parser.add_argument("data", type=Path)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--neon", action="store_true", help="Run the two Gemini 4 Neon arms")
    parser.add_argument("--recover-capped", action="store_true", help="Retry only capped Neon drafts at 8,192 tokens")
    parser.add_argument("--evaluator", choices=("decider", "fidelity"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--workers", type=int, default=12)
    args = parser.parse_args()
    if args.mode != "plan" and not args.live:
        parser.error("generate and evaluate require --live")
    if args.workers < 1 or (args.limit is not None and args.limit < 1):
        parser.error("workers and limit must be positive")

    if args.recover_capped and not args.neon:
        parser.error("--recover-capped requires --neon")

    data = args.data
    sources = data / "sources"
    base = data / "run"
    output = data / ("neon" if args.neon else "followup")
    frozen = load(data / "frozen.json")
    skill = read_skill(sources / "work-humanizer/skills/work-humanizer", frozen["config"])
    original = compose(frozen, skill)
    if args.neon:
        extra = neon_jobs(original, frozen["tasks"])
        expected_count = 64
        provenance = {"model": NEON}
    else:
        blader = sources / "blader-v4/SKILL.md"
        content = blader.read_bytes()
        revision = subprocess.check_output(["git", "-C", str(blader.parent), "rev-parse", "HEAD"],
                                           text=True).strip()
        if revision != BLADER_SHA or subprocess.check_output(
                ["git", "-C", str(blader.parent), "show", f"{BLADER_SHA}:SKILL.md"]) != content:
            raise ValueError("Blader SKILL.md differs from the pinned v4.0.0")
        extra = new_jobs(original, frozen["tasks"], content.decode("utf-8"))
        expected_count = 96
        provenance = dict(blader_tag="v4.0.0", commit=BLADER_SHA,
                          skill_sha256=hashlib.sha256(content).hexdigest())
    if len(extra) != expected_count or extra.keys() & original.keys():
        raise ValueError("Unexpected follow-up matrix")
    if args.recover_capped:
        initial_output = output
        output = data / "neon-recovery"
        capped = {}
        for identifier, payload in extra.items():
            path = initial_output / "generation" / f"{identifier}.json"
            if not path.exists():
                continue
            record = load(path)
            choices = record.get("response", {}).get("choices") or [{}]
            if choices[0].get("finish_reason") == "length":
                capped[identifier] = {**payload, "max_tokens": 8192}
        extra = capped
        provenance["recovery_max_tokens"] = 8192
    dump(output / "requests.json", extra)
    dump(output / "source.json", provenance)

    if args.mode == "generate":
        generation(output, dict(list(extra.items())[:args.limit]), args.workers)
    elif args.mode == "evaluate":
        tasks, rows = evaluate_input(output, frozen, extra, sources)
        new_rows = {key: row for key, row in rows.items() if key in extra}
        plan, _ = evaluation_plan(tasks, new_rows, frozen["config"])
        dump(output / "local-metrics.json", {**load(base / "local-metrics.json"), **new_rows})
        dump(output / "evaluator-plan.json", plan)
        selected = {key: item for key, item in plan.items()
                    if args.evaluator is None or key.endswith(f"--{args.evaluator}")}
        score_missing(output, dict(list(selected.items())[:args.limit]), args.workers)
        print(f"{len(new_rows)} generation records; {len(plan)} evaluator calls planned")
    else:
        print(f"{len(extra)} requests ready")


if __name__ == "__main__":
    main()
