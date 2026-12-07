"""Round-trip reviewed actions through the official Inkling2 renderer. No training."""
from copy import deepcopy
import gzip
from hashlib import sha256
import importlib.metadata as metadata
import json
from pathlib import Path
from statistics import median

from tml_renderers import chat, renderers

HERE=Path(__file__).resolve().parent
DATA=HERE/"data"
VERSION=metadata.version("tml-renderers")
R=renderers.Inkling2(0.7)
STOP=R.stop()
assert isinstance(STOP,list) and len(STOP)==1 and isinstance(STOP[0],int)


def read(path):
    return json.loads(path.read_text())

def token_ids(spans):
    return [t for s in spans for t in s.span.tokens]

def normalize(messages):
    native=deepcopy(messages)
    for m in native:
        if m["role"]=="assistant":
            reasoning=m.pop("reasoning",None)
            blocks=m.pop("reasoning_details",None)
            if not reasoning:
                reasoning="".join(x.get("text","") for x in blocks or [] if x.get("type")=="reasoning.text")
            if reasoning:
                if m.get("reasoning_content") and m["reasoning_content"]!=reasoning:
                    raise ValueError("Conflicting reasoning fields")
                m["reasoning_content"]=reasoning
    return native

def render(row):
    source=HERE/row["request"]
    raw=gzip.decompress(source.read_bytes())
    d=json.loads(raw)
    assert d["reasoning"]=={"effort":"medium"}
    prefix=normalize(d["messages"])
    actions=row["gpt_target"]["actions"]
    out={"role":"assistant","content":None,"tool_calls":[
        {"id":f"reviewed_{i}","type":"function","function":{"name":a["name"],
          "arguments":json.dumps(a["args"],ensure_ascii=False,separators=(",",":"))}} for i,a in enumerate(actions)]}
    native=chat.MessageList.from_openai_chat_dicts(prefix,tools=d["tools"])
    p,parser=R.render_for_completion(native)
    pids=token_ids(p)
    s=R.render_for_sft(chat.MessageList.from_openai_chat_dicts(prefix+[out],tools=d["tools"]))[-1]
    ids=token_ids(s.input_token_spans)
    assert ids[:len(pids)]==pids,"Prefix drift"
    suffix=ids[len(pids):]
    assert suffix[-1] in STOP and sum(x in STOP for x in suffix)==1,"Premature/absent assistant stop"
    weight=s.per_token_loss_weight_unshifted
    assert len(ids)==len(weight)
    # Mask every historical token, including prior tool calls and reasoning.
    assert all(x>0 for x in weight[len(pids):]),"Native assistant suffix contains unsupervised tokens"
    mask=[0.0]*len(pids)+[1.0]*len(suffix)
    parsed=parser.parse_tokens(suffix).messages
    invocations=[m.content for m in parsed if isinstance(m.content,chat.InvokeTool)]
    reconstructed=[{"name":v.name,"args":{a.name:json.loads(a.value) for a in v.args}} for v in invocations]
    assert reconstructed==actions,"Native tool round-trip mismatch"
    assert isinstance(parsed[-1].content,chat.ModelEndSampling)
    provider=read(source.parent/"meta.json")["usage"]["prompt_tokens"]
    result={"task":row["task"],"split":row["split"],"kind":row["kind"],"source_request":row["request"],
            "wire_sha256":sha256(raw).hexdigest(),"native_renderer":"Inkling2","renderer_version":VERSION,
            "effort":0.7,"training_prompt_tokens":len(pids),"provider_reported_prompt_tokens":provider,
            "supervised_suffix_tokens":len(suffix),"stop_token":STOP[0],"call_count":len(actions),
            "tool_calls":out["tool_calls"],"token_ids":ids,"loss_weight_unshifted":mask}
    return result

def main():
    best={}
    for pattern in ("*/review-*/validation.json","*/alternative-*/validation.json",
                    "*/adjudication-*/validation.json","*/later-review-*/validation.json"):
        for path in sorted(DATA.glob(pattern)):
            d=read(path)
            if d["validation"]["verified"]:
                best[(d["task"],d["turn"])]=d
    train={d["task"] for d in best.values() if d["split"]=="train"}
    validation={d["task"] for d in best.values() if d["split"]=="validation"}
    assert train.isdisjoint(validation)
    cases=[render(d) for d in best.values()]
    with (DATA/"verified-tokens.jsonl").open("w") as f:
        for r in cases:
            print(json.dumps(r,separators=(",",":")),file=f)
    report=[]
    for case in cases:
        report.append({k:v for k,v in case.items() if k not in ("token_ids","loss_weight_unshifted","tool_calls")})
    (DATA/"renderer-report.json").write_text(json.dumps(report,indent=2)+"\n")
    pct=sorted(c["training_prompt_tokens"] for c in cases)
    print("Native-rendered and round-tripped",len(cases),"examples. Prefix min/median/max",min(pct),median(pct),max(pct))
    for r in report:
        print(r["task"],r["kind"],r["training_prompt_tokens"],r["provider_reported_prompt_tokens"],
              r["supervised_suffix_tokens"],r["call_count"])

if __name__=="__main__":
    main()
