"""Run narrow behavior checks after verified-equivalent sampled edits."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from grade import Worktree, call_native, checkout, observations
from train import HERE, PILOT, data, load, save

PROBES = {
    "more-itertools-continued-11": """
from more_itertools import nth_or_last
assert nth_or_last([], 2, default_factory=lambda: 42) == 42
assert nth_or_last([1], 2, default_factory=lambda: 42) == 1
try:
    nth_or_last([], 2, default=0, default_factory=lambda: 42)
except TypeError:
    pass
else:
    raise AssertionError("accepted default and default_factory together")
""",
    "tabulate-continued-12": """
from tabulate import tabulate
from tabulate.cli import _main
assert 'markdown' in _main.__doc__.split('Supported output formats:')[1].split('.')[0]
rows = [[1, "present"], [2, "expected"]]
assert tabulate(rows, tablefmt="markdown") == tabulate(rows, tablefmt="pipe")
""",
}


def main():
    rows, _, _ = data()
    results = []
    for case, probe in PROBES.items():
        row = rows["A"][case]
        original = PILOT / row["original_request"]
        req = json.loads(gzip.decompress(original.read_bytes()))
        state = load(original.parent / "before.json")
        identity = load(PILOT / "captures" / row["repository"] / "task.json")
        for model in ("base","A2","B2"):
            item = load(HERE/"evaluation"/model/(case+".json"))
            grades = load(HERE/"graded"/model/(case+".json"))["actions"]
            for j, (sample,judged) in enumerate(zip(item["free"],grades,strict=True),1):
                applied = [(c,g) for c,g in zip(sample["calls"],judged,strict=True)
                           if c["name"]=="edit" and g["label"]=="useful"]
                needed = 1 if case.startswith("more-itertools") else 2
                if needed not in {unit for _,g in applied for unit in g["covers"]}:
                    continue
                with tempfile.TemporaryDirectory(prefix="action-sft-functional-") as tmp:
                    work = Path(tmp).resolve()/"work"
                    checkout(work,Path("/tmp")/f'inkling-pilot-repo-{row["repository"]}',state)
                    repo = Worktree(work,Path(identity["work"]))
                    observations(req,repo)
                    for i,(c,_) in enumerate(applied,1):
                        ok,_ = repo.execute(call_native(c,i))
                        assert ok
                    result = subprocess.run([sys.executable,"-c",probe],cwd=work,timeout=20,
                        env={"PATH":os.environ["PATH"],"PYTHONPATH":str(work),"PYTHONDONTWRITEBYTECODE":"1"},
                        capture_output=True,text=True)
                    results.append({"id":case,"model":model,"draw":j,"applied_calls":len(applied),
                                    "returncode":result.returncode,"output":result.stdout+result.stderr})
    save(HERE/"functional-spot-checks.json",results)
    print("Sampled edit behavior probes:", sum(x["returncode"]==0 for x in results), "/",len(results))


if __name__=="__main__":
    main()
