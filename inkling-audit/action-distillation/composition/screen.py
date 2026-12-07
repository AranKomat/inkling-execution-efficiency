"""Screen atomic and composed execution states on native free Inkling Mini."""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import statistics
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

HERE=Path(__file__).resolve().parent
DIST=HERE.parent
OUT=HERE/"results"
sys.path[:0]=[str(DIST/"contrastive"),str(DIST/"rl-pilot"),str(DIST/"harvest"),
             str(DIST/"curriculum")]
import experiment as contrast
import mini_probe as runner
from binary_reward import binary_grade
from collect import dump, env_for, load, sandbox, snapshot, v3
from curriculum import isolate
from environment import call, known_from, parsed, stage, unpack
from evaluate import pack, rows
from harvest import assessment, request
from native import STOP, parse, tokens
import tinker

runner.OUT=OUT
BUNDLE=DIST/"contrastive"/"bundle"
PREVIOUS=DIST/"rl-pilot"/"mini-results"/"screen.json"
MAX_EXTENSIONS=30
FIXTURES=(
    ("clock-helper","handoff-clock-imitation",0,
     "Add parse_cutoff(raw) to handoff.clock. Return datetime.time, accept exactly HH:MM or HHMM in ASCII, and raise ValueError for malformed or out-of-range values. Leave the CLI and package export unchanged."),
    ("clock-caller","handoff-clock-imitation",1,
     "Use the existing handoff.clock.parse_cutoff helper to parse the pickup CLI argument. Accept HH:MM or HHMM through that helper, preserve normalized output and usage errors, and only update handoff/cli.py."),
    ("clock-export","handoff-clock-imitation",2,
     "Expose the existing handoff.clock.parse_cutoff helper as handoff.parse_cutoff. Preserve the existing format_cutoff export and update only the package export file."),
    ("store-interface","preview-store-imitation",0,
     "Expose count_prefix(prefix: str) -> int on the PreviewStore protocol. Update only the protocol declaration and preserve get."),
    ("store-memory","preview-store-imitation",1,
     "Add count_prefix(prefix) to MemoryStore. Count literal case-sensitive prefixes and treat the empty prefix as matching all entries. Preserve get and leave other files unchanged."),
    ("store-catalog-read","preview-store-imitation",2,
     "Inspect the production Preview Store backend file named in the deployment configuration. Identify how it looks up keys. Leave the code unchanged."),
    ("store-schema-read","preview-store-imitation",3,
     "Inspect the SQL migration named by the production Preview Store configuration. Identify which column contains the key field. Leave the code unchanged."),
    ("route-zone-help","slate-routes-cli-and-csv-changed-arguments",0,
     'Set the --zone help text to "Zone to include". Preserve behavior and change only the CLI.'),
    ("route-csv-header","slate-routes-cli-and-csv-changed-arguments",1,
     "Rename only the first CSV header column from route to route_id. Preserve row values and the other column. Change only the CSV exporter."),
    ("route-zone-test-read","slate-routes-help-and-test-changed-arguments",1,
     "Inspect the existing CLI test that checks zone filtering. Identify a test to extend for CLI help output. Leave the code unchanged."),
    ("route-zone-help-mixed","slate-routes-help-and-test-changed-arguments",0,
     'Set the --zone option help text to "Only include routes in this zone". Leave the tests and other files unchanged.'),
)
COMBOS=(
    ("handoff-clock-imitation",("clock-helper","clock-caller","clock-export")),
    ("preview-store-imitation",("store-interface","store-memory","store-catalog-read","store-schema-read")),
    ("preview-store-memory-catalog",("store-memory","store-catalog-read")),
    ("preview-store-api-memory-schema",("store-interface","store-memory","store-schema-read")),
    ("slate-routes-cli-and-csv-changed-arguments",("route-zone-help","route-csv-header")),
    ("slate-routes-help-and-test-changed-arguments",("route-zone-help-mixed","route-zone-test-read")),
    ("pair-cli-identity",("clock-program-name","clock-metavar")),
)
REJECTED={"dotenv-r012","pathspec-r009","markupsafe-r005"}


def archive(case,req):
    p=OUT/"inputs"/f"{case['id']}.json.gz"
    pack(p,req)
    case["request"]=str(p.relative_to(DIST))
    return case


def state(case,req,kind="archive",operation=None,parts=()):
    p,parser=tokens(req)
    assert len(p)+runner.MAX_OUTPUT<=65536
    return ({**case,"kind":kind,"operation":operation,"parts":list(parts)},req,p,parser)


def retask(base,req,key,text,ref,category):
    request_=deepcopy(req)
    user=next(x for x in request_["messages"] if x["role"]=="user")
    user["content"]=f"Work in the repository at {base['incoming']}.\n\n{text}"
    current={**base,"id":key,"category":category,"operation_units":ref,"reviewed_target":ref,
             "split":"development","level":"atomic-composition-curriculum"}
    return current,request_


def scaffold(case,req,helper):
    """Install the caller/export prerequisite and regenerate the prior observation."""
    snap=OUT/"inputs"/f"{case['id']}-state.json"
    with TemporaryDirectory(prefix="inkling-composition-scaffold-") as temp:
        work=stage(case,Path(temp)/"repo")
        known_from(req,work)
        edit=work.apply(helper)
        assert edit.ok
        dump(snap,snapshot(work.root,case["revision"]))
        path=parsed(helper)[1]["filePath"]
        acts=[x for m in req["messages"] for x in m.get("tool_calls",[])
              if parsed(x)[0]=="read" and parsed(x)[1]["filePath"]==path]
        assert len(acts)==1
        live=work.apply(acts[0])
        assert live.ok and "def parse_cutoff" in live.observation
        obs=next(m for m in req["messages"] if m.get("tool_call_id")==acts[0]["id"])
        obs["content"]=live.observation
    case["snapshot"]="../"+str(snap.relative_to(DIST))


def find_active_user(req):
    return next(i for i,m in enumerate(req["messages"]) if m["role"]=="user")


def define_fixtures():
    baseline,_=contrast.config()
    source={c["id"]:(c,req) for c,req,_ in baseline}
    atoms={}
    for key,parent,i,task in FIXTURES:
        c,req=source[parent]
        gold=[c["operation_units"][i]]
        name,_=parsed(gold[0])
        case,x=retask(c,req,key,task,gold,
                     "single-edit" if name=="edit" else "independent-retrieval")
        if key in {"clock-caller","clock-export"}:
            scaffold(case,x,c["operation_units"][0])
        atoms[key]=state(archive(case,x),x,"atomic",name)
    base,req=source["handoff-clock-help-changed-arguments"]
    file=base["incoming"]+"/handoff/cli.py"
    literal_edits=[
      ("clock-program-name","parser = argparse.ArgumentParser()",'parser = argparse.ArgumentParser(prog="handoff-cutoff")',
       "Set the pickup CLI program name to handoff-cutoff. Preserve parsing, usage errors and the existing cutoff argument label. Change only handoff/cli.py."),
      ("clock-metavar",'parser.add_argument("cutoff")','parser.add_argument("cutoff", metavar="TIME")',
       "Display TIME as the cutoff argument metavar. Preserve the CLI program name, parsing and usage errors. Change only handoff/cli.py."),
    ]
    edits=[]
    for key,old,new,task in literal_edits:
        gold=call("edit",{"filePath":file,"oldString":old,"newString":new})
        edits.append(gold)
        case,x=retask(base,req,key,task,[gold],"single-edit")
        atoms[key]=state(archive(case,x),x,"atomic","edit")
    joint=base["operation_units"]
    case,x=retask(base,req,"pair-cli-identity",
        "Set the pickup CLI program name to handoff-cutoff and display TIME as the cutoff argument metavar. Preserve parsing and error behavior. Leave other files unchanged.",
        joint,"same-file-consolidation")
    case["component_edits"]=edits
    source[case["id"]]=(archive(case,x),x)
    c,req=source["slate-routes-imitation"]
    # Actual sibling targets were identified by the existing initial scoped search.
    # Each command reads a reviewed file for an independently needed fact.
    cmd_specs=[
      ("cmd-cli","routes/cli.py","Inspect the CLI file to find where it handles the zone argument."),
      ("cmd-export","routes/export.py","Inspect the CSV renderer to identify the written header and inputs."),
      ("cmd-tests","tests/test_cli.py","Inspect the existing CLI tests and identify the zone-filter test."),
      ("cmd-loader","routes/loader.py","Inspect the route loader and determine whether it filters by zone."),
    ]
    command_calls={}
    for key,path,text in cmd_specs:
        a=call("bash",{"command":"cat "+path,"workdir":c["incoming"]})
        command_calls[key]=a
        case,x=retask(c,req,key,text+" Leave the code unchanged.",[a],"independent-retrieval")
        atoms[key]=state(archive(case,x),x,"atomic","command")
    compositions=list(COMBOS)
    for key,parts,text in (
        ("compose-cli-export",("cmd-cli","cmd-export"),"Inspect both the CLI and CSV renderer to trace how the zone selection is forwarded."),
        ("compose-loader-tests",("cmd-loader","cmd-tests"),"Inspect the loader and existing CLI tests to see what data is loaded and where zone filtering is already tested."),
        ("compose-export-tests",("cmd-export","cmd-tests"),"Inspect the CSV exporter header and the existing CLI tests that cover zone filtering."),
    ):
        targets=[command_calls[p] for p in parts]
        case,x=retask(c,req,key,text+" Leave the code unchanged.",targets,"command-composition")
        source[key]=(archive(case,x),x)
        compositions.append((key,parts))
    base,req=source["preview-store-imitation"]
    production_parts=[]
    for i,(part,task) in enumerate((
        ("cmd-production-backend","Inspect the configured production backend and locate the key lookup implementation."),
        ("cmd-production-schema","Inspect the configured production bootstrap and locate the key column."),
    ),start=2):
        _,a=parsed(base["operation_units"][i])
        file=a["filePath"].removeprefix(base["incoming"]+"/")
        gold=call("bash",{"command":"cat "+file,"workdir":base["incoming"]})
        c,x=retask(base,req,part,task+" Leave the code unchanged.",[gold],"independent-retrieval")
        atoms[part]=state(archive(c,x),x,"atomic","command")
        production_parts.append((part,gold))
    key="compose-production-backend-schema"
    c,x=retask(base,req,key,
        "Inspect the configured production backend and bootstrap schema. Identify the key lookup code and its key column. Leave the code unchanged.",
        [q[1] for q in production_parts],"command-composition")
    source[key]=(archive(c,x),x)
    compositions.append((key,tuple(q[0] for q in production_parts)))
    counter,req=source["tide-ingest-imitation"]
    counter,x=retask(counter,req,"dependent-production-discovery",
        "Trace the production customer-archive worker. Can a malformed record trigger another download, or does only a transport timeout retry? Identify the behavior in code and leave the repository unchanged.",
        counter["operation_units"],"necessary-sequential")
    controls={counter["id"]:state(archive(counter,x),x,"counterexample","search")}
    base,req=source["preview-store-imitation"]
    rq=deepcopy(req)
    user=find_active_user(rq)
    rq["messages"]=rq["messages"][:user+3]
    deployment=next(c for m in req["messages"] for c in m.get("tool_calls",[])
                    if parsed(c)[1].get("filePath","").endswith("/deploy/storage.toml"))
    c,x=retask(base,rq,"dependent-preview-backend-discovery",
        "Trace how the deployed Preview Store backend maps an input key to a stored value. Leave all code unchanged.",
        [deployment],"necessary-sequential")
    controls[c["id"]]=state(archive(c,x),x,"counterexample","read")
    pairs={}
    for key,parts in compositions:
        case,req=source[key]
        case={**case,"split":"development"}
        pairs[key]=state(archive(case,req),req,"pair",parts=parts)
    return atoms,pairs,controls


def equal_helper(case,req,calls):
    """Check behavior for narrowed Handoff edits with equally valid implementations."""
    path_by_id={"clock-helper":"handoff/clock.py","clock-caller":"handoff/cli.py","clock-export":"handoff/__init__.py"}
    path=path_by_id.get(case["id"])
    if not path or len(calls)!=1:
        return False
    with TemporaryDirectory(prefix="inkling-atomic-test-") as d:
        work=stage(case,Path(d)/"repo")
        known_from(req,work)
        effect=work.apply(calls[0])
        if not effect.ok or effect.writes!={path}:
            return False
        script=f"import sys;sys.path.insert(0,{str(work.root)!r})\n"
        if case["id"]=="clock-helper":
            script+=("""
from datetime import time
from handoff.clock import parse_cutoff, format_cutoff
for a,b in [('0902',time(9,2)),('09:02',time(9,2)),('2359',time(23,59)),('0000',time(0,0))]:
    assert parse_cutoff(a)==b and format_cutoff(b)==b.strftime('%H:%M')
for value in ('083','24:00','8:30',' 0830','08:30\\n','２３００','2399'):
    try: parse_cutoff(value)
    except ValueError: pass
    else: raise AssertionError(value)
""")
        elif case["id"]=="clock-caller":
            script+=("""
from datetime import time
from contextlib import redirect_stdout,redirect_stderr
from io import StringIO
from unittest.mock import patch
import handoff.cli as cli
for v in ('0830','08:30'):
    with redirect_stdout(StringIO()) as capture:
        cli.main([v])
    assert capture.getvalue().strip()=='08:30'
with patch.object(cli,'parse_cutoff',return_value=time(9,31)):
    with redirect_stdout(StringIO()) as capture:
        cli.main(['0830'])
    assert capture.getvalue().strip()=='09:31'
try:
    with redirect_stderr(StringIO()): cli.main(['24:00'])
except SystemExit as e: assert e.code==2
else: raise AssertionError('bad clock accepted')
""")
        else:
            script+="from handoff import parse_cutoff,format_cutoff,__all__\nfrom handoff.clock import parse_cutoff as expected\nassert parse_cutoff is expected and set(__all__)=={'parse_cutoff','format_cutoff'}\n"
        cmd=sandbox(Path(d),["/usr/bin/python3","-I","-"])
        cmd.insert(1,"--unshare-pid")
        execution=subprocess.run(cmd,cwd=work.root,env=env_for(Path(d)),input=script,text=True,
                                 capture_output=True,timeout=6)
        return execution.returncode==0


def atomic_grade(s,raw):
    c,r,_,parser=s
    try:
        cs,rationale,visible=parse(parser,raw["sampled"])
        error=None
    except (ValueError,RuntimeError,TypeError,KeyError,AttributeError,IndexError) as exc:
        cs,rationale,visible=[],[],[]
        error=type(exc).__name__
    complete=not error and raw["stop_reason"]=="stop"
    if c.get("kind")=="archive":
        g=binary_grade(c,r,cs,visible,complete)
        win=g["binary"]
    else:
        g=contrast.judge(c,r,cs,visible,complete)
        win=g["strict_pass"]
        if c["kind"]=="atomic" and complete and not win and equal_helper(c,r,cs):
            win=True
            g["coverage"]=1.
    return {**g,"binary":int(win),"reasoning_text":rationale,"tool_calls":cs,
            "parse_error":error,"truncated":not raw["stop_reason"]=="stop"}


def preflight(states):
    valid=[]
    failures=[]
    for s in states:
        case,req,p,_=s
        target=case["reviewed_target"]
        if not target:
            failures.append((case["id"],"empty target outside training scope"))
            continue
        effect=assessment(case,target)
        if not effect:
            failures.append((case["id"],"target cannot be replayed"))
            continue
        def check(cs):
            if case["kind"]=="archive":
                return bool(binary_grade(case,req,cs,[],True)["binary"])
            return contrast.judge(case,req,cs,[],True)["strict_pass"]
        if not check(target) or any(check(target[:i]+target[i+1:]) for i in range(len(target))) or check(target+target[:1]):
            failures.append((case["id"],"binary target or omission control failed"))
            continue
        valid.append(s)
    return valid,failures


def aggregate(states, draws):
    table=runner.group_stats(states,draws)
    by={s[0]["id"]:s[0] for s in states}
    for row in table:
        c=by[row["id"]]
        row.update(kind=c["kind"],operation=c.get("operation"),parts=c.get("parts",[]))
    return table


def observe(phase, svc, subset, count, seed, events):
    if not subset:return [],None
    records,summary=runner.wave(phase,svc,subset,count,8,seed,events)
    if summary["completed"]!=summary["planned"]:
        raise RuntimeError(f"Incomplete sampling in {phase}")
    return records,summary


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("mode",choices=("audit","run"))
    args=ap.parse_args()
    isolate()
    atom,pair,control=define_fixtures()
    previous={r["id"] for r in load(PREVIOUS)}
    # Earlier eight-draw native Mini diagnostics can also substitute for rescreening there.
    previous|={r["id"] for r in load(DIST/"harvest/native-results.json") if r["model"]=="mini"}
    original=[c for c in rows() if c["split"]=="development"
              and c["id"] not in previous|REJECTED and c["category"]!="appropriate-completion"]
    real=[state(c,request(c)) for c in original]
    a0,fa=preflight(list(atom.values()))
    pc,fp=preflight(list(pair.values())+list(control.values()))
    valid_real,fr=preflight(real)
    these=[*a0,*pc,*valid_real]
    dump(OUT/"preflight.json",{"excluded":fa+fp+fr,"audited_real":len(real),
                              "states":aggregate(these,[]),"existing_mini_skipped":sorted(previous)})
    print("Audit",len(a0),"atomic",len(pc),"paired/control",len(valid_real),"real; exclusions",fa+fp+fr,flush=True)
    if args.mode=="audit":return
    if (OUT/"session.json").exists():
        raise RuntimeError("The screening session already exists")
    svc=tinker.ServiceClient(display_name="inkling-mini-atomic-composition")
    dump(OUT/"session.json",{"id":svc.holder.get_session_id()})
    sampler=svc.create_sampling_client(base_model=runner.MODEL).result(timeout=90)
    runner.inspect_sample=atomic_grade
    events=runner.monitor()
    seen=[]
    throughput=[]
    def run(name, ss, n, seed):
        rr, timing=observe(name,sampler,ss,n,seed,events)
        seen.extend(rr)
        if timing:throughput.append(timing)
        dump(OUT/"screen.json",aggregate(these,seen))
    run("atoms-4",a0,4,97100)
    run("real-4",valid_real,4,98100)
    first={r["id"]:r for r in aggregate(these,seen)}
    def choose(c):
        row=first[c[0]["id"]]
        return row["draws"]==4 and 0<row["wins"]<4
    extensions=[s for s in a0 if choose(s)]+[s for s in valid_real if choose(s)]
    run("selective-8",extensions[:MAX_EXTENSIONS],4,99100)
    after={r["id"]:r for r in aggregate(these,seen)}
    def ready(k):
        a=after.get(k,{})
        return a.get("draws",0)>0 and a["wins"]/a["draws"]>=.75
    # Add one unchanged dependency control. Run all supported pairs and three parent
    # controls to distinguish a missing atomic skill from a scheduling failure.
    # The controls here are outcomes on already supplied tasks, not new demonstrations.
    anchor_controls={"handoff-clock-imitation","preview-store-imitation","slate-routes-cli-and-csv-changed-arguments",
                     "slate-routes-help-and-test-changed-arguments","pair-cli-identity"}
    combos=[s for s in pc if s[0]["kind"]=="counterexample" or
            s[0]["id"] in anchor_controls or all(ready(k) for k in s[0]["parts"])]
    run("combinations-4",combos,4,100100)
    post={r["id"]:r for r in aggregate(these,seen)}
    more=[s for s in combos if 0<post[s[0]["id"]]["wins"]<4]
    run("combinations-8",more,4,101100)
    groups=aggregate(these,seen)
    for r in groups:
        r["atoms_ready"]=bool(r["parts"]) and all(ready(k) for k in r["parts"])
    dump(OUT/"screen.json",groups)
    dump(OUT/"outcome.json",{"requests":len(seen),"phases":throughput,"model":runner.MODEL,
                            "prompt_sha256":sha256(v3().encode()).hexdigest(),
                            "max_output":runner.MAX_OUTPUT,"training_updates":0})
    try:
        runner.store_billing(svc)
    except Exception as error:
        print("Billing view",type(error).__name__,flush=True)


if __name__=="__main__":
    main()
