"""Replay repository-local decisions through a restricted OpenCode-schema interpreter."""
from collections import defaultdict
from dataclasses import dataclass
import base64
from functools import lru_cache
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re
import shlex
import subprocess

from collect import GIT, HERE, REPO_BASE, VERIFIER_PYTHON, dependency, env_for, sandbox, load, snapshot
from tasks import TASKS

READ = {"read", "grep", "glob", "bash"}
WRITE = {"edit", "write"}
PILOT = HERE.parent/"real-repo-pilot"

def unpack(path):
    return json.loads(gzip.decompress(Path(path).read_bytes()))

def call(name,args,i=0):
    return {"id":f"reviewed-{i}","type":"function",
            "function":{"name":name,"arguments":json.dumps(args,separators=(",",":"),ensure_ascii=False)}}

def parsed(tool):
    f=tool["function"]
    return f["name"],json.loads(f["arguments"])

def relevant(m):
    c=m.get("content")
    if not isinstance(c,str):
        return ""
    return re.sub(r"(?m)^\d+: ?", "", c)

def return_message(step):
    return unpack(step/"response-0.json.gz")["choices"][0]["message"]

def stages(folder):
    return [p for p in sorted(folder.glob("turn-*"))
            if (p/"request-0.json.gz").exists() and (p/"response-0.json.gz").exists()
            and (p/"snapshot.json").exists() and load(p/"snapshot.json")["tool_bearing"]]

def stored(folder,turn):
    step=folder/f"turn-{turn:03}"
    return load(folder/"snapshots"/(load(step/"snapshot.json")["id"]+".json"))

def apply_state(root,state):
    if state["patch"]:
        subprocess.run([GIT,"apply","--binary","-"],cwd=root,input=state["patch"],text=True,
                       check=True,timeout=10,capture_output=True)
    for rel,data in state["untracked"].items():
        p=where(root,root,rel)
        p.parent.mkdir(exist_ok=True,parents=True)
        if isinstance(data,str):
            p.write_text(data)
        elif "contents_b64" in data:
            p.write_bytes(base64.b64decode(data["contents_b64"]))
            p.chmod(data["mode"])
        else:
            target=Path(data["symlink"])
            if target.is_absolute() or not (p.parent/target).resolve().is_relative_to(root):
                raise ValueError("snapshot symlink leaves worktree")
            p.symlink_to(target)

def stage(case,dest):
    dest=dest.resolve()
    if case["provenance"]=="pilot":
        repo=case["repository"]
        src=REPO_BASE/f"inkling-pilot-repo-{repo}"
        state=load(HERE.parent/case["snapshot"])
    else:
        repo=case["repository"]
        src=REPO_BASE/f"inkling-harvest-source-{repo}"
        state=load(HERE/case["snapshot"])
    assert subprocess.check_output([GIT,"rev-parse","HEAD"],cwd=src,text=True).strip()==case["revision"]
    subprocess.run([GIT,"clone","--quiet","--shared",src,dest],check=True,capture_output=True,timeout=20)
    if repo in TASKS:
        dependency(dest,TASKS[repo])
    apply_state(dest,state)
    return Work(dest,Path(case["incoming"]))

def where(root,incoming,value):
    path=Path(value)
    if path.is_absolute():
        path=path.relative_to(incoming)
    result=(root/path).resolve()
    if not result.is_relative_to(root) or ".git" in path.parts:
        raise ValueError("Path is outside the repository")
    return result

def script_parts(command):
    if re.search(r"\$\(|\x60|(?<!&)&(?!&)|\\\n",command):
        raise ValueError("Unsupported shell expansion or background operation")
    lex=shlex.shlex(command.replace("\n"," ; "),posix=True,punctuation_chars="|;&<>")
    lex.whitespace_split=True
    words=[]
    parts=[]
    for token in lex:
        if token in ("<",">",">>","<<"):
            raise ValueError("Unsupported shell redirection")
        if token in ("&&",";", "|"):
            if words:
                parts.append((words,token))
                words=[]
        else:
            words.append(token)
    if words:
        parts.append((words,""))
    if not parts:
        raise ValueError("Empty shell call")
    return parts

@lru_cache
def tool_bin(name):
    from shutil import which
    executable=which(name)
    if not executable:
        raise ValueError(f"Replay command unavailable: {name}")
    return executable

@dataclass
class Effect:
    ok: bool
    observation: str
    category: str
    paths: set
    writes: set
    primary: dict

class Work:
    def __init__(self,root,incoming):
        self.root=root
        self.incoming=incoming
        self.established=set()
    def loc(self,value):
        return where(self.root,self.incoming,value)
    def rel(self,p):
        return str(p.relative_to(self.root))
    def original(self,p):
        return str(self.incoming/p.relative_to(self.root))
    def command(self,command,workdir=None):
        current=self.loc(workdir or ".")
        env={"PATH":"/opt/homebrew/bin:/usr/bin:/bin","LC_ALL":"C","GIT_OPTIONAL_LOCKS":"0",
             "GIT_CONFIG_NOSYSTEM":"1","GIT_CONFIG_GLOBAL":"/dev/null","RG_CONFIG_PATH":"/dev/null"}
        output=[]
        stdin=None
        accessed=set()
        for words,control in script_parts(command):
            verb,*a=words
            if verb in ("python","python3","pytest") and (verb=="pytest" or a[:2]==["-m","pytest"]):
                test_args=a if verb=="pytest" else a[2:]
                flags={"-q","-x","-v","-vv","--disable-warnings","--tb=short","--tb=line",
                       "--maxfail=1","--maxfail=2","--collect-only"}
                paths=[]
                for arg in test_args:
                    if arg in flags:
                        paths.append(arg)
                        continue
                    p,sep,selector=arg.partition("::")
                    if not p or p.startswith("-"):
                        raise ValueError("Unsupported test option")
                    mapped=self.loc(p if p.startswith("/") else current.relative_to(self.root)/p)
                    paths.append(str(mapped)+sep+selector)
                    if mapped.is_file():
                        accessed.add(self.rel(mapped))
                test_env=env_for(self.root.parent)
                test_env["PYTHONPATH"]=f"{self.root/'src'}:{self.root}:/tmp/inkling-tinker-sdk"
                test_env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"]="1"
                run=subprocess.run(sandbox(self.root.parent,[VERIFIER_PYTHON,"-m","pytest",*paths]),cwd=current,env=test_env,
                     timeout=18,check=False,text=True,errors="replace",capture_output=True)
                text=(run.stdout+run.stderr).replace(str(self.root),str(self.incoming))
                output.append(f"Exit {run.returncode}\n"+text)
                if run.returncode and control=="&&":
                    break
                continue
            if verb=="git":
                if not a or a[0] not in ("grep","ls-files","status","diff"):
                    raise ValueError("Only read-only git operations are replayed")
                if any(w.startswith(("--output","--ext-diff","--textconv","-C","--config")) for w in a):
                    raise ValueError("Unsupported git option")
                if a[0]=="diff":
                    a.insert(1,"--no-ext-diff")
            elif verb not in ("ls","cat","sed","head","tail","rg","grep","wc","sort","pwd"):
                raise ValueError("Shell action is outside the supported read-only subset")
            if verb=="sed":
                if len(a)<2 or a[0]!="-n" or any(not re.fullmatch(r"\d+(?:,\d+)?p",r) for r in a[1].split(";")):
                    raise ValueError("Only sed line-range reads are replayed")
            if verb=="rg" and any(w.startswith(("--pre","--search-zip","--follow","-L","--hostname-bin")) for w in a):
                raise ValueError("Unsupported ripgrep option")
            if verb=="sort" and any(w.startswith(("-o","--output","--compress-program","-T","--temporary-directory")) for w in a):
                raise ValueError("Unsupported sort option")
            remapped=[]
            for w in a:
                if w.startswith("/") or w.startswith(".."):
                    p=self.loc(w if w.startswith("/") else current.relative_to(self.root)/w)
                    remapped.append(str(p))
                    if p.is_file():
                        accessed.add(self.rel(p))
                    continue
                if w and not w.startswith("-") and "/" in w:
                    p=(current/w).resolve()
                    if p.exists():
                        if not p.is_relative_to(self.root) or ".git" in p.parts:
                            raise ValueError("Shell argument leaves repository")
                        if p.is_file():
                            accessed.add(self.rel(p))
                elif w and not w.startswith("-") and (current/w).is_file():
                    accessed.add(self.rel((current/w).resolve()))
                remapped.append(w)
            if verb in ("cat","head","tail","sed","wc") and any(w in ("-", "/dev/stdin") for w in a) and stdin is None:
                raise ValueError("No supplied stdin")
            result=subprocess.run([tool_bin(verb),*remapped],cwd=current,input=stdin if stdin is not None else "",
                                  text=True,errors="replace",capture_output=True,timeout=5,env=env)
            text=result.stdout
            if result.returncode not in (0,1) or (result.returncode==1 and verb not in ("rg","grep","git")):
                raise ValueError(result.stderr[:300] or f"{verb} exit {result.returncode}")
            text=text.replace(str(self.root),str(self.incoming))
            if control=="|":
                stdin=text
            else:
                output.append(text)
                stdin=None
        return "\n".join(output),accessed
    def apply(self,tool):
        name,a=parsed(tool)
        try:
            if name=="read":
                p=self.loc(a["filePath"])
                if p.is_dir():
                    files=sorted(f.name+("/" if f.is_dir() else "") for f in p.iterdir() if f.name!=".git")
                    result=f"<path>{self.original(p)}</path>\n<type>directory</type>\n<entries>\n"+"\n".join(files)+"\n</entries>"
                    return Effect(True,result,"list",{self.rel(p)},set(),{})
                lines=p.read_text().splitlines()
                offset,limit=a.get("offset",1),a.get("limit",2000)
                if offset<1 or limit<1 or offset>len(lines)+1:
                    raise ValueError("Invalid read bounds")
                end=min(offset+limit-1,len(lines))
                text=[]
                size=0
                for i in range(offset,end+1):
                    numbered=f"{i}: {lines[i-1]}"
                    text.append(numbered)
                    size+=len(numbered)
                    if size > 46_000:
                        end=i
                        break
                self.established.add(self.rel(p))
                result=f"<path>{self.original(p)}</path>\n<type>file</type>\n<content>\n"+"\n".join(text)+"\n</content>"
                return Effect(True,result,"read",{self.rel(p)},set(),{"range":[offset,end]})
            if name in ("grep","glob"):
                scope=self.loc(a.get("path","."))
                base=[tool_bin("rg"),"--color","never","--no-heading"]
                if name=="glob":
                    args=[*base,"--files","-g",a["pattern"],str(scope)]
                else:
                    args=[*base,"-n","--with-filename"]
                    if a.get("include"):
                        args.extend(("-g",a["include"]))
                    args.extend(("--",a["pattern"],str(scope)))
                result=subprocess.run(args,cwd=self.root,timeout=5,env={"PATH":"/usr/bin:/bin","LC_ALL":"C"},
                                      text=True,errors="replace",capture_output=True)
                if result.returncode not in (0,1):
                    raise ValueError(result.stderr[:300])
                text="\n".join(sorted(result.stdout.splitlines())[:100])
                hits={line.split(":",1)[0] for line in text.splitlines() if line.startswith(str(self.root))}
                return Effect(True,(text or "No files found").replace(str(self.root),str(self.incoming)),name,
                              {self.rel(Path(p)) for p in hits},set(),{})
            if name=="bash":
                text,paths=self.command(a["command"],a.get("workdir"))
                return Effect(True,text[:64_000],"shell",paths,set(),{})
            if name in WRITE:
                p=self.loc(a["filePath"])
                loc=self.rel(p)
                if p.exists() and loc not in self.established:
                    raise ValueError("Existing file write lacks a prior read")
                before=p.read_text() if p.exists() else ""
                if name=="edit":
                    old,new=a["oldString"],a["newString"]
                    if not old or old==new or not before.count(old) or (before.count(old)>1 and not a.get("replaceAll")):
                        raise ValueError("Missing, ambiguous, or unchanged edit anchor")
                    after=before.replace(old,new,-1 if a.get("replaceAll") else 1)
                else:
                    if p.exists() and before==a["content"]:
                        raise ValueError("Unchanged write")
                    after=a["content"]
                p.parent.mkdir(exist_ok=True,parents=True)
                p.write_text(after)
                return Effect(True,"Edit applied successfully." if name=="edit" else "Wrote file successfully.",
                              "write",{loc},{loc},{"before":before,"after":after})
            if name=="todowrite":
                return Effect(True,json.dumps(a["todos"]),"plan",set(),set(),{})
            raise ValueError("Unsupported tool")
        except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError) as error:
            return Effect(False,"Tool error: "+str(error)[:350],"failed",set(),set(),{})

def observation_map(messages):
    tool_obs={m["tool_call_id"]:relevant(m) for m in messages if m["role"]=="tool"}
    pairs=[]
    for m in messages:
        for c in m.get("tool_calls") or []:
            n,a=parsed(c)
            if c["id"] in tool_obs:
                pairs.append((n,a,tool_obs[c["id"]],c["id"]))
    return pairs

def known_from(req,work):
    grounded=defaultdict(list)
    listing=set()
    # The user description can establish paths and task symbols, independent of tool execution.
    user_text="\n".join(str(m.get("content","")) for m in req["messages"] if m["role"]=="user")
    texts=[user_text]
    for n,a,text,i in observation_map(req["messages"]):
        if not text or any(s in text[:450] for s in ("Tool error","ripgrep execution failed","permission","not permitted", "command not found")):
            continue
        texts.append(text)
        if n in ("edit","write","read"):
            try:
                p=work.loc(a["filePath"])
            except (ValueError,KeyError):
                continue
            if n=="read" and "<type>file</type>" in text:
                grounded[work.rel(p)].append((i,text))
                work.established.add(work.rel(p))
            elif n=="read" and "<entries>" in text:
                for entry in text.split("<entries>",1)[1].split("</entries>",1)[0].strip().splitlines():
                    if entry:
                        listing.add(work.rel(p/entry.rstrip("/")))
            elif n in WRITE and "successfully" in text:
                work.established.add(work.rel(p))
                value=a.get("newString",a.get("content",""))
                texts.append(value)
                grounded[work.rel(p)].append((i,value))
        if n=="bash":
            try:
                parts=script_parts(a["command"])
            except ValueError:
                continue
            try:
                current=work.loc(a.get("workdir") or ".")
            except ValueError:
                continue
            for words,_ in parts:
                if words[0]=="ls" and len(words)==1:
                    for line in text.splitlines():
                        if re.fullmatch(r"[\w.\-]+",line) and (current/line).exists():
                            listing.add(work.rel(current/line))
                if words[0] in ("sed","cat","head","tail"):
                    for candidate in words[1:]:
                        try:
                            q=work.loc(candidate if candidate.startswith("/") else current.relative_to(work.root)/candidate)
                        except ValueError:
                            continue
                        if q.is_file() and q.stat().st_size<900_000:
                            contents=q.read_text(errors="replace")
                            if any(len(line)>24 and line in text for line in contents.splitlines()):
                                work.established.add(work.rel(q))
                                grounded[work.rel(q)].append((i,text))
    return "\n\n".join(texts),listing,grounded
