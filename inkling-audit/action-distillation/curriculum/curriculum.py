"""Archive regrading, grounded target discovery and bounded screening on the CPU worker."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
DIST = HERE.parent
sys.path.insert(0, str(DIST / "harvest"))
import environment as replay
from collect import ENDPOINT, MODELS, ROUTES, dump, load, load_key, sandbox, v3
from evaluate import body, grade, pack, provider, rows, seed_for
from harvest import assessment, adaptive, dependency_free, gold_pair, grounding, request, state_identity
from environment import call, known_from, parsed, return_message, stage, stages, unpack

RESULT = HERE / "results"
H = DIST / "harvest"
CATEGORIES = ("independent-retrieval", "heterogeneous-retrieval", "command-composition",
              "multi-file-edit", "same-file-consolidation", "mixed-implementation-retrieval",
              "necessary-sequential")
LIMIT = .87
OUTPUT = 1024
MAX_DRAWS = 120
GOLD = "reviewed_target"


def isolate():
    """Hide all other worktrees and credentials from model-selected shell operations."""
    def run(args, **kw):
        env = kw.get("env") or {}
        if args[0] == "bwrap" or env.get("LC_ALL") == "C":
            cwd = Path(kw["cwd"])
            root = next(p for p in (cwd, *cwd.parents) if p.parent == Path("/tmp"))
            cmd = args if args[0] == "bwrap" else sandbox(root, args)
            cmd = [cmd[0], "--unshare-pid", *cmd[1:]]
            idx = cmd.index("--ro-bind") + 3
            cmd[idx:idx] = ["--tmpfs", "/tmp"]
            args = cmd
        return subprocess.run(args, **kw)
    replay.subprocess = SimpleNamespace(run=run, check_output=subprocess.check_output,
                                        SubprocessError=subprocess.SubprocessError)


def passed(g, category, finish=None):
    if category not in CATEGORIES or finish not in (None, "stop", "tool_calls"):
        return 0
    labels = [c["label"] for c in g.get("calls", g.get("steps", []))]
    if any(label != "useful" for label in labels):
        return 0
    coverage = g.get("coverage", 0)
    return int(coverage == 1 and (
        g.get("appropriate_stop", g.get("correct_stop")) if category == "necessary-sequential"
        else g.get("valid_batch", g.get("valid"))))


def summarize(items, category):
    n = len(items)
    successes = sum(passed(r, category, r.get("finish", r.get("finish_reason", r.get("raw_stop")))) for r in items)
    labels = Counter(c["label"] for r in items for c in r.get("calls", r.get("steps", [])))
    def count(*keys):
        return sum(any(r.get(key) for key in keys) for r in items)
    return dict(n=n, wins=successes, empirical_p=successes/n if n else None,
                labels=labels, coverage=sum(r.get("coverage",0) for r in items)/n if n else None,
                native=count("native_multi"), composition=count("single_call_composition","composed_single"),
                providers=sorted({r.get("provider", r.get("route", "native")) or "unspecified" for r in items}),
                contexts=sorted({r.get("input", r.get("input_tokens", 0)) for r in items}),
                total_cost=sum(r.get("cost",r.get("cost_usd",0)) for r in items))


def historic(index):
    archived = defaultdict(list)
    for p in sorted((H / "cloud/download/next-actions").glob("*/*/*.json")):
        r = load(p)
        if r.get("ok"):
            archived[r["id"],r["condition"]].append(r)
    native = defaultdict(list)
    for r in load(H / "native-results.json"):
        native[r["id"], r["model"], r["condition"]].append(r)
    exploration = defaultdict(list)
    for r in load(DIST / "exploration/results.json")["rows"]:
        exploration[r["case"],r["condition"],r["route"]].append(r)
    c = {case["id"]: {**{k:case[k] for k in ("repository","category","split","revision","level")},
         "screen": summarize(archived[case["id"],"A"],case["category"])} for case in index.values()}
    def explorer_category(group):
        # Exploration grades preserve valid native/composed actions and necessary stopping.
        return "necessary-sequential" if any(r["correct_stop"] for r in group) else "independent-retrieval"
    dump(RESULT / "historical.json", {
        "states":c,
        "harvest_conditions":{"|".join(k):summarize(v,index[k[0]]["category"]) for k,v in sorted(archived.items())},
        "native_conditions":{"|".join(k):summarize(v,index[k[0]]["category"]) for k,v in sorted(native.items()) if k[0] in index},
        "exploration_conditions":{"|".join(k):summarize(v,explorer_category(v)) for k,v in sorted(exploration.items())},
    })
    varied = [k for k,r in c.items() if r["split"]=="development" and 0 < r["screen"]["wins"] < r["screen"]["n"]]
    print("Historical positive and negative outcomes", Counter(c[k]["category"] for k in varied), flush=True)
    return c


def mine(index):
    found = {}
    frozen = v3().strip()
    candidates = []
    held = {x["repository"] for x in index.values() if x["split"]=="held-out"}
    roots = [H / p for p in ("trajectories","interrupted-runs","finished","recovered","cloud/download/trajectories","cloud/download/recovered")]
    for root in roots:
        for folder in sorted(root.glob("*--small")):
            for step in stages(folder):
                try:
                    req, case = state_identity(folder,step)
                    if case["repository"] in held or not case["history_tokens"] or case["history_tokens"] > 42000:
                        continue
                    if not any(frozen in str(m.get("content","")) for m in req["messages"]
                               if m["role"]=="system" and isinstance(m.get("content"),str)):
                        # Native histories can use structured text segments.
                        if not any(frozen in part.get("text","") for m in req["messages"]
                                   if m["role"]=="system" and isinstance(m.get("content"),list)
                                   for part in m["content"] if isinstance(part,dict)):
                            continue
                    original = case["original_calls"]
                    if len(original)>1 or any(parsed(c)[0]=="bash" and re.search(r"&&|;|\|",parsed(c)[1]["command"]) for c in original):
                        candidates.append((case,original))
                except (KeyError,ValueError,OSError):
                    continue
    older = DIST / "real-repo-pilot/captures"
    pilot_details = []
    repos = {r["repository"]:r for r in index.values() if r["provenance"]=="pilot"}
    for file in sorted(older.glob("**/response.json.gz")):
        repo=file.relative_to(older).parts[0]
        capture=file.parent
        marker="continued" if "continued" in capture.parts else "native"
        response=unpack(file)
        if not response.get("choices"):
            continue
        req=unpack(capture/"request.json.gz")
        choice=response["choices"][0]
        calls=choice["message"].get("tool_calls") or []
        if len(calls)<2 and not any(parsed(c)[0]=="bash" and re.search(r"&&|;|\|",parsed(c)[1]["command"]) for c in calls):
            continue
        base=repos.get(repo)
        record=dict(repository=repo,branch=marker,turn=capture.name,raw_calls=len(calls),
                    provider=response.get("provider"),model=response.get("model",req.get("model")),
                    effort=req.get("reasoning"),context=(response.get("usage") or {}).get("prompt_tokens"),
                    in_training_split=bool(base and repo not in held))
        pilot_details.append(record)
        if not base or repo in held or not record["context"] or not (capture/"before.json").exists():
            continue
        case={**base,"id":f"{repo}-{marker}-{capture.name.removeprefix('turn-')}",
              "request":str((capture/"request.json.gz").relative_to(DIST)),
              "snapshot":str((capture/"before.json").relative_to(DIST)),
              "source_response":str(file.relative_to(DIST)),
              "history_tokens":record["context"],"original_calls":calls}
        candidates.append((case,calls))
    def check(item):
        case, calls = item
        try:
            with TemporaryDirectory(prefix="inkling-curriculum-mine-") as tmp:
                work = stage(case,Path(tmp)/"repo")
                req = request(case)
                text, paths, proof = known_from(req,work)
                anchor = [grounding(work,c,text,paths,proof,initial=False) for c in calls]
                effects = assessment(case,calls)
                if not effects:
                    return None
                kind = "observed-shell-composition" if len(calls)==1 else "observed-native-multi"
                evidence = dict(id=case["id"], repository=case["repository"], request=case["request"],
                       revision=case["revision"], context=case["history_tokens"], kind=kind,
                       calls=effects["calls"], grounding=anchor, variants=[])
                if len(calls)==2 and all(anchor):
                    target = gold_pair(case,calls,anchor,[])
                    if target and case["id"] not in index:
                        target["split"]="development"
                        return evidence,target
                return evidence,None
        except (ValueError,OSError,KeyError,AssertionError,subprocess.SubprocessError):
            return None
    with ThreadPoolExecutor(max_workers=3) as pool:
        reviewed = [r for r in pool.map(check,candidates) if r]
    for evidence, target in reviewed:
        if target and evidence["id"] not in found:
            found[evidence["id"]] = target
    dump(RESULT / "mined.json", {"observed":len(candidates),"validated":[r[0] for r in reviewed],
                                 "discovered":list(found.values()), "pilot_structural_inventory":pilot_details})
    print("Observed grouped calls",len(candidates),"replayable",len(reviewed),"new states",len(found),flush=True)
    return found


def clean_target(case, req, message):
    """Run the reviewed units and matching response with guarded write and replay checks."""
    calls = message.get("tool_calls") or []
    g = grade(case, req, calls)
    # A credited write must match the intended final source effect. This closes
    # the archived grader's substring-credit path for writes with incidental changes.
    if g["started_implementation"] and g["coverage"] == 1:
        gold = assessment(case,case[GOLD])
        actual = assessment(case,calls)
        if not gold or not actual or gold["snapshot_after"] != actual["snapshot_after"]:
            # Compare AST equivalence for formatting-only Python variants.
            from evaluate import ast_equal
            with TemporaryDirectory(prefix="inkling-curriculum-effects-") as tmp:
                expected, found = [stage(case,Path(tmp)/n) for n in ("expected","found")]
                for work in (expected,found):
                    known_from(req,work)
                def effects(work, actions):
                    return {name: r.primary["after"] for c in actions
                            for r in [work.apply(c)] for name in r.writes}
                e,f = effects(expected,case[GOLD]),effects(found,calls)
                if not e or e.keys()!=f.keys() or not all(ast_equal(name,e[name],f[name]) for name in e):
                    g["calls"].append({"label":"scope-mismatch","units":[]})
    return g


def screening(index, historical, new, limit):
    seen = {}
    ledger_file = RESULT / "screen-ledger.json"
    ledger = load(ledger_file) if ledger_file.exists() else {}
    fixture_ids = [k for k in new if k.startswith("fixture-")]
    # New grounded historical successes and narrow controlled fixtures are the top priority.
    selected = fixture_ids + [k for k in new if k not in fixture_ids]
    historical_candidates = [k for k,r in historical.items() if r["split"]=="development"
              and r["screen"]["wins"]>0 and k in index and r["category"] in CATEGORIES]
    selected = list(dict.fromkeys(selected))[:28]
    selected = [i for i in selected if index[i]["history_tokens"]<=42000]
    if len(selected) < 18:
        # Screen difficult states only where the archive records a useful original action;
        # comparable pre-existing successes otherwise carry forward without another paid draw.
        selected += [k for k in sorted(historical_candidates, key=lambda k:index[k]["history_tokens"])
                     if k not in selected and historical[k]["screen"]["wins"]==historical[k]["screen"]["n"]
                     and index[k]["category"] in {"multi-file-edit","necessary-sequential"}][:6]
    creds = load_key(Path(os.environ["HARVEST_CREDENTIAL_FILE"]))
    def draw(job):
        case, raw, key = job
        ok, attempts = provider(raw,creds)
        file = RESULT / "screen" / f"{key}.json.gz"
        pack(file,{"request":raw,"attempts":attempts})
        r = attempts[-1]["response"]
        usage = r.get("usage") or {}
        cost = sum((a["response"].get("usage") or {}).get("cost",0) for a in attempts)
        summary = dict(id=case["id"], route="primeintellect/flex", model=r.get("model"),
                       provider=r.get("provider"), ok=ok, cost=cost, seconds=attempts[-1]["seconds"],
                       seed=raw["seed"], status=attempts[-1]["http_status"])
        if ok:
            choice=r["choices"][0]
            g=clean_target(case,raw,choice["message"])
            summary.update(g,finish=choice["finish_reason"],usage=usage,input=usage.get("prompt_tokens",0),
                           binary=passed(g,case["category"],choice["finish_reason"]))
        dump(file.with_suffix("").with_suffix(".json"),summary)
        return key,summary

    for round_no in range(1,5):
        jobs = []
        for key in selected:
            case = index[key]
            prior = [v for v in seen.get(key,[]) if v["ok"]]
            if round_no > 2 and (len(prior)<2 or (sum(v["binary"] for v in prior)==0
                        and case["category"] not in {"mixed-implementation-retrieval","same-file-consolidation","multi-file-edit"})):
                continue
            jid=f"{key}-{round_no:02d}"
            file=RESULT/"screen"/f"{jid}.json"
            if file.exists():
                seen.setdefault(key, []).append(load(file))
                continue
            if jid in ledger or len(ledger) >= limit:
                continue
            req = body(case,request(case),seed_for(case,52000+round_no))
            req["max_tokens"]=OUTPUT
            reserve=(case["history_tokens"]+7500)*ROUTES["flex"][2]+OUTPUT*ROUTES["flex"][3]
            if sum(r["bound"] for r in ledger.values())+reserve > LIMIT:
                continue
            ledger[jid]={"bound":reserve}
            jobs.append((case,req,jid))
        dump(ledger_file,ledger)
        with ThreadPoolExecutor(max_workers=5) as pool:
            for jid,r in pool.map(draw,jobs):
                if r["ok"]:
                    ledger[jid]["bound"]=max(r["cost"],0)
                seen.setdefault(r["id"], []).append(r)
                dump(ledger_file,ledger)
        print("Round",round_no,"requests",len(jobs),"retained",sum(map(len,seen.values())),
              "total reserved/billed",round(sum(v["bound"] for v in ledger.values()),4),flush=True)
    dump(RESULT/"screen-summary.json",{k: summarize([r for r in rr if r["ok"]],index[k]["category"])
                       for k,rr in seen.items()})


def narrow_real(original):
    proposals = {
        "itsdangerous-r011": (
            "Add a keyword-only default to Serializer.loads_unsafe in serializer.py. If invalid signed data has no recoverable payload, return (False, default). Preserve recovery of unsigned payloads and the existing default behavior. Leave TimedSerializer, documentation and tests for a later change.",
            "Limit work to one already-read method. Both the signature and no-payload return must change together."),
        "pluggy-r015": (
            "Add PluginManager.get_plugin_names(), returning currently registered and unblocked plugin names in registration order. Also inspect the beginning of the API reference to identify where this new method should be documented later. Leave the documentation and tests unchanged.",
            "The manager source anchor is known. The independent API reference read will inform later documentation."),
    }
    cases = {}
    for source,(task,detail) in proposals.items():
        base=original[source]
        req=request(base)
        user=next(m for m in req["messages"] if m["role"]=="user")
        if not isinstance(user["content"],str):
            user["content"]=[p for p in user["content"] if p.get("type")!="text"]+[{"type":"text","text":task}]
        else:
            user["content"]=task
        name="narrow-"+source
        saved=RESULT/"fixtures"/(name+".json.gz")
        pack(saved,req)
        case={**base,"id":name,"task":task,"source_state":source,
              "request":str(saved.relative_to(DIST)),"scope_change":detail}
        verified=assessment(case,case[GOLD])
        with TemporaryDirectory(prefix="inkling-variant-") as tmp:
            work=stage(case,Path(tmp)/"repo")
            evidence=known_from(req,work)
            anchors=[grounding(work,c,*evidence,initial=True) for c in case["operation_units"]]
        if verified and all(anchors) and grade(case,req,case[GOLD])["coverage"]==1:
            cases[name]={**case,"validation":verified,"narrowed_evidence":anchors}
    return cases


def audit_targets(original, new, historical):
    positive = [k for k,x in historical.items() if x["split"]=="development"
                and 0<x["screen"]["wins"]<x["screen"]["n"]]
    screen=load(RESULT/"screen-summary.json")
    ids=list(dict.fromkeys(positive+list(new)+[k for k,r in screen.items() if r["wins"]]))
    index = original | new

    def check(key):
        case=index[key]
        req=request(case)
        calls=case[GOLD]
        category=case["category"]
        def score(action):
            g=clean_target(case,req,{"tool_calls":action})
            return passed(g,category,"tool_calls")
        check_result={"id":key,"category":category,"target":score(calls),
                      "empty":score([]),"duplicated_first":score(calls+[calls[0]]),
                      "omissions":[score(calls[:i]+calls[i+1:]) for i in range(len(calls))]}
        checked=[]
        for file in (H/"cloud/download/next-actions"/key/"A").glob("*.json.gz"):
            data=unpack(file)
            last=data["attempts"][-1]["response"]
            if not last.get("choices"):
                continue
            c=last["choices"][0]
            g=clean_target(case,data["request"],c["message"])
            checked.append(passed(g,category,c["finish_reason"]))
        check_result["raw_historical_n"]=len(checked)
        check_result["raw_historical_wins"]=sum(checked)
        return check_result

    with ThreadPoolExecutor(max_workers=3) as pool:
        audit=list(pool.map(check,ids))
    dump(RESULT/"validator-audit.json",audit)
    print("Audited",len(audit),"targets and",sum(e["raw_historical_n"] for e in audit),"archived raw draws",flush=True)


def main():
    a=argparse.ArgumentParser()
    a.add_argument("mode",choices=("archive","screen","audit"))
    a.add_argument("--limit",type=int,default=MAX_DRAWS)
    args=a.parse_args()
    assert sys.platform == "linux"
    isolate()
    original = {c["id"]:c for c in rows()}
    historical = historic(original)
    if args.mode=="archive":
        new = mine(original)
        from few_shot_fixture import fixtures
        new.update(fixtures(original))
        new.update(narrow_real(original))
        dump(RESULT/"new-states.json",new)
        return
    new = load(RESULT/"new-states.json")
    if args.mode=="audit":
        audit_targets(original,new,historical)
    else:
        screening(original | new,historical,new,min(args.limit,MAX_DRAWS))

if __name__=="__main__":
    main()
