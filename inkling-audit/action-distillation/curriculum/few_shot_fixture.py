"""Controlled scopes using the existing executable repository fixtures."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

from collect import dump, load
from environment import call, parsed, stage
from evaluate import pack, grade
from harvest import assessment, gold_pair, request
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
DIST = HERE.parent
sys.path.insert(0, str(DIST / "few-shot"))
from fixtures import FIXTURES

def relocate(value, original, substitute):
    if isinstance(value, str):
        return value.replace(original, substitute)
    if isinstance(value, list):
        return [relocate(x, original, substitute) for x in value]
    if isinstance(value, dict):
        return {k:relocate(v, original, substitute) for k,v in value.items()}
    return value

def make_repo(fixture):
    name = fixture["name"]
    repo = Path("/tmp") / f"inkling-harvest-source-fixture-{name}"
    if not repo.exists():
        repo.mkdir()
        for name_, text in fixture["files"].items():
            p=repo/name_
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text(text)
        subprocess.run(["git","init","-q",str(repo)],check=True)
        subprocess.run(["git","-C",str(repo),"add","-A"],check=True)
        subprocess.run(["git","-C",str(repo),"-c","user.name=Fixture",
            "-c","user.email=fixture@localhost","commit","-qm","Baseline"],check=True)
    return subprocess.check_output(["git","-C",str(repo),"rev-parse","HEAD"],text=True).strip()

def fixtures(index):
    template_case = index["iniconfig-r007"]
    template = request(template_case)
    traces = {f["name"]:f for f in load(DIST/"few-shot/replay-evidence.json")}
    fixtures_ = {f["name"]:f for f in FIXTURES}
    output = {}

    def add(slug, suffix, category, task, at, picks=None, custom=None, prime_test=False, keep_prior=None):
        fixture=fixtures_[slug]
        archive=traces[slug]["messages"]
        virtual=f"/examples/{slug}"
        prefix=relocate([m for m in template["messages"] if m["role"]=="system"],
                        template_case["incoming"],virtual)
        history=deepcopy(archive[:at])
        history[0]["content"]=task
        if keep_prior is not None:
            prior = history[3]
            prior["tool_calls"]=[prior["tool_calls"][i] for i in keep_prior]
            ids={c["id"] for c in prior["tool_calls"]}
            history=[m for n,m in enumerate(history) if n<4 or
                     m["role"]!="tool" or m.get("tool_call_id") in ids]
        if prime_test:
            # The named contract was returned by the initial discovery. Open it with the other reads.
            from environment import Work
            incoming=Path(virtual)
            repository=Path("/tmp") / f"inkling-harvest-source-fixture-{slug}"
            make_repo(fixture)
            test=call("read",{"filePath":str(incoming/"tests/test_cutoff.py")})
            test["id"]="fixture-contract-read"
            observed=Work(repository,incoming).apply(test)
            assert observed.ok
            history[3]["tool_calls"].append(test)
            history.append({"role":"tool","tool_call_id":test["id"],"content":observed.observation})
        req=dict(messages=prefix+history, tools=template["tools"],model=template["model"])
        name=f"fixture-{slug}-{suffix}"
        requestfile=HERE/"results/fixtures"/f"{name}.json.gz"
        statefile=HERE/"results/fixtures"/f"{name}-snapshot.json"
        pack(requestfile,req)
        dump(statefile,{"patch":"","untracked":{}})
        original=archive[at].get("tool_calls", [])
        selected=custom if custom is not None else [original[i] for i in picks]
        case=dict(id=name,repository=f"fixture-{slug}",provenance="new",revision=make_repo(fixture),
            source="original local fixture",license="original project fixture",incoming=virtual,task=task,
            split="development",category=category,level=len(selected),history_tokens=max(6500,len(json.dumps(req))//3),
            request=str(requestfile.relative_to(DIST)),snapshot="../"+str(statefile.relative_to(DIST)),
            original_calls=original, operation_units=selected, reviewed_target=selected)
        if category == "same-file-consolidation":
            result=gold_pair(case,selected,["both edit regions shown in the CLI read"],[])
            if not result:
                raise RuntimeError(f"Consolidation failed: {name}")
            case=result
        else:
            target=assessment(case,selected)
            if not target:
                raise RuntimeError(f"Fixture validation failed: {name}")
            reverse=assessment(case,selected,list(reversed(range(len(selected)))))
            if reverse!=target:
                raise RuntimeError(f"Fixture dependencies failed: {name}")
            case.update(validation=target,reverse_order_verified=True)
        check=grade(case,req,case["reviewed_target"])
        if check["coverage"]!=1 or check["faults"]:
            raise RuntimeError(f"Fixture gold does not get full credit: {name}")
        output[name]=case

    mix="mixed-implementation-retrieval"
    add("preview-store","memory-catalog",mix,
        "Add count_prefix(prefix) to MemoryStore. Match literal case-sensitive prefixes, with empty prefix counting all entries. Inspect the configured production backend so we can see whether the same interface can be implemented there. Leave production and the shared protocol unchanged in this patch.",8,[1,2])
    add("preview-store","api-memory-schema",mix,
        "Add count_prefix(prefix) to the PreviewStore interface and MemoryStore, with literal case-sensitive prefixes and an empty prefix matching every key. Also inspect the configured production table schema to identify which column a later SQLite implementation would query. Leave the production backend unchanged.",8,[0,1,3])
    add("handoff-clock","internal-helper-cli","multi-file-edit",
        "Extract cutoff parsing into a helper in handoff.clock and use it in the pickup CLI. Accept exactly HH:MM or HHMM, reject invalid and out-of-range times, and keep the CLI's current usage-error and normalized output behavior. Leave package exports unchanged.",7,[0,1])
    add("handoff-clock","public-helper-cli","multi-file-edit",fixtures_["handoff-clock"]["task"],7,[0,1,2])
    path="/examples/handoff-clock/handoff/cli.py"
    edits=[call("edit",{"filePath":path,"oldString":"parser = argparse.ArgumentParser()",
                       "newString":"parser = argparse.ArgumentParser(prog=\"handoff-pickup\")"}),
           call("edit",{"filePath":path,"oldString":"parser.add_argument(\"cutoff\")",
                       "newString":"parser.add_argument(\"cutoff\", metavar=\"HH:MM\")"})]
    add("handoff-clock","help-format","same-file-consolidation",
        "Set the pickup CLI's program name to handoff-pickup and display HH:MM as the cutoff argument's metavar. Preserve parsing and error behavior.",7,custom=edits)
    add("slate-routes","csv-cli-renderer","independent-retrieval",
        "Trace how zone selection is passed from the CLI into CSV rendering by inspecting the CLI and export implementation. Leave the code unchanged.",3,[0,1])
    add("tide-ingest","production-discovery","necessary-sequential",fixtures_["tide-ingest"]["task"],1,[0])
    add("handoff-clock","reviewed-tests-internal","multi-file-edit",
        "Extract cutoff parsing into a function in handoff.clock and use it in the pickup CLI. Keep the package exports unchanged in this change. Accept exactly HH:MM or HHMM, reject invalid or out-of-range times, and preserve normalized CLI output and usage errors.",
        7,[0,1],prime_test=True)
    add("handoff-clock","reviewed-tests-public","multi-file-edit",fixtures_["handoff-clock"]["task"],7,[0,1,2],prime_test=True)
    slate="/examples/slate-routes"
    cli=slate+"/routes/cli.py"
    export=slate+"/routes/export.py"
    source=fixtures_["slate-routes"]["files"]
    zone=next(l.strip() for l in source["routes/cli.py"].splitlines() if '("--zone"' in l)
    old_zone=zone
    assert zone.endswith(")")
    new_zone=zone[:-1]+', help="Filter routes by zone")'
    edit_cli=call("edit",{"filePath":cli,"oldString":old_zone,"newString":new_zone})
    read_test=call("read",{"filePath":slate+"/tests/test_cli.py"})
    add("slate-routes","zone-help-and-test-read",mix,
        "Set the --zone option help text to 'Filter routes by zone'. Identify which existing CLI test checks zone filtering and could be extended to cover help output. Leave tests unchanged.",
        8,custom=[edit_cli,read_test],keep_prior=[0])
    header=next(l for l in source["routes/export.py"].splitlines() if 'writer.writerow(("route", "zone"))' in l)
    old_header=header.strip()
    new_header=old_header.replace('"route"', '"route_name"').replace("route,zone","route_name,zone")
    assert old_header!=new_header
    edit_csv=call("edit",{"filePath":export,"oldString":old_header,"newString":new_header})
    add("slate-routes","cli-help-and-csv-header","multi-file-edit",
        "Set the --zone option help text to 'Filter routes by zone' and rename only the first CSV header column from route to route_name. Preserve row values and other output. Leave the tests for a follow-up.",
        8,custom=[edit_cli,edit_csv],keep_prior=[0,1])
    return output
