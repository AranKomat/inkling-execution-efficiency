"""Build both prompt variants and validate their local Inkling serialization."""
from copy import deepcopy
from hashlib import sha256
import gzip
from importlib import metadata
from itertools import permutations
import json
from math import factorial
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from fixtures import FIXTURES
from replay import HERE, ROOT, NOTE, compact, tool_schema

sys.path.insert(0, str(HERE.parent / "pilot"))
from render_targets import normalize, token_ids
from tml_renderers import chat, renderers

PREFIXES = ROOT / "inkling-audit/next-action-v3.1/prefixes"
V3 = ROOT / "product-surface/outputs/deepswe-opencode-prompt-v3-20261206/staging/stage/efficient-agent-execution.txt"
RENDERER = renderers.Inkling2(0.7)
STOP = RENDERER.stop()[0]
HEADINGS = (
    "Slate Routes | Four known retrieval targets",
    "Handoff Clock | Public helper, caller and export",
    "Preview Store | Edit the understood backend while investigating SQLite",
    "Tide Ingest | Discover the production driver before opening it",
)
RATIONALES = (
    "The symbol map establishes four useful files. The follow-up compares the CLI, loader, formatter and test together. This applies the True Myth read pattern to the same missed opportunity as the serial Textual reads.",
    "Prior reads expose the parser definition area, CLI call site and public export. Three disjoint edits address them together and the first package-level check follows their acknowledgements. This mirrors the True Myth edit batch and the fragmentation seen in cattrs integration.",
    "The initial symbol search yields four useful files, and the assistant reads all four together. That batch establishes the interface and memory edit anchors and reveals which production adapter and migration to read next. The two independent edits can proceed while those two newly identified files are read.",
    "The worktree contains competing production and preview implementations. The search reveals which entry point production selects, following the discovery-then-read pattern in Textual.",
)


def wire_prefix(id_):
    with gzip.open(PREFIXES / f"{id_}.v3.json.gz", "rt") as source:
        return json.load(source)


def system_text(message):
    content = message["content"]
    return content if isinstance(content, str) else "".join(part["text"] for part in content)


def compose(payload, mode, demo_messages, structured_appendix):
    """Apply only to the outbound context. Preserve all active non-system messages."""
    response = deepcopy(payload)
    messages = response["messages"]
    leading = next(i for i, m in enumerate(messages) if m["role"] != "system")
    if not leading or messages[leading]["role"] != "user":
        raise ValueError("Expected leading system messages followed by the active user task")
    if mode == "a":
        addition = structured_appendix
    elif mode == "b":
        addition = NOTE
        original_ids = {c["id"] for m in messages[leading:] for c in m.get("tool_calls", [])}
        historical_ids = {c["id"] for m in demo_messages for c in m.get("tool_calls", [])}
        if original_ids & historical_ids:
            raise ValueError("Demo and live call identifiers overlap")
        messages[leading:leading] = deepcopy(demo_messages)
    else:
        raise ValueError("Expected mode a or b")
    system = messages[leading - 1]
    if isinstance(system["content"], str):
        system["content"] += "\n\n" + addition
    else:
        assert system["content"][-1]["type"] == "text"
        system["content"][-1]["text"] += "\n\n" + addition
    return response


def rendered(messages, tools):
    data = chat.MessageList.from_openai_chat_dicts(normalize(messages), tools=tools)
    return RENDERER.render_for_completion(data)


def recovered_calls(message):
    return [(call["function"]["name"], json.loads(call["function"]["arguments"])) for call in message["tool_calls"]]


def validate_native(system, examples, tools):
    accumulated = [system]
    boundary_rows = []
    for example in examples:
        pending = set()
        rows = []
        for message in example["messages"]:
            if message.get("tool_calls"):
                assert not pending
                prefix, parser = rendered(accumulated, tools)
                prefix_ids = token_ids(prefix)
                sample = RENDERER.render_for_sft(chat.MessageList.from_openai_chat_dicts(
                    normalize(accumulated + [message]), tools=tools))[-1]
                all_ids = token_ids(sample.input_token_spans)
                assert all_ids[:len(prefix_ids)] == prefix_ids
                suffix = all_ids[len(prefix_ids):]
                parsed = parser.parse_tokens(suffix).messages
                original = recovered_calls(message)
                assert [(m.content.name, {arg.name: json.loads(arg.value) for arg in m.content.args})
                        for m in parsed[:-1] if isinstance(m.content, chat.InvokeTool)] == original
                assert len(parsed) == len(original) + 1 and isinstance(parsed[-1].content, chat.ModelEndSampling)
                assert suffix.count(STOP) == 1 and suffix[-1] == STOP == 200006
                specials = [{"offset": idx, "id": token, "name": name}
                            for idx, token in enumerate(suffix) if (name := RENDERER.tokenizer.decode_special(token))]
                assert [x["id"] for x in specials] == [200001, 200049, 200010] * len(original) + [200006]
                boundaries = [suffix[x["offset"]:x["offset"] + 2] for x in specials if x["id"] == 200010]
                assert boundaries == [[200010, 200001]] * (len(original) - 1) + [[200010, 200006]]
                rows.append({"tool_names": [n for n, _ in original], "assistant_suffix_tokens": len(suffix),
                             "special_tokens": specials, "continuation_or_stop_ids": boundaries})
                pending = {c["id"] for c in message["tool_calls"]}
            elif message["role"] == "tool":
                pending.remove(message["tool_call_id"])
            else:
                assert not pending
            accumulated.append(message)
        assert not pending
        boundary_rows.append({"name": example["name"], "focus_step": example["focus_step"], "assistants": rows})
    return boundary_rows


def validate_dependencies(examples):
    rows = []
    for fixture, observed in zip(FIXTURES, examples, strict=True):
        focus = fixture["focus"]
        instructions = fixture["turns"][focus]
        state = dict(fixture["files"])
        # Expected file mutations are checked against the genuine replay separately.
        for prior in fixture["turns"][:focus]:
            assert not any(tool == "edit" for tool, _ in prior)
        reads = {a["filePath"] for tool, a in instructions if tool == "read"}
        writes = [a["filePath"] for tool, a in instructions if tool == "edit"]
        searches = {
            a["command"].rsplit(" -- ", 1)[1]
            for tool, a in instructions if tool == "bash" and " -- " in a["command"] and writes
        }
        assert len(writes) == len(set(writes)) and not ((reads | searches) & set(writes))
        focus_message = [
            i for i, m in enumerate(observed["messages"]) if m.get("tool_calls")
        ][focus]
        visible = "\n".join(m["content"] for m in observed["messages"][:focus_message]
                            if m["role"] in ("user", "tool"))
        assert all(path in visible or (path.endswith(".py") and path[:-3].replace("/", ".") in visible)
                   for path in reads | searches | set(writes))
        edit_preconditions = {}
        reachable_effects = set()
        for order in permutations(instructions):
            current = dict(state)
            for tool, a in order:
                if tool == "edit":
                    path, old, new = a["filePath"], a["oldString"], a["newString"]
                    assert current[path].count(old) == 1
                    edit_preconditions[path] = True
                    current[path] = current[path].replace(old, new, 1)
                elif tool == "read":
                    assert current[a["filePath"]] == state[a["filePath"]]
            reachable_effects.add(tuple(sorted(current.items())))
        assert len(reachable_effects) == 1
        # Any post-edit integrated test follows its writer and must be red on the input fixture.
        before, after = (observed["replay"][name] for name in ("test_before", "test_after"))
        if fixture["test"]:
            assert before["exit_code"] != 0 and after["exit_code"] == 0
            final_action = fixture["turns"][-2]
            assert final_action == [("bash", {"command": fixture["test"], "workdir": "."})]
        rows.append({"name": fixture["name"], "focus_read_paths": sorted(reads),
                     "focus_search_paths": sorted(searches), "focus_write_paths": sorted(writes),
                     "unique_edit_anchors": edit_preconditions,
                     "simulated_focus_orders": factorial(len(instructions)),
                     "same_worktree_and_read_inputs_for_all_focus_orders": True,
                     "integrated_check_early_exit": before["exit_code"] if before else None,
                     "integrated_check_post_edit_exit": after["exit_code"] if after else None,
                     "test_exit_when_one_edit_is_omitted": observed["replay"]["test_exit_when_one_edit_is_omitted"]})
    preview = examples[2]["messages"]
    first_result = preview[2]["content"]
    first_known = {line.split(":", 1)[0] for line in first_result.splitlines()
                   if re.match(r"[^:]+:\d+:", line)}
    initial_reads = {a["filePath"].split("/examples/preview-store/", 1)[1]
                     for n, a in recovered_calls(preview[3]) if n == "read"}
    assert first_known == initial_reads
    registry = next(m["content"] for m in preview if m.get("tool_call_id") == "call_demo3_2_3")
    backend_module = re.search(r'factory = "([^:]+):', registry)[1]
    bootstrap = re.search(r'bootstrap = "([^"]+)"', registry)[1]
    discovered = {backend_module.replace(".", "/") + ".py", bootstrap}
    assert not initial_reads & discovered
    assert not any(path in first_result or backend_module in first_result for path in discovered)
    assert discovered == set(rows[2]["focus_read_paths"])
    rows[2]["initial_search_paths_all_read_in_next_batch"] = sorted(first_known)
    rows[2]["new_targets_resolved_by_registry"] = sorted(discovered)
    # Tide's single initial search must lead to different next reads if production selects another driver.
    tide = FIXTURES[-1]
    captured = examples[-1]["messages"]
    assert "stream_import" not in str(captured[:2])
    command = tide["turns"][0][0][1]["command"]
    def selected(text):
        match = re.search(r'^deploy/production\.toml-\d+-module = "([^"]+)"$', text, re.M)
        assert match, text
        return match[1].replace(".", "/") + ".py"
    observed_driver = selected(captured[2]["content"])
    assert observed_driver == tide["turns"][1][0][1]["filePath"]
    with tempfile.TemporaryDirectory(prefix="demo-branch-selection-") as tmp:
        root = Path(tmp)
        for p, text in tide["files"].items():
            path = root / p
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text(text.replace("drivers.stream_import", "drivers.fixture_import")
                            if p == "deploy/production.toml" else text)
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        subprocess.run(["git", "add", "."], cwd=root, check=True)
        alternate = selected(subprocess.check_output(command, shell=True, cwd=root, text=True))
    assert alternate == "tide_ingest/drivers/fixture_import.py" and alternate != observed_driver
    rows[-1]["production_driver_from_replay_search"] = observed_driver
    rows[-1]["production_driver_from_counterfactual_search"] = alternate
    return rows


def author_artifacts(examples):
    flattened = [m for e in examples for m in e["messages"]]
    appendix = NOTE + "\n\n" + "\n\n".join(
        f"### Demonstration {i}: {heading.split(' | ', 1)[0]}\n\n" + "```jsonl\n"
        + "\n".join(compact(message) for message in e["messages"]) + "\n```"
        for i, (heading, e) in enumerate(zip(HEADINGS, examples, strict=True), 1)
    )
    assert [json.loads(line) for block in re.findall(r"```jsonl\n(.*?)\n```", appendix, re.S)
            for line in block.splitlines()] == flattened
    assert "<|" not in appendix
    b = {"system_appendix": NOTE, "history": flattened, "insert_before": "first active user message"}
    (HERE / "variant-b-native.json").write_text(json.dumps(b, ensure_ascii=False, indent=2) + "\n")
    control = wire_prefix("textual-im-004")
    base = system_text(control["messages"][0])
    v3 = V3.read_bytes()
    assert base.encode().endswith(b"\n\n" + v3)
    (HERE / "variant-a-system.txt").write_text(base + "\n\n" + appendix + "\n")
    (HERE / "variant-a-appendix.txt").write_text(appendix)
    readable = [
        "# Four replayed OpenCode demonstrations",
        "The assistant decisions and final answers were authored for these fixtures. OpenCode 1.19.6 executed the shown operations against separate local repositories and returned the tool output below. Local checkout roots are displayed as `/examples/<repository>`. Call IDs use a fixture namespace.",
    ]
    for i, (e, heading, why) in enumerate(zip(examples, HEADINGS, RATIONALES, strict=True), 1):
        readable += [f"## {i}. {heading}", why]
        next_call = 0
        call_names = {}
        for message in e["messages"]:
            if message["role"] == "user":
                readable += ["### User request", message["content"]]
            elif message.get("tool_calls"):
                calls = message["tool_calls"]
                call_names.update({c["id"]: c["function"]["name"] for c in calls})
                extra = " · decision showcased" if next_call == e["focus_step"] else ""
                readable += [f"### Assistant · {len(calls)} {'call' if len(calls) == 1 else 'calls'} in one response{extra}",
                             "```json\n" + json.dumps(calls, ensure_ascii=False, indent=2) + "\n```"]
                next_call += 1
            elif message["role"] == "tool":
                cid = message["tool_call_id"]
                readable += [f"**{call_names[cid]} result · `{cid}`**", "```text\n" + message["content"].rstrip() + "\n```"]
            else:
                readable += ["### Assistant reply", message["content"]]
    (HERE / "demonstrations.md").write_text("\n\n".join(readable) + "\n")
    return appendix, flattened, sha256(v3).hexdigest()


def main():
    examples = json.loads((HERE / "replay-evidence.json").read_text())
    appendix, flattened, frozen_hash = author_artifacts(examples)
    rows = []
    for prefix in ("textual-im-004", "narwhals-im-112"):
        control = wire_prefix(prefix)
        tools = control["tools"]
        assert tools == tool_schema()
        prompts = [control] + [compose(control, mode, flattened, appendix) for mode in "ab"]
        sizes = [len(token_ids(rendered(p["messages"], tools)[0])) for p in prompts]
        assert prompts[1]["messages"][1:] == control["messages"][1:]
        assert prompts[2]["messages"][1:1 + len(flattened)] == flattened
        assert prompts[2]["messages"][1 + len(flattened):] == control["messages"][1:]
        assert all({k: v for k, v in p.items() if k != "messages"}
                   == {k: v for k, v in control.items() if k != "messages"} for p in prompts)
        rows.append({"prefix": prefix, "V3": sizes[0], "A": sizes[1], "B": sizes[2],
                     "A_added": sizes[1] - sizes[0], "B_added": sizes[2] - sizes[0],
                     "A_request_bytes_added": len(compact(prompts[1]).encode()) - len(compact(control).encode()),
                     "B_request_bytes_added": len(compact(prompts[2]).encode()) - len(compact(control).encode())})
    # Validate one exact full demonstration history with the native lead-in.
    example_system = compose(wire_prefix("textual-im-004"), "b", flattened, appendix)["messages"][0]
    result = {
        "renderer": {"name": "Inkling2", "package_version": metadata.version("tml-renderers"), "effort": 0.7},
        "frozen_v3_sha256": frozen_hash,
        "pinned_tool_schema_sha256": sha256(compact(tool_schema()).encode()).hexdigest(),
        "messages_injected_for_b": len(flattened),
        "counted_example_prefixes": rows,
        "serialization_checks": validate_native(example_system, examples, tool_schema()),
        "dependency_checks": validate_dependencies(examples),
    }
    (HERE / "validation.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    print(rows)


if __name__ == "__main__":
    main()
