"""Verify the public snapshot without model calls or running archived commands."""
from hashlib import sha256
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "inkling-audit/action-distillation/few-shot"


def load(path):
    return json.loads(path.read_text())


def verify():
    manifest = load(ROOT / "prompts/manifest.json")
    for path, expected in manifest.items():
        assert sha256((ROOT / path).read_bytes()).hexdigest() == expected, path
    recorded = load(DEMO / "validation.json")
    assert manifest["prompts/v3.txt"] == recorded["frozen_v3_sha256"]
    tools = load(DEMO / "tool-schemas.json")
    canonical = json.dumps(tools, ensure_ascii=False, separators=(",", ":")).encode()
    assert sha256(canonical).hexdigest() == recorded["pinned_tool_schema_sha256"]
    schema = {tool["function"]["name"]: tool["function"]["parameters"] for tool in tools}
    structured = [
        json.loads(line)
        for line in (DEMO / "variant-a-appendix.txt").read_text().splitlines()
        if line.startswith('{"role"')
    ]
    native = load(DEMO / "variant-b-native.json")["history"]
    replay = load(DEMO / "replay-evidence.json")
    assert structured == native == [message for run in replay for message in run["messages"]]
    assert len(native) == 47
    pending = set()
    seen = set()
    for message in native:
        if message["role"] == "tool":
            pending.remove(message["tool_call_id"])
            continue
        assert not pending
        for call in message.get("tool_calls", []):
            call_id = call["id"]
            assert call_id.startswith("call_demo") and call_id not in seen
            function = call["function"]
            params = schema[function["name"]]
            args = json.loads(function["arguments"])
            assert set(params.get("required", ())) <= args.keys() <= params["properties"].keys()
            pending.add(call_id)
            seen.add(call_id)
    assert not pending and len(seen) == 26
    for source in ROOT.rglob("*.py"):
        compile(source.read_bytes(), str(source), "exec")
    print(f"Verified {len(manifest)} hashes, {len(native)} demonstration messages, "
          f"{len(seen)} paired calls, and Python source syntax.")


if __name__ == "__main__":
    verify()
