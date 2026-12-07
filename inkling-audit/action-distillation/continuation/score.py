"""Render exact captured action prefixes and score suffix tokens with base Inkling via Tinker."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import gzip
from hashlib import sha256
from importlib import metadata
import json
import math
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent.parent
FEW = HERE.parent / "few-shot"
sys.path[:0] = [str(AUDIT / "next-action-v3.1"), str(FEW), str(HERE.parent / "pilot")]
from archive_source import archived
from build import compose, V3
from render_targets import normalize, token_ids
from tml_renderers import chat, renderers

SCHEMA = "thinkingmachines/Inkling-2-Small"
STOP = 200006
HEADER = 200001
END = 200010


def load(path):
    return json.loads(path.read_text())


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def shape(call):
    f = call["function"]
    return f["name"], json.loads(f["arguments"])


def append_call(unit, i):
    return {"id": f"reviewed-cont-{i}", "type": "function",
            "function": {"name": unit["function"], "arguments": json.dumps(unit["arguments"], separators=(",", ":"), ensure_ascii=False)}}


def assistant_for(message, calls):
    keep = {k: deepcopy(message[k]) for k in ("role", "content", "reasoning", "reasoning_content", "reasoning_details") if k in message}
    keep["tool_calls"] = calls
    return keep


def rendered(renderer, state, message):
    prompt, parser = renderer.render_for_completion(chat.MessageList.from_openai_chat_dicts(
        normalize(state["messages"]), tools=state["tools"]))
    input_ids = token_ids(prompt)
    sample = renderer.render_for_sft(chat.MessageList.from_openai_chat_dicts(
        normalize(state["messages"] + [message]), tools=state["tools"]))[-1]
    ids = token_ids(sample.input_token_spans)
    assert ids[:len(input_ids)] == input_ids
    response = ids[len(input_ids):]
    assert response[-2:] == [END, STOP] and response.count(STOP) == 1
    parsed = parser.parse_tokens(response).messages
    calls = [(m.content.name, {a.name: json.loads(a.value) for a in m.content.args})
             for m in parsed if isinstance(m.content, chat.InvokeTool)]
    assert calls == list(map(shape, message["tool_calls"]))
    return input_ids, response


def inputs():
    targets = {c["case"]: c for c in load(AUDIT/"next-action-v3.1/reviewed-targets.json")}
    b = load(FEW/"variant-b-native.json")["history"]
    a = (FEW/"variant-a-appendix.txt").read_text()
    choices = [
        ("textual", 4, "independent retrieval", [1], "The listing named both widgets before the first read."),
        ("cattrs", 9, "independent retrieval", [1, 2], "The three source paths appeared in the earlier listing."),
        ("textual", 116, "coherent integration", "recorded", "Both edits affect different widget files. The recorded response already continued."),
        ("true", 33, "heterogeneous work", [1, 2], "Maybe and Result anchors had been read, while the Task iterator anchor required search."),
        ("textual", 35, "necessary sequential decision", [], "The search return exposed tests/test_textlog.py for the first time."),
    ]
    stats = []
    data = []
    for task, req, category, indices, evidence in choices:
        case = f"{task}-im-{req:03}"
        wire, path, raw = archived(task,"im",req,"request")
        output, out_path, out_raw = archived(task,"im",req,"response")
        message = output["choices"][0]["message"]
        first = message["tool_calls"][:1]
        tail = message["tool_calls"][1:] if indices == "recorded" else [
            append_call(targets[case]["reviewed_target"][j], i) for i,j in enumerate(indices or [],1)]
        variants = {"original-max": (wire,.99)}
        base = deepcopy(wire)
        system = base["messages"][0]
        if isinstance(system["content"],str):
            system["content"] += "\n\n" + V3.read_text()
        else:
            system["content"][0]["text"] += "\n\n" + V3.read_text()
        base["reasoning"]["effort"] = "medium"
        variants["v3"] = (base,.7)
        variants.update({v:(compose(base,v,b,a),.7) for v in ("a","b")})
        for variant,(state,effort) in variants.items():
            renderer = renderers.Inkling2(effort)
            ids, original = rendered(renderer,state,assistant_for(message,message["tool_calls"]))
            first_ids, one = rendered(renderer,state,assistant_for(message,first))
            assert ids == first_ids and original[:len(one)-1] == one[:-1]
            target_ids, target = rendered(renderer,state,assistant_for(message,first+tail))
            assert target_ids == ids and target[:len(one)-1] == one[:-1]
            suffix = target[len(one)-1:]
            assert suffix[0] == (HEADER if tail else STOP)
            prefix = ids+one[:-1]
            name = case+"::"+variant
            stats.append({"id": name, "category":category, "evidence":evidence,"first":shape(first[0]),
                          "additional_calls":[shape(t) for t in tail], "original_next":original[len(one)-1],
                          "prefix_tokens_after_first_call":len(prefix),"history_tokens":len(ids),
                          "conditioned_on_original_reasoning":bool(message.get("reasoning") or message.get("reasoning_content")),
                          "original_provider_prompt_tokens":output["usage"].get("prompt_tokens"),
                          "source_request":str(path),"source_response":str(out_path),
                          "request_sha256":sha256(raw).hexdigest(),"response_sha256":sha256(out_raw).hexdigest()})
            data.append({"id":name,"prefix":prefix,"continuation_including_stop":suffix if tail else []})
    dump(HERE/"rendering-audit.json",stats)
    (HERE/"scoring-inputs.json.gz").write_bytes(gzip.compress(json.dumps(data,separators=(",",":")).encode(),mtime=0))
    return data


def score(data, destination=HERE/"scored.json"):
    import tinker
    sampler = tinker.ServiceClient().create_sampling_client(base_model=SCHEMA).result()
    assert sampler.get_base_model() == SCHEMA
    def force(prompt, suffix):
        value = tinker.types.ModelInput.from_ints(prompt+suffix)
        terms = sampler.compute_logprobs(value,prompt_logprobs_last_n=len(suffix)).result(timeout=120)[-len(suffix):]
        if any(t is None for t in terms):
            raise RuntimeError("Tinker omitted requested suffix scores")
        return terms
    def one(item):
        prefix = item["prefix"]
        suffix = item["continuation_including_stop"]
        stop = force(prefix,[STOP])[0]
        seq = force(prefix,suffix or [HEADER])
        parts = {"stop_after_first":stop,"next_model_header":seq[0]}
        if suffix:
            parts.update({"exact_additional_calls_without_stop":sum(seq[:-1]),
                          "exact_additional_calls_given_header":sum(seq[1:-1]),
                          "stop_after_complete_batch":seq[-1]})
        return {"id":item["id"],"log_p":parts,"p":{k:math.exp(v) for k,v in parts.items()},
                "target_token_logprobs":seq}
    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(one,data))
    dump(destination,results)
    if destination == HERE/"scored.json":
        dump(HERE/"provider-status.json",{"status":"scored","base_model":SCHEMA,
             "states":len(results),"interface":"compute_logprobs(prompt, prompt_logprobs_last_n=...)",
             "training_started":False})


if __name__ == "__main__":
    items = inputs()
    print(f"Verified {len(items)} native boundaries with tml-renderers {metadata.version('tml-renderers')}.")
    if "--score" in sys.argv:
        try:
            score(items)
        except Exception as exc:
            clean = str(exc).splitlines()[0]
            if "The api_key client option must be set" not in clean:
                raise
            dump(HERE/"provider-status.json",{"status":"missing_tinker_credential","message":clean,
                  "interface":"compute_logprobs(prompt, prompt_logprobs_last_n=...)", "base_model":SCHEMA})
            print("Tinker scoring blocked by missing credentials. Native inputs are saved.")
