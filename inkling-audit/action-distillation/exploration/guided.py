"""Sample native continuations from freshly generated first calls on base Small."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
import sys
import time

import tinker
from tml_renderers import chat, renderers
from run import HERE, dump

sys.path.insert(0, str(HERE.parent / "pilot"))
from render_targets import normalize, token_ids

STOP, HEADER, END = 200006, 200001, 200010
MODEL = "thinkingmachines/Inkling-2-Small"
STATES = {
    "true-im-005": ("maybe.ts", "result.ts", "task.ts"),
    "narwhals-im-010": ("_utils.py",),
    "humanize-native-04": ("tests/test_filesize.py", "/src/humanize/filesize.py"),
    "humanize-native-11": ("filesize.py",),
}

def parse(parser, ids, keep_stop=True):
    sequence = ids if not keep_stop or (ids and ids[-1] == STOP) else ids+[STOP]
    messages = parser.parse_tokens(sequence)
    calls = [{"function": m.content.name,
              "arguments": {a.name: json.loads(a.value) for a in m.content.args}}
             for m in messages if isinstance(m.content, chat.InvokeTool)]
    thinking = [m.content.text for m in messages if isinstance(m.content, chat.Thinking)]
    return calls, thinking

def sample(client, prefix, seed, max_tokens):
    value = client.sample(
        tinker.ModelInput.from_ints(prefix), num_samples=1,
        sampling_params=tinker.types.SamplingParams(max_tokens=max_tokens, temperature=.7, seed=seed, stop=[STOP]),
    ).result(timeout=100)
    seq = value.sequences[0]
    return {"tokens": list(seq.tokens), "stop_reason": seq.stop_reason,
            "cached_input": getattr(value, "prompt_cache_hit_tokens", None), "input_count": len(prefix)}

def first_boundary(parser, seq):
    # Try only END positions at which the rendered prefix parses as exactly one tool call.
    for i, token in enumerate(seq):
        if token == END:
            try:
                calls, thinking = parse(parser, seq[:i+1])
            except (RuntimeError, ValueError, TypeError, AttributeError):
                continue
            if len(calls) == 1:
                return i+1, calls[0], thinking
    return None

def main():
    renderer = renderers.Inkling2(.7)
    for attempt in range(3):
        try:
            svc = tinker.ServiceClient().create_sampling_client(base_model=MODEL).result(timeout=75)
            break
        except tinker.BadRequestError as error:
            if attempt == 2 or "Sampling is not supported" not in str(error):
                raise
            time.sleep(attempt+1)
    assert svc.get_base_model() == MODEL
    prepared = {}
    for case, grounded in STATES.items():
        request = json.loads(gzip.decompress((HERE / "prefixes" / f"{case}-A.json.gz").read_bytes()))
        input_, parser = renderer.render_for_completion(chat.MessageList.from_openai_chat_dicts(
            normalize(request["messages"]), tools=request["tools"]))
        prepared[case] = (token_ids(input_), parser, grounded)
    def original(job):
        case, idx, i = job
        prefix, parser, grounded = prepared[case]
        value = sample(svc, prefix, 207722+idx*199+i, 2150)
        boundary = first_boundary(parser, value["tokens"])
        if boundary:
            stop, call, reasoning = boundary
            if not any(path in json.dumps(call) for path in grounded):
                boundary = None
        return {"case": case, "i": i, "sample": value, "boundary": boundary}
    with ThreadPoolExecutor(max_workers=8) as pool:
        originals = list(pool.map(original, [(case, idx, i) for idx, case in enumerate(STATES) for i in range(5)]))
    jobs = []
    used = {}
    for item in originals:
        case = item["case"]
        if item["boundary"] is None or used.get(case, 0) >= 3:
            continue
        used[case] = used.get(case, 0)+1
        jobs.append(item)
    dump(HERE / "guided-originals.json", originals)
    def continuations(job):
        case, i = job["case"], job["i"]
        source, parser, _ = prepared[case]
        end, call, reasoning = job["boundary"]
        start = job["sample"]["tokens"][:end]
        assert start[-1] == END
        p = source + start
        path = HERE / "guided" / f"{case}-{i}.json"
        if path.exists():
            return
        record = {"case": case, "source_draw": i, "source_prefix": source, "source_first_suffix": start,
                  "first_call": call, "reasoning": reasoning, "conditions": {}}
        for name, supplied in (("ordinary", []), ("forced", [HEADER])):
            observations = []
            for draw in range(3):
                generated = sample(svc, p+supplied, 61130+i*139+draw, 1536)
                new = supplied+generated["tokens"]
                try:
                    parsed, thoughts = parse(parser, start+new)
                    assert parsed[:1] == [call]
                    error = None
                except (RuntimeError, ValueError, TypeError, AssertionError, AttributeError) as exc:
                    parsed, thoughts, error = [], [], type(exc).__name__
                observations.append({**generated, "supplied": supplied, "calls": parsed, "extra_reasoning": thoughts[len(reasoning):],
                                     "parse_error": error})
            record["conditions"][name] = observations
        dump(path, record)
        print(case, i, [sum(len(x["calls"])>1 for x in obs) for obs in record["conditions"].values()], flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(continuations, jobs))
    print("guided prefixes:", used, flush=True)

if __name__ == "__main__":
    main()
