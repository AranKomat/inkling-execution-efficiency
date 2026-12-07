"""Validate action effects in pinned, isolated repository states."""
import ast
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import shlex
from statistics import mean, median, pstdev
import subprocess
from tempfile import TemporaryDirectory

from run import DEEP, HERE, LOCAL, PILOT, ROOT, dump, read, verify_frozen

RETRIEVAL = {
    "true-im-005": {"src/maybe.ts": ("maybe implementation", r"class MaybeImpl|export (?:function|const) (?:just|nothing|isJust)"),
                    "src/result.ts": ("result implementation", r"class ResultImpl|export (?:function|const) (?:ok|err|isOk)"),
                    "src/task.ts": ("task implementation", r"class TaskImpl|export (?:function|const) (?:resolve|reject|all)"),
                    "src/toolbelt.ts": ("toolbelt composition", r"export function (?:transpose|toMaybe|fromMaybe)")},
    "cattrs-im-006": {"src/cattrs/converters.py": ("converter dispatch", r"class (?:BaseConverter|Converter)|def structure(?:_|\()"),
                      "src/cattrs/__init__.py": ("package exports", r"BaseConverter|global_converter"),
                      "src/cattrs/errors.py": ("validation errors", r"ValidationError|ValidationNote"),
                      "src/cattrs/gen/typeddicts.py": ("TypedDict handling", r"def make_dict_structure_fn|ForbiddenExtraKeysError")},
    "textual-im-004": {"src/textual/widgets/_log.py": ("Log write/scroll", r"def write\(|is_vertical_scroll_end"),
                       "src/textual/widgets/_rich_log.py": ("RichLog write/render", r"def write\(|def _make_renderable")},
    "narwhals-im-010": {"narwhals/_utils.py": ("argument validation", r"def _validate_rolling_arguments"),
                        "narwhals/_compliant/expr.py": ("expression protocol", r"def rolling_(?:sum|mean|std|var)"),
                        "narwhals/_arrow/series.py": ("Arrow implementation", r"def rolling_(?:sum|mean|std|var)"),
                        "narwhals/series.py": ("public Series API", r"def rolling_(?:sum|mean|std|var)")},
    "humanize-native-04": {"tests/test_filesize.py": ("test anchors", r"def test_naturalsize|@pytest.mark.parametrize")},
}
EDITS = {
    "humanize-native-04": {"src/humanize/filesize.py": ["implementation"]},
    "humanize-native-10": {"src/humanize/filesize.py": ["option documentation", "mantissa implementation"]},
    "humanize-native-11": {"src/humanize/filesize.py": ["mantissa implementation"],
                           "tests/test_filesize.py": ["decimal and binary tests"]},
    "tabulate-continued-12": {"tabulate/__init__.py": ["library format documentation"],
                             "tabulate/cli.py": ["CLI format help"]},
}
BASES = {
    "true": "d8fbebc75de4991a32354518beff1abf628d0b07",
    "cattrs": "6bc4708fb9b2ac52d9a18997e923da6a58916102",
    "narwhals": "061c97f8a01bf9e721835978b039303c5051501c",
    "textual": "0f0849fd37fbd0d4d6f81889476c22340129df67",
}

def verified_base(case):
    if case in DEEP:
        repo = DEEP[case][0]
        root = Path(f"/tmp/inkling-exploration-base-{repo}").resolve()
        assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip() == BASES[repo]
        return root, Path("/app"), BASES[repo], {"patch": "", "untracked": {}}
    repo, loc, _ = LOCAL[case]
    capture = PILOT / "captures" / repo
    source = read(capture / "task.json")
    root = Path(f"/tmp/inkling-pilot-repo-{repo}").resolve()
    assert subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip() == source["commit"]
    return root, Path(source["work"]), source["commit"], read(capture / loc / "before.json")

def path_in(root, incoming, value):
    path = Path(value)
    if path.is_absolute():
        path = path.relative_to(incoming)
    result = (root / path).resolve()
    if ".git" in path.parts or not result.is_relative_to(root.resolve()):
        raise ValueError("path outside worktree")
    return result

def relative(root, path):
    return path.relative_to(root).as_posix()

def normalized(call):
    f = call["function"]
    return f["name"], json.loads(f["arguments"])

def seed_repo(case, folder):
    root, incoming, commit, state = verified_base(case)
    try:
        from shutil import copytree
        copytree(root, folder, symlinks=True, ignore=lambda p, names: {x for x in names if x in (".git", ".venv", "__pycache__")})
        if state["patch"]:
            subprocess.run(["git", "apply", "--binary", "-"], cwd=folder, input=state["patch"],
                           check=True, text=True, timeout=10)
        for f, data in state["untracked"].items():
            p = path_in(folder, incoming, f)
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(data)
    except Exception as e:
        raise RuntimeError(f"snapshot failed for {case}") from e
    return incoming, commit

def get_facts(case, records):
    found = set()
    for path, content in records:
        if path in RETRIEVAL.get(case, {}):
            unit, criterion = RETRIEVAL[case][path]
            if re.search(criterion, content):
                found.add(unit)
    if case == "narwhals-im-006":
        backend = {p for p, text in records if p.startswith("narwhals/") and "/_" in p and "rolling_" in text}
        if len(backend) >= 2:
            found.add("map existing rolling adapters")
    if case == "textual-im-007" and any(p in ("src/textual/widget.py", "src/textual/scroll_view.py")
                                       and re.search(r"def (?:watch_scroll_y|scroll_end|is_vertical_scroll_end)|max_scroll_y", s)
                                       for p, s in records):
        found.add("locate base scrolling hooks")
    return found

def read_file(root, p, offset=1, limit=2000):
    lines = p.read_text().splitlines()
    if offset < 1 or limit < 1 or offset > len(lines)+1:
        raise ValueError("invalid read range")
    # OpenCode also caps displayed bytes. Use the full permitted line window for
    # shell reads and retain only a bounded diagnostic excerpt.
    return relative(root, p), "\n".join(lines[offset-1:offset-1+limit])

def find_matches(root, start, pattern, ignore=None, include=None, filenames=False):
    matcher = re.compile(pattern, re.I if ignore else 0)
    files = [start] if start.is_file() else sorted(start.rglob(include or "*.py"))
    matches = []
    for p in files:
        if not p.is_file() or not p.resolve().is_relative_to(root) or ".git" in p.parts:
            continue
        if include and not p.match(include):
            continue
        try:
            text = p.read_text()
        except (OSError, UnicodeError):
            continue
        lines = [l for l in text.splitlines() if matcher.search(l)]
        if lines:
            matches.append((relative(root, p), pattern if filenames else "\n".join(lines)))
    return matches

class Unverified(Exception):
    pass

def bash_records(root, incoming, command, workdir, case):
    # Interpret a small read-only command grammar. No generated shell is executed.
    if re.search(r"\$|\x60|(?<!&)&(?!&)", command):
        raise Unverified("shell form outside the validated read-only subset")
    lexer = shlex.shlex(command.replace("\n", " ; "), posix=True, punctuation_chars="|;&<>")
    lexer.whitespace_split = True
    parts = []
    words = []
    for w in lexer:
        if w in ("<", ">", "<<", ">>"):
            raise Unverified("shell redirection outside the validated read-only subset")
        if w in ("|", "&&", ";"):
            if words:
                parts.append((words, w))
            words = []
        else:
            words.append(w)
    if words:
        parts.append((words, ""))
    current = path_in(root, incoming, workdir) if workdir else root
    done = []
    pipe = []
    for words, control in parts:
        verb, *params = words
        supported = ("cat", "head", "tail", "sed", "wc", "grep", "rg", "git", "sort", "ls", "pwd", "echo")
        if verb not in supported:
            raise Unverified("shell command outside the validated read-only subset")
        if verb == "rg":
            if case.startswith(("textual", "narwhals")):
                raise ValueError("rg unavailable in this archived runtime")
            raise Unverified("rg availability not confirmed for this archived runtime")
        if verb in ("grep", "git"):
            if verb == "git":
                if not params or params.pop(0) != "grep":
                    raise Unverified("only git grep is validated")
            opts = [v for v in params if v.startswith("-")]
            args = [v for v in params if not v.startswith("-")]
            if any(x in opts for x in ("-v", "--invert-match")):
                result = [(p,s) for p,s in pipe if args and args[0] not in p + " " + s]
            elif not args:
                raise ValueError("missing grep pattern")
            else:
                flags = "".join(v[1:] for v in opts if not v.startswith("--"))
                pattern = args[0]
                if "E" not in flags:
                    pattern = pattern.replace(r"\|", "|").replace(r"\(", "(").replace(r"\)", ")")
                if "F" in flags:
                    pattern = re.escape(pattern)
                include = next((v.split("=",1)[1] for v in opts if v.startswith("--include=")), None)
                if pipe and len(args) == 1:
                    result = [(p,t) for p,t in pipe if re.search(pattern, p + " " + t)]
                else:
                    roots = [path_in(root, incoming, v) if Path(v).is_absolute() else path_in(root, incoming, current.relative_to(root) / v)
                             for v in args[1:]] or [current]
                    result = [item for p in roots for item in find_matches(root,p,pattern,"i" in flags,include,"l" in flags)]
        elif verb in ("cat", "head", "tail", "sed"):
            offset, limit = 1, 2000
            params = list(params)
            if verb == "sed":
                if not params or params.pop(0) != "-n" or not params:
                    raise Unverified("unsupported sed expression")
                m = re.fullmatch(r"(\d+)(?:,(\d+))?p", params.pop(0))
                if not m:
                    raise Unverified("unsupported sed expression")
                offset, end = int(m[1]), int(m[2] or m[1])
                limit = end - offset + 1
            elif verb in ("head", "tail"):
                limit = 10
                if params and params[0] == "-n":
                    params.pop(0)
                    limit = int(params.pop(0))
                elif params and re.fullmatch(r"-\d+", params[0]):
                    limit = int(params.pop(0)[1:])
            paths = []
            for p in params:
                paths.append(path_in(root,incoming,p) if Path(p).is_absolute() else path_in(root,incoming,current.relative_to(root) / p))
            if params:
                if verb == "tail":
                    result = [(relative(root,p),"\n".join(p.read_text().splitlines()[-limit:])) for p in paths]
                else:
                    result = [read_file(root,p,offset,limit) for p in paths]
            elif pipe:
                remaining = limit
                result = []
                for p, s in pipe:
                    lines = [s] if verb=="head" and "rolling_" in s and len(s)<100 else s.splitlines()
                    if remaining <= 0:
                        break
                    result.append((p, "\n".join(lines[:remaining])))
                    remaining -= len(lines)
            else:
                raise Unverified("stdin not available")
        elif verb == "wc" and params and params[0]=="-l":
            result=[]
            for pattern in params[1:]:
                path=Path(pattern)
                if path.is_absolute():
                    path=path.relative_to(incoming)
                else:
                    path=current.relative_to(root)/path
                if ".." in path.parts or ".git" in path.parts:
                    raise ValueError("path outside worktree")
                for p in sorted(root.glob(str(path))):
                    if p.is_file() and p.resolve().is_relative_to(root):
                        result.append((relative(root,p),str(len(p.read_text().splitlines()))))
        else:
            result = pipe if verb=="sort" else []
        if control == "|":
            pipe = result
        else:
            done.extend(result)
            pipe = []
    return done

def ast_function(source, name):
    return next((node for node in ast.parse(source).body
                 if isinstance(node, ast.FunctionDef) and node.name == name), None)

def write_facts(case, path, before, after):
    if path not in EDITS.get(case, {}) or before == after:
        return set()
    tree = ast.parse(after)
    if path == "src/humanize/filesize.py":
        f = ast_function(after, "naturalsize")
        prior = ast_function(before, "naturalsize")
        if f is None or prior is None:
            return set()
        seen = set()
        doc = ast.get_docstring(f) or ""
        option_doc = r"(?m)^\s*strip_trailing_zeros\s*(?:\([^)]*\))?\s*:"
        if re.search(option_doc, doc) and not re.search(option_doc, ast.get_docstring(prior) or ""):
            seen.add("option documentation")
        conditionals = [n for n in ast.walk(f) if isinstance(n, ast.If)
                        and "strip_trailing_zeros" in ast.unparse(n.test)]
        if any("_strip_mantissa_zeros" in ast.unparse(n) or ".rstrip(" in ast.unparse(n) for n in conditionals):
            if case == "humanize-native-04":
                kw = dict(zip((a.arg for a in f.args.kwonlyargs), f.args.kw_defaults))
                default = kw.get("strip_trailing_zeros")
                if isinstance(default, ast.Constant) and default.value is False:
                    seen.add("implementation")
            else:
                seen.add("mantissa implementation")
        return seen & set(EDITS[case][path])
    if path=="tests/test_filesize.py":
        diff = "\n".join(l for l in after.splitlines() if l not in before.splitlines())
        if "strip_trailing_zeros" in diff and re.search(r"\bkB\b|\bMB\b",diff) and re.search(r"\bKiB\b|\bMiB\b",diff):
            return {"decimal and binary tests"}
        return set()
    if path.startswith("tabulate/"):
        for n in ast.walk(tree):
            if isinstance(n,ast.Constant) and isinstance(n.value,str) and "markdown" in n.value and "orgtbl" in n.value and "pipe" in n.value:
                if not any(isinstance(m,ast.Constant) and m.value==n.value for m in ast.walk(ast.parse(before))):
                    return set(EDITS[case][path])
    return set()

def declared(body, name, args):
    schema = next((t["function"]["parameters"] for t in body["tools"] if t["function"]["name"]==name), None)
    if not schema or not isinstance(args,dict):
        return False
    return set(schema.get("required",[])) <= args.keys() <= schema.get("properties",{}).keys()

def edit_file(root, incoming, name, a):
    p = path_in(root,incoming,a["filePath"])
    before = p.read_text() if p.exists() else ""
    if name == "edit":
        old, new = a["oldString"], a["newString"]
        if not old or old==new or not before.count(old) or (before.count(old)!=1 and not a.get("replaceAll")):
            raise ValueError("edit anchor absent, unchanged or ambiguous")
        after = before.replace(old,new,-1 if a.get("replaceAll") else 1)
    else:
        after = a["content"]
    return p,before,after

def grade(case, root, incoming, request, actions):
    out = []
    covered = set()
    touched = set()
    observed_in_batch = set()
    actions = [(a["function"], a["arguments"]) for a in actions]
    prior_read = {m["content"].split("</path>")[0][len("<path>"):]
                  for m in request["messages"] if m["role"]=="tool" and isinstance(m["content"],str)
                  and m["content"].startswith("<path>") and "<type>file</type>" in m["content"]}
    for name,a in actions:
        try:
            if not declared(request, name, a):
                raise ValueError("tool name or argument keys do not match the archived schema")
            p = None
            if name == "read":
                p = path_in(root,incoming,a["filePath"])
                if p in touched:
                    out.append({"name":name,"units":[],"label":"conflict","detail":"read depends on a write in the same assistant response"})
                    continue
                observed_in_batch.add(p)
                records = [read_file(root,p,a.get("offset",1),a.get("limit",2000))] if p.is_file() else []
            elif name == "bash":
                records = bash_records(root,incoming,a["command"],a.get("workdir"),case)
            elif name == "grep":
                if case.startswith(("textual","narwhals")):
                    raise ValueError("native grep failed in the archived runtime because ripgrep was unavailable")
                records = find_matches(root,path_in(root,incoming,a.get("path",".")),a["pattern"],include=a.get("include"))
            elif name in ("edit","write"):
                p = path_in(root,incoming,a["filePath"])
                if p in touched or p in observed_in_batch:
                    out.append({"name":name,"units":[],"label":"conflict","detail":"same-file observation or overlapping write in this response"})
                    continue
                touched.add(p)
                if p.exists() and not any(path_in(root,incoming,q)==p for q in prior_read if q.startswith(str(incoming))):
                    out.append({"name":name,"units":[],"label":"speculative","detail":"existing file without a prior native read"})
                    continue
                p,before,after = edit_file(root,incoming,name,a)
                units = write_facts(case,relative(root,p),before,after)
                if units:
                    p.write_text(after)
                out.append({"name":name,"units":sorted(units),"label":"useful" if units else "uncredited",
                            "detail":relative(root,p),"before_sha256":sha256(before.encode()).hexdigest(),
                            "after_sha256":sha256(after.encode()).hexdigest()})
                covered.update(units)
                continue
            elif name in ("glob","todowrite"):
                records = []
            else:
                raise Unverified("tool effect not executed")
            units = get_facts(case,records)
            label = "useful" if units-covered else ("redundant" if units else "uncredited")
            if not units and name == "read" and any(path_in(root,incoming,q)==p for q in prior_read if q.startswith(str(incoming))):
                label = "redundant"
            if not units and case=="humanize-native-04" and name=="grep" and a["pattern"] in ("naturalsize","strip_trailing_zeros"):
                label = "redundant"
            if not units and name == "bash" and re.match(r"^wc\b",a["command"]):
                label = "setup-only"
            covered.update(units)
            out.append({"name":name,"units":sorted(units),"label":label,
                        "result_paths":list(dict.fromkeys(p for p,t in records))[:50],
                        "output_head":"\n".join(s for p,s in records)[:300]})
        except Unverified as exc:
            out.append({"name":name,"units":[],"label":"unverified","detail":str(exc)})
        except (ValueError,OSError,KeyError,TypeError,IndexError,SyntaxError,re.error) as exc:
            out.append({"name":name,"units":[],"label":"invalid","detail":str(exc)[:380]})
    return out

def safe_actions(response):
    try:
        message=response["choices"][0]["message"]
        return [{"function":n,"arguments":a} for n,a in map(normalized,message.get("tool_calls") or [])]
    except (ValueError,TypeError,KeyError,IndexError):
        return []

def units_total(case):
    return max(1,len(RETRIEVAL.get(case,{}))+sum(map(len,EDITS.get(case,{}).values())))

def label(case, steps):
    labels = Counter(s["label"] for s in steps)
    useful = [s for s in steps if s["label"]=="useful"]
    units = {u for s in useful for u in s["units"]}
    faults = sum(labels[k] for k in ("invalid","conflict","speculative","unverified"))
    adaptive = case.endswith(("im-006", "im-007")) and case.startswith(("textual","narwhals"))
    valid = not adaptive and len(units)>=2 and not faults
    correct_stop = adaptive and len(steps)==1 and bool(units) and not faults
    coverage = len(units)/units_total(case)
    mixed = valid and any(s["name"] in ("edit","write") for s in useful) and any(s["name"] not in ("edit","write") for s in useful)
    return {"coverage":coverage, "first_correct":bool(steps and steps[0]["units"]),
            "valid":valid,"valid_homogeneous":valid and not mixed and len({s["name"] for s in useful})==1,
            "valid_heterogeneous":valid and (mixed or len({s["name"] for s in useful})>1),
            "native_multi":valid and len(useful)>1, "composed_single":valid and len(useful)==1,
            "correct_stop":bool(correct_stop),"premature_continuation":adaptive and len(steps)>1,
            "reward":max(0., min(1., .75*coverage + .25*(valid or correct_stop) - .25*faults)), "labels":labels}

@lru_cache(maxsize=None)
def request_for(case,condition):
    return json.loads(gzip.decompress((HERE/"prefixes"/f"{case}-{condition}.json.gz").read_bytes()))

def evaluate(case, condition, calls):
    req = request_for(case,condition)
    if not any(c["function"] in ("edit","write") for c in calls):
        root,incoming,_,state = verified_base(case)
        if not state["patch"] and not state["untracked"]:
            steps=grade(case,root,incoming,req,calls)
            return {"steps":steps,**label(case,steps)}
    with TemporaryDirectory(prefix="inkling-exploration-replay-") as tmp:
        root=Path(tmp).resolve()/"repo"
        incoming,_=seed_repo(case,root)
        steps=grade(case,root,incoming,req,calls)
        return {"steps":steps,**label(case,steps)}

def wilson(x,n):
    if not n:
        return None
    z=1.95996398454005
    p=x/n
    mid=(p+z*z/(2*n))/(1+z*z/n)
    delta=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
    return [max(0,mid-delta),min(1,mid+delta)]

def aggregate(rows):
    n=len(rows)
    yes=lambda key:sum(r[key] for r in rows)
    def metric(name):
        return mean(r[name] for r in rows)
    labels=Counter()
    for r in rows:labels.update(r["labels"])
    return {"n":n,"valid":yes("valid"),"valid_ci95":wilson(yes("valid"),n),"homogeneous":yes("valid_homogeneous"),
            "heterogeneous":yes("valid_heterogeneous"),"native_multi":yes("native_multi"),"composed_single":yes("composed_single"),
            "coverage":metric("coverage"),"first_correct":yes("first_correct"),"correct_stop":yes("correct_stop"),
            "premature_continuation":yes("premature_continuation"),"labels":labels,"reward_mean":metric("reward"),
            "reward_sd":pstdev(r["reward"] for r in rows),"prompt_tokens_med":median(r["input_tokens"] for r in rows),
            "reason_tokens_avg":metric("reasoning_tokens"),"other_tokens_avg":metric("other_tokens"),
            "cost_usd":sum(r["cost_usd"] for r in rows),"seconds_med":median(r["seconds"] for r in rows)}

def main():
    verify_frozen()
    rows=[]
    buckets=defaultdict(list)
    lost=[]
    for p in sorted(HERE.glob("samples/*/*/result.json")):
        used=read(p)
        if not used["ok"]:
            lost.append(used)
            continue
        resp=json.loads(gzip.decompress((p.parent/used["response_file"]).read_bytes()))
        usage=used["usage"]
        actions=safe_actions(resp)
        result=evaluate(used["case"],used["condition"],actions)
        reason=(usage.get("completion_tokens_details") or {}).get("reasoning_tokens",0)
        summary={"id":p.parent.name,"case":used["case"],"condition":used["condition"],"route":used["route"],
                 "replicate":used["replicate"],"seconds":used["seconds"],"input_tokens":usage["prompt_tokens"],
                 "cached_input":usage["prompt_tokens_details"]["cached_tokens"],"reasoning_tokens":reason,
                 "other_tokens":usage["completion_tokens"]-reason,"cost_usd":usage.get("cost",0),
                 "raw_call_count":len(actions),"raw_stop":used["finish_reason"],**result}
        rows.append(summary)
        buckets[(used["route"],used["case"],used["condition"])].append(summary)
    by_group={"/".join(k):aggregate(v) for k,v in sorted(buckets.items())}
    dump(HERE/"results.json",{"groups":by_group,"rows":rows,"failed":lost})
    print(len(rows),"completed;",len(lost),"failed")
    for k,v in by_group.items():
        print(k, v["valid"],"/",v["n"], "coverage",round(v["coverage"],3),"first",v["first_correct"],
              "stop",v["correct_stop"],"reward SD",round(v["reward_sd"],3),"tokens",v["prompt_tokens_med"])
    guided=[]
    for p in sorted(HERE.glob("guided/*.json")):
        record=read(p)
        for arm,obs in record["conditions"].items():
            for i,draw in enumerate(obs,1):
                before=record["first_call"]
                result=evaluate(record["case"],"A",draw["calls"])
                guided.append({"case":record["case"],"source_draw":record["source_draw"],"arm":arm,"sample":i,
                               "raw_calls":len(draw["calls"]),"parse_error":draw["parse_error"],
                               "generated_tokens":len(draw["tokens"]),"input_tokens":draw["input_count"],
                               "cached_input":draw["cached_input"],"native_header_supplied":bool(draw["supplied"]),**result})
    if guided:
        dump(HERE/"guided-results.json",guided)
if __name__=="__main__":
    main()
