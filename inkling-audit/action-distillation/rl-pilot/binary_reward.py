"""Binary effect reward for the difficulty-selected Inkling pilot."""
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from curriculum import clean_target, passed
from environment import WRITE, known_from, parsed, stage

EXCLUDED = {"dotenv-r012", "pathspec-r009"}


def facts(observation):
    """Normalize native line prefixes while keeping actual observed source text."""
    lines = set()
    for line in observation.splitlines():
        if line.lstrip().startswith(("<path>", "<type>", "<content>", "</content>",
                                     "<entries>", "</entries>", "Exit ")):
            continue
        line = re.sub(r"^.*?:\d+:\s*|^\d+:\s*", "", line).strip()
        if line and line not in {"No files found", "(End of file)"}:
            lines.add(line)
    return lines


def confirms(expected, actual):
    if not expected.ok or not actual.ok or expected.writes or actual.writes:
        return False
    want = facts(expected.observation)
    got = facts(actual.observation)
    if not want or not got:
        return False
    if expected.paths and not expected.paths <= actual.paths:
        return False
    # The legacy grader recognizes approximate range overlap for two reads.
    # Keep that path only when the observations independently confirm the overlap.
    if expected.category == actual.category == "read":
        minimum = max(1, (len(want) * 2 + 2) // 3)
        return len(want & got) >= minimum
    # Cross-tool equivalence needs actual output, including for same-path
    # search vs. read. Every expected fact must appear for these alternatives.
    return want <= got


def guard_retrieval(case, request, calls, report):
    claimed = [unit for row in report["calls"] if row["label"] == "useful"
               for unit in row["units"]]
    if not claimed:
        return
    reference = case["operation_units"]
    verify = [(i, u) for i, (c, row) in enumerate(zip(calls, report["calls"]))
              if row["label"] == "useful" for u in row["units"]
              if parsed(reference[u])[0] not in WRITE and parsed(c) != parsed(reference[u])]
    if not verify:
        return
    with TemporaryDirectory(prefix="inkling-rl-retrieval-") as tmp:
        expected, actual = [stage(case, Path(tmp) / name) for name in ("expected", "actual")]
        for work in expected, actual:
            known_from(request, work)
        targets = {u: expected.apply(reference[u]) for u in dict.fromkeys(u for _, u in verify)}
        results = {i: actual.apply(calls[i]) for i in dict.fromkeys(i for i, _ in verify)}
        failed = [(i, u) for i, u in verify if not confirms(targets[u], results[i])]
    if not failed:
        return
    bad = set(failed)
    coverage = set()
    for i, row in enumerate(report["calls"]):
        removed = [unit for unit in row["units"] if (i, unit) in bad]
        row["units"] = [unit for unit in row["units"] if (i, unit) not in bad]
        coverage.update(row["units"])
        if removed:
            row["unconfirmed_units"] = removed
            if not row["units"]:
                row["label"] = "uncredited"
    report["coverage"] = len(coverage) / len(reference)
    report["retrieval_unconfirmed"] = len(failed)
    if report["coverage"] < 1:
        for k in ("valid_batch", "native_multi", "homogeneous", "heterogeneous", "single_call_composition",
                  "appropriate_stop"):
            report[k] = False


def binary_grade(case, request, calls, visible, complete):
    report = clean_target(case, request, {"tool_calls": calls})
    guard_retrieval(case, request, calls, report)
    if case["category"] == "appropriate-completion":
        outcome = int(complete and not calls and any(s.strip() for s in visible))
        report["appropriate_stop"] = bool(outcome)
        report["coverage"] = float(outcome)
    else:
        outcome = passed(report, case["category"], "stop") if complete else 0
    labels = [c["label"] for c in report["calls"]]
    report.update(binary=outcome, reward=outcome,
                  invalid=labels.count("invalid"), speculative=labels.count("speculative"),
                  conflicts=labels.count("conflict"), redundant=labels.count("redundant"),
                  scope_mismatches=labels.count("scope-mismatch"), uncredited=labels.count("uncredited"))
    return report
