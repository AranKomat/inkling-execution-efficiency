"""Continue stalled acquisitions using their captured OpenCode policy and a local replay adapter."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time

from collect import CREDENTIAL, HERE, MODELS, TASKS, digest, dump, load, load_key, snapshot, verifier, v3
from environment import READ, WRITE, call, known_from, parsed, return_message, stage, stages, unpack
from evaluate import body, grade, pack, provider, rows, seed_for
from harvest import request, state_identity

def as_provider_message(message):
    fields=("role","content","reasoning","reasoning_content","reasoning_details","tool_calls","refusal")
    return {k:message[k] for k in fields if k in message and message[k] is not None or k=="content" and k in message}

def execute_turn(req, message, work):
    req["messages"].append(as_provider_message(message))
    outcomes=[]
    for item in message.get("tool_calls") or []:
        result=work.apply(item)
        text=result.observation
        if len(text)>26000:
            text=text[:17000]+"\n[Observation truncated by bounded adapter.]\n"+text[-6500:]
        req["messages"].append({"role":"tool","tool_call_id":item["id"],"content":text})
        outcomes.append({"id":item["id"],"tool":parsed(item)[0],"ok":result.ok,
                         "obs":text,"paths":sorted(result.paths),"writes":sorted(result.writes)})
    return outcomes

def save_round(folder,turn,req,attempt,work,task,rev):
    p=folder/f"turn-{turn:03}"
    p.mkdir(exist_ok=True,parents=True)
    state=snapshot(work.root,rev)
    key=digest(state)
    dest=folder/"snapshots"/f"{key}.json"
    if not dest.exists():
        dump(dest,state)
    dump(p/"snapshot.json",{"id":key,"tool_bearing":True})
    pack(p/"request-0.json.gz",req)
    pack(p/"response-0.json.gz",attempt["response"])
    dump(p/"response-0.json",{"status":attempt["http_status"],"http_elapsed_seconds":attempt["seconds"],
                                "continued_with_replay_adapter":True})
    return p

def recover(source,key,limit=20,dest="recovered"):
    name,arm=source.name.split("--")
    folder=HERE/dest/source.name
    if (folder/"outcome.json").exists():
        return
    available=stages(source)
    if not available:
        return
    start=available[-1]
    req,case=state_identity(source,start)
    message=return_message(start)
    if not message.get("tool_calls"):
        return
    task=TASKS[name]
    info=load(source/"provenance.json")
    dump(folder/"provenance.json",{**info,"continued_from":str(start.relative_to(HERE)),
                                  "adapter":"bounded OpenCode-schema replay","opencode_original":info["opencode"]})
    step=int(start.name.split("-")[-1])
    charges=[]
    started=time.monotonic()
    errors=[]
    done=False
    with TemporaryDirectory(prefix="inkling-harvest-recovery-") as temp:
        work=stage(case,Path(temp)/"repo")
        known_from(req,work)
        dump(folder/"replayed_boundary.json",execute_turn(req,message,work))
        for i in range(1,limit+1):
            outbound=deepcopy(req)
            if len(outbound["messages"])>160:
                break
            ok,attempts=provider(outbound,key)
            charges.extend(attempts)
            if not ok:
                errors.append(attempts[-1]["http_status"])
                break
            path=save_round(folder,step+i,outbound,attempts[-1],work,task,case["revision"])
            message=attempts[-1]["response"]["choices"][0]["message"]
            outcome=execute_turn(req,message,work)
            dump(path/"tool-results.json",outcome)
            if not outcome:
                done=True
                break
        final=snapshot(work.root,case["revision"])
        dump(folder/"final.json",final)
        check=verifier(work.root,Path(temp),task)
    dump(folder/"outcome.json",{"task":name,"arm":arm,"route":info["route"],"wall_seconds":time.monotonic()-started,
                               "exit_code":0 if done else "bounded-or-provider-error","snapshot":digest(final),
                               "verifier":check,"requests":len(charges),"attempt_http_errors":errors,
                               "cost_usd":sum((x["response"].get("usage") or {}).get("cost",0) for x in charges)})
    print(source.name,"adapter",len(charges),"finished",done,"passed",check["passed"],flush=True)

def branch(case,mode,repl,key,rounds,destination="branches"):
    folder=HERE/destination/case["id"]/mode/f"{repl:02}"
    if (folder/"outcome.json").exists():
        return
    req=request(case)
    measured=[]
    started=time.monotonic()
    with TemporaryDirectory(prefix="inkling-harvest-transfer-") as temp:
        work=stage(case,Path(temp)/"repo")
        known_from(req,work)
        task=TASKS.get(case["repository"])
        before=verifier(work.root,Path(temp),task) if task else None
        first_pass=0 if before and before["passed"] else None
        terminal=False
        target=case["reviewed_target"]
        if mode=="reviewed":
            prefix={"role":"assistant","content":None,"tool_calls":target}
            effects=execute_turn(req,prefix,work)
            dump(folder/"intervention.json",{"externally_supplied_actions":target,"effects":effects})
            if not all(x["ok"] for x in effects):
                dump(folder/"outcome.json",{"id":case["id"],"mode":mode,"error":"reviewed target failed replay"})
                return
            if task and any(e["writes"] for e in effects):
                after=verifier(work.root,Path(temp),task)
                if after["passed"] and first_pass is None:
                    first_pass=0
        for i in range(rounds):
            raw=body(case,req,seed_for(case,repl*20+i))
            ok,attempts=provider(raw,key)
            path=folder/f"round-{i+1}.json.gz"
            pack(path,{"request":raw,"attempts":attempts})
            if not ok:
                measured.append({"ok":False})
                break
            msg=attempts[-1]["response"]["choices"][0]["message"]
            before=grade(case,req,msg.get("tool_calls") or []) if i==0 and mode=="ordinary" else None
            effect=execute_turn(req,msg,work)
            usage=attempts[-1]["response"]["usage"]
            check=None
            if task and first_pass is None and any(e["writes"] for e in effect):
                check=verifier(work.root,Path(temp),task)
                if check["passed"]:
                    first_pass=i+1
            measured.append({"ok":True,"usage":usage,"seconds":attempts[-1]["seconds"],"effects":effect,
                             "initial_grade":before,"checkpoint_verifier":check})
            if not effect:
                terminal=attempts[-1]["response"]["choices"][0].get("finish_reason")=="stop"
                break
        if task:
            check=verifier(work.root,Path(temp),task)
        else:
            check={"passed":None,"reason":"Comparable standalone task probe unavailable"}
        dump(folder/"final.json",snapshot(work.root,case["revision"]))
    dump(folder/"outcome.json",{"id":case["id"],"mode":mode,"replicate":repl,"rounds":measured,
                                "verifier":check,"wall_seconds":time.monotonic()-started,"natural_stop":terminal,
                                "first_passing_request":first_pass})
    print("Branch",case["id"],mode,repl,len(measured),check["passed"],flush=True)

def main():
    p=ArgumentParser()
    p.add_argument("--recover",action="store_true")
    p.add_argument("--finish",nargs="+")
    p.add_argument("--branch",nargs="+")
    p.add_argument("--workers",type=int,default=5)
    p.add_argument("--rounds",type=int,default=4)
    p.add_argument("--branch-destination",choices=["branches","full-branches"],default="branches")
    p.add_argument("--repeat",type=int,default=2)
    args=p.parse_args()
    v3()
    key=load_key(CREDENTIAL)
    if args.recover:
        choices={}
        for folder in [*sorted((HERE/"interrupted-runs").glob("*--*")),*sorted((HERE/"trajectories").glob("*--*"))]:
            relevant=stages(folder)
            if not relevant:
                continue
            outcome=folder/"outcome.json"
            if outcome.exists() and load(outcome)["exit_code"]==0:
                choices.pop(folder.name,None)
                continue
            stem=folder.name
            if not outcome.exists() and time.time()-relevant[-1].stat().st_mtime<45:
                continue
            if stem not in choices or len(relevant)>len(stages(choices[stem])):
                choices[stem]=folder
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda folder:recover(folder,key),choices.values()))
    if args.branch:
        cases={r["id"]:r for r in rows()}
        jobs=[(cases[i],a,rep) for i in args.branch for a in ("ordinary","reviewed") for rep in range(1,args.repeat+1)]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda job:branch(*job,key,args.rounds,args.branch_destination),jobs))
    if args.finish:
        names=[HERE/"recovered"/name for name in args.finish]
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda folder:recover(folder,key,14,"finished"),names))

if __name__=="__main__":
    main()
