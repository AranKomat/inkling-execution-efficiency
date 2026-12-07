"""Audit saved contexts and run matched V3-only menu and effort comparisons."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from decimal import Decimal
import gzip
import json
from pathlib import Path
import random
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent.parent
SOURCE = HERE.parent/"few-shot/experiment"
sys.path.insert(0,str(AUDIT/"next-action-v3.1"))
import sample
from review_cards import response, simple_call

ARCHIVED = ("textual-im-004","cattrs-im-009","true-im-014","cattrs-im-035","textual-im-116","true-im-033")


def read(path):
    return json.loads(path.read_text())


def body(case):
    return json.loads(gzip.decompress((SOURCE/"prefixes"/f"{case}.v3.json.gz").read_bytes()))


def stats():
    results = read(SOURCE/"results.json")["rows"]
    targets = {c["case"]:c for c in read(AUDIT/"next-action-v3.1/reviewed-targets.json")+read(SOURCE/"fresh-targets.json")}
    rows = []
    for name in sorted({r["case"] for r in results}):
        data = body(name)
        arr = [m["tool_calls"] for m in data["messages"] if m.get("tool_calls")]
        control = [r for r in results if r["case"]==name and r["variant"]=="v3"]
        rows.append({"case":name,"cohort":control[0]["cohort"],"kind":targets[name]["kind"],
            "eligible":control[0]["eligible"],"gold_units":len(targets[name]["reviewed_target"]),
            "prompt_tokens":median(r["prompt"] for r in control),"prior_call_turns":len(arr),
            "prior_single":sum(len(a)==1 for a in arr),"prior_multi":sum(len(a)>1 for a in arr),
            "prior_tool_observations":sum(m["role"]=="tool" for m in data["messages"]),
            "tools":[t["function"]["name"] for t in data["tools"]],
            "history_effort":"xhigh" if control[0]["cohort"]=="archived" else "medium",
            "sampling_effort":data["reasoning"]["effort"],
            "by_arm":{v:{"num_valid_batches":sum(r["valid_batched"] for r in results if r["case"]==name and r["variant"]==v),
                         "num_multi_arrays":sum(r["total_calls"]>1 for r in results if r["case"]==name and r["variant"]==v)}
                      for v in ("v3","a","b")}})
    sample.write(HERE/"context-features.json",rows)
    return rows


def run():
    rows=stats()
    full_tools=body("textual-im-004")["tools"]
    builds={}
    for row in rows:
        name=row["case"]
        if row["cohort"]=="fresh":
            for condition in ("narrow","full"):
                d=body(name)
                if condition=="full":d["tools"]=full_tools
                builds[name,condition]=d
        elif name in ARCHIVED:
            for condition in ("medium","xhigh"):
                d=body(name)
                d["reasoning"]["effort"]=condition
                builds[name,condition]=d
    queue=[(name,condition,repeat) for name,condition in builds for repeat in (1,2)]
    random.Random(32148).shuffle(queue)
    plan=[(f"m{i:02d}",{"case":name,"source_arm":"im"},condition,r) for i,(name,condition,r) in enumerate(queue,1)]
    sample.OUT=HERE/"matched-samples"
    sample.OUT.mkdir(exist_ok=True)
    def payload(case,condition):
        d=builds[case["case"],condition]
        b=json.dumps(d,separators=(",",":"),ensure_ascii=False).encode()
        return b,sample.cost_bound(b,d,"im")
    sample.payload=payload
    sample.write(HERE/"matched-plan.json",[{"id":i,"case":c["case"],"condition":v,"repeat":r} for i,c,v,r in plan])
    spend=sample.Spend(Decimal("1.40"),[read(p) for p in sample.OUT.glob("*/result.json")])
    key=sample.load_key(sample.CREDENTIAL)
    with ThreadPoolExecutor(max_workers=10) as pool:
        list(pool.map(lambda x:sample.run(x,spend,key),plan))
    result=[]
    for i,c,v,r in plan:
        directory=sample.OUT/i
        d=read(directory/"result.json")
        calls=[simple_call(x) for x in response(d,directory).get("tool_calls",[])]
        u=d["usage"]
        result.append({"id":i,"case":c["case"],"condition":v,"repeat":r,"calls":calls,"status":d["status"],
                       "prompt":u.get("prompt_tokens"),"reasoning":(u.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                       "provider":d["provider"],"cost_usd":d["known_cost_usd"]})
    sample.write(HERE/"matched-results.json",result)
    print(len(result),"matched requests, billed",spend.charged)


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("--sample-matched",action="store_true")
    args=parser.parse_args()
    if args.sample_matched:run()
    else: stats()
