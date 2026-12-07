"""Execute supported sampled tools and score coverage against grounded pilot actions."""
import ast
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import tempfile

from train import HERE, PILOT, data, load, save
sys.path.insert(0,str(PILOT))
from replay_actions import Worktree, args, checkout

READ_ONLY=("read","grep","glob")
WRITES=("edit","write")
ALLOWED=READ_ONLY+WRITES+("todowrite",)
RUBRIC_VERSION=3
# These are the decision-relevant facts inside large reviewed retrieval ranges.
# A shorter observation earns the unit when it still delivers all these facts.
RETRIEVAL_FACTS={
    ("boltons-native-02",1):("boltons/strutils.py",("def bytes2human","for (size, symbol)","return '{hnbytes:.")),
    ("boltons-native-04",1):("tests/test_strutils.py",("def test_bytes2human","assert")),
    ("prettytable-native-02",1):("src/prettytable/prettytable.py",("def get_formatted_string","def get_csv_string","csv.writer")),
    ("prettytable-native-03",1):("src/prettytable/prettytable.py",("def get_formatted_string","return self.get_csv_string")),
    ("prettytable-native-03",2):("src/prettytable/prettytable.py",("def get_csv_string","csv.writer","csv_writer.writerow(row)")),
    ("prettytable-native-04",1):("src/prettytable/prettytable.py",("def get_csv_string","csv.writer","csv_writer.writerow(row)")),
}


def call_native(call, i):
    return {"id":f"eval-{i}", "type":"function","function":{
        "name":call["name"],"arguments":json.dumps(call["arguments"],ensure_ascii=False,separators=(",",":"))}}


def schema_valid(name, a, tools):
    if name not in tools or name not in ALLOWED or not isinstance(a,dict):
        return False
    schema=tools[name]
    if not set(schema.get("required",[])) <= a.keys() <= schema["properties"].keys():
        return False
    types={"string":str,"integer":int,"boolean":bool,"number":(int,float),"array":list,"object":dict}
    return all(type(v) in t if isinstance(t,tuple) else type(v) is t
               for k,v in a.items() if (t:=types.get(schema["properties"][k].get("type"))) is not None)


def observations(req, repo):
    settled={m["tool_call_id"]:m["content"] for m in req["messages"] if m["role"]=="tool"}
    prior=[]
    for m in req["messages"]:
        for c in m.get("tool_calls") or []:
            if c["id"] not in settled:
                continue
            name,a=args(c); result=settled[c["id"]]
            if isinstance(result,list):
                result="\n".join(x.get("text","") for x in result if isinstance(x,dict))
            if not isinstance(result,str) or result.startswith(("Tool error","Error","ripgrep execution failed")):
                continue
            p=path_of(repo,name,a)
            if name=="read" and "<type>file</type>" in result and p is not None:
                repo.reads.add(p)
            prior.append({"name":name,"arguments":a,"output":result,"path":p})
    return prior


def path_of(repo,name,a):
    from_arg="filePath" if name in ("read",*WRITES) else "path" if name in ("glob","grep") else None
    if from_arg is None:
        return None
    try:
        return repo.path(a.get(from_arg,"."))
    except (ValueError,TypeError):
        return None


def rel(repo,path):
    if path is None:return None
    return str(path.relative_to(repo.root))


def numbered(content):
    return {int(m[1]):m[2] for m in re.finditer(r"(?m)^(\d+): (.*)$",content)}


def hits(output):
    return {re.sub(r"^\./","",line) for line in output.splitlines() if re.search(r":\d+:",line)}


def hash_file(p):
    return sha256(p.read_bytes()).hexdigest() if p is not None and p.is_file() else None


def source_effect(path, normalize_tabulate_help=False):
    """Fingerprint Python semantics while tolerating formatting-only edits."""
    if path is None or path.suffix not in (".py",".pyi") or not path.is_file():
        return None
    try:
        tree=ast.parse(path.read_text())
    except (OSError,SyntaxError,UnicodeError,ValueError):
        return None
    if normalize_tabulate_help:
        pattern=r"(Supported output formats:\s*)([^.]+)(\.)"
        for node in ast.walk(tree):
            if isinstance(node,ast.Constant) and isinstance(node.value,str) and "Supported output formats:" in node.value:
                node.value=re.sub(pattern, lambda m:m[1]+", ".join(sorted(z.strip() for z in m[2].split(",")))+m[3], node.value)
    return sha256(ast.dump(tree,include_attributes=False).encode()).hexdigest()


def equivalent(fresh, target):
    n,a=fresh["name"],fresh["arguments"]
    t,b=target["name"],target["arguments"]
    if fresh["path"]==target["path"]:
        if n in WRITES and t in WRITES:
            return (fresh["post_hash"] is not None and fresh["post_hash"]==target["post_hash"]
                    or fresh["semantic_hash"] is not None and fresh["semantic_hash"]==target["semantic_hash"])
        if n==t=="read":
            x,y=numbered(fresh["output"]),numbered(target["output"])
            return bool(y) and y.items()<=x.items() or fresh["output"]==target["output"]
        if n==t=="glob":
            return frozenset(target["output"].splitlines())<=frozenset(fresh["output"].splitlines()) and fresh["output"]!="No files found"
    if n==t=="grep":
        x,y=hits(fresh["output"]),hits(target["output"])
        return bool(y) and y<=x
    return False


def enough_facts(row_id,unit,fresh):
    spec=RETRIEVAL_FACTS.get((row_id,unit))
    if spec is None or fresh["name"] not in READ_ONLY:
        return False
    path, need=spec
    output=fresh["output"]
    if fresh["name"]=="grep":
        output="\n".join(line for line in output.splitlines() if line.startswith(path+":"))
    elif fresh["path"]!=path:
        return False
    return all(part in output for part in need)


def stale(fresh, prior):
    n,a=fresh["name"],fresh["arguments"]; p=fresh["path"]
    for prev in reversed(prior):
        t=prev["name"]
        if t in WRITES and (n in ("grep","glob") or p==prev["path"]):
            return False
        if n!=t or p!=prev["path"]:continue
        if n=="read":
            x,y=numbered(fresh["output"]),numbered(prev["output"])
            if x and x.items()<=y.items():return True
        if n in ("glob","grep") and a.get("pattern")==prev["arguments"].get("pattern") and a.get("include")==prev["arguments"].get("include"):
            return True
    return False


def record(repo,call,i,row_id=None):
    n,a=call["name"],call["arguments"]
    p=path_of(repo,n,a)
    try:
        ok,out=repo.execute(call_native(call,i))
    except (ValueError,OSError,TypeError) as exc:
        ok,out=False,str(exc)
    edited=ok and n in WRITES
    normalize_help=row_id=="tabulate-continued-12" and rel(repo,p)=="tabulate/cli.py"
    return {**call,"path":p,"output":out,"ok":ok,"post_hash":hash_file(p) if edited else None,
            "semantic_hash":source_effect(p,normalize_help) if edited else None}


def grade(row, sample):
    source=PILOT/row["original_request"]
    q=json.loads(gzip.decompress(source.read_bytes()))
    tools={t["function"]["name"]:t["function"]["parameters"] for t in q["tools"]}
    state=load(source.parent/"before.json")
    identity=load(PILOT/"captures"/row["repository"]/"task.json")
    incoming=Path(identity["work"])
    original=Path(f"/tmp/inkling-pilot-repo-{row['repository']}")
    with tempfile.TemporaryDirectory(prefix="action-sft-eval-") as tmp:
        base=Path(tmp).resolve()
        def branch(name):
            p=base/name
            checkout(p,original,state)
            r=Worktree(p,incoming)
            return r,observations(q,r)
        gold,_=branch("reviewed")
        wanted=[]
        for i,c in enumerate(row["reviewed_target"]):
            n,a=args(c)
            result=record(gold,{"name":n,"arguments":a},i,row["id"])
            assert result["ok"],(row["id"],c,result["output"])
            result["path"]=rel(gold,result["path"])
            wanted.append(result)
        work,prior=branch("sampled")
        judged=[]
        observed=[]
        for i,call in enumerate(sample["calls"]):
            n,a=call["name"],call["arguments"]
            if not schema_valid(n,a,tools):
                judged.append({"label":"invalid","reason":"unknown tool or schema mismatch","covers":[]})
                observed.append(None)
                continue
            p=path_of(work,n,a)
            if n in WRITES and p is None:
                judged.append({"label":"invalid","reason":"write outside worktree","covers":[]})
                observed.append(None)
                continue
            if any(prev and p is not None and prev["path"]==p and (n in WRITES or prev["name"] in WRITES)
                   and n not in ("grep","glob") for prev in observed):
                judged.append({"label":"conflict","reason":"same-file read/write or write/write overlap","covers":[]})
                observed.append(None)
                continue
            got=record(work,call,i,row["id"])
            observed.append(got)
            comp={**got,"path":rel(work,got["path"])}
            covers=[j+1 for j,w in enumerate(wanted) if got["ok"]
                    and (equivalent(comp,w) or enough_facts(row["id"],j+1,comp))]
            if not got["ok"]:
                label,reason="invalid",got["output"][:400]
            elif covers and not set(covers)-{m for j in judged for m in j["covers"]}:
                label,reason="redundant","operation already covered in this response"
            elif covers:
                label,reason="useful","matches reviewed retrieval or applied replacement"
            elif stale(got,prior):
                label,reason="redundant","same evidence already in the input"
            elif n=="todowrite":
                label,reason="unneeded","plan update does not advance the reviewed decision"
            elif got["output"]=="No files found":
                label,reason="unneeded","search returned no matches"
            else:
                label,reason="unreviewed","executable alternative without verified equivalence"
            judged.append({"label":label,"reason":reason,"covers":covers,"path":comp["path"],
                           "output_head":got["output"][:550],"post_hash":got["post_hash"],
                           "semantic_hash":got["semantic_hash"]})
        # Re-check searches against modified state, which catches answer-changing overlap.
        for i,got in enumerate(observed):
            if not got or not got["ok"] or got["name"] not in ("grep","glob"):
                continue
            later_writes=any(e and e["ok"] and e["name"] in WRITES for j,e in enumerate(observed) if j!=i)
            if later_writes:
                baseline,_=branch(f"search-{i}")
                before=record(baseline,{k:got[k] for k in ("name","arguments")},i)
                after=record(work,{k:got[k] for k in ("name","arguments")},i)
                if before["ok"] and after["ok"] and before["output"]!=after["output"]:
                    judged[i].update(label="conflict",reason="concurrent write changes retrieval",covers=[])
        return judged


def main():
    rows,_,_=data()
    paths=sorted(p for p in (HERE/"evaluation").glob("*/*.json") if p.name!="checkpoint.json")
    output=HERE/"graded"
    def job(p):
        e=load(p)
        r=rows["A"][e["id"]]
        dest=output/p.parent.name/p.name
        dest.parent.mkdir(exist_ok=True,parents=True)
        sample_hash=sha256(json.dumps([s["sample_tokens"] for s in e["free"]]).encode()).hexdigest()
        if dest.exists() and load(dest).get("key")==[RUBRIC_VERSION,sample_hash]:
            return
        grades=[grade(r,s) if s["calls"] else [] for s in e["free"]]
        save(dest,{"id":e["id"],"model":e["model"],"key":[RUBRIC_VERSION,sample_hash],"actions":grades})
    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(job,paths))
    print("Executed and graded",len(paths),"model/decision pairs")


if __name__=="__main__":
    main()
