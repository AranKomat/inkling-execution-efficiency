"""Review rejected tuples with explicit evidence already present in their prefixes."""
import gzip
import json
from pathlib import Path
from decimal import Decimal
from collect import HERE, RUN, REVIEW, sample, request_body, call, validate, save
from task_fixtures import TASKS

if __name__=="__main__":
    all_meta=[sample.read(p) for p in RUN.glob("**/meta.json")]
    budget=sample.Spend(Decimal(3),all_meta)
    key=sample.load_key(sample.CREDENTIAL)
    tasks={t["name"]:t for t in TASKS}
    to_review=[]
    for f in RUN.glob("*/review-00/validation.json"):
        prior=sample.read(f)
        if not prior["validation"]["verified"]:
            to_review.append((prior["task"],0,prior["turn"]))
    # The original second request contains the completed registry result, even
    # though the collector's first-pass selector missed Bash cat observations.
    to_review.append(("reading-room",1,2))
    for task,n,i in to_review:
        t=tasks[task]
        f=RUN/task/f"turn-{i:02}"
        d=json.loads(gzip.decompress((f/"request.json.gz").read_bytes()))
        if task=="reading-room":
            assert any(m["role"]=="tool" and "policies/evening.txt" in m["content"] for m in d["messages"])
            facts="The registry observation is already in context. It provides the active file. Read just that file now."
        else:
            facts=("The user's task text supplies exact old and new strings and filenames. "
                   "The edit tool rejects absent or ambiguous old anchors. Use those known, guarded replacements now, "
                   "alongside any explicitly requested independent read. Consolidate multiple edits within a file when the observed or requested text permits.")
        prompt={"prefix_request":d,"evidence_to_use":facts,"review_focus":t["points"][n]["kind"]}
        out=RUN/task/f"adjudication-{n:02}"
        z=call(request_body("gpt",[{"role":"system","content":REVIEW},
                                  {"role":"user","content":json.dumps(prompt,ensure_ascii=False)}]),"gpt",out,budget,key)
        candidate=json.loads(z["message"]["content"])
        before=sample.read(f/"before.json")["files"]
        try:
            a=validate(t["points"][n],before,candidate["actions"])
        except (ValueError,TypeError,KeyError) as e:
            a={"verified":False,"reason":str(e)}
        save(out/"validation.json",{"task":task,"split":t["split"],"kind":t["points"][n]["kind"],
                                    "turn":i,"request":str((f/"request.json.gz").relative_to(HERE)),
                                    "reference":t["points"][n]["reference"],"gpt_target":candidate,"validation":a})
        print(task,a["verified"],a.get("reason",""),flush=True)
    print("Combined pilot spend",float(budget.charged),"unsettled",float(budget.held))
