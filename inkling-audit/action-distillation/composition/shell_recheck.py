"""Score executable Bash effects on disposable fixtures separately from native rewards."""
from collections import defaultdict
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import screen as base
from binary_reward import facts
from collect import dump, load
from environment import known_from, parsed, stage, unpack
from evaluate import ast_equal

OUT=base.OUT


def tree(root):
    found={}
    for path in root.rglob("*"):
        if ".git" in path.relative_to(root).parts:
            continue
        key=str(path.relative_to(root))
        if path.is_symlink():
            found[key]=("symlink",path.readlink().as_posix())
        elif path.is_file():
            size=path.stat().st_size
            if size>400_000:
                found[key]=("oversized",size)
            else:
                found[key]=("file",path.read_bytes())
    return found


def run_shell(cmd,args,case,root):
    """Mount only the disposable fixture and the read-only system runtime."""
    active=case["incoming"]
    wd=args.get("workdir",".")
    if wd.startswith("/"):
        if wd!=active and not wd.startswith(active+"/"):
            return None
        cwd=wd
    else:
        cwd=active+"/"+wd
    wrapped=["bwrap","--unshare-all","--die-with-parent","--new-session",
             "--ro-bind","/usr","/usr","--symlink","usr/bin","/bin","--symlink","usr/lib","/lib",
             "--symlink","usr/lib64","/lib64","--dev","/dev","--proc","/proc","--tmpfs","/tmp",
             "--bind",str(root),active,"--ro-bind",str(root/".git"),active+"/.git",
             "--chdir",cwd,"/bin/bash","--noprofile","--norc","-c",cmd]
    try:
        return subprocess.run(wrapped,cwd=root,env={"PATH":"/usr/bin:/bin","HOME":"/tmp",
                  "LANG":"C.UTF-8","PYTHONDONTWRITEBYTECODE":"1","PYTEST_ADDOPTS":"-p no:cacheprovider"},
                  text=True,errors="replace",capture_output=True,timeout=6)
    except (OSError,subprocess.TimeoutExpired):
        return None


def one(state,record):
    case, req, _, _=state
    tool_calls=record["tool_calls"]
    if len(tool_calls)!=1:
        return None
    n,args=parsed(tool_calls[0])
    if n!="bash":
        return None
    cmd=args["command"]
    with TemporaryDirectory(prefix="inkling-shell-shadow-") as temp:
        root=Path(temp)
        sample=stage(case,root/"sample")
        expected=stage(case,root/"target")
        known_from(req,expected)
        target=[expected.apply(c) for c in case["operation_units"]]
        assert all(r.ok for r in target)
        before=tree(sample.root)
        execution=run_shell(cmd,args,case,sample.root)
        if execution is None:
            return dict(complete=False,io_match=False,patch_match=False,status="timeout or unsupported workdir")
        after=tree(sample.root)
        gold=tree(expected.root)
        changed={k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
        expected_delta={k for k in before.keys()|gold.keys() if before.get(k)!=gold.get(k)}
        writes_ok=changed==expected_delta and all(
            after.get(k)==gold.get(k) or
            (after[k][0]==gold[k][0]=="file" and ast_equal(k,after[k][1],gold[k][1]))
            for k in expected_delta)
        got=facts(execution.stdout)
        obs=[facts(r.observation) for r in target if not r.writes]
        io_match=all(want<=got for want in obs)
        return dict(complete=writes_ok and io_match and execution.returncode==0,
                    io_match=io_match,patch_match=bool(expected_delta) and writes_ok,
                    status=execution.returncode,modified_files=len(changed))


def main():
    base.isolate()
    atom,pair,control=base.define_fixtures()
    index=atom|pair|control
    groups=defaultdict(list)
    for path in sorted(OUT.glob("*/*.json.gz")):
        if path.name=="requests.json.gz":
            continue
        row=unpack(path)
        if row.get("id") not in index or "binary" not in row:
            continue
        groups[row["id"]].append((path,row))
    detail=[]
    for key,chunk in groups.items():
        for path,row in chunk:
            grade=one(index[key],row)
            if grade is not None:
                detail.append(dict(id=key,file=path.name,phase=path.parent.name,native=row["binary"],**grade))
    dump(OUT/"shell-recheck.json",detail)
    print("Shell checks",len(detail),"effect matches",sum(r["patch_match"] for r in detail),
          "clean",sum(r["complete"] and not r["native"] for r in detail),flush=True)

if __name__=="__main__":
    main()
