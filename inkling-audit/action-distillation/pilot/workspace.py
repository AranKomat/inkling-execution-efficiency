"""Deterministic text workspace and command interpreter. No host command execution."""
import json
import posixpath
import re
import shlex
from fnmatch import fnmatch
from hashlib import sha256

class Workspace:
    def __init__(self,files):
        self.original=dict(files)
        self.files=dict(files)

    @staticmethod
    def path(value):
        if not isinstance(value,str):
            raise ValueError("Expected a path")
        if value.startswith("/app/"): value=value[5:]
        if value in ("/app",".",""): return ""
        if value.startswith("/") or ".." in value.split("/"):
            raise ValueError("Path is outside the local fixture")
        return posixpath.normpath(value)

    def stamp(self):
        return sha256(json.dumps(self.files,sort_keys=True).encode()).hexdigest()

    def file(self,path):
        key=self.path(path)
        if not key or key not in self.files:
            raise ValueError(f"No file {path}")
        return self.files[key]

    def read(self,path,offset=1,limit=160):
        key=self.path(path)
        if key not in self.files:
            pattern=key+"/" if key else ""
            group=sorted(k for k in self.files if k.startswith(pattern))
            if not group: raise ValueError(f"No path {path}")
            return "\n".join(group)
        lines=self.file(path).splitlines()
        if offset<1 or limit<1 or limit>2000:
            raise ValueError("Invalid file range")
        return "\n".join(f"{n}: {line}" for n,line in enumerate(lines[offset-1:offset+limit-1],offset))

    def normalize(self,path):
        values=json.loads(self.file(path))
        if not isinstance(values,list) or any(type(x.get("count")) is not int or not isinstance(x.get("id"),str) for x in values):
            raise ValueError("Expected records with id and integer count")
        if len({x["id"] for x in values})!=len(values):raise ValueError("Duplicate id")
        return json.dumps(sorted(values,key=lambda x:x["id"]),indent=2,sort_keys=True)+"\n"

    def simple(self,words):
        match words:
            case ["taskops","normalize",src,dst]:
                if self.path(src)==self.path(dst): raise ValueError("Normalize needs a separate destination")
                self.files[self.path(dst)]=self.normalize(src)
                return "Normalized "+dst
            case ["taskops","validate",path]:
                if self.file(path)!=self.normalize(path):raise ValueError("File is not normalized and sorted")
                return "Validated "+path
            case ["ls",*paths]:
                return "\n".join(self.read(p) for p in paths or ["."])
            case ["cat",*paths] if paths:
                return "\n".join(self.file(p) for p in paths)
            case ["pwd"]:
                return "/app"
            case ["git","status","--short"]:
                return "\n".join(("?? " if k not in self.original else " M ")+k
                                 for k in self.files if self.original.get(k)!=self.files[k])
            case _:
                raise ValueError("Unsupported fixture command")

    def bash(self,command):
        lexer=shlex.shlex(command,posix=True,punctuation_chars="&;|<>")
        lexer.whitespace_split=True
        words=list(lexer)
        parts=[]
        current=[]
        for word in words:
            if word in ("&&",";"):
                if not current:raise ValueError("Empty shell segment")
                parts.append(current)
                current=[]
            else:
                current.append(word)
        if not current:raise ValueError("Empty command")
        if any(w in ("|","||","<",">","&") or "$" in w or "`" in w for w in words):
            raise ValueError("Unsupported shell operator")
        return "\n".join(self.simple(part) for part in [*parts,current])

    def execute(self,name,args):
        try:
            match name:
                case "read":
                    value=self.read(args["filePath"],args.get("offset",1),args.get("limit",160))
                case "edit":
                    p=self.path(args["filePath"])
                    old,new=args["oldString"],args["newString"]
                    src=self.file(p)
                    if not old or old==new or (src.count(old)!=1 and not args.get("replaceAll")) or old not in src:
                        raise ValueError("Expected an unambiguous changed edit anchor")
                    self.files[p]=src.replace(old,new)
                    value="Edit applied successfully."
                case "write":
                    p=self.path(args["filePath"])
                    if not p:raise ValueError("Expected a file")
                    self.files[p]=args["content"]
                    value="Wrote file successfully."
                case "glob":
                    p=self.path(args.get("path",""))
                    value="\n".join(f for f in sorted(self.files) if (not p or f.startswith(p+"/"))
                                    and (fnmatch(f,args["pattern"]) or fnmatch(f.split("/")[-1],args["pattern"])))
                case "grep":
                    pattern=args["pattern"]
                    if len(pattern)>180:raise ValueError("Search pattern too long")
                    rx=re.compile(pattern)
                    p=self.path(args.get("path",""))
                    value="\n".join(f"{f}:{n}: {line}" for f,text in sorted(self.files.items())
                                    if not p or f==p or f.startswith(p+"/")
                                    for n,line in enumerate(text.splitlines(),1)
                                    if rx.search(line))
                case "bash":
                    value=self.bash(args["command"])
                case _:
                    raise ValueError("Unknown fixture tool")
            return True,value
        except (ValueError,KeyError,TypeError,AttributeError,re.error) as e:
            return False,f"Tool error: {e}"
