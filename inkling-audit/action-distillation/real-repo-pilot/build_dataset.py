"""Validate reviewed action alternatives and emit two native-token loss masks."""
from copy import deepcopy
from difflib import SequenceMatcher
import gzip
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import re
import sys
import tempfile

from collect import HERE,RUN,snapshot,dump
from replay_actions import args,checkout,Worktree,load,readonly_reasoning
from rows import ROWS

sys.path.insert(0,str(HERE.parent/"pilot"))
from render_targets import normalize,token_ids
from tml_renderers import chat,renderers

RENDERER=renderers.Inkling2(.7)
STOP=200006
END=200010
HELD_OUT={"boltons","tabulate"}


def unpack(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def caught(work,incoming,base):
    checkout(work,base[0],base[1])
    return Worktree(work,incoming)


def message(step):
    return unpack(step/"response.json.gz")["choices"][0]["message"]


def read_state(req, incoming):
    texts=[]
    permissions=[]
    valid={m["tool_call_id"]:m["content"] for m in req["messages"] if m["role"]=="tool"}
    for m in req["messages"]:
        if m["role"]=="tool":
            content=m["content"]
            if isinstance(content,str):
                texts.append(re.sub(r"(?m)^\d+: ?", "",content))
        for c in m.get("tool_calls") or []:
            name,a=args(c)
            result=valid.get(c["id"])
            if name=="read" and isinstance(result,str) and "<type>file</type>" in result:
                permissions.append(a["filePath"])
            if name=="edit" and isinstance(result,str) and result.startswith("Edit applied"):
                texts.append(a["newString"])
    return "\n\n".join(texts),permissions


def make_call(name, arguments, index=0):
    return {"id":f"reviewed-local-{index}","type":"function","function":
            {"name":name,"arguments":json.dumps(arguments,ensure_ascii=False,separators=(",",":"))}}


def shape(calls):
    return [args(c) for c in calls]


def capture(at,repo,branch):
    return RUN/repo/(f"turn-{at:02}" if branch=="native" else f"continued/turn-{at:02}")


def render(req,orig,target,preserve,reasoning_ok):
    R=RENDERER
    hist=normalize(req["messages"])
    inp,parser=R.render_for_completion(chat.MessageList.from_openai_chat_dicts(hist,tools=req["tools"]))
    p=token_ids(inp)
    end={"role":"assistant","content":None,"tool_calls":target}
    if reasoning_ok:
        canonical=normalize([readonly_reasoning(orig)])[0]
        if canonical.get("reasoning_content"):end["reasoning_content"]=canonical["reasoning_content"]
    t=R.render_for_sft(chat.MessageList.from_openai_chat_dicts(hist+[end],tools=req["tools"]))[-1]
    ids=token_ids(t.input_token_spans)
    assert ids[:len(p)]==p
    suffix=ids[len(p):]
    parsed=parser.parse_tokens(suffix).messages
    recovered=[(m.content.name,{a.name:json.loads(a.value) for a in m.content.args})
               for m in parsed if isinstance(m.content,chat.InvokeTool)]
    assert recovered==shape(target)
    assert suffix[-2:]==[END,STOP] and suffix.count(STOP)==1 and isinstance(parsed[-1].content,chat.ModelEndSampling)
    first_json=suffix.index(200049)
    action_begin=max(i for i in range(first_json) if suffix[i]==200001)
    first_end=suffix.index(END,first_json)
    full=len(p)+action_begin
    continuation=len(p)+first_end+1 if preserve else full
    assert full < len(ids) and continuation < len(ids)
    return {"input_ids":ids,"full_mask_from":full,"continuation_mask_from":continuation,
            "mask_format":"All token indices before mask_from have loss weight 0. Indices at or after have weight 1.",
            "history_tokens":len(p),"masked_reasoning_tokens_including_frame":action_begin,
            "captured_reasoning_retained":action_begin>0,"first_call_preserved":preserve,
            "stop_token":STOP}


def build(item):
    repo,branch,turn,later,kind,evidence,reasoning_ok=item
    if repo in ("true","cattrs","narwhals","textual"):
        raise ValueError("Held-out repository")
    identity=load(RUN/repo/"task.json")
    incoming=Path(identity["work"])
    step=capture(turn,repo,branch)
    req=unpack(step/"request.json.gz")
    orig=message(step)
    prior,known_reads=read_state(req,incoming)
    original=orig["tool_calls"]
    subsequent=[c for k in later for c in message(capture(k,repo,branch))["tool_calls"]]
    script=original+subsequent
    for n,a in shape(subsequent):
        loc=a.get("filePath") or a.get("path") or "."
        rel=loc.removeprefix(str(incoming)+"/").removeprefix("./")
        if n not in ("read","grep","edit"):
            raise ValueError("Later call is outside reviewed action types")
        if n=="grep" and repo=="humanize" and turn==2:
            # Coverage symbol is in the user task. Scope the search by the test filename convention
            # instead of presuming the tests directory had already been identified.
            continue
        if rel not in (".",str(incoming),"") and rel not in prior:
            raise ValueError("Later path unavailable at initial prefix: "+rel)
        if n=="edit" and a["oldString"] not in prior:
            raise ValueError("Exact later edit anchor unavailable at initial prefix")
    base=(Path(f"/tmp/inkling-pilot-repo-{repo}"),load(step/"before.json"))
    with tempfile.TemporaryDirectory(prefix="inkling-validate-") as sandbox:
        s=Path(sandbox).resolve()
        def stage(label):
            w=caught(s/label,incoming,base)
            for loc in known_reads:
                try:w.reads.add(w.path(loc))
                except ValueError:pass
            return w
        old=stage("observed-order")
        checks=[]
        retrievals={}
        for c in script:
            ok,out=old.execute(c)
            if not ok:
                raise ValueError(out)
            n,a=args(c)
            if n in ("read","grep","glob"):
                if out=="No files found":raise ValueError("Recorded action yields no relevant retrieval")
                retrievals[c["id"]]=out
            checks.append({"call":c["id"],"observation_sha256":sha256(out.encode()).hexdigest()})
        after=snapshot(old.root)
        target=deepcopy(script)
        if repo=="humanize" and turn==2:
            g,_args=args(target[1])
            target[1]=make_call(g,{**_args,"path":".","include":"test*.py"},1)
        if kind=="consolidated":
            paths={a["filePath"] for _,a in shape(script)}
            assert len(paths)==1 and all(n=="edit" for n,a in shape(script))
            p=next(iter(paths))
            start=stage("original")
            before=start.path(p).read_text()
            post=old.path(p).read_text()
            before_lines,after_lines=before.splitlines(),post.splitlines()
            diffs=[x for x in SequenceMatcher(None,before_lines,after_lines,autojunk=False).get_opcodes() if x[0]!="equal"]
            _,a,_,c,_=diffs[0]
            _,_,b,_,d=diffs[-1]
            target=[make_call("edit",{"filePath":p,
                "oldString":"\n".join(before_lines[max(0,a-1):b+1]),
                "newString":"\n".join(after_lines[max(0,c-1):d+1])})]
        writes=[a["filePath"] for n,a in shape(target) if n in ("edit","write")]
        reads=[a["filePath"] for n,a in shape(target) if n=="read"]
        assert len(writes)==len(set(writes)) and not set(writes)&set(reads)
        if writes and any(n in ("glob","grep") for n,a in shape(target)):
            raise ValueError("Review read/write footprints before mixing search and edit")
        order_count=0
        for i,order in enumerate(permutations(target)):
            w=stage("candidate-"+str(i))
            for c in order:
                ok,out=w.execute(c)
                if not ok:raise ValueError(out)
                if c["id"] in retrievals and out!=retrievals[c["id"]]:
                    raise ValueError("Retrieval depends on action ordering")
                if c["id"]=="reviewed-local-1":
                    # Both commands must recover the same naturalsize test lines.
                    original_lines={line.split(":",2)[-1].strip() for line in retrievals[script[1]["id"]].splitlines()}
                    proposed_lines={line.split(":",2)[-1].strip() for line in out.splitlines()}
                    assert original_lines==proposed_lines
            assert snapshot(w.root)==after
            order_count+=1
        # For untouched, contiguous original turns, verify the relevant mutation
        # against the next archived worktree, in addition to exact replay equivalence.
        last=turn if not later else later[-1]
        exact_checkpoint=None
        next_before=capture(last+1,repo,branch)/"before.json"
        if writes and next_before.exists():
            captured=load(next_before)
            other=Path(s/"captured")
            checkout(other,base[0],captured)
            exact_checkpoint=all((other/old.path(p).relative_to(old.root)).read_bytes()==old.path(p).read_bytes() for p in writes)
            if not exact_checkpoint:
                raise ValueError("Relevant mutation differs from archived worktree")
    mask=render(req,orig,target,args(original[0])==args(target[0]),reasoning_ok)
    return {"id":f"{repo}-{branch}-{turn:02d}","repository":repo,"kind":kind,
            "split":"validation" if repo in HELD_OUT else "train","revision":identity["commit"],"license":identity["license"],
            "repo_source":identity["source"],"original_request":str((step/"request.json.gz").relative_to(HERE)),
            "raw_request_sha256":sha256(gzip.decompress((step/"request.json.gz").read_bytes())).hexdigest(),
            "effort":.7,"grounding":evidence,"reviewed_target":target,"observed_calls":script,
            "validation":{"passed_action_orders":order_count,"exact_replayed_worktree_equivalence":True,
                          "archived_mutation_checkpoint_match":exact_checkpoint,"observed_order_checks":checks},**mask}


def main():
    out=[]
    failures=[]
    for row in ROWS:
        try:
            got=build(row)
            out.append(got)
            print(got["id"],got["kind"],got["history_tokens"],flush=True)
        except (ValueError,AssertionError,OSError,KeyError) as exc:
            failures.append({"candidate":row[:5],"reason":str(exc)})
            print("excluded",row[:3],str(exc),flush=True)
    for name,mask in [("full-action","full_mask_from"),("continuation-focused","continuation_mask_from")]:
        path=HERE/(name+".jsonl.gz")
        with gzip.open(path,"wt") as f:
            for row in out:
                data={k:v for k,v in row.items() if k not in ("full_mask_from","continuation_mask_from")}
                data["loss_mask_from"]=row[mask]
                print(json.dumps(data,separators=(",",":"),ensure_ascii=False),file=f)
    dump(HERE/"dataset-review.json",{"rows":[{k:v for k,v in x.items() if k!="input_ids"} for x in out],"excluded":failures})
    print("Accepted",len(out),"of",len(ROWS))


if __name__=="__main__":
    main()
