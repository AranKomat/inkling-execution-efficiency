"""Summarize saved acquisition, sampling, and branch evidence without rerunning work."""
from collections import Counter, defaultdict
import gzip
from math import fsum
from pathlib import Path
from statistics import mean, median

from collect import HERE, dump, load, v3
from environment import parsed, unpack

ROOTS=("setup-attempt-1","setup-attempt-2","interrupted-runs","trajectories","recovered","finished")

def acquisition(trial):
    provider=[]
    for d in sorted(trial.glob("turn-*")):
        for p in sorted(d.glob("response-*.json.gz")):
            response=unpack(p)
            reqfile=d/p.name.replace("response","request")
            if not reqfile.exists():
                continue
            req=unpack(reqfile)
            tool_bearing=bool(req.get("tools"))
            m=next(iter(response.get("choices") or []),{}).get("message") or {}
            info=d/p.name.removesuffix(".gz")
            metrics=load(info) if info.exists() else {}
            usage=response.get("usage") or {}
            actions=m.get("tool_calls") or []
            calls=[]
            for item in actions:
                try:
                    calls.append(parsed(item))
                except (ValueError,KeyError):
                    pass
            provider.append({"turn":d.name,"tool_bearing":tool_bearing,"provider":response.get("provider"),
                "model":response.get("model"),"route":req.get("provider"),"effort":req.get("reasoning",{}).get("effort"),
                "response_id":response.get("id"),"status":metrics.get("status"),
                "latency":metrics.get("http_elapsed_seconds"),"usage":usage,"tools":[t["function"]["name"] for t in req.get("tools",[])],
                "actions":calls,"stop":next(iter(response.get("choices") or []),{}).get("finish_reason")})
    build=[a for a in provider if a["tool_bearing"] and a["response_id"]]
    tools=Counter(name for a in build for name,arg in a["actions"])
    previous=set()
    repeats=0
    mixed=0
    native_multi=0
    shell_composed=0
    for turn in build:
        actions=turn["actions"]
        names={n for n,_ in actions}
        native_multi+=len(actions)>1
        mixed+=len(names)>1
        for n,a in actions:
            if n in ("edit","write","apply_patch"):
                previous.clear()
            elif n in ("read","grep","glob","bash"):
                key=(n,repr(sorted(a.items())))
                repeats+=key in previous
                previous.add(key)
            if n=="bash" and " && " in a.get("command",""):
                shell_composed+=1
    ledger=trial/"ledger.json"
    metadata=load(trial/"provenance.json") if (trial/"provenance.json").exists() else {}
    outcome=load(trial/"outcome.json") if (trial/"outcome.json").exists() else {}
    for f in ("verifier-corrected.json",):
        if (trial/f).exists():
            outcome["verifier"]=load(trial/f)
    return {"trial":trial.name,"location":str(trial.relative_to(HERE)),"meta":metadata,"outcome":outcome,
        "calls_with_tools":len(build),"tools":dict(tools),"native_multi":native_multi,"heterogeneous_turns":mixed,
        "repeat_identical_read_request_lower_bound":repeats,"shell_and_compositions":shell_composed,
        "cost_usd":fsum(a["usage"].get("cost",0) for a in provider),
        "unsettled_usd":load(ledger).get("held_usd",0) if ledger.exists() else 0.,
        "prompt":sum(x["usage"].get("prompt_tokens",0) for x in provider),
        "cached":sum((x["usage"].get("prompt_tokens_details") or {}).get("cached_tokens",0) for x in provider),
        "reasoning":sum((x["usage"].get("completion_tokens_details") or {}).get("reasoning_tokens",0) for x in provider),
        "output":sum(x["usage"].get("completion_tokens",0) for x in provider),
        "provider_seconds":fsum(x["latency"] or 0. for x in provider),
        "request_routes":[{"model":x["model"],"provider":x["provider"],"route":x["route"],"effort":x["effort"],"tools":x["tools"]}
                          for x in build[:1]],"observed_http_failures":Counter(x["status"] for x in provider if x["status"] not in (200,None))}

def selected(all_runs):
    choices={}
    for x in all_runs:
        if not x["location"].startswith(("trajectories/","recovered/","finished/")):
            continue
        checked=x["outcome"].get("verifier",{})
        if not checked.get("passed"):
            continue
        incumbent=choices.get(x["trial"])
        def prefer(r):
            return (r["outcome"].get("exit_code")==0, r["location"].startswith("trajectories/"),
                    r["location"].startswith("finished/"))
        if incumbent is None or prefer(x)>prefer(incumbent):
            choices[x["trial"]]=x
    return choices

def samples():
    out=defaultdict(list)
    for f in (HERE/"next-actions").glob("*/*/*.json"):
        x=load(f)
        if x["ok"]:
            out[x["condition"]].append(x)
    groups={}
    for condition,items in sorted(out.items()):
        counts=Counter(c["label"] for x in items for c in x["calls"])
        groups[condition]={"n":len(items),"batch":sum(x["valid_batch"] for x in items),
                          "heterogeneous":sum(x["heterogeneous"] for x in items),
                          "single_command_or_consolidation":sum(x["single_call_composition"] for x in items),
                          "proper_stop":sum(x["appropriate_stop"] for x in items),
                          "coverage":mean(x["coverage"] for x in items),"cost":fsum(x["cost"] for x in items),
                          "input_median":median(x["input"] for x in items),"call_outcomes":counts}
    return groups

def native():
    groups=defaultdict(list)
    costs=Counter()
    for f in (HERE/"native-responses").glob("*/*/*/*.json"):
        x=load(f)
        y=f"{x['id']}/{x['model']}/{x['condition']}"
        groups[y].append(x)
        if x["model"]=="small":
            k=x["cached"] or 0
            costs["small_estimate"]+=(.3*(x["input"]-k)+.03*k+x["output"])/1e6
    return {k:{"n":len(a),"batch":sum(x.get("valid_batch",False) for x in a),
               "coverage":mean(x.get("coverage",0) for x in a),
               "stops":sum(x.get("appropriate_stop",False) for x in a),
               "faults":sum(x.get("faults",0) for x in a),
               "parse_errors":sum(bool(x["parse_error"]) for x in a)} for k,a in sorted(groups.items())},dict(costs)

def branch():
    groups=defaultdict(list)
    for f in (HERE/"branches").glob("*/*/*/outcome.json"):
        o=load(f)
        if "rounds" in o:
            groups[o["id"],o["mode"]].append(o)
    def tally(k,a):
        rounds=[r for x in a for r in x["rounds"] if r.get("ok")]
        return {"draws":len(a),"passing":sum(x["verifier"]["passed"] for x in a),
                "requests":len(rounds),"inference_usd":fsum(x["usage"].get("cost",0) for x in rounds),
                "input":sum(x["usage"].get("prompt_tokens",0) for x in rounds),
                "generated":sum(x["usage"].get("completion_tokens",0) for x in rounds),
                "provider_seconds":fsum(x["seconds"] for x in rounds),
                "tool_calls":sum(len(x["effects"]) for x in rounds),
                "failed_tool_calls":sum(not e["ok"] for x in rounds for e in x["effects"])}
    return {"/".join(k):tally(k,a) for k,a in sorted(groups.items())}

def main():
    v3()
    runs=[acquisition(p) for name in ROOTS for p in sorted((HERE/name).glob("*--*"))]
    native_groups,native_cost=native()
    summary={"acquisition":runs,"best_verified_runs":selected(runs),
             "billed_acquisition_usd":fsum(r["cost_usd"] for r in runs),
             "unsettled_acquisition_usd":fsum(r["unsettled_usd"] for r in runs),
             "environment_compute_usd":0.0,"local_cost_measurement":"No cloud instances used. Laptop power was not separately metered.",
             "sampling":samples(),"native":native_groups,"native_costs":native_cost,"branches":branch(),
             "native_episodes":[load(p) for p in sorted((HERE/"native-episodes").glob("*/*/outcome.json"))]}
    dump(HERE/"summary.json",summary)
    print("Acquisitions",len(runs),"passing best",len(summary["best_verified_runs"]),
          "metered",summary["billed_acquisition_usd"],"samples",sum(v["n"] for v in summary["sampling"].values()))
if __name__=="__main__":
    main()
