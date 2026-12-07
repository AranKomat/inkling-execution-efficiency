"""Run pinned OpenCode on separate real repositories and archive each provider turn."""
from argparse import ArgumentParser
import base64
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import importlib.util
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from tasks import TASKS

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
BIN = Path(os.environ.get("HARVEST_OPENCODE", "/tmp/inkling-wire-audit/bin/package/bin/opencode"))
STAGE = ROOT/"product-surface/outputs/deepswe-opencode-effort-model-20261206/staging/stage"
CREDENTIAL = Path(os.environ.get("HARVEST_CREDENTIAL_FILE", str(Path.home()/"Developer/random/gpu/.env")))
ENDPOINT = "https://openrouter.ai/api/v1/chat/completions"

def load_key(path):
    matches=[]
    for line in Path(path).read_text().splitlines():
        name,sep,value=line.strip().removeprefix("export ").partition("=")
        if sep and name.strip()=="OPENROUTER_API_KEY":
            matches.append(value.strip().strip("\"'"))
    if len(matches)!=1 or not matches[0]:
        raise ValueError("Expected one OpenRouter credential")
    return matches[0]

spec = importlib.util.spec_from_file_location("archive_broker", STAGE/"broker.py")
broker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(broker)
broker.MAX_OUTPUT = 8192
broker.MAX_BYTES = 6_000_000
V3_HASHES = HERE.parent/"continuation/frozen-candidates.json"
MODELS = {"small": "thinkingmachines/inkling-2-small", "gpt": "openai/gpt-6.1-sol"}
ROUTES = {"free": ("thinkingmachines/inkling-2-small:free", None, 0., 0.),
          "flex": (MODELS["small"], "primeintellect/flex", .000000075, .00000025),
          "regular": (MODELS["small"], "primeintellect/fp4", .00000015, .00000050),
          "gpt": (MODELS["gpt"], "openai/flex", .000001, .000005)}
VERIFIER_PYTHON = shutil.which("python3")
GIT = shutil.which("git")
REPO_BASE = Path("/tmp")

def dump(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix+".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2)+"\n")
    tmp.replace(path)

def load(path):
    return json.loads(path.read_bytes())

def v3():
    manifest=load(V3_HASHES)["files"]
    for row in manifest:
        assert sha256((ROOT/row["path"]).read_bytes()).hexdigest()==row["sha256"]
    return (ROOT/manifest[0]["path"]).read_text()

def git(work,*args):
    return subprocess.check_output([GIT,*args],cwd=work,timeout=20)

def snapshot(work,base):
    patch=git(work,"diff","--binary",base,"--").decode(errors="surrogateescape")
    files={}
    for name in git(work,"ls-files","--others","--exclude-standard","-z").decode().split("\0"):
        if not name:
            continue
        p=work/name
        if p.is_symlink():
            files[name]={"symlink":os.readlink(p)}
        if p.is_file() and not p.is_symlink():
            files[name]={"contents_b64":base64.b64encode(p.read_bytes()).decode(),"mode":p.stat().st_mode&0o777}
    return {"patch":patch,"untracked":files}

def digest(state):
    return sha256(json.dumps(state,sort_keys=True).encode()).hexdigest()

def hardware_profile(temp):
    home=Path.home().resolve()
    q=json.dumps
    return ("(version 1)(allow default)"
            f"(deny file-read* (subpath {q(str(home))}))"
            f"(allow file-read* (subpath {q(str(temp))}))"
            "(deny file-write*)"
            f"(allow file-write* (subpath {q(str(temp))}) (literal \"/dev/null\") (literal \"/dev/tty\"))")

def sandbox(temp,command,*,network=False):
    temp=temp.resolve()
    if sys.platform=="darwin":
        profile=hardware_profile(temp)+("" if network else "(deny network*)")
        return ["/usr/bin/sandbox-exec","-p",profile,*command]
    if sys.platform=="linux":
        args=["bwrap","--die-with-parent","--ro-bind","/","/","--dev","/dev","--proc","/proc",
              "--tmpfs","/root","--tmpfs","/opt","--bind",str(temp),str(temp)]
        if not network:
            args.append("--unshare-net")
        return [*args,"--",*command]
    raise RuntimeError("Unsupported replay host")

def env_for(temp):
    env={k:os.environ[k] for k in ("LANG","LC_ALL") if k in os.environ}
    # SDK/tool processes see only an ephemeral home and no upstream API key.
    env.update(PATH=f"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
               HOME=str(temp/"home"), TMPDIR=str(temp/"tmp"),
               XDG_DATA_HOME=str(temp/"data"),XDG_CONFIG_HOME=str(temp/"config"),
               XDG_STATE_HOME=str(temp/"state"),XDG_CACHE_HOME=str(temp/"cache"),
               OPENCODE_DISABLE_MODELS_FETCH="1",OPENCODE_DISABLE_AUTOUPDATE="1",
               OPENCODE_DISABLE_DEFAULT_PLUGINS="1",OPENCODE_FAKE_VCS="git",
               OPENCODE_DISABLE_LSP_DOWNLOAD="1",OPENCODE_EXPERIMENTAL_DISABLE_FILEWATCHER="true",GIT_CONFIG_NOSYSTEM="1",PYTHONDONTWRITEBYTECODE="1")
    for path in ("home","data","config","state","cache","tmp"):
        (temp/path).mkdir(exist_ok=True)
    return env

def verifier(work,temp,task):
    temp=temp.resolve()
    env=env_for(temp)
    if task.runtime=="node":
        cmd=[shutil.which("node"),"--input-type=module","-"]
        source=task.probe
    else:
        cmd=[VERIFIER_PYTHON,"-I","-"]
        source=f"import sys; sys.path[:0]=[{str(work/'src')!r},{str(work)!r}]\n"+task.probe
    started=time.monotonic()
    try:
        result=subprocess.run(sandbox(temp,cmd),
                              input=source,text=True,capture_output=True,timeout=25,cwd=work,env=env)
        status=result.returncode
        out=result.stdout
        err=result.stderr
    except subprocess.TimeoutExpired:
        status,out,err="timeout","",""
    return {"passed":status==0,"exit_code":status,"stdout":out,"stderr":err,"seconds":time.monotonic()-started}

def dependency(work,task):
    if task.runtime=="node":
        package=work/"node_modules/yocto-queue"
        package.parent.mkdir(exist_ok=True)
        shutil.copytree(REPO_BASE/"inkling-harvest-yocto-queue",package,ignore=shutil.ignore_patterns(".git"))
    elif task.repo=="tox-dev/platformdirs":
        version=work/"src/platformdirs/version.py"
        if not version.exists():
            version.write_text("__version__ = '0.0.0'\n__version_tuple__ = (0, 0, 0)\n")

class Archive:
    def __init__(self,folder,key):
        self.folder=folder
        self.key=key.encode()
    def body(self,trial,seq,attempt,kind,data,**metrics):
        dest=self.folder/f"turn-{seq:03}"
        dest.mkdir(exist_ok=True,parents=True)
        name=f"{kind}-{attempt}.json.gz"
        (dest/name).write_bytes(gzip.compress(data.replace(self.key,b"[redacted]"),mtime=0))
        if metrics:
            dump(dest/f"{kind}-{attempt}.json",metrics)

def provider_probe(key):
    folder=HERE/"provider"
    for family in ("free","flex","regular","gpt"):
        model,route,_,_=ROUTES[family]
        body={"model":model,"messages":[{"role":"user","content":"Reply OK."}],"max_tokens":32,
              "reasoning":{"effort":"medium"},"usage":{"include":True}}
        body["provider"]={"only":[route],"allow_fallbacks":False,"require_parameters":True} if route else {
            "allow_fallbacks":False,"require_parameters":True,"max_price":{"prompt":0,"completion":0}}
        started=time.monotonic()
        try:
            with urlopen(Request(ENDPOINT,data=json.dumps(body).encode(),
                          headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"}),timeout=30) as response:
                status,raw=response.status,response.read()
        except HTTPError as error:
            status,raw=error.code,error.read()
        except OSError as error:
            status=None
            raw=json.dumps({"error":type(error).__name__}).encode()
        result=json.loads(raw.replace(key.encode(),b"[redacted]"))
        result.pop("user_id",None)
        dump(folder/f"{family}.json",{"request":body,"status":status,"seconds":time.monotonic()-started,"response":result})
        print("route",family,status,"cost",(result.get("usage") or {}).get("cost"),flush=True)

def go(name, arm, route, key):
    task=TASKS[name]
    trial=f"{name}--{arm}"
    folder=HERE/"trajectories"/trial
    if (folder/"outcome.json").exists():
        return load(folder/"outcome.json")
    folder.mkdir(exist_ok=False,parents=True)
    temp=Path(tempfile.mkdtemp(prefix=f"inkling-harvest-{trial}-")).resolve()
    repo=temp/"repo"
    src=REPO_BASE/f"inkling-harvest-source-{name}"
    subprocess.run([GIT,"clone","--quiet","--shared",src,repo],check=True,timeout=20)
    base=git(repo,"rev-parse","HEAD").decode().strip()
    dependency(repo,task)
    notice=(repo/task.license_path).read_bytes()
    (folder/"LICENSE.txt").write_bytes(notice)
    before=verifier(repo,temp,task)
    prompt=task.prompt+" Leave your changes in the worktree. Use focused checks where useful."
    dump(folder/"provenance.json",{"task":name,"url":f"https://github.com/{task.repo}.git","base":base,
        "license":task.license,"license_path":task.license_path,"worktree":str(repo),"objective":prompt,"opencode":"1.19.6",
        "effort":"medium","model":MODELS[arm],"route":route,"v3":arm=="small","runtime":task.runtime,"base_verifier":before})
    if before["passed"] or before["exit_code"]=="timeout":
        raise RuntimeError(f"bad baseline verifier for {trial}")
    frozen=v3()
    model,pin,rate_in,rate_out=ROUTES[route]
    route_policy={"only":[pin],"allow_fallbacks":False,"require_parameters":True} if pin else {
        "allow_fallbacks":False,"require_parameters":True,"max_price":{"prompt":0,"completion":0}}
    token="local-harvest"
    cache={}
    def prepare(body,_):
        for message in body["messages"]:
            if message["role"]!="system":
                continue
            content=message.get("content")
            parts=[(message,"content")] if isinstance(content,str) else [
                (p,"text") for p in content or [] if p["type"]=="text"]
            for p,k in parts:
                if arm=="gpt":
                    p[k]=p[k].replace(model+"/tool-parity-oss",model)
                elif body.get("tools") and not p[k].endswith(frozen):
                    p[k]+="\n\n"+frozen
        return body
    def observe(_,seq,body):
        t=folder/f"turn-{seq:03}"
        t.mkdir(exist_ok=True)
        state=snapshot(repo,base)
        identity=digest(state)
        if identity not in cache:
            cache[identity]=state
            dump(folder/"snapshots"/f"{identity}.json",state)
        dump(t/"snapshot.json",{"id":identity,"tool_bearing":bool(body.get("tools"))})
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    conf={"key":key,"token":"","cap":.90 if arm=="small" else 2.50, "authorized_cap":3,
          "ledger":str(folder/"ledger.json"),"trial_tokens":{trial:token},"per_trial_limit":65,
          "trial_routes":{trial:{"model":model,"rates":(route_policy,rate_in,rate_out)}},
          "max_messages":220,"prepare_request":prepare,"observe_request":observe,"archive":Archive(folder,key),
          "reservation_wait_seconds":0,"stop_on_uncertain":True}
    thread=threading.Thread(target=broker.serve,args=(conf,),kwargs={"address":("127.0.0.1",port)},daemon=True)
    thread.start()
    for _ in range(50):
        try:
            with urlopen(f"http://127.0.0.1:{port}/health",timeout=1):break
        except OSError:
            time.sleep(.1)
    catalog_id=MODELS[arm]
    local_model=catalog_id
    catalog={"name":"Inkling 2 Small" if arm=="small" else "GPT-6.1 Sol",
             "limit":{"context":800000,"output":8192}}
    if arm=="gpt":
        catalog.update(id=model+"/tool-parity-oss",reasoning=True,tool_call=True,temperature=False,
                       options={"reasoningEffort":"medium"})
        local_model="sol-medium-flex-control"
    bash={pattern:"allow" for pattern in ("git status*","git diff*","git grep*","git ls-files*","rg *","ls*",
              "cat *","head *","tail *","sed -n *","wc *","python -m pytest*","python3 -m pytest*","node --check *")}
    bash={"*":"deny",**bash}
    config={"enabled_providers":["openrouter"],"provider":{"openrouter":{"npm":"@openrouter/ai-sdk-provider",
            "options":{"baseURL":f"http://127.0.0.1:{port}/v1","apiKey":token},"models":{local_model:catalog}}},
            "permission":{"*":"deny","read":"allow","glob":"allow","grep":"allow","edit":"allow","write":"allow",
                          "todowrite":"allow","bash":bash},"snapshot":False,"autoupdate":False,"share":"disabled"}
    env=env_for(temp)
    env.update(OPENROUTER_API_KEY=token,OPENCODE_CONFIG_CONTENT=json.dumps(config),
               PYTHONPATH=os.pathsep.join(map(str,(repo/"src",repo,Path("/tmp/inkling-tinker-sdk")))),PYTEST_DISABLE_PLUGIN_AUTOLOAD="1")
    cmd=sandbox(temp,[str(BIN),"--print-logs",f"--model=openrouter/{local_model}",
                     "run","--format=json","--thinking","--",prompt],network=True)
    started=time.monotonic()
    with (folder/"events.jsonl").open("wb") as out, (folder/"stderr.txt").open("wb") as err:
        with subprocess.Popen(cmd,cwd=repo,env=env,stdout=out,stderr=err) as child:
            try:
                status=child.wait(timeout=450)
            except subprocess.TimeoutExpired:
                child.terminate()
                try: child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                status="timeout"
    wall=time.monotonic()-started
    final=snapshot(repo,base)
    dump(folder/"final.json",final)
    test=verifier(repo,temp,task)
    row={"task":name,"arm":arm,"route":route,"exit_code":status,"wall_seconds":wall,"verifier":test,
         "snapshot":digest(final),"requests":len(list(folder.glob("turn-*")))}
    dump(folder/"outcome.json",row)
    print(trial,row["exit_code"],row["requests"],test["passed"],flush=True)
    return row

def main():
    p=ArgumentParser()
    p.add_argument("tasks",nargs="*")
    p.add_argument("--probe",action="store_true")
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--arm",choices=MODELS,default="small")
    p.add_argument("--route",choices=ROUTES)
    args=p.parse_args()
    v3()
    assert subprocess.check_output([BIN,"--version"],text=True,timeout=20).strip()=="1.19.6"
    key=load_key(CREDENTIAL)
    if args.probe:
        provider_probe(key)
    if args.tasks:
        route=args.route
        if not route:
            route="gpt" if args.arm=="gpt" else next((r for r in ("free","flex","regular")
                if (HERE/"provider"/f"{r}.json").is_file() and load(HERE/"provider"/f"{r}.json")["status"]==200),"flex")
        with ThreadPoolExecutor(max_workers=args.workers) as pool:
            list(pool.map(lambda t:go(t,args.arm,route,key),args.tasks))
if __name__=="__main__":
    main()
