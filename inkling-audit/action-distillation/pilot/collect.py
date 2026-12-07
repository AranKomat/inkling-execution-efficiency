"""Collect exact Inkling wire histories and request GPT action reviews."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import gzip
import json
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from task_fixtures import TASKS
from workspace import Workspace

HERE=Path(__file__).resolve().parent
AUDIT=HERE.parents[1]
sys.path.insert(0,str(AUDIT/'next-action-v3.1'))
import sample
from archive_source import ROOT

RUN=HERE/'data'
BASE=ROOT/'product-surface/outputs/deepswe-opencode-effort-model-20261206/staging/stage/native-default.txt'
V3=ROOT/'product-surface/outputs/deepswe-opencode-prompt-v3-20261206/staging/stage/efficient-agent-execution.txt'
ORIGINAL=AUDIT/'next-action-v3.1/prefixes/textual-im-004.json.gz'
TOOL_NAMES={'read','glob','grep','edit','write','bash'}
TOOLS=[t for t in json.loads(gzip.decompress(ORIGINAL.read_bytes()))['tools'] if t['function']['name'] in TOOL_NAMES]
for tool in TOOLS:
    if tool['function']['name']=='bash':
        tool['function']['description']=("Run commands in the virtual text fixture. Supported: pwd, ls [paths], cat files, git status --short, "
                                        "taskops normalize INPUT OUTPUT, taskops validate FILE. Use && to guard dependent steps. "
                                        "Other shell syntax and subprocesses are unavailable.")
MODEL={"im":"thinkingmachines/inkling-2-small","gpt":"openai/gpt-6.1-sol"}
ROUTE={"im":"primeintellect/fp4","gpt":"openai/flex"}


def save(p,obj):
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+"\n")

def zip_save(p,raw):
    p.write_bytes(gzip.compress(raw,compresslevel=4,mtime=0))

def request_body(role,messages,tools=None):
    out=dict(model=MODEL[role],provider={"only":[ROUTE[role]],"allow_fallbacks":False,"require_parameters":True},
             reasoning={"effort":"medium"},max_tokens=4096,usage={"include":True},stream=False,messages=messages)
    if tools is not None:
        out.update(tools=tools,tool_choice="auto")
    else:
        out["response_format"]={"type":"json_object"}
    return out

def call(body,role,folder,budget,key):
    folder.mkdir(parents=True,exist_ok=False)
    raw=json.dumps(body,ensure_ascii=False,separators=(",",":")).encode()
    reserve=sample.cost_bound(raw,body,role)
    if not budget.reserve(reserve):
        raise RuntimeError("Pilot budget admission stopped")
    # Persist a conservative held estimate before making a network request.
    save(folder/"meta.json",{"reserved_usd":float(reserve),"known_cost_usd":None,"status":"pending"})
    zip_save(folder/"request.json.gz",raw)
    started=time.monotonic()
    bill=None
    try:
        req=Request(sample.ENDPOINT,data=raw,headers={"Authorization":"Bearer "+key,"Content-Type":"application/json",
                                                    "X-Title":"Original text-repo action-distillation pilot"})
        try:
            with urlopen(req,timeout=120) as r:
                response=r.read(4*1024*1024)
                status=r.status
        except HTTPError as e:
            response=e.read(4*1024*1024)
            status=e.code
        response=response.replace(key.encode(),b"[REDACTED_CREDENTIAL]")
        zip_save(folder/"response.json.gz",response)
        d=json.loads(response)
        usage=d.get("usage") or {}
        bill=usage.get("cost")
        save(folder/"meta.json",{"reserved_usd":float(reserve),"known_cost_usd":bill,"status":status,
                                 "seconds":time.monotonic()-started,"usage":usage,"model":body["model"]})
        if status!=200 or not d.get("choices"):
            raise RuntimeError(f"Provider returned HTTP {status}")
        return d["choices"][0]
    finally:
        budget.settle(reserve,bill)

def action(name,args):
    return {"name":name,"args":args}
def decoded(m):
    return [action(t["function"]["name"],json.loads(t["function"]["arguments"])) for t in m.get("tool_calls") or []]
def record_history(m):
    result={k:m[k] for k in ("role","content","tool_calls","reasoning","reasoning_content","reasoning_details") if k in m}
    result.setdefault("role","assistant")
    result.setdefault("content",None)
    return result

def schema_valid(entry):
    if not isinstance(entry,dict) or set(entry)!={"name","args"} or not isinstance(entry["args"],dict):
        return False
    lookup={t["function"]["name"]:t["function"]["parameters"] for t in TOOLS}
    p=lookup.get(entry["name"])
    if not p:return False
    args=entry["args"]
    if not set(p.get("required",[]))<=args.keys()<=p["properties"].keys():return False
    types={"string":str,"integer":int,"boolean":bool,"number":float}
    return all(type(v) is types[p["properties"][k]["type"]] for k,v in args.items())

def proposed_for_review(task,items,index,register):
    for n,point in enumerate(task["points"]):
        if n in register or not set(point["must_see"])<=items.keys():continue
        if n==0 and not point["must_see"] and index!=1:continue
        if n and index<=1:continue
        register[n]=index

def observe(task,folder,budget,key):
    system=BASE.read_text().strip()+"\n\nWorking directory: /app, a virtual text repository. Only the supplied tools are available.\n\n"+V3.read_text()
    messages=[{"role":"system","content":system},{"role":"user","content":task["request"]}]
    ws=Workspace(task["files"])
    seen={}
    points={}
    saved=[]
    for i in range(1,10):
        t=folder/f"turn-{i:02}"
        proposed_for_review(task,seen,i,points)
        reply=call(request_body("im",messages,TOOLS),"im",t,budget,key)
        save(t/"before.json",{"files":ws.files,"sha256":ws.stamp(),"seen":seen})
        msg=reply["message"]
        if "tool_calls" not in msg or not msg["tool_calls"]:
            saved.append({"turn":i,"finish":reply["finish_reason"],"tools":0})
            break
        observed=[]
        for t_call, a in zip(msg["tool_calls"],decoded(msg)):
            if a["name"]=="edit" and ws.path(a["args"].get("filePath","")) not in seen:
                ok,out=False,"Tool error: use read on this file before edit."
            elif not schema_valid(a):
                ok,out=False,"Tool error: arguments do not match the declared schema"
            else:
                ok,out=ws.execute(a["name"],a["args"])
            if ok and a["name"]=="read":
                k=ws.path(a["args"]["filePath"])
                if k in ws.files:seen[k]=out
            observed.append({"role":"tool","tool_call_id":t_call["id"],"name":a["name"],"content":out})
        messages.append(record_history(msg))
        messages.extend(observed)
        save(t/"after.json",{"files":ws.files,"sha256":ws.stamp(),"observations":observed})
        saved.append({"turn":i,"finish":reply["finish_reason"],"tools":len(observed)})
    save(folder/"trajectory.json",{"task":task["name"],"split":task["split"],"decision_points":points,
                                  "turns":saved,"final_snapshot_sha256":ws.stamp(),
                                  "expected_mutations_present":all(value in ws.file(path) for path,value in task["checks"])} )
    return points

REVIEW="""You review one next response in an original text-only coding task. Use only the exact saved history, tool declarations, and initial task request. Propose actual tool actions, whose arguments can be determined now, to make the next meaningful step. Group independent calls; never write twice to the same file in separate concurrent calls. For an explicitly unknown path, use only the required lookup. For taskops normalize then validate, use one Bash call with &&. Do not execute anything or include future observations. Provide a JSON object with \"actions\": a list of {\"name\": tool name, \"args\": argument object}, \"ready\": brief evidence, and \"deferred\": brief dependencies. If retrieved facts are sufficient, proposes the relevant command or tool rather than a hypothetical answer."""

def effect(before,actions):
    ws=Workspace(before)
    access=set()
    writes=set()
    for a in actions:
        if not schema_valid(a):raise ValueError("Schema mismatch")
        n,args=a["name"],a["args"]
        if n in ("edit","write"):
            path=ws.path(args["filePath"])
            if path in writes:raise ValueError("Concurrent write collision")
            writes.add(path)
        before_act=dict(ws.files)
        ok,value=ws.execute(n,args)
        if not ok:raise ValueError(value)
        touched={k for k in ws.files if before_act.get(k)!=ws.files[k]}
        possible_reads=set()
        if n=="read":
            path=ws.path(args["filePath"])
            if path in ws.files:possible_reads.add(path)
        if n=="bash":
            possible_reads={k for k in before_act if k in args["command"]}
        if possible_reads & writes or touched & access:
            raise ValueError("Cross-call order dependency")
        access.update(possible_reads)
        writes.update(touched)
    return ws.files,access,writes

def validate(point,before,actions,seen=None):
    if not isinstance(actions,list) or not actions:raise ValueError("No actions")
    if seen is not None:
        for a in actions:
            if a["name"] in ("edit","write"):
                file=Workspace.path(a["args"]["filePath"])
                if file in before and file not in seen:
                    raise ValueError("Existing edit target was not read before this turn")
    reference=point["reference"]
    expected,required_reads,mut=effect(before,reference)
    result,actual_reads,writes=effect(before,actions)
    if result!=expected:raise ValueError("Worktree differs from reference")
    # Recover the exact requested reads, using native tools or cat. Subset/order
    # restrictions on adaptive prompts prevent preemptively reading hidden choices.
    required={a["args"]["filePath"][5:] for a in reference if a["name"]=="read"}
    if not required<=actual_reads:raise ValueError("Missing required retrieval")
    if point["kind"]=="adaptive" and actual_reads!=required:raise ValueError("Adaptive read set exceeded")
    if point["kind"] in ("homogeneous","heterogeneous","coherent_edits") and len(actions)>1:
        reversed_state,reversed_reads,_=effect(before,list(reversed(actions)))
        if reversed_state!=result or reversed_reads!=actual_reads:
            raise ValueError("Actions are not order-independent")
    if point["kind"]=="ordered":
        if len(actions)!=1 or actions[0]["name"]!="bash":raise ValueError("Expected guarded shell composition")
        c=actions[0]["args"]["command"]
        if "&&" not in c or "taskops validate " not in c:raise ValueError("Producer/check guard missing")
    if point["kind"] in ("coherent_edits","heterogeneous") and any(a["name"]=="write" for a in actions):
        raise ValueError("Full-file replacements require prior exact file contents")
    return {"verified":True,"snapshot_sha256":Workspace(result).stamp(),"retrieved_paths":sorted(actual_reads),
            "write_paths":sorted(writes)}

def review(task,folder,points,budget,key):
    results=[]
    for n,i in points.items():
        local=folder/f"turn-{i:02}"
        body=json.loads(gzip.decompress((local/"request.json.gz").read_bytes()))
        state=sample.read(local/"before.json")
        before=state["files"]
        choice=json.loads(gzip.decompress((local/"response.json.gz").read_bytes()))["choices"][0]
        prompt={"prefix_request":body,"observed_action":decoded(choice["message"]),
                "review_focus":task["points"][n]["kind"]}
        out=folder/f"review-{n:02}"
        reviewed=call(request_body("gpt",[{"role":"system","content":REVIEW},
                                        {"role":"user","content":json.dumps(prompt,ensure_ascii=False)}]),"gpt",out,budget,key)
        candidate={"actions":[]}
        try:
            candidate=json.loads(reviewed["message"]["content"])
            evidence=validate(task["points"][n],before,candidate["actions"],state["seen"])
        except (TypeError,ValueError,KeyError) as e:
            evidence={"verified":False,"reason":str(e)}
        save(out/"candidate.json",candidate)
        result={"task":task["name"],"split":task["split"],"kind":task["points"][n]["kind"],"turn":i,
                "request":str((local/"request.json.gz").relative_to(HERE)),
                "reference":task["points"][n]["reference"],"gpt_target":candidate,"validation":evidence}
        save(out/"validation.json",result)
        results.append(result)
    return results

def main():
    p=ArgumentParser()
    p.add_argument("--budget",type=Decimal)
    args=p.parse_args()
    if args.budget is None:
        for t in TASKS:
            for pt in t["points"]:
                validate(pt,t["files"],pt["reference"])
        print("Verified",len(TASKS),"original fixtures.")
        return
    if not 0<args.budget<=Decimal(3):
        raise ValueError("Pilot cap must be within $3")
    RUN.mkdir(exist_ok=False)
    budget=sample.Spend(args.budget,[])
    key=sample.load_key(sample.CREDENTIAL)
    def trial(t):
        folder=RUN/t["name"]
        folder.mkdir()
        save(folder/"task.json",t)
        try:
            points=observe(t,folder,budget,key)
            count=len(review(t,folder,points,budget,key))
            return t["name"],count
        except (RuntimeError,ValueError,KeyError,TypeError,OSError) as e:
            save(folder/"failure.json",{"type":type(e).__name__,"message":str(e)})
            return t["name"],"error"
    with ThreadPoolExecutor(max_workers=8) as pool:
        for name,count in pool.map(trial,TASKS): print(name,count,flush=True)
    print("Pilot actual spend",float(budget.charged),"unsettled",float(budget.held),flush=True)

if __name__=="__main__":
    main()
