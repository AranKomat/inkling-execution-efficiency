"""Check selected real-repository checkpoints with focused functional probes."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys
import tempfile

from collect import HERE,RUN,dump
from replay_actions import checkout,load

PROBES={
"humanize": ("native",14,"src",'''
from humanize import naturalsize
assert naturalsize(3_000_000) == "3.0 MB"
assert naturalsize(3_000_000, strip_trailing_zeros=True) == "3 MB"
assert naturalsize(-4096, True, strip_trailing_zeros=True) == "-4 KiB"
assert naturalsize(1200, strip_trailing_zeros=True) == "1.2 kB"
assert naturalsize(1, strip_trailing_zeros=True) == "1 Byte"
''',"tests/test_filesize.py"),
"more-itertools": ("continued",14,".",'''
from more_itertools import first, last, nth_or_last
for f in (first,last,nth_or_last):
    args=(5,) if f is nth_or_last else ()
    assert f([], *args, default_factory=lambda: 42)==42
    assert f([1], *args, default_factory=lambda: 42)==1
    try:
        f([], *args, default=0, default_factory=lambda: 42)
    except TypeError:
        pass
    else:
        raise AssertionError(f)
''',"tests/test_more.py"),
"tabulate": ("native",17,".",'''
from tabulate import tabulate, tabulate_formats
rows=[[1, "data"], [2, "more"]]
headers=["ID", "Value"]
assert "markdown" in tabulate_formats
assert tabulate(rows,headers,tablefmt="markdown")==tabulate(rows,headers,tablefmt="pipe")
''',"test/test_regression.py"),
}


def case(name, spec):
    branch,turn,pythonpath,code,tests=spec
    repo=RUN/name
    checkpoint=repo/(f"turn-{turn:02d}" if branch=="native" else f"continued/turn-{turn:02d}")/"before.json"
    if not checkpoint.exists():return name,{"status":"no checkpoint"}
    upstream=Path(f"/tmp/inkling-pilot-repo-{name}")
    with tempfile.TemporaryDirectory(prefix="inkling-feature-check-") as tmp:
        work=Path(tmp)/"work"
        checkout(work,upstream,load(checkpoint))
        env={"PATH":os.environ["PATH"],"PYTHONDONTWRITEBYTECODE":"1",
             "PYTHONPATH":str(work/pythonpath)+":/tmp/inkling-tinker-sdk"}
        if name == "humanize":
            # The normal wheel build creates this file with hatch-vcs.
            # Use a placeholder version for this scratch source-only test.
            (work/"src/humanize/_version.py").write_text('__version__ = "0.0.0+pilot"\n')
        prog=subprocess.run([sys.executable,"-c",code],cwd=work,env=env,capture_output=True,text=True,timeout=25)
        pytest=subprocess.run([sys.executable,"-m","pytest",tests,"-q","--disable-warnings","--maxfail=1","-p","no:cacheprovider"],
                              cwd=work,env=env,capture_output=True,text=True,timeout=40)
        return name,{"checkpoint":str(checkpoint.relative_to(HERE)),"probe_exit":prog.returncode,
                      "probe_output":(prog.stdout+prog.stderr)[-4000:],"pytest_exit":pytest.returncode,
                      "pytest_output":(pytest.stdout+pytest.stderr)[-5000:]}


if __name__=="__main__":
    with ThreadPoolExecutor(max_workers=3) as pool:
        result=dict(pool.map(lambda p:case(*p),PROBES.items()))
    dump(HERE/"feature-checks.json",result)
    print({n:(x.get("probe_exit"),x.get("pytest_exit")) for n,x in result.items()})
