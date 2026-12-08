"""Validate the frozen matrix and exercise the evaluation path without a network."""

import ast
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from run import (blind_pairs, compose, dump, evaluate_input, evaluation_plan, load,
                 messages, read_skill)


def main(frozen_path, sources, report):
    frozen = load(frozen_path)
    assert sum(t["dataset"] == "slopbench" for t in frozen["tasks"]) == 16
    assert sum(t.get("reference_type") == "human" for t in frozen["tasks"]) == 4
    assert len(frozen["examples"]) == 4
    assert all(len(rows) == 10 for rows in frozen["examples"].values())
    config = frozen["config"]
    skill = read_skill(sources / "work-humanizer/skills/work-humanizer", config)
    jobs = compose(frozen, skill)
    generator = sources / "slop-index/harness/generate.py"
    parsed = ast.parse(generator.read_text(encoding="utf-8"))
    published_builder = next(node for node in parsed.body
                             if isinstance(node, ast.FunctionDef) and node.name == "build_user_prompt")
    published_scaffold = next(node.value for node in parsed.body if isinstance(node, ast.Assign)
                              and any(isinstance(target, ast.Name) and target.id == "SCAFFOLD"
                                      for target in node.targets))
    upstream = {}
    exec(compile(ast.Module(body=[published_builder], type_ignores=[]), str(generator), "exec"), upstream)
    scenario_dir = sources / "slop-index/scenarios/pilot"
    scenarios = {row["id"]: row for domain in frozen["examples"] for row in load(scenario_dir / f"{domain}.json")}
    for task in frozen["tasks"]:
        if task["dataset"] == "slopbench":
            assert task["system"] == ast.literal_eval(published_scaffold)[task["format"]]
            assert task["user"] == upstream["build_user_prompt"](scenarios[task["id"]])
    for task in frozen["tasks"]:
        stock = messages(task, "stock", [], skill)
        assert stock == [{"role": "system", "content": task["system"]},
                         {"role": "user", "content": task["user"]}]
        for arm in config["arms"]:
            example_set = frozen["examples"][task["format"]]
            request = messages(task, arm, example_set, skill)
            assert request[1] == stock[1]
            assert request[0]["content"].startswith(task["system"])
            for name in ("SKILL.md", "tells.md"):
                assert (skill[name] in request[0]["content"]) == (arm in ("skill", "combined"))
            assert request[0]["content"].count("<example>") == (10 if arm in ("fewshot", "combined") else 0)
    assert len(set(jobs)) == 384 and all("tools" not in job for job in jobs.values())
    with TemporaryDirectory() as tmp:
        output = Path(tmp)
        for key in jobs:
            text = "<final>Plain fixture text. It never went to a provider.</final>"
            response = {"choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                        "usage": {"prompt_tokens": 50, "completion_tokens": 16, "cost": 0,
                                  "prompt_tokens_details": {"cached_tokens": 12},
                                  "completion_tokens_details": {"reasoning_tokens": 3}}}
            dump(output / "generation" / f"{key}.json", {"response": response, "seconds": 0})
        tasks, rows = evaluate_input(output, frozen, jobs, sources)
        plan, default_subset = evaluation_plan(tasks, rows, config)
        extended_plan, subset = evaluation_plan(tasks, rows, config, include_pangram=True)
        assert not default_subset and len(plan) == 808
        assert all(extended_plan[key] == item for key, item in plan.items())
        assert sum(item.endswith("--pangram") for item in extended_plan) == 101
        review, key = blind_pairs(tasks, rows, config)
        assert len(review) == len(key) == 64
        assert len(rows) == 404 and len(subset) == 8
        assert sum(item.endswith("--decider") for item in plan) == 404
        assert sum(item.endswith("--fidelity") for item in plan) == 404
        assert rows[next(iter(jobs))]["uncached_input_tokens"] == 38
        assert rows[next(iter(jobs))]["other_generated_tokens"] == 13
        result = {"generation_requests": len(jobs), "released_prose_controls": 16,
                  "human_tweet_controls": 4, "blind_pairs_on_mock_outputs": len(review),
                  "decider_requests_on_mock_outputs": 404, "fidelity_requests_on_mock_outputs": 404,
                  "pangram_requests_default": 0, "pangram_tasks_if_enabled": subset, "provider_calls": 0}
        dump(report, result)
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
