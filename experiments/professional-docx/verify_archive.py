"""Validate matched requests, workspace sources and archived deliverables."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from run_docs import (ARMS, BASE, MAX_OUTPUT, MAX_REQUESTS, TASKS, TARGET, assemble,
                      load_template, prepare, verify)
from experiment import CONFIG


def check(root):
    verify()
    template = load_template(BASE / "serial-template.json")
    template["messages"][-1] = {"role": "user", "content":
        "Complete the professional assignment in the workspace. Read WORKSPACE_PATH/TASK.md first and save the requested editable DOCX."}
    template_by_arm = {arm: assemble(template, arm) for arm in ARMS}
    covered = Counter()
    failures = []
    with TemporaryDirectory() as temporary:
        for task in TASKS:
            folder = root / task["id"]
            reference = Path(temporary) / task["id"]
            prepare(task, reference)
            for arm in ARMS:
                record = folder / arm
                if not (record / "run.json").is_file():
                    failures.append((task["id"], arm, "missing run"))
                    continue
                expected = template_by_arm[arm]
                workspace = record / "workspace"
                for path in reference.rglob("*"):
                    if path.is_file():
                        observed = workspace / path.relative_to(reference)
                        if path.suffix in {".xlsx", ".docx"}:
                            with ZipFile(path) as expected_zip, ZipFile(observed) as observed_zip:
                                assert set(expected_zip.namelist()) == set(observed_zip.namelist()), observed
                                assert all(expected_zip.read(name) == observed_zip.read(name)
                                           for name in expected_zip.namelist()), observed
                            covered["office_sources"] += 1
                        else:
                            assert observed.read_bytes() == path.read_bytes(), observed
                requests = sorted(record.glob("request-*/provider.json"))
                assert len(requests) <= MAX_REQUESTS
                total = 0.0
                for path in requests:
                    payload = json.loads(path.read_text())
                    # The archived request retains its remote absolute path.
                    literal = json.dumps(payload["messages"][:len(expected["messages"])])
                    match = re.search(r"(/[^\s\"<>]+/" + task["id"] + "/" + arm + r"/workspace)", literal)
                    assert match, path
                    prefix = json.loads(json.dumps(expected["messages"]).replace("WORKSPACE_PATH", match.group(1)))
                    assert payload["messages"][:len(prefix)] == prefix, path
                    assert payload["tools"] == expected["tools"] and payload["max_tokens"] == MAX_OUTPUT, path
                    assert payload["model"] == CONFIG["model"] and payload["reasoning"] == {"effort": "medium"}, path
                    assert payload["provider"] == {"order": ["OpenAI"], "allow_fallbacks": False,
                                                   "require_parameters": True}, path
                    assert payload["stream"] is False, path
                    response = path.with_name("response.raw")
                    if response.is_file():
                        received = json.loads(response.read_text())
                        usage = received.get("usage") or {}
                        if usage.get("cost") is not None:
                            covered["priced_requests"] += 1
                        total += usage.get("cost") or 0
                    covered["requests"] += 1
                run = json.loads((record / "run.json").read_text())
                assert abs(total - run["generation_cost"]) < 1e-8, record
                covered.update([run["status"]])
                covered["runs"] += 1
                if not (workspace / TARGET).is_file():
                    failures.append((task["id"], arm, "artifact missing"))
    return {"verified": dict(covered), "recorded_failures": failures}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    print(json.dumps(check(ap.parse_args().root), indent=2))
