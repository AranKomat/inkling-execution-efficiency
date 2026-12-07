"""Sample and replay held-out and development decisions without weight updates."""
from argparse import ArgumentParser
import ast
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
import re
from statistics import mean, median, pstdev
import time
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from collect import CREDENTIAL, ENDPOINT, HERE, MODELS, dump, load, load_key, v3
from environment import READ, WRITE, call, parsed, stage, known_from
from harvest import assessment, grounding, request, scope_files

DATASET=HERE/"dataset/decisions.jsonl"
OUTPUT=HERE/"next-actions"
HISTORY_LIMIT=42000
STOP=200006
HEADER=200001

def rows():
    return [json.loads(line) for line in DATASET.read_text().splitlines()]

def groups(messages):
    start=0
    while start<len(messages):
        m=messages[start]
        if m["role"]=="assistant" and m.get("tool_calls"):
            count=len(m["tool_calls"])
            results=messages[start+1:start+1+count]
            if len(results)==count and {x.get("tool_call_id") for x in results}=={x["id"] for x in m["tool_calls"]}:
                yield start,start+1+count,m,results
                start+=count
        start+=1

def split_reasoning(m):
    return bool(m.get("content") or m.get("reasoning") or m.get("reasoning_content") or m.get("reasoning_details"))

def read_only(c):
    n,a=parsed(c)
    if n in ("read","grep","glob"):
        return True
    if n!="bash":
        return False
    from environment import script_parts
    try:
        return all(words[0] in ("cat","rg","grep","sed","head","tail","wc","ls","pwd","sort") or
                   words[0]=="git" and len(words)>1 and words[1] in ("grep","ls-files","status","diff")
                   for words,_ in script_parts(a["command"]))
    except ValueError:
        return False

def variants(case):
    original=request(case)
    result={"A":(deepcopy(original),{})}
    before=original["messages"]
    exchanges=list(groups(before))
    drop=set()
    prior={}
    # Detect exact duplicate retrieval exchanges and stale to-do updates. A write
    # resets the duplicate detector because the file evidence might have changed.
    last_plan=None
    for i,j,m,out in exchanges:
        n,a=parsed(m["tool_calls"][0])
        if any(parsed(c)[0] in WRITE for c in m["tool_calls"]):
            prior.clear()
        if len(m["tool_calls"])!=1:
            continue
        if n=="todowrite":
            if last_plan is not None:
                drop.update(range(*last_plan))
            last_plan=(i,j)
        if n in {"read","grep","glob"}:
            key=(n,json.dumps(a,sort_keys=True),str(out[0].get("content")))
            if key in prior and not split_reasoning(m):
                drop.update(range(i,j))
            prior[key]=i
    if drop:
        body=deepcopy(original)
        body["messages"]=[m for i,m in enumerate(body["messages"]) if i not in drop]
        result["B"]=(body,{"removed_message_indices":sorted(drop)})
    if case["level"]>=2 and case["category"] not in ("appropriate-completion","necessary-sequential"):
        raw=load(HERE.parent/"few-shot/variant-b-native.json")
        demo=[]
        for m in raw["history"]:
            if m["role"]=="user":
                if demo:
                    break
                if "/examples/preview-store" not in str(m.get("content")):
                    continue
            if demo or (m["role"]=="user" and "/examples/preview-store" in str(m.get("content"))):
                demo.append(m)
        if demo:
            body=deepcopy(original)
            at=next(i for i,m in enumerate(body["messages"]) if m["role"]=="user")
            body["messages"][at:at]=demo
            result["E"]=(body,{"demonstration":"preview-store"})
    # Merge a contiguous pair of silent independent retrieval actions with
    # archived observations intact and no intervening or later repository writes.
    for (i,j,m,a),(k,l,n,b) in list(zip(exchanges,exchanges[1:]))[::-1]:
        if j!=k or split_reasoning(m) or split_reasoning(n) or not all(read_only(c) for c in m["tool_calls"]+n["tool_calls"]):
            continue
        if any(not read_only(c) and parsed(c)[0]!="todowrite" for x in before[l:] for c in x.get("tool_calls") or []):
            continue
        with TemporaryDirectory(prefix="inkling-matched-history-") as temp:
            w=stage(case,Path(temp)/"repo")
            txt,vis,proof=known_from({"messages":before[:i]},w)
            items=m["tool_calls"]+n["tool_calls"]
            if not all(grounding(w,c,txt,vis,proof,initial=False) for c in items):
                continue
            if len({(x['function']['name'],x['function']['arguments']) for x in items})!=len(items):
                continue
            effects=[w.apply(c) for c in items]
            if not all(e.ok and e.observation.strip() and e.observation!="No files found" for e in effects):
                continue
        combined={**m,"tool_calls":items}
        body=deepcopy(original)
        body["messages"][i:l]=[combined,*a,*b]
        result["D"]=(body,{"combined_message_ranges":[[i,j],[k,l]],"observations_retained":len(a)+len(b)})
        break
    # Reverse control. Start from an actual efficient history and change only
    # the turn grouping. Keep all original observations and call identities.
    for i,j,m,replies in reversed(exchanges):
        calls=m["tool_calls"]
        if len(calls)<2 or split_reasoning(m) or not all(read_only(c) for c in calls):
            continue
        reply_by_id={r["tool_call_id"]:r for r in replies}
        serialized=[]
        for c in calls:
            serialized.extend([{**m,"tool_calls":[c]},reply_by_id[c["id"]]])
        history=deepcopy(original)
        history["messages"][i:j]=serialized
        result["S"]=(history,{"control":"original efficient history versus serialized replay",
                               "range":[i,j],"original_tool_calls":len(calls),"retained_observations":len(replies)})
        break
    if case["id"] in ("humanize-native-10","humanize-native-11"):
        body=deepcopy(original)
        user=next(m for m in body["messages"] if m["role"]=="user")
        text=("Finish naturalsize's opt-in zero stripping and update the adjacent API documentation. Use the existing helper and leave the worktree modified."
              if case["id"].endswith("10") else
              "Finish naturalsize's opt-in zero stripping and add focused decimal and binary coverage. Preserve default behavior and leave the worktree modified.")
        user["content"]=text
        result["C"]=(body,{"local_objective":text,"history_from_broader_task":True})
    return result

def select_variant_cases(cases):
    chosen={}
    for case in sorted(cases,key=lambda c:(c["history_tokens"] or 99999,c["id"])):
        if case["category"] not in ("mixed-implementation-retrieval","same-file-consolidation","multi-file-edit",
                                    "heterogeneous-retrieval","command-composition","independent-retrieval"):
            continue
        extra=variants(case)
        for name in ("B","C","D","E","S"):
            if name=="E" and case["category"] not in ("mixed-implementation-retrieval","same-file-consolidation","multi-file-edit"):
                continue
            if name in extra and sum(k[1]==name for k in chosen.keys())<5:
                chosen[case["id"],name]=extra[name]
    return chosen

def body(case,prefix,seed):
    raw=deepcopy(prefix)
    raw.update(model=MODELS["small"],reasoning={"effort":"medium"},seed=seed,temperature=.7,
               max_tokens=4096,stream=False,usage={"include":True},
               provider={"only":["primeintellect/flex"],"allow_fallbacks":False,"require_parameters":True})
    return raw

def seed_for(case,draw):
    return int.from_bytes(sha256(f'harvest-eval-{case["id"]}-{draw}'.encode()).digest()[:4],"big")%2147483647

def provider(raw,key):
    b=json.dumps(raw,ensure_ascii=False,separators=(",",":")).encode()
    attempts=[]
    for retry in range(3):
        started=time.monotonic()
        try:
            with urlopen(Request(ENDPOINT,data=b,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json",
                          "X-Title":"Real repository decision evaluation"}),timeout=95) as response:
                status,data=response.status,response.read()
        except HTTPError as error:
            status,data=error.code,error.read()
        except OSError as error:
            status=None
            data=json.dumps({"error":type(error).__name__}).encode()
        cleaned=data.replace(key.encode(),b"[REDACTED]")
        r=json.loads(cleaned)
        r.pop("user_id",None)
        ok=status==200 and bool(r.get("choices")) and not r["choices"][0].get("error") and r["choices"][0].get("finish_reason")!="error"
        attempts.append({"http_status":status,"seconds":time.monotonic()-started,"response":r})
        if ok or status not in (429,502,503) or (r.get("usage") or {}).get("cost"):
            return ok,attempts
        time.sleep(2**retry)
    return False,attempts

def ast_equal(path,a,b):
    if a==b:
        return True
    if not path.endswith((".py",".pyi")):
        return False
    try:
        return ast.dump(ast.parse(a),include_attributes=False)==ast.dump(ast.parse(b),include_attributes=False)
    except SyntaxError:
        return False

def grade(case,req,actions):
    out=[]
    with TemporaryDirectory(prefix="inkling-harvest-sample-") as temp:
        tmp=Path(temp)
        expected=stage(case,tmp/"target")
        actual=stage(case,tmp/"sample")
        known_from(req,expected)
        txt,listing,grounded=known_from(req,actual)
        targets=case["operation_units"]
        gold=[]
        for c in targets:
            gold.append((c,expected.apply(c)))
        allowed={t["function"]["name"]:t["function"]["parameters"] for t in req["tools"]}
        already=set()
        occupied=set()
        reads=set()
        for c in actions:
            try:
                name,a=parsed(c)
                p=allowed.get(name)
                if not p or set(a)-set(p.get("properties",{})) or set(p.get("required",[]))-set(a):
                    raise ValueError("Tool call outside the archived schema")
                paths=scope_files(actual,name,a) if name in READ|WRITE else set()
                if paths & occupied or (name in WRITE and paths & reads):
                    out.append({"label":"conflict","name":name,"units":[]})
                    continue
                justified=grounding(actual,c,txt,listing,grounded,initial=True) if name in WRITE else None
                r=actual.apply(c)
                if not r.ok:
                    out.append({"label":"invalid","name":name,"units":[],"detail":r.observation})
                    continue
                occupied|=r.writes
                reads|=r.paths-r.writes
                provides=set()
                for i,(g,e) in enumerate(gold):
                    if not e.ok:
                        continue
                    gn,ga=parsed(g)
                    if r.writes & e.writes:
                        loc=next(iter(r.writes & e.writes))
                        if ast_equal(loc,r.primary["after"],e.primary["after"]):
                            provides.add(i)
                        elif name=="edit" and gn=="edit" and ga["newString"] in r.primary["after"]                                 and ga["newString"] not in r.primary["before"]:
                            provides.add(i)
                    elif not r.writes and not e.writes:
                        if name==gn and a==ga:
                            provides.add(i)
                        elif r.paths & e.paths:
                            if r.category=="read" and e.category=="read":
                                s,t=r.primary["range"];u,v=e.primary["range"]
                                if max(0,min(t,v)-max(s,u)+1)>=.65*max(1,v-u+1):
                                    provides.add(i)
                            elif r.category in ("read","shell") and e.category in ("read","shell"):
                                s=set(re.sub(r"(?m)^\d+: ","",r.observation).splitlines())
                                t=set(re.sub(r"(?m)^\d+: ","",e.observation).splitlines())
                                fact={line for line in s&t if len(line.strip())>18}
                                if len(fact)>=min(4,max(2,len(t)//3)):
                                    provides.add(i)
                            elif r.category in ("grep","glob","shell") and e.category in ("grep","glob","shell") and e.paths<=r.paths:
                                provides.add(i)
                new=provides-already
                label="useful" if new else "redundant" if provides else "uncredited"
                if label=="uncredited":
                    if name in WRITE and not justified:
                        label="speculative"
                    elif name=="todowrite" or r.observation=="No files found" or r.observation.strip() in txt and r.observation.strip():
                        label="redundant"
                already|=new
                out.append({"label":label,"name":name,"units":sorted(new),"paths":sorted(r.paths),
                            "writes":sorted(r.writes),"observation_prefix":r.observation[:240]})
            except (ValueError,KeyError,TypeError) as e:
                out.append({"label":"invalid","name":c.get("function",{}).get("name"),"units":[],"detail":str(e)[:220]})
        readied=any(p["label"]=="useful" and p.get("writes") for p in out)
        faults=sum(p["label"] in ("invalid","conflict","speculative") for p in out)
        eligible=case["category"] not in ("necessary-sequential","appropriate-completion")
        completed=case["category"]=="appropriate-completion" and not out
        stopped=case["category"]=="necessary-sequential" and len(out)==1 and bool(already) and faults==0
        needed=2 if len(targets)>1 else 1
        good_batch=eligible and len(already)>=needed and faults==0
        names={p["name"] for p in out if p["label"]=="useful"}
        native=good_batch and sum(p["label"]=="useful" for p in out)>1
        composed=good_batch and not native
        coverage=len(already)/len(targets) if targets else float(completed)
        reward=max(0., min(1., .7*coverage+.3*(good_batch or stopped or completed)-.25*faults))
        return {"coverage":coverage,"first_correct":bool(out and out[0]["units"]),
                "valid_batch":good_batch,"native_multi":native,"single_call_composition":composed,
                "heterogeneous":native and len(names)>1,"homogeneous":good_batch and len(names)==1,
                "started_implementation":readied,"appropriate_stop":stopped or completed,
                "premature_continue":case["category"]=="necessary-sequential" and len(out)>1,
                "faults":faults,"reward":reward,"calls":out}

def pack(path,value):
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_bytes(gzip.compress(json.dumps(value,ensure_ascii=False,separators=(",",":")).encode(),mtime=0))

def one_case(case,condition,n,source,key):
    path=OUTPUT/case["id"]/condition/f"{n:02}.json"
    if path.exists():
        return
    prefix,intervention=source
    raw=body(case,prefix,seed_for(case,n))
    wire=path.with_suffix(".json.gz")
    if wire.exists():
        import gzip
        prior=json.loads(gzip.decompress(wire.read_bytes()))
        raw,attempts=prior["request"],prior["attempts"]
        last=attempts[-1]
        ok=last["http_status"]==200 and bool(last["response"].get("choices")) and not last["response"]["choices"][0].get("error")
    else:
        ok,attempts=provider(raw,key)
        pack(wire,{"request":raw,"attempts":attempts})
    if not ok:
        dump(path,{"id":case["id"],"condition":condition,"ok":False,"status":attempts[-1]["http_status"]})
        return
    response=attempts[-1]["response"]
    message=response["choices"][0]["message"]
    usage=response["usage"]
    reason=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens",0)
    res=grade(case,raw,message.get("tool_calls") or [])
    dump(path,{"id":case["id"],"category":case["category"],"split":case["split"],"level":case["level"],
               "condition":condition,"replicate":n,"intervention":intervention,"ok":True,
               "input":usage["prompt_tokens"],"output":usage["completion_tokens"],"reasoning":reason,
               "cached":usage.get("prompt_tokens_details",{}).get("cached_tokens",0),
               "cost":sum((x["response"].get("usage") or {}).get("cost",0) for x in attempts),
               "seconds":attempts[-1]["seconds"],"finish":response["choices"][0].get("finish_reason"),
               "provider":response.get("provider"),**res})

def summarize():
    values=[load(p) for p in OUTPUT.glob("*/*/*.json")]
    buckets=defaultdict(list)
    for x in values:
        if x["ok"]:
            buckets[x["id"],x["condition"]].append(x)
    out={}
    for (key,cond),b in sorted(buckets.items()):
        out[f"{key}/{cond}"]={"n":len(b),"category":b[0]["category"],"level":b[0]["level"],"split":b[0]["split"],
                              **{k:sum(x[k] for x in b) for k in ("valid_batch","native_multi","single_call_composition",
                                     "heterogeneous","homogeneous","first_correct","started_implementation","appropriate_stop","premature_continue","faults")},
                              "coverage":mean(x["coverage"] for x in b),"reward_sd":pstdev(x["reward"] for x in b),
                              "input_med":median(x["input"] for x in b),"latency_med":median(x["seconds"] for x in b),
                              "reasoning_mean":mean(x["reasoning"] for x in b),
                              "action_output_mean":mean(x["output"]-x["reasoning"] for x in b),
                              "cost":sum(x["cost"] for x in b)}
    dump(HERE/"next-action-results.json",{"states":out,"failed":[x for x in values if not x["ok"]],
                                         "sample_count":sum(x["ok"] for x in values),
                                         "cost":sum(x.get("cost",0) for x in values)})
    print(len(values),"evaluations on",len(out),"state/condition pairs",flush=True)

def main():
    p=ArgumentParser()
    p.add_argument("--draws",type=int,default=8)
    p.add_argument("--workers",type=int,default=10)
    p.add_argument("--variants",action="store_true")
    p.add_argument("--only",nargs="+")
    p.add_argument("--regrade-writes",action="store_true")
    args=p.parse_args()
    v3()
    data=[c for c in rows() if not args.only or c["id"] in args.only]
    if args.regrade_writes:
        lookup={c["id"]:c for c in data}
        def rescore(path):
            old=load(path)
            if not old["ok"] or old["id"] not in lookup or not any(x["name"] in WRITE for x in old["calls"]):
                return
            prior=json.loads(gzip.decompress(path.with_suffix(".json.gz").read_bytes()))
            actions=prior["attempts"][-1]["response"]["choices"][0]["message"].get("tool_calls") or []
            revised=grade(lookup[old["id"]],prior["request"],actions)
            dump(path,{**old,**revised})
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(rescore,OUTPUT.glob("*/*/*.json")))
        summarize()
        return
    items=[(c,"A",i,(request(c),{})) for c in data for i in range(1,args.draws+1)]
    if args.variants:
        selected=select_variant_cases(data)
        lookup={c["id"]:c for c in data}
        items.extend((lookup[k],c,i,v) for (k,c),v in selected.items() for i in range(1,args.draws+1))
        dump(HERE/"history-conditions.json",{f"{k}/{c}":v[1] for (k,c),v in selected.items()})
    random.Random(20261207).shuffle(items)
    key=load_key(CREDENTIAL)
    with ThreadPoolExecutor(args.workers) as p:
        list(p.map(lambda a:one_case(*a,key),items))
    summarize()

if __name__=="__main__":
    main()
