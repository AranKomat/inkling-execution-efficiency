"""Score bounded argument alternatives and same-prefix reasoning/menu changes."""
import gzip
import json
from pathlib import Path
from copy import deepcopy

from score import HERE, FEW, AUDIT, archived, assistant_for, append_call, rendered, score
from tml_renderers import renderers

R=renderers.Inkling2(.7)
SOURCE=FEW/"experiment"


def unpack(p):
    return json.loads(gzip.decompress(p.read_bytes()))


def state(case,arm="v3"):
    return unpack(SOURCE/"prefixes"/f"{case}.{arm}.json.gz")


def setup(name,req,message,continuations):
    p,s1=rendered(R,req,assistant_for(message,message["tool_calls"][:1]))
    _,st=rendered(R,req,assistant_for(message,message["tool_calls"][:1]+continuations))
    assert st[:len(s1)-1]==s1[:-1]
    return {"id":name,"prefix":p+s1[:-1],"continuation_including_stop":st[len(s1)-1:] if continuations else []}


def main():
    result=[]
    for arm in ("v3","a","b"):
        for task,at,next_file in (
            ("textual",4,"/app/src/textual/widgets/_rich_log.py"),
            ("cattrs",9,"/app/src/cattrs/__init__.py"),
        ):
            case=f"{task}-im-{at:03d}"
            orig=archived(task,"im",at,"response")[0]["choices"][0]["message"]
            c=append_call({"function":"read","arguments":{"filePath":next_file}},1)
            result.append(setup(case+f"::{arm}-one-minimal-read",state(case,arm),orig,[c]))
    originals=unpack(HERE/"scoring-inputs.json.gz")
    original_req=archived("true","im",33,"response")[0]["choices"][0]["message"]
    ablated=assistant_for(original_req,original_req["tool_calls"][:1])
    for key in list(ablated):
        if key.startswith("reasoning"):
            ablated.pop(key)
    for arm in ("v3","b"):
        base=next(x for x in originals if x["id"]=="true-im-033::"+arm)
        p, suffix=rendered(R,state("true-im-033",arm),ablated)
        result.append({"id":f"true-im-033::{arm}-reasoning-ablated","prefix":p+suffix[:-1],
                       "continuation_including_stop":base["continuation_including_stop"]})
    full_menu=state("textual-im-004")["tools"]
    for target in json.loads((SOURCE/"fresh-targets.json").read_text()):
        case=target["case"]
        calls=[append_call(c,i) for i,c in enumerate(target["reviewed_target"],1)]
        msg={"role":"assistant","content":None,"tool_calls":calls}
        for mode in ("narrow","full"):
            req=state(case)
            if mode=="full":req["tools"]=deepcopy(full_menu)
            result.append(setup(case+f"::{mode}",req,msg,calls[1:]))
    score(result, destination=HERE/"supplement-scores.json")
    with gzip.open(HERE/"supplement-inputs.json.gz","wt") as f:json.dump(result,f,separators=(",",":"))


if __name__=="__main__":
    main()
