"""Compare base Small and Mini, and test native continuation interventions."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import sys
import time
from tempfile import TemporaryDirectory

import tinker
from tml_renderers import chat, renderers
from collect import HERE, TASKS, dump, load, v3, verifier
from evaluate import grade, pack, rows, seed_for, variants
from harvest import request

sys.path.insert(0,str(HERE.parent/"pilot"))
from render_targets import normalize, token_ids

SMALL="thinkingmachines/Inkling-2-Small"
MINI="thinkingmachines/Inkling-2-Mini:peft:65536:free"
STOP, HEADER, END=200006,200001,200010
RENDER=renderers.Inkling2(.7)
OUT=HERE/"native-responses"

def connect(m):
    return tinker.ServiceClient().create_sampling_client(base_model=m).result(timeout=60)

def tokens(req):
    seq=chat.MessageList.from_openai_chat_dicts(normalize(req["messages"]),tools=req["tools"])
    inp,parser=RENDER.render_for_completion(seq)
    return token_ids(inp),parser

def infer(client,seq,seed,max_output=1600):
    start=time.monotonic()
    params=tinker.types.SamplingParams(max_tokens=max_output,temperature=.7,seed=seed,stop=[STOP])
    value=client.sample(tinker.ModelInput.from_ints(seq),num_samples=1,sampling_params=params).result(timeout=100)
    result=value.sequences[0]
    return {"tokens":list(result.tokens),"stop_reason":result.stop_reason,"input":len(seq),
            "cache":getattr(value,"prompt_cache_hit_tokens",None),"seconds":time.monotonic()-start}

def parse(parser,suffix):
    complete=suffix if suffix and suffix[-1]==STOP else suffix+[STOP]
    pieces=parser.parse_tokens(complete)
    calls=[]
    reason=[]
    text=[]
    for p in pieces:
        c=p.content
        if isinstance(c,chat.InvokeTool):
            calls.append({"id":f"native-replay-{len(calls)}","type":"function","function":{
                "name":c.name,"arguments":json.dumps({a.name:json.loads(a.value) for a in c.args},ensure_ascii=False)}})
        if isinstance(c,chat.Thinking):
            reason.append(c.text)
        if isinstance(c,chat.Text):
            text.append(c.text)
    return calls,reason,text

def target_suffix(req,prefix,cs):
    message={"role":"assistant","content":None,"tool_calls":cs}
    seq=chat.MessageList.from_openai_chat_dicts(normalize(req["messages"]+[message]),tools=req["tools"])
    ids=token_ids(RENDER.render_for_sft(seq)[-1].input_token_spans)
    assert ids[:len(prefix)]==prefix and ids[-2:]==[END,STOP]
    return ids[len(prefix):-1]

def first_native(parser,suffix):
    for i,t in enumerate(suffix):
        if t!=END:
            continue
        try:
            calls,_,_=parse(parser,suffix[:i+1])
        except (RuntimeError,ValueError,TypeError,AttributeError):
            continue
        if len(calls)==1:
            return suffix[:i+1],calls
    return None

def evaluated(case,req,client,condition,draw,conditioned=None,model="small"):
    folder=OUT/case["id"]/model/condition
    file=folder/f"{draw:02}.json"
    if file.exists():
        return load(file)
    prefix,parser=tokens(req)
    supplied=conditioned or []
    result=infer(client,prefix+supplied,seed_for(case,draw),2048)
    suffix=supplied+result["tokens"]
    error=None
    try:
        calls,reason,text=parse(parser,suffix)
        grade_=grade(case,req,calls)
    except (RuntimeError,ValueError,TypeError,AttributeError) as exc:
        error=type(exc).__name__
        calls,reason,text,grade_=[],[],[],{}
    pack(file.with_suffix(".json.gz"),{"input_prefix":prefix,"supplied_native_suffix":supplied,
                                    "native_output":result["tokens"],"reasoning":reason,"assistant_text":text,
                                    "tool_calls":calls})
    data={"id":case["id"],"category":case["category"],"level":case["level"],"model":model,
          "condition":condition,"replicate":draw,"parse_error":error,"input":result["input"],
          "cached":result["cache"],"output":len(result["tokens"]),"seconds":result["seconds"],
          "stop_reason":result["stop_reason"],"supplied":len(supplied),**grade_}
    dump(file,data)
    return data

def native_single(case,model,client,count):
    req=request(case)
    prefix,_=tokens(req)
    if len(prefix)>62_000:
        print(case["id"],"context outside Mini comparison cap",len(prefix))
        return
    for i in range(1,count+1):
        evaluated(case,req,client,"ordinary",i,model=model)

def guided(case,client):
    req=request(case)
    prefix,parser=tokens(req)
    target=case["reviewed_target"]
    if len(target)<2:
        return
    expert=target_suffix(req,prefix,target)
    initial=target_suffix(req,prefix,target[:1])
    assert expert[:len(initial)]==initial and expert[len(initial)]==HEADER
    remaining=len(expert)-len(initial)
    half=initial+expert[len(initial):len(initial)+min(36,max(8,remaining//3))] if remaining>15 else None
    alternatives={"expert-first":initial,"expert-header":initial+[HEADER]}
    if half and len(half)<len(expert)-2:
        alternatives["expert-partial-second"]=half
    successful=[]
    for draw in range(1,9):
        evaluated(case,req,client,"ordinary",draw)
        raw=OUT/case["id"]/"small/ordinary"/f"{draw:02}.json.gz"
        from environment import unpack
        try:
            observed=first_native(parser,unpack(raw)["native_output"])
        except (ValueError,TypeError):
            continue
        if observed and len(successful)<3 and grade(case,req,observed[1])["first_correct"]:
            successful.append((draw,observed[0]))
    for i,(source,first) in enumerate(successful):
        for j in range(2):
            draw=100+source*5+j
            evaluated(case,req,client,"natural-first-only",draw,first)
            evaluated(case,req,client,"natural-forced-header",draw,first+[HEADER])
    for name,suffix in alternatives.items():
        for draw in range(1,9):
            evaluated(case,req,client,name,draw,suffix)
    extra=variants(case).get("E")
    if extra:
        for draw in range(1,9):
            evaluated(case,extra[0],client,"native-example",draw)
    print("Guided",case["id"],"useful sampled prefixes",len(successful),flush=True)

def episode(case,model,client):
    from environment import known_from, stage
    from recover import execute_turn
    folder=HERE/"native-episodes"/case["id"]/model
    if (folder/"outcome.json").exists():
        return
    req=request(case)
    events=[]
    with TemporaryDirectory(prefix="inkling-harvest-native-episode-") as temp:
        work=stage(case,Path(temp)/"repo")
        known_from(req,work)
        task=TASKS[case["repository"]]
        before=verifier(work.root,Path(temp).resolve(),task)
        first_pass=0 if before["passed"] else None
        for step in range(1,7):
            t,parser=tokens(req)
            if len(t)>61_500:
                break
            result=infer(client,t,seed_for(case,700+step),2048)
            try:
                calls,reason,text=parse(parser,result["tokens"])
            except (RuntimeError,ValueError,TypeError,AttributeError) as error:
                events.append({"parse_error":type(error).__name__})
                break
            for i,c in enumerate(calls):
                c["id"]=f"native-episode-{step}-{i}"
            message={"role":"assistant","content":"\n".join(text) or None,"tool_calls":calls}
            if reason:
                message["reasoning_content"]="\n".join(reason)
            effect=execute_turn(req,message,work)
            check=verifier(work.root,Path(temp).resolve(),task) if any(r["writes"] for r in effect) else None
            if check and check["passed"] and first_pass is None:
                first_pass=step
            pack(folder/f"round-{step}.json.gz",{"prefix_tokens":t,"sample":result,"message":message})
            events.append({"input":result["input"],"cached":result["cache"],"output":len(result["tokens"]),
                           "seconds":result["seconds"],"effects":effect,"verifier":check})
            if not calls:
                break
        last=verifier(work.root,Path(temp).resolve(),task)
    dump(folder/"outcome.json",{"id":case["id"],"model":model,"rounds":events,"first_passing_round":first_pass,
                                "initial_verifier":before,"final_verifier":last})
    print("Native subepisode",case["id"],model,len(events),first_pass,last["passed"],flush=True)

def main():
    p=ArgumentParser()
    p.add_argument("--matched",nargs="+",default=[])
    p.add_argument("--guided",nargs="+",default=[])
    p.add_argument("--episodes",nargs="+",default=[])
    p.add_argument("--draws",type=int,default=8)
    args=p.parse_args()
    v3()
    index={c["id"]:c for c in rows()}
    small=connect(SMALL)
    mini=connect(MINI) if args.matched or args.episodes else None
    jobs=[]
    for name in args.matched:
        for model,client in (("small",small),("mini",mini)):
            if name not in args.guided or model=="mini":
                jobs.append((native_single,(index[name],model,client,args.draws)))
    for name in args.guided:
        jobs.append((guided,(index[name],small)))
    for name in args.episodes:
        for model,client in (("small",small),("mini",mini)):
            jobs.append((episode,(index[name],model,client)))
    with ThreadPoolExecutor(max_workers=9) as pool:
        list(pool.map(lambda j:j[0](*j[1]),jobs))
    values=[load(p) for p in OUT.glob("*/*/*/*.json")]
    dump(HERE/"native-results.json",values)
    print("Native samples",len(values),flush=True)

if __name__=="__main__":
    main()
