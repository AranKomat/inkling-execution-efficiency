"""Extract an unexecuted Add File patch as a labeled secondary draft."""

import argparse
import json
from pathlib import Path
import re

from experiment import write_json


def recover(root):
    for record in sorted(root.glob("[0-9][0-9]/*")):
        task = json.loads((record / "task.json").read_text())
        if task["target"] != "artifact.md" or (record / "workspace/artifact.md").exists():
            continue
        for path in reversed(sorted(record.glob("request-*/response.raw"))):
            try:
                reply = json.loads(path.read_text())
            except json.JSONDecodeError:
                continue
            choice = (reply.get("choices") or [{}])[0]
            for tool in choice.get("message", {}).get("tool_calls") or []:
                fn = tool.get("function", {})
                if fn.get("name") != "apply_patch":
                    continue
                try:
                    patch = json.loads(fn["arguments"])["patchText"]
                except (KeyError, json.JSONDecodeError):
                    continue
                match = re.fullmatch(r"\s*\*\*\* Begin Patch\n\*\*\* Add File: (?:\./)?artifact\.md\n"
                                     r"((?:\+[^\n]*\n)+)\*\*\* End Patch\s*", patch)
                if match:
                    text = "".join(line[1:] for line in match[1].splitlines(keepends=True))
                    (record / "recovered-artifact.md").write_text(text, encoding="utf-8")
                    write_json(record / "recovery.json", {"source": str(path.relative_to(root)),
                               "method": "Exact text of the unexecuted Add File patch; no model rerun"})
                    break
            if (record / "recovery.json").exists():
                break


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    recover(parser.parse_args().root)
