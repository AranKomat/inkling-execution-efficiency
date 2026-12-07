"""Score alternate native tool arguments that preserve the reviewed action."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import math

import tinker
from tml_renderers import chat

from evaluate import HEADER, R, STOP, force, native, token_ids
from train import HERE, MODEL, data, load, save


def equivalent_arguments(calls):
    updated = deepcopy(calls)
    changes = []
    for c in updated[1:]:
        f = c["function"]
        a = json.loads(f["arguments"])
        if f["name"] == "read" and a.get("offset", 1) == 1:
            if "offset" in a:
                del a["offset"]
                changes.append("implicit first line")
            else:
                a["offset"] = 1
                changes.append("explicit first line")
        elif f["name"] == "edit" and not a.get("replaceAll", False):
            if "replaceAll" in a:
                del a["replaceAll"]
                changes.append("implicit single replacement")
            else:
                a["replaceAll"] = False
                changes.append("explicit single replacement")
        elif f["name"] in ("glob", "grep") and a.get("path", ".") in ("", "."):
            if "path" in a:
                del a["path"]
                changes.append("implicit working directory")
            else:
                a["path"] = "."
                changes.append("explicit working directory")
        f["arguments"] = json.dumps(a, separators=(",", ":"), ensure_ascii=False)
    return updated, changes


def build(row, boundary):
    req, history, prefix, parser = native(row)
    calls, changes = equivalent_arguments(row["reviewed_target"])
    if not changes:
        return None
    suffix = row["input_ids"][len(prefix):]
    messages = parser.parse_tokens(suffix)
    msg = {"role": "assistant", "content": None, "tool_calls": calls}
    thinking = [m.content.text for m in messages if isinstance(m.content, chat.Thinking)]
    if thinking:
        assert len(thinking) == 1
        msg["reasoning_content"] = thinking[0]
    example = R.render_for_sft(chat.MessageList.from_openai_chat_dicts(history + [msg], tools=req["tools"]))[-1]
    ids = token_ids(example.input_token_spans)
    assert ids[:boundary] == row["input_ids"][:boundary] and ids[boundary] == HEADER and ids[-1] == STOP
    assert ids != row["input_ids"]
    return ids, changes


def main():
    rows, training, valid = data()
    candidates = {}
    for i in training + valid:
        row = rows["A"][i]
        b = rows["B"][i]["loss_mask_from"]
        if row["input_ids"][b] != HEADER:
            continue
        alt = build(row, b)
        if alt:
            candidates[i] = (alt[0], alt[1], b)
    checkpoints = load(HERE/"checkpoints.json")
    client = tinker.ServiceClient()
    models = {"base": client.create_sampling_client(base_model=MODEL)}
    for arm, entries in checkpoints.items():
        for entry in entries:
            models[f'{arm}{entry["epoch"]}'] = client.create_sampling_client(model_path=entry["sampler"])
    samplers = {v: future.result(timeout=120) for v,future in models.items()}
    def work(pair):
        model,i = pair
        ids,changes,b = candidates[i]
        values,cache = force(samplers[model],ids[:b],ids[b:])
        original = load(HERE/"evaluation"/model/(i+".json"))["teacher_forced"]["log_p_exact_reviewed_calls_given_header"]
        new = math.fsum(values[1:-1])
        return {"id":i,"model":model,"changes":changes,"canonical_log_p_given_header":original,
                "alternate_log_p_given_header":new,"delta_nats":new-original,
                "alternate_p_final_stop":math.exp(values[-1]),"tokens":len(ids),"cached":cache}
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(work, [(v,i) for v in samplers for i in candidates]))
    save(HERE/"equivalent-argument-scores.json",results)
    print("Equivalent argument measurements:",len(results),"from",len(candidates),"distinct states",flush=True)


if __name__ == "__main__":
    main()
