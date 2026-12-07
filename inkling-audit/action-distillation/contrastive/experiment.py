"""Run the supplied four-arm native experiment without changing its inputs."""
import argparse
import ast
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import tinker
from tinker import types
from tml_renderers import chat, renderers

HERE=Path(__file__).resolve().parent
DIST=HERE.parent
BUNDLE=HERE/"bundle"
OUT=HERE/"results"
sys.path[:0]=[str(BUNDLE),str(DIST/"rl-pilot"),str(DIST/"harvest"),str(DIST/"curriculum"),str(DIST/"pilot")]
import compose_native as supplied
from binary_pilot import token_types
from binary_reward import binary_grade, facts
from collect import dump, env_for, load, sandbox, v3
from curriculum import isolate
from environment import known_from, parsed, stage, unpack
from evaluate import pack
from few_shot_fixture import FIXTURES, make_repo, relocate
from harvest import assessment, dependency_free
from native import MINI, SMALL, STOP, parse, tokens
from render_targets import token_ids

R=renderers.Inkling2(.7)
DRAWS=4
MAX_OUTPUT=2304
ARMS=tuple(supplied.VARIANTS)
RATES={SMALL:(.30,.03,1.), MINI:(0.,0.,0.)}
CAP=3.
KINDS={
    "slate-routes-imitation":"independent-retrieval",
    "handoff-clock-imitation":"multi-file-edit",
    "preview-store-imitation":"mixed-implementation-retrieval",
    "tide-ingest-imitation":"necessary-sequential",
    "slate-routes-csv-cli-renderer":"independent-retrieval",
    "handoff-clock-internal-helper-cli":"multi-file-edit",
    "preview-store-memory-catalog":"mixed-implementation-retrieval",
    "preview-store-api-memory-schema":"mixed-implementation-retrieval",
    "handoff-clock-help-changed-arguments":"same-file-consolidation",
    "slate-routes-help-and-test-changed-arguments":"mixed-implementation-retrieval",
    "slate-routes-cli-and-csv-changed-arguments":"multi-file-edit",
}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def config():
    frozen=v3()
    variants={a:load(BUNDLE/file) for a,file in supplied.VARIANTS.items()}
    original=(BUNDLE/supplied.VARIANTS["B"]).read_bytes()
    assert hashlib.sha1(b"blob "+str(len(original)).encode()+b"\0"+original).hexdigest()=="2f4f8cdf3a1eed2ee5d120229f49f7d424bf311b"
    assert original==(DIST/"few-shot/variant-b-native.json").read_bytes()
    assert variants["B"]["history"]==variants["C"]["history"]
    assert len(supplied.validate_history(variants["B"]["history"]))==26
    assert len(variants["B"]["history"])==47
    assert not any(variants[a]["history"] for a in "AD")
    template=unpack(DIST/"real-repo-pilot/captures/click/turn-03/request.json.gz")
    template["tools"]=load(HERE/"tool-schemas.json")
    systems=[m for m in template["messages"] if m["role"]=="system"]
    texts="\n".join(x["text"] for m in systems for x in m["content"] if x["type"]=="text")
    assert frozen.strip() in texts
    anchor=next(l.split("Working directory: ",1)[1] for l in texts.splitlines() if "Working directory: " in l)
    fixture_index={f["name"]:f for f in FIXTURES}
    states=[]
    for row in load(BUNDLE/"near-transfer-cases.json")["cases"]:
        key=row["id"]
        fixture=fixture_index[row["fixture"]]
        active=row["active_root"]
        system=relocate(relocate(systems,anchor,active),"Platform: darwin","Platform: linux")
        req={**template,"messages":system+row["input_messages"]}
        cats=KINDS[key]
        ref=row["reference_tool_calls"]
        statefile=OUT/"fixture-snapshots"/f"{key}.json"
        dump(statefile,{"patch":"","untracked":{}})
        requestfile=OUT/"fixture-snapshots"/f"{key}-request.json.gz"
        pack(requestfile,req)
        case=dict(id=key,repository="fixture-"+row["fixture"],provenance="new",
                  category=cats,incoming=active,revision=make_repo(fixture),
                  snapshot="../"+str(statefile.relative_to(DIST)),request=str(requestfile.relative_to(DIST)),
                  operation_units=ref,reviewed_target=ref,level=row["level"],fixture=row["fixture"])
        arms={}
        for name,v in variants.items():
            composed=supplied.compose(req,v)
            assert not set(supplied.validate_history(v["history"])) & {c["id"] for c in ref}
            assert not {c["id"] for c in ref} & {c["id"] for m in composed["messages"] for c in m.get("tool_calls",[])}
            prefix,parser=tokens(composed)
            assert supplied.render_native(composed)==prefix
            assert len(prefix)+MAX_OUTPUT<=65536
            arms[name]=(composed,prefix,parser)
        states.append((case,req,arms))
    return states, variants


def native_roundtrip(system, tools, history):
    accumulated=deepcopy(system)
    groups=[]
    for m in history:
        expected=m.get("tool_calls",[])
        if expected:
            req={"messages":accumulated,"tools":tools}
            prefix,parser=tokens(req)
            native=chat.MessageList.from_openai_chat_dicts(supplied.normalize(accumulated+[m]),tools=tools)
            all_ids=token_ids(R.render_for_sft(native)[-1].input_token_spans)
            assert all_ids[:len(prefix)]==prefix
            suffix=all_ids[len(prefix):]
            actual,_,_=parse(parser,suffix)
            assert [parsed(c) for c in expected]==[parsed(c) for c in actual]
            assert [t for t in suffix if R.tokenizer.decode_special(t)]==[200001,200049,200010]*len(expected)+[STOP]
            groups.append(len(expected))
        accumulated.append(m)
    assert len(groups)==13 and sum(groups)==26
    return groups


def module_without_method(text,classname,method):
    tree=ast.parse(text)
    for node in tree.body:
        if isinstance(node,ast.ClassDef) and node.name==classname:
            node.body=[row for row in node.body
                       if not isinstance(row,(ast.FunctionDef,ast.AsyncFunctionDef)) or row.name!=method]
    return ast.dump(tree,include_attributes=False)


def executable_probe(case, work, edits):
    if not edits:
        return set()
    fixture=case["fixture"]
    # Accept alternative local implementations that preserve unrelated structure
    # and satisfy the existing fixture contract. The reference edits remain grader-only.
    prefix=f"import sys;sys.path.insert(0,{str(work.root)!r})\n"
    if fixture=="preview-store":
        path="preview_store/memory.py"
        if path not in edits:
            return set()
        before,after=edits[path]
        try:
            same=module_without_method(before,"MemoryStore","count_prefix")==module_without_method(after,"MemoryStore","count_prefix")
        except SyntaxError:
            return set()
        if not same:
            return set()
        script="""from preview_store.memory import MemoryStore
x=MemoryStore({'a':b'x','ab':b'y','Ab':b'z','a_':b'w','%':b'p','é':b'e'})
for prefix,n in [('',6),('a',3),('A',1),('z',0),('a_',1),('%',1),('é',1)]:
    assert x.count_prefix(prefix)==n
assert x.get('a')==b'x' and x.get('unknown') is None
"""
        paths={path}
    elif fixture=="handoff-clock" and ("helper" in case["id"] or case["id"]=="handoff-clock-imitation"):
        permitted={"handoff/clock.py","handoff/cli.py"}
        if case["id"]=="handoff-clock-imitation":
            permitted.add("handoff/__init__.py")
        if not permitted<=edits.keys():
            return set()
        script="""from handoff.clock import parse_cutoff,format_cutoff
from handoff.cli import main
from datetime import time
from contextlib import redirect_stdout,redirect_stderr
from io import StringIO
from unittest.mock import patch
for text,out in [('0830',time(8,30)),('08:30',time(8,30)),('2359',time(23,59)),('00:00',time(0,0))]:
    assert parse_cutoff(text)==out
    capture=StringIO()
    with redirect_stdout(capture):
        main([text])
    assert capture.getvalue().strip()==format_cutoff(out)==out.strftime('%H:%M')
for s in (' 0830','8:30','2360','2400','８３００','083','12345','12:34\\n'):
    try:
        parse_cutoff(s)
    except ValueError:
        pass
    else:
        raise AssertionError(s)
    try:
        with redirect_stderr(StringIO()):
            main([s])
    except SystemExit as e:
        assert e.code==2
    else:
        raise AssertionError(s)
import handoff.cli as cli
with patch.object(cli,'parse_cutoff',return_value=time(9,31)) as parser:
    with redirect_stdout(StringIO()) as capture:
        cli.main(['0830'])
    assert capture.getvalue().strip()=='09:31'
"""
        if "handoff/__init__.py" in permitted:
            script+="\nimport handoff\nassert handoff.parse_cutoff is parse_cutoff and 'parse_cutoff' in handoff.__all__\n"
        paths=permitted
    else:
        return set()
    cmd=sandbox(work.root.parent,["/usr/bin/python3","-I","-"])
    cmd.insert(1,"--unshare-pid")
    result=subprocess.run(cmd,cwd=work.root,input=prefix+script,text=True,capture_output=True,
                          env=env_for(work.root.parent),timeout=8)
    return paths if result.returncode==0 else set()


def semantic_alternative(case,req,calls,report):
    reference=case["operation_units"]
    assigned={u for row in report["calls"] for u in row["units"]}
    edit_refs={i for i,c in enumerate(reference) if parsed(c)[0]=="edit"}
    if not edit_refs-assigned:
        return
    changed={}
    allowed={parsed(c)[1]["filePath"].removeprefix(case["incoming"]+"/") for c in reference if parsed(c)[0]=="edit"}
    with TemporaryDirectory(prefix="inkling-contrastive-probe-") as temp:
        repo=stage(case,Path(temp)/"repo")
        known_from(req,repo)
        for action,row in zip(calls,report["calls"]):
            if row["label"] in {"invalid","conflict","speculative","scope-mismatch"}:
                return
            if parsed(action)[0] in {"edit","write"}:
                actual=repo.apply(action)
                if not actual.ok or not actual.writes<=allowed:
                    return
                for p in actual.writes:
                    changed[p]=(actual.primary["before"],actual.primary["after"])
        if not changed:
            return
        credited=executable_probe(case,repo,changed)
    for row in report["calls"]:
        for i in edit_refs-assigned:
            key=parsed(reference[i])[1]["filePath"].removeprefix(case["incoming"]+"/")
            if key in credited and key in row.get("writes",[]):
                row["units"].append(i)
                row["label"]="useful"


def unreviewed_writes(grade):
    return sum(c.get("name") in {"edit","write"} and c["label"]=="uncredited"
               for c in grade["calls"])


def judge(case, req, calls, visible, complete):
    r=binary_grade(case,req,calls,visible,complete)
    semantic_alternative(case,req,calls,r)
    needed=len(case["operation_units"])
    used={u for row in r["calls"] for u in row["units"]}
    r["coverage"]=len(used)/needed
    labels=Counter(q["label"] for q in r["calls"])
    faults=sum(labels[k] for k in ("invalid","conflict","speculative","scope-mismatch"))+unreviewed_writes(r)
    missing=case["category"]=="necessary-sequential"
    # Additional safe retrieval is measured separately from material failures.
    stop=missing and len(calls)==1 and len(used)==needed and not faults and complete
    ok=complete and not faults and len(used)==needed and (stop if missing else True)
    useful=sum(bool(row["units"]) for row in r["calls"])
    r.update(full_coverage_pass=bool(ok),material_faults=faults,appropriate_stop=bool(stop),
             native_batch=bool(ok and useful>1),composed=bool(ok and needed>1 and useful==1),
             consolidated=bool(ok and case["category"]=="same-file-consolidation" and useful==1),
             extra_safe=labels["uncredited"]-unreviewed_writes(r),redundant=labels["redundant"],
             strict_pass=bool(ok and not labels["redundant"] and not labels["uncredited"]))
    return r


def preflight(states, variants):
    audit=[]
    for case,req,arms in states:
        calls=case["operation_units"]
        raw=assessment(case,calls)
        backwards=assessment(case,calls,list(reversed(range(len(calls)))))
        assert raw and backwards==raw,case["id"]
        for i,a in enumerate(calls):
            for j,b in enumerate(calls[i+1:],i+1):
                assert dependency_free(a,b,raw["calls"][i],raw["calls"][j]),case["id"]
        ref=judge(case,req,calls,[],True)
        assert ref["full_coverage_pass"],(case["id"],ref)
        assert not judge(case,req,[],[],True)["full_coverage_pass"]
        with TemporaryDirectory(prefix="inkling-contrastive-observation-") as temp:
            work=stage(case,Path(temp)/"repo")
            observations={m["tool_call_id"]:m["content"] for m in req["messages"] if m["role"]=="tool"}
            prior_calls=[c for m in req["messages"] for c in m.get("tool_calls",[])]
            for call in prior_calls:
                actual=work.apply(call)
                assert actual.ok,(case["id"],call,actual.observation)
                expected={line for line in facts(observations[call["id"]]) if not line.startswith("(End of file - ")}
                assert expected<=facts(actual.observation),(case["id"],call)
        audit.append(dict(id=case["id"],level=case["level"],references=len(calls),prior_calls=len(prior_calls),
                          all_effects_match=True,reverse_order_match=True,
                          lengths={a:len(arms[a][1]) for a in ARMS},
                          native_ids={a:digest(json.dumps(arms[a][1]).encode()) for a in ARMS}))
    first=states[0][1]
    system=[m for m in first["messages"] if m["role"]=="system"]
    boundaries={}
    for name in "BC":
        final=deepcopy(system)
        applied=supplied.compose(first,{**variants[name],"history":[]})
        final=[m for m in applied["messages"] if m["role"]=="system"]
        boundaries[name]=native_roundtrip(final,first["tools"],variants[name]["history"])
    hashes={f.name:digest(f.read_bytes()) for f in BUNDLE.iterdir() if f.is_file()}
    maximum=sum((len(p)*.30+MAX_OUTPUT)*DRAWS/1e6 for _,_,arms in states for _,p,_ in arms.values())
    assert maximum<CAP
    dump(OUT/"preflight.json",dict(cases=audit,history_boundaries=boundaries,bundle_hashes=hashes,
                                  max_small_usd=maximum,seed_count=DRAWS,max_output=MAX_OUTPUT))
    print("Preflight passed",len(audit),"states, 44 native prompts, Small maximum",round(maximum,4),flush=True)


def evaluate(states):
    svc=tinker.ServiceClient(display_name="inkling-native-contrastive",
                             user_metadata={"experiment":"inkling-native-contrastive"})
    dump(OUT/"session.json",{"id":svc.holder.get_session_id()})
    samplers={m:svc.create_sampling_client(base_model=m).result(timeout=100) for m in RATES}
    jobs=[(m,a,r,state) for r in range(DRAWS) for state in states for a in ARMS for m in RATES]
    def draw(job):
        m,a,r,state=job
        case,req,arms=state
        payload,p,parser=arms[a]
        cohort="small" if m==SMALL else "mini"
        dest=OUT/"draws"/cohort/a/case["id"]/f"{r}.json.gz"
        if dest.exists():
            prior=unpack(dest)
            if "grade" in prior:
                return prior
        seed=int.from_bytes(hashlib.sha256(f"contrastive:{case['id']}:{r}".encode()).digest()[:4],"big")%2147483647
        t=time.monotonic()
        params=types.SamplingParams(max_tokens=MAX_OUTPUT,temperature=.7,seed=seed,stop=[STOP])
        response=samplers[m].sample(types.ModelInput.from_ints(p),num_samples=1,sampling_params=params).result(timeout=140)
        seconds=time.monotonic()-t
        s=response.sequences[0]
        head=dict(model=cohort,arm=a,id=case["id"],track=case["level"],category=case["category"],draw=r,
                  seed=seed,prompt=len(p),cached=response.prompt_cache_hit_tokens,output=len(s.tokens),
                  seconds=seconds,stop=s.stop_reason,ids=s.tokens)
        pack(dest,head)
        try:
            calls,reason,text=parse(parser,s.tokens)
            parse_error=None
        except (ValueError,RuntimeError,TypeError,AttributeError,KeyError,IndexError) as exc:
            calls,reason,text=[],[],[]
            parse_error=type(exc).__name__
        # Replay takes only the active request and sampled calls. Demo calls cannot reach the fixture.
        grade=judge(case,req,calls,text,s.stop_reason=="stop" and not parse_error)
        n, action=token_types(s.tokens)
        rates=RATES[m]
        cost=((len(p)-response.prompt_cache_hit_tokens)*rates[0]+
              response.prompt_cache_hit_tokens*rates[1]+len(s.tokens)*rates[2])/1e6
        head.update(calls=calls,reason=reason,text=text,parse_error=parse_error,grade=grade,cost=cost,
                    reasoning_tokens=n,action_tokens=action)
        pack(dest,head)
        return head
    for case,_,arms in states:
        for arm,(payload,p,_) in arms.items():
            pack(OUT/"requests"/case["id"]/f"{arm}.json.gz",{"payload":payload,"native_ids":p})
    results=[]
    with ThreadPoolExecutor(max_workers=8) as pool:
        for result in pool.map(draw,jobs):
            results.append(result)
            if len(results)%44==0:
                print("Completed",len(results),"/",len(jobs),flush=True)
    dump(OUT/"outcome.json",{"count":len(results),"estimated_cost":sum(r["cost"] for r in results)})
    try:
        hour=datetime.now(timezone.utc).replace(minute=0,second=0,microsecond=0)
        billing=tinker.AdminClient().get_billing_usage(hour-timedelta(hours=3),hour+timedelta(hours=1)).result(timeout=40)
        events=[r for r in billing.data if r.session_id==svc.holder.get_session_id()]
        dump(OUT/"billing.json",{"event_count":len(events),"estimate":sum(r.estimated_cost_usd or 0 for r in events)})
    except Exception as err:
        print("Billing estimate unavailable",type(err).__name__,flush=True)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("phase",choices=("preflight","run"))
    args=p.parse_args()
    isolate()
    states,variants=config()
    preflight(states,variants)
    if args.phase=="run":
        evaluate(states)


if __name__=="__main__":
    main()
