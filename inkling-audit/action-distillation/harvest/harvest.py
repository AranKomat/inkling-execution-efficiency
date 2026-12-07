"""Extract replay-validated alternatives from archived decision boundaries."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from difflib import SequenceMatcher
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from collect import HERE, ROOT, TASKS, digest, dump, load, snapshot, v3, verifier
from environment import WRITE, READ, Work, call, known_from, observation_map, parsed, return_message, stage, stages, unpack

PILOT=HERE.parent/"real-repo-pilot"
OUT=HERE/"dataset"
HELD={"boltons","tabulate","colorama","markupsafe","platformdirs","p-limit"}
UNITS_PER_REPO=7

def rel(p):
    return str(p.relative_to(HERE.parent))

def request(case):
    return unpack(HERE.parent/case["request"])

def tool_id(c):
    name,a=parsed(c)
    if name in WRITE|{"read"}:
        return name,a.get("filePath")
    return name,json.dumps(a,sort_keys=True)

def state_identity(folder,step):
    meta=load(folder/"provenance.json")
    req=unpack(step/"request-0.json.gz")
    t=step.name.split("-")[-1]
    snap=load(step/"snapshot.json")["id"]
    resp=unpack(step/"response-0.json.gz")
    return req,{"id":f"{meta['task']}-r{t}", "repository":meta["task"],"provenance":"new",
        "revision":meta["base"],"source":meta["url"],"license":meta["license"],"incoming":meta["worktree"],
        "task":meta["objective"],"split":"held-out" if meta["task"] in HELD else "development",
        "request":rel(step/"request-0.json.gz"),"snapshot":str((folder/"snapshots"/(snap+".json")).relative_to(HERE)),
        "source_response":rel(step/"response-0.json.gz"),"history_tokens":resp.get("usage",{}).get("prompt_tokens"),
        "original_finish_reason":resp["choices"][0].get("finish_reason"),"original_calls":return_message(step).get("tool_calls") or []}

def scope_evidence(path,text,listing,grounded):
    if path in grounded:
        return [i for i,_ in grounded[path]]
    if path in listing or re.search(r"(?<![\w./-])"+re.escape(path)+r"(?![\w.-])",text):
        return ["path present in task or previous observation"]
    return []

def scope_files(work,name,args):
    if name in WRITE|{"read"}:
        return {work.rel(work.loc(args["filePath"]))}
    if name in {"grep","glob"}:
        return {work.rel(work.loc(args.get("path",".")))}
    from environment import script_parts
    found=set()
    for words,_ in script_parts(args["command"]):
        base=work.loc(args.get("workdir") or ".")
        for token in words[1:]:
            if token.startswith("-"):
                continue
            try:
                p=work.loc(token if token.startswith("/") else base.relative_to(work.root)/token)
            except ValueError:
                return set()
            if p.is_file() or p.is_dir():
                found.add(work.rel(p))
    return found

def grounding(work,c,text,listing,grounded,initial=False):
    n,a=parsed(c)
    if n not in READ|WRITE or (n=="bash" and not a.get("command")):
        return
    try:
        paths=scope_files(work,n,a)
    except (ValueError,KeyError):
        return
    evidence={}
    for p in paths:
        if p==".":
            continue
        seen=scope_evidence(p,text,listing,grounded)
        # A root lookup can use a named directory without knowing its contents.
        if not seen:
            return
        evidence[p]=seen
    if n in WRITE:
        p=next(iter(paths))
        loc=work.loc(p)
        if n=="write":
            if loc.exists():
                return
            return {"new-file":p,"scope":evidence} if initial and evidence else None
        anchor=a.get("oldString","")
        seen=[i for i,chunk in grounded[p] if anchor in chunk]
        if not anchor or not seen or not loc.is_file() or loc.read_text().count(anchor)!=1:
            return
        return {"anchor_observations":seen,"scope":evidence}
    if not paths or paths=={"."}:
        if n not in ("grep","glob","bash") or not initial:
            return
        pattern=a.get("pattern") or a.get("command","")
        if not re.search(r"\b(?:rg|grep|find)\b",pattern) and n=="bash":
            return
        words={w for w in re.findall(r"\w{4,}",pattern.lower()) if w not in
               {"grep","python","files","head","type","name","recursive","include","exclude","line","test","tests"}}
        if not any(w in text.lower() for w in words):
            return
    return {"scope":evidence,"named_evidence":bool(evidence)}

def assessment(case,targets,order=None):
    with TemporaryDirectory(prefix="inkling-harvest-grade-") as temp:
        repo=stage(case,Path(temp)/"repo")
        known_from(request(case),repo)
        seen=[]
        for i in order if order is not None else range(len(targets)):
            result=repo.apply(targets[i])
            if not result.ok or not result.observation.strip() or result.observation=="No files found":
                return None
            # A search's returned path set may include many files. Keep it for an order check.
            seen.append({"index":i,"tool":parsed(targets[i])[0],"category":result.category,
                         "paths":sorted(result.paths),"writes":sorted(result.writes),
                         "observation_sha256":sha256(result.observation.encode()).hexdigest(),
                         "observation_prefix":result.observation[:320],
                         "effect_hash":{k:sha256(v.encode()).hexdigest() for k,v in result.primary.items()
                                        if k in ("before","after")}})
        return {"calls":sorted(seen,key=lambda s:s["index"]),"snapshot_after":digest(snapshot(repo.root,case["revision"]))}

def dependency_free(a,b,first,second):
    names=[parsed(c)[0] for c in (a,b)]
    overlap=set(first["paths"]) & set(second["paths"])
    if set(first["writes"]) & set(second["writes"]):
        return False
    if overlap and (first["writes"] or second["writes"]):
        return False
    if "bash" in names and (first["writes"] or second["writes"]):
        # A shell command with unresolved scope is not safe to batch with a write.
        effect=first if names[0]=="bash" else second
        if not effect["paths"]:
            return False
    return True

def compose_edit(case, original, evidence):
    a,b=[parsed(c)[1] for c in original]
    if a["filePath"]!=b["filePath"] or not a.get("oldString") or not b.get("oldString"):
        return None
    if any(x.get("replaceAll") for x in (a,b)):
        return None
    with TemporaryDirectory(prefix="inkling-harvest-consolidate-") as temp:
        repo=stage(case,Path(temp)/"repo")
        _,_,known=known_from(request(case),repo)
        f=repo.loc(a["filePath"])
        src=f.read_text()
        if any(src.count(x["oldString"])!=1 for x in (a,b)):
            return None
        ordered=sorted([a,b],key=lambda x:src.index(x["oldString"]))
        one,two=ordered
        i=src.index(one["oldString"])
        j=src.index(two["oldString"])
        if i+len(one["oldString"])>j:
            return None
        old=src[i:j+len(two["oldString"])]
        if len(old)>9000 or not any(old in s for _,s in known[repo.rel(f)]):
            return None
        new=one["newString"]+src[i+len(one["oldString"]):j]+two["newString"]
        return [call("edit",{"filePath":a["filePath"],"oldString":old,"newString":new})]

def classify(target,report):
    kinds=[c["category"] for c in report["calls"]]
    names=[parsed(c)[0] for c in target]
    if "write" in kinds and len(set(kinds))>1:
        return "mixed-implementation-retrieval",4,"partially-ready"
    if kinds==["write","write"]:
        return "multi-file-edit",3,"ready"
    if len(set(names))>1:
        return "heterogeneous-retrieval",3,"not-ready"
    if kinds and all(k=="shell" for k in kinds):
        return "command-composition",2,"not-ready"
    return "independent-retrieval",0 if names==["read","read"] else 1,"not-ready"

def gold_pair(case,targets,evidence,turns):
    first=assessment(case,targets)
    if not first:
        return None
    a,b=first["calls"]
    narrowed=None
    if not dependency_free(*targets,a,b):
        if a["writes"] and a["writes"]==b["writes"]:
            narrowed=compose_edit(case,targets,evidence)
            if not narrowed:
                return None
            comp=assessment(case,narrowed)
            if not comp or comp["snapshot_after"]!=first["snapshot_after"]:
                return None
        else:
            return None
    second=assessment(case,targets,[1,0]) if narrowed is None else None
    if narrowed is None and (not second or first["snapshot_after"]!=second["snapshot_after"] or first["calls"]!=second["calls"]):
        return None
    category,level,ready=classify(targets,first)
    if narrowed:
        category,level,ready="same-file-consolidation",2,"ready"
    alt=narrowed or targets
    if category=="command-composition":
        args=[parsed(c)[1] for c in targets]
        if args[0].get("workdir")==args[1].get("workdir"):
            composed=call("bash",{**args[0],"command":" && ".join(a["command"] for a in args)})
            effect=assessment(case,[composed])
            if effect and effect["snapshot_after"]==first["snapshot_after"]:
                alt=[composed]
    return {**case,"category":category,"level":level,"readiness":ready,"reviewed_target":alt,
            "operation_units":targets,"grounding":evidence,"dependencies":"Both operations are grounded and replay to equivalent effects without an intermediate model decision.",
            "invalid_operations":["concurrent same-file writes","reads whose useful content depends on a same-turn write"],
            "reviewed_turns":turns,"potential_requests_saved":max(0,len(set(turns))-1),
            "validation":first,"reverse_order_verified":second is not None}

def adaptive(case,targets,req,turns):
    if len(targets)!=1 or parsed(targets[0])[0] not in {"grep","glob","bash"}:
        return None
    r=assessment(case,targets)
    if not r:
        return None
    future=case.get("next_calls",[])
    if not future:
        return None
    with TemporaryDirectory(prefix="inkling-harvest-search-") as temp:
        work=stage(case,Path(temp)/"repo")
        text,listing,proof=known_from(req,work)
        effect=work.apply(targets[0])
        discovered=[]
        for c in future:
            name,a=parsed(c)
            if name!="read":
                continue
            path=work.rel(work.loc(a["filePath"]))
            if path not in effect.observation or scope_evidence(path,text,listing,proof):
                continue
            discovered.append(path)
    if not discovered:
        return None
    return {**case,"category":"necessary-sequential","level":1,"readiness":"not-ready","reviewed_target":targets,
            "operation_units":targets,"grounding":{"new_paths_in_observation":discovered},
            "dependencies":"The search result establishes a path needed for the later read.",
            "invalid_operations":["guessing the unseen file path or edit anchor"],"reviewed_turns":turns,
            "potential_requests_saved":0,"validation":r}

def completion(case,folder,outcome):
    if case["original_calls"] or not outcome["verifier"]["passed"] or not case["original_finish_reason"]=="stop":
        return None
    state=load(HERE/case["snapshot"])
    final=load(folder/"final.json")
    if digest(state)!=digest(final) or not final["patch"]:
        return None
    return {**case,"category":"appropriate-completion","level":2,"readiness":"complete","reviewed_target":[],
            "operation_units":[],"grounding":{"unchanged_verified_final_worktree":True},
            "dependencies":"Behavior probe passes. The final worktree is unchanged after this response.",
            "invalid_operations":["unnecessary tool calls after completion"],"reviewed_turns":[],"potential_requests_saved":0,
            "validation":{"verifier":outcome["verifier"]}}

def new_rows(folder):
    turns=stages(folder)
    outcome=load(folder/"outcome.json")
    fixed=folder/"verifier-corrected.json"
    if fixed.exists():
        outcome["verifier"]=load(fixed)
    saved=[]
    for index,step in enumerate(turns):
        req,c=state_identity(folder,step)
        if not c["history_tokens"] or c["history_tokens"]>42000:
            continue
        first=completion(c,folder,outcome)
        if first:
            saved.append(first)
            continue
        upcoming=turns[index:index+3]
        candidates=[]
        with TemporaryDirectory(prefix="inkling-harvest-evidence-") as temp:
            work=stage(c,Path(temp)/"repo")
            txt,paths,proof=known_from(req,work)
            for i,s in enumerate(upcoming):
                for a in return_message(s).get("tool_calls") or []:
                    validate=grounding(work,a,txt,paths,proof,initial=i==0)
                    if validate:
                        item=(a,validate,int(s.name.split("-")[-1]))
                        if all(tool_id(q[0])!=tool_id(a) for q in candidates) or parsed(a)[0]=="edit":
                            candidates.append(item)
        found=None
        for x,y in combinations(candidates[:5],2):
            if x[2]!=int(step.name.split("-")[-1]) or x[0]==y[0]:
                continue
            try:
                found=gold_pair(c,[x[0],y[0]],[x[1],y[1]],[x[2],y[2]])
            except (ValueError,OSError,KeyError):
                found=None
            if found:
                break
        if not found and index+1<len(turns) and c["original_calls"]:
            next_calls=return_message(turns[index+1]).get("tool_calls") or []
            found=adaptive({**c,"next_calls":next_calls},c["original_calls"],req,[int(step.name.split("-")[-1])])
        if found:
            saved.append(found)
    counts=Counter()
    diverse=[]
    for row in sorted(saved,key=lambda r:(r["category"] in {"independent-retrieval","command-composition"},
                                          r["history_tokens"])):
        if counts[row["category"]]>=2 or len(diverse)>=UNITS_PER_REPO:
            continue
        diverse.append(row)
        counts[row["category"]]+=1
    return diverse

def archived_rows():
    category={
        "adaptive":("necessary-sequential",1,"not-ready"),
        "homogeneous":("independent-retrieval",0,"not-ready"),
        "heterogeneous":("heterogeneous-retrieval",3,"not-ready"),
        "coherent_edits":("multi-file-edit",3,"ready"),
        "consolidated":("same-file-consolidation",2,"ready")}
    rows=[]
    for previous in load(PILOT/"dataset-review.json")["rows"]:
        repo=previous["repository"]
        meta=load(PILOT/"captures"/repo/"task.json")
        kind,level,ready=category[previous["kind"]]
        r=PILOT/previous["original_request"]
        target=previous["reviewed_target"]
        rows.append({"id":previous["id"],"repository":repo,"provenance":"pilot","revision":previous["revision"],
                     "source":meta["source"],"license":meta["license"],"incoming":meta["work"],"task":meta["task"],
                     "split":"held-out" if repo in HELD else "development","request":rel(r),
                     "snapshot":str((r.parent/"before.json").relative_to(HERE.parent)),
                     "original_calls":previous["observed_calls"],"reviewed_target":target,
                     "operation_units":target,"grounding":previous["grounding"],"category":kind,"level":level,
                     "readiness":ready,"history_tokens":previous["history_tokens"],
                     "dependencies":previous["grounding"],
                     "invalid_operations":["calls requiring evidence absent at this decision"],
                     "validation":previous["validation"],
                     "potential_requests_saved":0})
    return rows

def main():
    v3()
    rows=archived_rows()
    sources={}
    for p in sorted((HERE/"recovered").glob("*--small"))+sorted((HERE/"trajectories").glob("*--small")):
        f=p/"outcome.json"
        if f.is_file():
            result=load(f)
            if p.name not in sources or result["exit_code"]==0 and result["verifier"]["passed"]:
                sources[p.name]=p
    def extract(p):
        try:
            new=new_rows(p)
        except Exception as error:
            print(p.name,type(error).__name__,str(error)[:240],flush=True)
            return []
        print(p.name,len(new),dict(Counter(x["category"] for x in new)),flush=True)
        return new
    with ThreadPoolExecutor(max_workers=5) as threads:
        for new in threads.map(extract,sources.values()):
            rows+=new
    assert len({r["id"] for r in rows})==len(rows)
    held={r["repository"] for r in rows if r["split"]=="held-out"}
    assert held.isdisjoint({r["repository"] for r in rows if r["split"]=="development"})
    OUT.mkdir(exist_ok=True)
    (OUT/"decisions.jsonl").write_text("".join(json.dumps(x,ensure_ascii=False)+"\n" for x in rows))
    dump(OUT/"inventory.json",{"states":len(rows),"category":Counter(x["category"] for x in rows),
                               "source":Counter(x["provenance"] for x in rows),"level":Counter(x["level"] for x in rows),
                               "split":Counter(x["split"] for x in rows),
                               "potential_requests_saved_across_targets":sum(x["potential_requests_saved"] for x in rows)})
    print("Validated decisions:",len(rows),flush=True)

if __name__=="__main__":
    main()
