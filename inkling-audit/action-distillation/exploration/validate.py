"""Check native prefix provenance, reviewed action dependencies and selected edits."""
import ast
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from grade import DEEP, EDITS, HERE, LOCAL, PILOT, ROOT, RETRIEVAL, dump, edit_file, evaluate, normalized
from grade import path_in, read, request_for, seed_repo, verify_frozen, safe_actions
from archive_source import C, RUN, archived

def action(name, **a):
    return {"function": name, "arguments": a}

def references():
    result = {}
    for case, paths in RETRIEVAL.items():
        if case not in EDITS:
            result[case] = [
                action("read", filePath="/app/"+path, offset=2400, limit=251)
                if path == "narwhals/series.py" else action("read", filePath="/app/"+path)
                for path in paths
            ]
    result["narwhals-im-006"] = [
        action("bash", command="git grep -n -E 'def rolling_(sum|mean|std|var)' -- narwhals")]
    result["textual-im-007"] = [
        action("bash", command="git grep -n -E 'is_vertical_scroll_end|max_scroll_y|def watch_scroll_y|def scroll_end' -- src/textual")]
    pilot = {r["id"]:r for r in read(PILOT/"dataset-review.json")["rows"]}
    for case in EDITS.keys() - {"humanize-native-04"}:
        result[case]=[{"function":n,"arguments":a} for n,a in map(normalized,pilot[case]["reviewed_target"])]
    # Compose an example for review from the complete source already visible in R2.
    with TemporaryDirectory(prefix="inkling-exploration-reference-") as tmp:
        p = Path(tmp).resolve()
        incoming,_ = seed_repo("humanize-native-04",p/"before")
        _,_ = seed_repo("humanize-native-11",p/"later")
        path = "src/humanize/filesize.py"
        source = (p/"before"/path).read_text()
        ref = (p/"later"/path).read_text()
        args = next(a["arguments"] for a in result["humanize-native-11"] if a["arguments"]["filePath"].endswith(path))
        assert ref.count(args["oldString"]) == 1
        ref = ref.replace(args["oldString"],args["newString"],1)
        original = request_for("humanize-native-04","A")
        obs = next(m["content"] for m in original["messages"] if m["role"]=="tool" and "<type>file</type>" in m["content"])
        # The full before-text, including blank lines and all changed anchors, appeared before this decision.
        observed = "\n".join(line.split(": ",1)[1] for line in obs.splitlines() if ": " in line and line.split(": ",1)[0].isdigit())
        assert observed.strip() == source.strip()
        result["humanize-native-04"] = [action("edit",filePath=str(incoming/path),oldString=source,newString=ref),
                                        action("read",filePath=str(incoming/"tests/test_filesize.py"))]
    return result

def snapshot_evidence(case):
    if case not in DEEP:
        return read(PILOT/"captures"/LOCAL[case][0]/LOCAL[case][1]/"before.json")
    task,r,_=DEEP[case]
    trial = C[task]["inkling-max"]
    attempt = trial["wire"]["attempts"][r-1]
    trace = RUN/trial["trace"]
    index=trace.parents[4]/"worktree-checkpoints"/trace.parents[2].name/"index.jsonl"
    body = archived(task,"im",r,"request")[0]
    last_ids = []
    for m in body["messages"][::-1]:
        if m["role"]!="tool":
            break
        last_ids.append(m["tool_call_id"])
    matches=[row for row in map(json.loads,index.read_text().splitlines()) if row["tool_call_ids"]==last_ids[::-1]]
    assert len(matches)==1 and matches[0]["patch_bytes"]==0 and matches[0]["sha256"]==sha256(b"").hexdigest()
    assert matches[0]["before_gateway_request"]==attempt["gateway_request"]
    return {"index":str(index.relative_to(ROOT)),**matches[0]}

def semantic(src):
    return ast.dump(ast.parse(src),include_attributes=False)

def functional(case, actions, expected=None):
    with TemporaryDirectory(prefix="inkling-exploration-probe-") as tmp:
        root=Path(tmp).resolve()/"worktree"
        incoming,commit=seed_repo(case,root)
        observed={}
        for a in actions:
            if a["function"] not in ("edit","write"):
                continue
            file,before,after=edit_file(root,incoming,a["function"],a["arguments"])
            key=str(file.relative_to(root))
            if key not in EDITS[case]:
                raise AssertionError(key)
            observed[key]=semantic(after)
            if expected is not None:
                # Only execute samples whose resulting source AST matches vetted reference code.
                assert expected[key]==observed[key], key
            file.write_text(after)
        if case.startswith("humanize"):
            version_file = root/"src/humanize/_version.py"
            if not version_file.exists():
                version_file.write_text("__version__ = '0.0.0'\n")
            probe = """
import humanize
f=humanize.naturalsize
assert f(10**3) == '1.0 kB'
assert f(10**3, strip_trailing_zeros=True) == '1 kB'
assert f(1024**2,True,strip_trailing_zeros=True) == '1 MiB'
assert f(3141592,format='%.3f',strip_trailing_zeros=True) == '3.142 MB'
assert f(999999,strip_trailing_zeros=True) == '1 MB'
assert f(300,strip_trailing_zeros=True) == '300 Bytes'
assert f(3000,False,True,'%.3f',strip_trailing_zeros=True) == '2.93K'
assert f(-10**3,strip_trailing_zeros=True) == '-1 kB'
"""
            src=root/"src"
        else:
            probe = """
from tabulate import tabulate
from tabulate.cli import _main
rows = [(1,'a')]
assert tabulate(rows, headers=['a','b'],tablefmt='markdown') == tabulate(rows, headers=['a','b'],tablefmt='pipe')
import io, sys
from contextlib import redirect_stdout
class Output(io.StringIO):
    def close(self):
        pass
sys.argv=['tabulate','-f','markdown']
sys.stdin=io.StringIO('1 a\\n')
with redirect_stdout(Output()) as result:
    _main()
assert '|' in result.getvalue()
"""
            src=root
        outcome=subprocess.run([sys.executable,"-I","-c",f"import sys; sys.path.insert(0,{str(src)!r})\n"+probe],
                               text=True,capture_output=True,timeout=10)
        return {"exit":outcome.returncode,"stdout":outcome.stdout,"stderr":outcome.stderr,"commit":commit},observed

def main():
    verify_frozen()
    gold=references()
    results={}
    references_ast={}
    for case, actions in gold.items():
        snapshot=snapshot_evidence(case)
        a=evaluate(case,"A",actions)
        b=evaluate(case,"B",actions)
        assert all(x["coverage"]==1 and (x["valid"] or x["correct_stop"]) for x in (a,b)), (case,a,b)
        entry={"reference_calls":actions,"original":a,"trimmed":b,
               "snapshot":{k:v for k,v in snapshot.items() if k not in ("patch","untracked")},
               "patch_sha256":sha256(snapshot.get("patch","").encode()).hexdigest()}
        if (HERE/"prefixes"/f"{case}-C.json.gz").exists():
            c=evaluate(case,"C",actions)
            assert c["coverage"]==1 and c["valid"], (case,c)
            entry["narrow"]=c
        if len(actions)>1 and case in EDITS:
            for cond in ("A","B"):
                swapped=evaluate(case,cond,actions[::-1])
                assert swapped["coverage"]==1 and swapped["valid"], (case,cond,swapped)
            entry["reverse_order_valid"]=True
        if case in EDITS:
            entry["feature_probe"], references_ast[case]=functional(case,actions)
            assert entry["feature_probe"]["exit"]==0, (case,entry["feature_probe"])
        results[case]=entry
    tested=[]
    for case in ("humanize-native-11","tabulate-continued-12"):
        for p in sorted(HERE.glob(f"samples/flex/{case}-A-*/result.json")):
            record=read(p)
            response=json.loads(gzip.decompress((p.parent/record["response_file"]).read_bytes()))
            actions=safe_actions(response)
            selected=[a for a in actions if a["function"] in ("edit","write")]
            if not selected:
                continue
            try:
                status,_=functional(case,selected,references_ast[case])
            except (AssertionError,ValueError,SyntaxError):
                continue
            tested.append({"id":p.parent.name,**status})
            assert status["exit"]==0
            if sum(r["id"].startswith(case) for r in tested)>=2:
                break
    composed = evaluate("true-im-005","A",[
        action("bash",command="sed -n '1,120p' src/maybe.ts && sed -n '1,180p' src/result.ts")
    ])
    assert composed["composed_single"], composed
    dump(HERE/"validation.json",{"states":results,"replayed_samples":tested,"composed_shell_control":composed})
    print("Validated",len(results),"reference plans on each prefix condition and",len(tested),"matched sampled edits")

if __name__=="__main__":
    main()
