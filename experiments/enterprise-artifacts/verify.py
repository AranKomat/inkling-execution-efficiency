"""Verify the captured stock and augmented OpenCode requests."""
import argparse
import json
from pathlib import Path

from experiment import CONFIG, PROMPTS, HERE, append_system, verify_sources


def system_contents(payload, field):
    content = [item["content"] for item in payload[field] if item["role"] in ("system", "developer")]
    return "".join(value if isinstance(value, str) else "".join(part["text"] for part in value)
                   for value in content)


def inspect(run, arm):
    appendix = "\n\n" + "\n\n".join((HERE / f).read_bytes().decode() for f in PROMPTS)
    agents = []
    for path in sorted(run.glob("request-*/provider.json")):
        sent = json.loads(path.read_text())
        native = json.loads(path.with_name("opencode.json").read_text())
        expected = append_system(native, arm)
        field = "messages" if "messages" in native else "input"
        for key in (field, "tools"):
            assert sent.get(key) == expected.get(key), (path, key)
        assert sent["model"] == CONFIG["model"], path
        if not native.get("tools"):
            continue
        assert sent["reasoning"]["effort"] == CONFIG["reasoning"], path
        text = system_contents(sent, field)
        original = system_contents(native, field)
        assert text.count(appendix) == (arm == "skill"), path
        assert text == original + (appendix if arm == "skill" else ""), path
        agents.append(sent["tools"])
    if not agents:
        raise AssertionError(f"No captured primary agent request in {run}")
    return agents, len(appendix.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    verify_sources()
    result = {}
    for pair in sorted(args.capture.glob("[0-9][0-9]")):
        stock, _ = inspect(pair / "stock", "stock")
        skill, appendix_bytes = inspect(pair / "skill", "skill")
        assert all(schema == stock[0] for schema in stock + skill), pair
        result[pair.name] = {"stock": len(stock), "skill": len(skill)}
    assert result, "No task directories"
    print(json.dumps({"model": CONFIG["model"], "reasoning": {"effort": CONFIG["reasoning"]},
                      "tools": [tool.get("function", tool)["name"] for tool in stock[0]], "appendix_bytes": appendix_bytes,
                      "verified": True, "primary_requests": result}, indent=2))


if __name__ == "__main__":
    main()
