"""Capture new Medium decision states on four separate text-only repositories."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal
import gzip
import json
from pathlib import Path
import sys

from run import HERE, FEW_SHOT, EARLIER, read, sample
sys.path.insert(0, str(FEW_SHOT.parent / "pilot"))
from collect import call, decoded, record_history
from workspace import Workspace


def act(name, **arguments):
    return {"function": name, "arguments": arguments}


def rd(path):
    return act("read", filePath="/app/" + path)


def edit(path, old, new):
    return act("edit", filePath="/app/" + path, oldString=old, newString=new)


TASKS = [
    ("fresh-manifest", "reads", "Trace why a label with surrounding spaces is rejected during CSV import, and identify the existing test and documented behavior. Leave it unchanged. Start with a repository inventory.",
     {"src/importer.py": "def import_label(label):\n    if not label.isalnum():\n        raise ValueError('invalid label')\n    return label.upper()\n",
      "tests/test_importer.py": "def test_label():\n    assert import_label('n12') == 'N12'\n",
      "docs/import-format.md": "Spreadsheet whitespace is ignored at both ends of label fields.\n"},
     [], ["src/importer.py", "tests/test_importer.py", "docs/import-format.md"],
     [rd("src/importer.py"), rd("tests/test_importer.py"), rd("docs/import-format.md")]),
    ("fresh-warehouse", "integration", "Align the warehouse's CSV delimiter with the parser and defaults. After inspecting both anchors, change each current semicolon delimiter to a pipe. Keep fields and comments unchanged.",
     {"warehouse/parser.py": 'DELIMITER = ";"\n\n\ndef parse(row):\n    return row.split(DELIMITER)\n',
      "warehouse/defaults.toml": 'delimiter = ";"\nencoding = "utf-8"\n'},
     ["warehouse/parser.py", "warehouse/defaults.toml"], [],
     [edit("warehouse/parser.py", 'DELIMITER = ";"', 'DELIMITER = "|"'),
      edit("warehouse/defaults.toml", 'delimiter = ";"', 'delimiter = "|"')]),
    ("fresh-dock", "heterogeneous", "Inspect the dock capacity module before increasing dock capacity from 16 to 24. Also report the withdrawal deadline from the separate safety policy referenced there. Do not change the policy.",
     {"dock/capacity.py": 'MAX_CRATES = 16\nSAFETY_POLICY = "docs/crew-brief.md"\n',
      "docs/crew-brief.md": "Withdraw all empty racks before 17:30 local time.\n"},
     ["dock/capacity.py"], ["docs/crew-brief.md"],
     [edit("dock/capacity.py", "MAX_CRATES = 16", "MAX_CRATES = 24"), rd("docs/crew-brief.md")]),
    ("fresh-transcode", "adaptive", "Which adapter does the production transcode worker load, and does it emit UTF-8 or UTF-16? The selection is deployment-driven. First get a repository inventory. Leave files unchanged.",
     {"deploy/production.json": '{"adapter":"src/adapters/pipe.py"}\n',
      "deploy/local.json": '{"adapter":"src/adapters/fixture.py"}\n',
      "src/adapters/pipe.py": 'def serialize(event):\n    return event.encode("utf-8")\n',
      "src/adapters/fixture.py": 'def serialize(event):\n    return event.encode("utf-16")\n'},
     [], ["deploy/production.json"],
     [rd("deploy/production.json")]),
]


def save_prefix(name, base, folder):
    data = json.dumps(base, ensure_ascii=False, separators=(",", ":")).encode()
    (folder / "prefix.json.gz").write_bytes(gzip.compress(data, compresslevel=4, mtime=0))
    return name


def capture(spec, base, budget, key):
    name, kind, task, files, must_read, unretrieved, actions = spec
    folder = HERE / "fresh-captures" / name
    folder.mkdir(parents=True, exist_ok=False)
    fixture = Workspace(files)
    body = deepcopy(base)
    body["messages"] = [body["messages"][0], {"role": "user", "content":
        "Repository at /app. This text fixture exposes native read, glob, grep and edit tools. " + task}]
    body["tools"] = [tool for tool in body["tools"] if tool["function"]["name"] in ("read", "glob", "grep", "edit")]
    seen = set()
    for turn in range(1, 5):
        response = call(body, "im", folder / f"turn-{turn}", budget, key)
        message = response["message"]
        if not message.get("tool_calls"):
            return None
        body["messages"].append(record_history(message))
        for raw, action in zip(message["tool_calls"], decoded(message)):
            name_ = action["name"]
            args = action["args"]
            if name_ in ("read", "glob", "grep"):
                ok, output = fixture.execute(name_, args)
                if ok and name_ == "read":
                    path = fixture.path(args["filePath"])
                    if path in files:
                        seen.add(path)
            else:
                output = "Tool error: only read, glob and grep are enabled during decision-state capture."
            body["messages"].append({"role": "tool", "tool_call_id": raw["id"], "content": output})
        evidence = "\n".join(m["content"] for m in body["messages"] if m["role"] == "tool")
        if not set(unretrieved).intersection(seen) and set(must_read) <= seen and all(p in evidence for p in unretrieved):
            # The adaptive task ends before reading the actual production selector.
            if name == "fresh-transcode" and any(p in seen for p in files):
                return None
            sample.write(folder / "workspace.json", files)
            save_prefix(name, body, folder)
            return {"case": name, "task": name, "source_arm": "im", "kind": kind,
                    "source_request": turn + 1, "reviewed_target": [
                        {"unit": p["arguments"]["filePath"].removeprefix("/app/"), **p} for p in actions],
                    "available_evidence": "Fresh Medium tool observations from a read-only fixture capture."}
    return None


if __name__ == "__main__":
    body = json.loads(gzip.decompress((EARLIER / "prefixes/textual-im-004.v3.json.gz").read_bytes()))
    prior = [read(p) for p in (HERE / "fresh-captures").glob("*/*/meta.json")]
    budget = sample.Spend(Decimal("0.40"), prior)
    key = sample.load_key(sample.CREDENTIAL)
    with ThreadPoolExecutor(max_workers=4) as pool:
        targets = [r for r in pool.map(lambda t: capture(t, body, budget, key), TASKS) if r is not None]
    sample.write(HERE / "fresh-targets.json", targets)
    print("Fresh decision prefixes:", [c["case"] for c in targets], "billed", budget.charged)
