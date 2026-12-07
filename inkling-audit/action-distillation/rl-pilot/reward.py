"""Pilot-only replay and reward. The archived grader and scores are immutable."""
import difflib
import subprocess
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import environment
from collect import sandbox
from evaluate import grade
from environment import known_from, parsed, stage

MATERIAL = {"invalid", "conflict", "speculative"}


def isolate_replay():
    def run(args, **kwargs):
        if (kwargs.get("env") or {}).get("LC_ALL") == "C" and args[0] != "bwrap":
            root = next(p for p in Path(kwargs["cwd"]).parents
                        if p.name.startswith("inkling-harvest-sample-"))
            wrapped = sandbox(root, args)
            args = [wrapped[0], "--unshare-pid", *wrapped[1:]]
            # Overlay /tmp after the host root mount, then restore the disposable worktree.
            i = args.index("--ro-bind") + 3
            args[i:i] = ["--tmpfs", "/tmp"]
        return subprocess.run(args, **kwargs)

    environment.subprocess = SimpleNamespace(run=run, check_output=subprocess.check_output,
                                             SubprocessError=subprocess.SubprocessError)


def changes(before, after):
    edits = difflib.SequenceMatcher(None, before.splitlines(), after.splitlines(), autojunk=False)
    added, removed = Counter(), Counter()
    for op, i, j, k, l in edits.get_opcodes():
        if op in {"replace", "insert"}:
            added.update(after.splitlines()[k:l])
        if op in {"replace", "delete"}:
            removed.update(before.splitlines()[i:j])
    return added, removed


def check_credited_writes(case, request, calls, judged):
    """Guard the original grader's substring credit against unrelated code changes."""
    writes = [(c, row) for c, row in zip(calls, judged["calls"])
              if row.get("writes") and row["label"] == "useful"]
    if not writes:
        return
    with TemporaryDirectory(prefix="inkling-harvest-sample-") as tmp:
        work = stage(case, Path(tmp) / "write-check")
        known_from(request, work)
        for call, row in writes:
            result = work.apply(call)
            if not result.ok:
                row["label"] = "invalid"
                continue
            before, after = result.primary["before"], result.primary["after"]
            expected = before
            for unit in row["units"]:
                name, args = parsed(case["operation_units"][unit])
                if name == "edit":
                    expected = expected.replace(args["oldString"], args["newString"],
                                                -1 if args.get("replaceAll") else 1)
                elif name == "write":
                    expected = args["content"]
            if expected == after:
                continue
            from evaluate import ast_equal
            path = next(iter(result.writes))
            if ast_equal(path, expected, after):
                continue
            additions, removals = changes(before, after)
            good_additions, good_removals = changes(before, expected)
            # Combined edits may reorder blank lines and vary formatting.
            extra = [line for delta in (additions - good_additions, removals - good_removals)
                     for line in delta if line.strip()]
            if extra:
                row["label"] = "speculative"
                row["detail"] = "Credited write also changes lines outside the reviewed effects"


def evaluate(case, request, calls, reason, text, complete):
    judged = grade(case, request, calls)
    check_credited_writes(case, request, calls, judged)
    counts = Counter(row["label"] for row in judged["calls"])
    material = sum(counts[label] for label in MATERIAL)
    if not complete or (case["category"] == "appropriate-completion" and not calls
                        and (not text or not any(part.strip() for part in text))):
        material += 1
    faults = 3 * material + counts["redundant"]
    if material:
        for label in ("valid_batch", "native_multi", "single_call_composition", "heterogeneous",
                      "homogeneous", "appropriate_stop"):
            judged[label] = False
    if case["category"] == "appropriate-completion" and material:
        judged["coverage"] = 0.0
    bonus = judged["valid_batch"] or judged["appropriate_stop"]
    judged.update(faults=faults, material_faults=material, redundant=counts["redundant"],
                  uncredited=counts["uncredited"],
                  reward=max(0.0, min(1.0, .75 * judged["coverage"] + .25 * bonus - .25 * faults)))
    return judged
