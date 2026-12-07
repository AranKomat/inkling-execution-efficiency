"""Validate read-before-edit alternatives and review later eligible edit states."""
import gzip
import json
from decimal import Decimal

from collect import RUN, HERE, REVIEW, sample, call, request_body, observe, review, validate, save
from task_fixtures import EXTRA, TASKS, rd, point


def grade_selected(t,n,i,pt,output,reviewer):
    folder=RUN/t["name"]
    local=folder/f"turn-{i:02}"
    body=json.loads(gzip.decompress((local/"request.json.gz").read_bytes()))
    state=sample.read(local/"before.json")
    if reviewer is None:
        candidate=sample.read(folder/"review-00"/"candidate.json")
    else:
        answer=reviewer(body,pt["kind"],output)
        candidate=json.loads(answer["message"]["content"])
    try:
        evidence=validate(pt,state["files"],candidate["actions"],state["seen"])
    except (TypeError,ValueError,KeyError) as e:
        evidence={"verified":False,"reason":str(e)}
    output.mkdir(exist_ok=True)
    save(output/"validation.json",{"task":t["name"],"split":t["split"],"kind":pt["kind"],"turn":i,
                                  "request":str((local/"request.json.gz").relative_to(HERE)),
                                  "reference":pt["reference"],"gpt_target":candidate,"validation":evidence})
    print(t["name"],i,pt["kind"],evidence["verified"],evidence.get("reason",""),flush=True)

if __name__=="__main__":
    prior=[sample.read(p) for p in RUN.glob("**/meta.json")]
    budget=sample.Spend(Decimal(3),prior)
    key=sample.load_key(sample.CREDENTIAL)
    tasks={t["name"]:t for t in TASKS}
    for n,files in {"loom-patch":["src/defaults.py","docs/tabs.md"],"marsh-units":["src/units.py","defaults.toml","docs/reading.md"],
                    "orchard-label":["src/stamp.py","docs/timing.md"]}.items():
        grade_selected(tasks[n],0,1,point("homogeneous",[],[rd(f) for f in files]),
                       RUN/n/"alternative-00",None)

    def reviewer(body,kind,out):
        prompt={"prefix_request":body,"review_focus":kind,
                "recorded_preconditions":"Prior native reads in this prefix satisfy the declared read-before-edit precondition for their files. "
                                         "Identify remaining changed bytes from the task and those observations. Do not revisit already completed edits."}
        return call(request_body("gpt",[{"role":"system","content":REVIEW},
                                       {"role":"user","content":json.dumps(prompt,ensure_ascii=False)}]),"gpt",out,budget,key)
    t=tasks["marsh-units"]
    grade_selected(t,1,6,point("coherent_edits",["defaults.toml","docs/reading.md"],t["points"][0]["reference"][1:]),
                   RUN/t["name"]/"later-review-01",reviewer)
    dest=RUN/EXTRA["name"]
    dest.mkdir()
    save(dest/"task.json",EXTRA)
    points=observe(EXTRA,dest,budget,key)
    result=review(EXTRA,dest,points,budget,key)
    print(EXTRA["name"],[(r["turn"],r["validation"]["verified"]) for r in result])
    print("Combined pilot spend",float(budget.charged),"unsettled",float(budget.held))
