"""Measure teacher-forced and free-sampled actions using only Tinker inference clients."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
from time import perf_counter

import tinker
from tml_renderers import chat, renderers

from train import BOUNDARY, DISTILL, END, HEADER, HERE, INVOKE, MODEL, PILOT, STOP, data, load, save

sys.path.insert(0, str(DISTILL/"pilot"))
from render_targets import normalize, token_ids

R = renderers.Inkling2(.7)
THINKING = 200008
N_SAMPLES = 2
MAX_OUTPUT = 4096
TEMPERATURE = .7
V3 = Path(load(DISTILL/"continuation/frozen-candidates.json")["files"][0]["path"]).read_text()


def native(row):
    req=json.loads(gzip.decompress((PILOT/row["original_request"]).read_bytes()))
    assert req["reasoning"]["effort"]=="medium"
    system=req["messages"][0]
    system_text=system["content"]
    if not isinstance(system_text,str):
        system_text=system_text[0]["text"]
    assert system_text.endswith("\n\n"+V3) or system_text.endswith(V3)
    normalized=normalize(req["messages"])
    inp,parser=R.render_for_completion(chat.MessageList.from_openai_chat_dicts(normalized,tools=req["tools"]))
    prefix=token_ids(inp)
    assert len(prefix)==row["history_tokens"] and row["input_ids"][:len(prefix)]==prefix
    return req,normalized,prefix,parser


def force(client, prefix, extra):
    tokens = prefix + extra
    out = client.sample(
        tinker.ModelInput.from_ints(tokens), num_samples=1,
        sampling_params=tinker.types.SamplingParams(max_tokens=1),
        include_prompt_logprobs=True, prompt_logprobs_last_n=len(extra),
    ).result(timeout=180)
    values=out.prompt_logprobs[-len(extra):]
    assert len(values)==len(extra) and all(x is not None and math.isfinite(x) for x in values)
    return list(values),getattr(out,"prompt_cache_hit_tokens",None)


def token_losses(ids, probs):
    groups={k:{"tokens":0,"sum_nll":0.0} for k in ("boundary","stop","header","other_boundary","ordinary")}
    for t,p in zip(ids,probs,strict=True):
        names=["ordinary"] if t not in BOUNDARY else [
            "boundary","stop" if t==STOP else "header" if t==HEADER else "other_boundary"]
        for key in names:
            g=groups[key]
            g["tokens"]+=1
            g["sum_nll"]-=p
    return groups


def alternative(row, req, normalized, parser, current):
    """Reverse JSON keys only in subsequent calls. This leaves action semantics unchanged."""
    if current[-1]==STOP and len(row["reviewed_target"])==1:
        return None
    calls = deepcopy(row["reviewed_target"])
    for c in calls[1:]:
        a=json.loads(c["function"]["arguments"],object_pairs_hook=dict)
        c["function"]["arguments"]=json.dumps(dict(reversed(list(a.items()))),ensure_ascii=False,separators=(",",":"))
    parsed=parser.parse_tokens(current)
    msg={"role":"assistant","content":None,"tool_calls":calls}
    thought=[m.content.text for m in parsed if isinstance(m.content,chat.Thinking)]
    if thought:
        assert len(thought)==1
        msg["reasoning_content"]=thought[0]
    sample=R.render_for_sft(chat.MessageList.from_openai_chat_dicts(normalized+[msg],tools=req["tools"]))[-1]
    return token_ids(sample.input_token_spans)


def parse_sample(parser, seq):
    original=list(seq.tokens)
    tokens=original[:]
    terminal_synthesized=False
    if seq.stop_reason=="stop" and (not tokens or tokens[-1]!=STOP):
        tokens=tokens+[STOP]
        terminal_synthesized=True
    reason=0
    thinking=False
    for t in original:
        if thinking and t==END:
            thinking=False
        elif thinking:
            reason+=1
        elif t==THINKING:
            thinking=True
    calls=[]; visible=[]; thoughts=[]
    error=None
    if seq.stop_reason!="stop":
        error="output limit reached"
    try:
        parsed=parser.parse_tokens(tokens)
        for m in parsed:
            c=m.content
            if isinstance(c,chat.InvokeTool):
                calls.append({"name":c.name,"arguments":{a.name:json.loads(a.value) for a in c.args}})
            elif isinstance(c,chat.Thinking):
                thoughts.append(c.text)
            elif isinstance(c,chat.Text):
                visible.append(c.text)
    except (ValueError,RuntimeError,AttributeError,TypeError) as exc:
        error=type(exc).__name__+": "+str(exc)[:300]
    return {"calls":calls,"response":"\n".join(visible),"reasoning_text":"\n".join(thoughts),
            "reasoning_tokens":reason,"other_tokens":len(original)-reason,"stop_reason":seq.stop_reason,
            "error":error,"sample_tokens":original,"parser_appended_stop":terminal_synthesized}


def free_request(client, row, prefix, index):
    seed=int(sha256(row["id"].encode()).hexdigest()[:7],16)+104729*index
    return client.sample(
        prompt=tinker.ModelInput.from_ints(prefix),num_samples=1,
        sampling_params=tinker.types.SamplingParams(max_tokens=MAX_OUTPUT,temperature=TEMPERATURE,top_p=1,top_k=-1,
                                                     seed=seed,stop=[STOP]),
    )


def measure(client, row, focus, variant):
    req, normalized, prefix, parser=native(row)
    ids=row["input_ids"]
    b=focus["loss_mask_from"]
    suffix_start=row["loss_mask_from"]
    observed_gate=ids[b]
    alternative_gate=STOP if observed_gate==HEADER else HEADER
    begin=perf_counter()
    outputs=[free_request(client,row,prefix,i) for i in range(N_SAMPLES)]
    scored, cache=force(client,ids[:suffix_start],ids[suffix_start:])
    other, cache_other=force(client,ids[:b],[alternative_gate])
    gate={observed_gate:scored[b-suffix_start],alternative_gate:other[0]}
    extra=scored[b-suffix_start:-1] if observed_gate==HEADER else []
    teacher={"gold_next_token":observed_gate,"log_p_stop":gate[STOP],"log_p_header":gate[HEADER],
             "p_stop":math.exp(gate[STOP]),"p_header":math.exp(gate[HEADER]),
             "log_p_exact_reviewed_suffix_given_first_call":math.fsum(extra) if extra else None,
             "log_p_exact_reviewed_calls_given_header":math.fsum(extra[1:]) if extra else None,
             "log_p_stop_after_batch":scored[-1],"p_stop_after_batch":math.exp(scored[-1]),
             "all_action_suffix_losses":token_losses(ids[suffix_start:],scored),
             "continuation_focused_losses":token_losses(ids[b:],scored[b-suffix_start:]),
             "teacher_forced_suffix_logprobs":scored,"alternative_gate_cached":cache_other,
             "full_score_prompt_cached":cache}
    alt=alternative(row,req,normalized,parser,ids[len(prefix):]) if extra else None
    if alt is not None:
        assert alt[:b]==ids[:b] and alt[b]==HEADER and alt[-1]==STOP
        if alt[b:] != ids[b:]:
            alt_scores, alt_cache=force(client,ids[:b],alt[b:])
            teacher["equivalent_json_alternative"]={"log_p_suffix_given_first":math.fsum(alt_scores[:-1]),
                "log_p_calls_given_header":math.fsum(alt_scores[1:-1]),"p_final_stop":math.exp(alt_scores[-1]),"cached":alt_cache}
    free=[output.result(timeout=180) for output in outputs]
    return {"id":row["id"],"model":variant,"split":row["split"],"kind":row["kind"],"teacher_forced":teacher,
            "free":[parse_sample(parser,value.sequences[0]) for value in free],"free_seed_protocol":"per-draw",
            "prefill_tokens":len(prefix),"teacher_prompt_tokens":len(ids)+b+1,
            "free_prompt_cached":[getattr(value,"prompt_cache_hit_tokens",None) for value in free],
            "elapsed":perf_counter()-begin}


def evaluate(v, workers):
    rows,train_ids,valid_ids=data()
    output=HERE/"evaluation"/v
    output.mkdir(parents=True,exist_ok=True)
    if v=="base":
        client=tinker.ServiceClient().create_sampling_client(base_model=MODEL).result(timeout=120)
    else:
        source=load(HERE/f"arm-{v[0]}"/"checkpoints.json")
        epoch=int(v[-1])
        match=next(x for x in source if x["epoch"]==epoch)
        client=tinker.ServiceClient().create_sampling_client(model_path=match["sampler"]).result(timeout=180)
        save(output/"checkpoint.json",match)
    def one(i):
        path=output/(i+".json")
        if not path.exists():
            save(path,measure(client,rows["A"][i],rows["B"][i],v))
        else:
            previous=load(path)
            if previous.get("free_seed_protocol")!="per-draw":
                _,_,prefix,parser=native(rows["A"][i])
                result=free_request(client,rows["A"][i],prefix,1).result(timeout=180)
                previous["legacy_same_seed_duplicate"]=previous["free"][1]["sample_tokens"]
                previous["free"][1]=parse_sample(parser,result.sequences[0])
                previous["free_prompt_cached"]=[previous["free_prompt_cached"],getattr(result,"prompt_cache_hit_tokens",None)]
                previous["free_seed_protocol"]="per-draw"
                save(path,previous)
        print(v,i,flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one,train_ids+valid_ids))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("model",choices=["base","A1","A2","B1","B2"])
    p.add_argument("--workers",type=int,default=5)
    ns=p.parse_args()
    evaluate(ns.model,ns.workers)
