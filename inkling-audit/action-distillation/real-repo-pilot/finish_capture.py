"""Continue isolated pilot captures from saved OpenCode boundaries using strict local replay."""
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from pathlib import Path
import gzip
import json
import sqlite3
import tempfile

from collect import HERE, RUN, ROOT, dump, packed, snapshot, sample
from replay_actions import checkout, Worktree, args, readonly_reasoning

from urllib.request import Request, urlopen


def unpack(path):
    return json.loads(gzip.decompress(path.read_bytes()))


def db_states(path):
    with sqlite3.connect(f"file:{path}?mode=ro",uri=True) as c:
        return {d["callID"]:d["state"] for row in c.execute("select data from part")
                if (d:=json.loads(row[0])).get("type")=="tool"}


def advance(folder, budget, key):
    identity = json.loads((folder/"task.json").read_text())
    original = Path(identity["work"])
    native = sorted(p for p in folder.glob("turn-*") if (p/"response.json.gz").exists())
    tail = native[-1]
    index = int(tail.name.split("-")[-1])
    prefix = unpack(tail/"request.json.gz")
    last = unpack(tail/"response.json.gz")
    continuation = folder/"continued"
    continuation.mkdir()
    states = db_states(original.parent/"data/opencode/opencode.db")
    root = Path(tempfile.mkdtemp(prefix="inkling-followup-")).resolve()/"work"
    state = json.loads((tail/"before.json").read_text())
    checkout(root, Path("/tmp")/f"inkling-pilot-repo-{folder.name}", state)
    repo = Worktree(root, original)
    successful_calls = {m["tool_call_id"] for m in prefix["messages"] if m["role"]=="tool" and
                        not (str(m.get("content")).startswith(("Tool error","Error","ripgrep execution failed")))}
    for m in prefix["messages"]:
        for c in m.get("tool_calls") or []:
            n,a=args(c)
            if n=="read" and c["id"] in successful_calls:
                try: repo.reads.add(repo.path(a["filePath"]))
                except ValueError: pass
    def forward(data, previous=None):
        msg = readonly_reasoning(data["choices"][0]["message"])
        calls = msg.get("tool_calls") or []
        prefix["messages"].append(msg)
        events=[]
        for c in calls:
            ok, out = repo.execute(c)
            if previous and (captured:=states.get(c["id"])) and captured.get("status")=="completed" and ok:
                out=captured["output"]
            prefix["messages"].append({"role":"tool","tool_call_id":c["id"],"content":out})
            events.append({"id":c["id"],"ok":ok,"output":out})
        return events
    first = forward(last, True)
    dump(continuation/"boundary-tool-results.json",first)
    for turn in range(index+1, max(index+7,16)):
        if not last["choices"][0]["message"].get("tool_calls"):
            break
        step = continuation/f"turn-{turn:02d}"
        step.mkdir()
        raw=json.dumps(prefix,ensure_ascii=False,separators=(",",":")).encode()
        reserve=sample.cost_bound(raw,prefix,"im")
        if not budget.reserve(reserve):
            break
        packed(step/"request.json.gz",prefix)
        dump(step/"before.json",snapshot(root))
        charge=None
        try:
            req=Request(sample.ENDPOINT,data=raw,headers={"Authorization":"Bearer "+key,
                       "Content-Type":"application/json","X-Title":"Real repo continuation pilot"})
            with urlopen(req,timeout=75) as result:
                last=json.load(result)
            charge=last.get("usage",{}).get("cost")
            packed(step/"response.json.gz",last)
            dump(step/"result.json",{"cost_usd":charge,"status":"ok"})
        except OSError as exc:
            dump(step/"result.json",{"status":type(exc).__name__})
            break
        finally:
            budget.settle(reserve,charge)
        dump(step/"tool-results.json",forward(last))
    dump(continuation/"final.json",snapshot(root))
    print(folder.name,"after native turn",index,"replayed branches stored",len(list(continuation.glob("turn-*"))),flush=True)


if __name__=="__main__":
    key=sample.load_key(sample.CREDENTIAL)
    budget=sample.Spend(Decimal("2"),[])
    folders=sorted(p for p in RUN.iterdir() if not (p/"continued").exists())
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(lambda p:advance(p,budget,key),folders))
    print("Continuation calls billed",budget.charged)
