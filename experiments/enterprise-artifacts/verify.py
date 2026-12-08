"""Verify the captured stock and augmented OpenCode requests."""
import argparse
import json
from pathlib import Path

from experiment import CONFIG, PROMPTS, HERE, append_system, verify_sources


def inspect(run):
    requests = [json.loads(path.read_text()) for path in sorted(run.glob("request-*/opencode.json"))]
    agents = [request for request in requests if request.get("tools")]
    if len(agents) != 1:
        raise AssertionError(f"Expected one primary agent request in preflight, got {len(agents)}")
    return agents[0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    verify_sources()
    pair = args.capture / "01"
    stock, skill = [inspect(pair / arm) for arm in ("stock", "skill")]
    for key in ("tools", "tool_choice", "reasoning", "include", "model"):
        assert stock[key] == skill[key], key
    assert stock["reasoning"]["effort"] == CONFIG["reasoning"]
    appendix = "\n\n" + "\n\n".join((HERE / f).read_bytes().decode() for f in PROMPTS)
    for arm, native in (("stock", stock), ("skill", skill)):
        for path in (pair / arm).glob("request-*/provider.json"):
            sent = json.loads(path.read_text())
            if not sent.get("tools"):
                continue
            expected = append_system(native, arm)
            for key in ("input", "tools", "reasoning"):
                assert sent[key] == expected[key], key
            text = next(item["content"] for item in sent["input"] if item["role"] == "developer")
            assert text.count(appendix) == (arm == "skill")
            original = next(item["content"] for item in native["input"] if item["role"] == "developer")
            assert text == original + (appendix if arm == "skill" else "")
    print(json.dumps({"model": CONFIG["model"], "reasoning": stock["reasoning"],
                      "tools": [tool["name"] for tool in stock["tools"]],
                      "appendix_bytes": len(appendix.encode()), "verified": True}, indent=2))


if __name__ == "__main__":
    main()
