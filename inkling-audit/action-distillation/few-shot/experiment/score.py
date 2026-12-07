"""Score reviewed saved tool-call arrays and provider metadata."""
from collections import Counter, defaultdict
import math
from pathlib import Path
import random
import statistics as stats

from review import HERE, cards, specs, earlier_labels, blind_id, load, save, response
from summarize import collapse, ELIGIBLE

ARMS = ("v3", "a", "b")
DEMO_ROOTS = ("/examples/slate-routes", "/examples/handoff-clock", "/examples/preview-store", "/examples/tide-ingest")
DEMO_RELATIVE = (
    "routes/cli.py", "routes/export.py", "routes/loader.py", "tests/test_cli.py", "docs/import-format.md",
    "handoff/clock.py", "handoff/cli.py", "handoff/__init__.py", "tests/test_cutoff.py",
    "preview_store/store.py", "preview_store/memory.py", "preview_store/backends/catalog.py",
    "migrations/014_preview_keys.sql", "tide_ingest/drivers/stream_import.py",
    "tide_ingest/drivers/fixture_import.py",
)
# Ignore general directory names and commands that independently apply to real tasks.
DEMO_ARGS = DEMO_ROOTS + tuple(p for p in DEMO_RELATIVE if p not in ("tests/test_cli.py", "docs/import-format.md"))


def label(token):
    if token.isdigit():
        return {"label": "target", "units": list(map(int, token))}
    return {"label": {"a": "alternative", "n": "unnecessary", "i": "invalid", "?": "uncertain"}[token], "units": []}


def cohere(calls, judgments):
    output = []
    previous = set()
    writers = set()
    for c, j in zip(calls, judgments):
        key = str(c)
        args = c.get("arguments", {})
        path = args.get("filePath")
        if path and c["function"] in ("edit", "write"):
            if path in writers:
                j = {"label": "invalid", "units": [], "reason": "second concurrent write to same file"}
            writers.add(path)
        elif key in previous:
            j = {"label": "unnecessary", "units": [], "reason": "duplicate call"}
        previous.add(key)
        output.append(j)
    return output


def evaluation():
    overrides = {}
    for line in (HERE / "review-decisions.txt").read_text().splitlines():
        if not line or line.startswith("#"):
            continue
        code, verdict = line.split()
        assert code not in overrides
        overrides[code] = label(verdict)
    blind, targets, prior = cards(), specs(), earlier_labels()
    reviewed = {}
    for case, data in blind.items():
        reviewed[case] = {}
        for k, ids in data["responses"].items():
            call_set = [data["calls"][i] for i in ids]
            judgments = []
            for i in ids:
                verdict = overrides.get(i) or prior.get(case, {}).get(i)
                if verdict is None:
                    raise ValueError(f"No review for {case}/{i}")
                judgments.append(verdict)
            reviewed[case][k] = cohere(call_set, judgments)
    save(HERE / "review-labels.json", reviewed)
    rows = []
    for s in load(HERE / "sampling-plan.json"):
        case = s["case"]
        folder = HERE / "samples" / s["blind_id"]
        record = load(folder / "result.json")
        metrics = record.get("usage") or {}
        reason = (metrics.get("completion_tokens_details") or {}).get("reasoning_tokens")
        comp = metrics.get("completion_tokens")
        prompt = metrics.get("prompt_tokens")
        cached = (metrics.get("prompt_tokens_details") or {}).get("cached_tokens")
        t = targets[case]
        row = {**s, "kind": t["kind"], "eligible": t["kind"] in ELIGIBLE and len(t["reviewed_target"]) > 1,
               "cohort": "fresh" if case.startswith("fresh-") else "archived",
               "status": record["status"], "http_status": record["http_status"],
               "provider": record["provider"], "finish_reason": record["finish_reason"],
               "attempts": record["attempt"] + 1, "cost_usd": record["known_cost_usd"],
               "latency": record["provider_elapsed_seconds"], "with_backoff": record["elapsed_with_backoff_seconds"],
               "prompt": prompt, "cached": cached, "uncached": prompt - cached if isinstance(prompt, int) and isinstance(cached, int) else None,
               "reasoning": reason, "output": comp, "other": comp - reason if isinstance(comp, int) and isinstance(reason, int) else None}
        if row["status"] == "ok":
            bid = blind_id(s)
            data = blind[case]
            calls = [data["calls"][i] for i in data["responses"][bid]]
            row.update(collapse({"labels": reviewed[case][bid]}, {"calls": calls, "units": len(t["reviewed_target"])}))
            msg = response(record, folder)
            scan = [str(c.get("arguments")) for c in calls] + [msg.get("content") or ""]
            row["demo_path_mentions"] = sorted({v for v in DEMO_ARGS if any(v in arg for arg in scan)})
            row["copied_demo_call_id"] = any(str(c.get("id", "")).startswith("call_demo") for c in msg.get("tool_calls", []))
        rows.append(row)
    return rows


def interval(rows, arm, key):
    by_case = defaultdict(lambda: defaultdict(list))
    for r in rows:
        if r.get(key) is not None:
            by_case[r["case"]][r["variant"]].append(r[key])
    deltas = [stats.mean(v[arm]) - stats.mean(v["v3"]) for v in by_case.values() if v[arm] and v["v3"]]
    if not deltas:
        return None
    rng = random.Random(5567)
    bs = sorted(stats.mean(rng.choices(deltas, k=len(deltas))) for _ in range(8000))
    return {"delta": stats.mean(deltas), "prefixes": len(deltas), "interval95": [bs[200], bs[7799]]}


def aggregate(rows):
    output = {}
    for arm in ARMS:
        bucket = [r for r in rows if r["variant"] == arm]
        valid = [r for r in bucket if r["status"] == "ok"]
        if not bucket:
            continue
        eligible = [r for r in valid if r["eligible"]]
        r = {"scheduled": len(bucket), "ok": len(valid), "eligible": len(eligible),
             "http_status": dict(Counter(r["http_status"] for r in bucket)),
             "finish_reasons": dict(Counter(r["finish_reason"] for r in bucket)),
             "valid_batched": sum(r["valid_batched"] for r in eligible),
             "demo_mentions": sum(bool(r["demo_path_mentions"]) for r in valid),
             "copied_ids": sum(r["copied_demo_call_id"] for r in valid),
             "cost_usd": math.fsum(r["cost_usd"] or 0 for r in bucket),
             "mean_useful_calls": stats.mean(row["useful_calls"] for row in valid) if valid else None,
             "mean_reviewed_operations": stats.mean(row["covered_units"] for row in valid) if valid else None,
             "coverage": stats.mean(row["coverage"] for row in valid) if valid else None}
        r["valid_batch_homogeneous"] = sum(x["valid_batched"] and x["valid_homogeneous"] for x in eligible)
        r["valid_batch_heterogeneous"] = sum(x["valid_batched"] and x["valid_heterogeneous"] for x in eligible)
        for k in ("native_homogeneous", "native_heterogeneous", "valid_semantic_heterogeneous", "valid_homogeneous",
                  "valid_heterogeneous", "unnecessary_calls", "invalid_calls", "uncertain_calls", "total_calls",
                  "reasoning", "output", "other", "cached", "uncached", "prompt"):
            r[k] = sum(x[k] for x in valid if x.get(k) is not None)
        r["latency_mean"] = stats.mean(x["latency"] for x in bucket)
        r["latency_median"] = stats.median(x["latency"] for x in bucket)
        output[arm] = r
    return output


if __name__ == "__main__":
    rows = evaluation()
    archive = [r for r in rows if r["cohort"] == "archived"]
    fresh = [r for r in rows if r["cohort"] == "fresh"]
    result = {"archived": aggregate(archive), "fresh": aggregate(fresh), "rows": rows,
              "archived_by_category": {kind: aggregate([r for r in archive if r["kind"] == kind])
                                       for kind in sorted({r["kind"] for r in archive})},
              "fresh_by_category": {kind: aggregate([r for r in fresh if r["kind"] == kind])
                                    for kind in sorted({r["kind"] for r in fresh})},
              "archived_pairs": {arm: {
                   "valid_batching": interval([r for r in archive if r["eligible"]], arm, "valid_batched"),
                   "coverage": interval(archive, arm, "coverage"),
                   "useful_calls": interval(archive, arm, "useful_calls"),
              } for arm in ("a", "b")}}
    save(HERE / "results.json", result)
    print("Reviewed", len(rows), "responses")
