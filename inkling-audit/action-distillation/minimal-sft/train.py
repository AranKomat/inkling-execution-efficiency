"""Run the frozen 17-example, two-arm action SFT comparison."""
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path
import random
from time import perf_counter

import tinker
import torch
from tinker_cookbook.supervised.common import datum_from_model_input_weights

HERE = Path(__file__).resolve().parent
DISTILL = HERE.parent
PILOT = DISTILL / "real-repo-pilot"
MODEL = "thinkingmachines/Inkling-2-Small"
SEED = 61206
STOP, HEADER, END, INVOKE = 200006, 200001, 200010, 200049
BOUNDARY = {STOP, HEADER, END, INVOKE}
BATCH = 4
EPOCHS = 2
FILES = {"A":"full-action.jsonl.gz", "B":"continuation-focused.jsonl.gz"}


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(path)


def load(path):
    return json.loads(path.read_text())


def verify_frozen():
    for entry in load(DISTILL/"continuation/frozen-candidates.json")["files"]:
        path = Path(entry["path"])
        assert sha256(path.read_bytes()).hexdigest() == entry["sha256"], path


def data():
    variants = {arm:{row["id"]:row for row in map(json.loads,gzip.open(PILOT/name,"rt"))} for arm,name in FILES.items()}
    a,b = variants.values()
    assert a.keys() == b.keys()
    training = [i for i,r in a.items() if r["split"]=="train" and r["first_call_preserved"]]
    validation = [i for i,r in a.items() if r["split"]=="validation"]
    assert len(training)==17 and len(validation)==9
    assert not {a[i]["repository"] for i in training} & {a[i]["repository"] for i in validation}
    for i in training+validation:
        assert a[i]["input_ids"]==b[i]["input_ids"] and a[i]["effort"]==b[i]["effort"]==.7
        assert a[i]["repository"] not in {"True Myth","true","cattrs","narwhals","textual"}
        ids=a[i]["input_ids"]
        start=a[i]["loss_mask_from"]
        focus=b[i]["loss_mask_from"]
        assert ids[start]==HEADER and ids[start+2]==INVOKE and ids[-2:]==[END,STOP]
        assert ids[focus-1]==END and ids[focus] in {STOP,HEADER}
        assert ids.index(END,start)==focus-1
        req=PILOT/a[i]["original_request"]
        assert sha256(gzip.decompress(req.read_bytes())).hexdigest()==a[i]["raw_request_sha256"]
    return variants,training,validation


def datum(row, reduction="mean"):
    ids=row["input_ids"]; start=row["loss_mask_from"]
    weights=torch.zeros(len(ids),dtype=torch.float32); weights[start:]=1
    item=datum_from_model_input_weights(tinker.ModelInput.from_ints(ids),weights,max_length=65536,reduction=reduction)
    d=item.loss_fn_inputs
    expected=[0]*(start-1)+[1]*(len(ids)-start)
    actual=d["weights"].tolist()
    assert item.model_input.to_ints()==ids[:-1] and d["target_tokens"].tolist()==ids[1:]
    assert [int(v>0) for v in actual]==expected
    assert len(actual)==len(ids)-1 and ids[-1]==STOP
    want=1 if reduction=="mean" else sum(expected)
    assert math.isclose(sum(actual),want,rel_tol=1e-6)
    if reduction=="mean":
        assert all(math.isclose(x,1/sum(expected),rel_tol=1e-6) for x in actual if x)
    return item


def metrics(result,batch):
    weighted=0.; kept=0
    categories={k:{"weighted_nll":0.,"weight":0.,"raw_nll":0.,"tokens":0}
                for k in ("stop","other_boundary","ordinary")}
    examples=[]
    for d,out in zip(batch,result.loss_fn_outputs,strict=True):
        weights=d.loss_fn_inputs["weights"].tolist()
        tokens=d.loss_fn_inputs["target_tokens"].tolist()
        lp=out["logprobs"].tolist()
        contribution=0.
        for t,w,p in zip(tokens,weights,lp,strict=True):
            if not w:continue
            assert math.isfinite(p)
            key="stop" if t==STOP else "other_boundary" if t in BOUNDARY else "ordinary"
            row=categories[key]
            row["weight"]+=w
            row["weighted_nll"]-=w*p
            row["raw_nll"]-=p
            row["tokens"]+=1
            contribution-=w*p
            kept+=1
        weighted+=contribution
        examples.append({"weight_sum":sum(weights),"weighted_nll":contribution,
                         "supervised_tokens":sum(w>0 for w in weights)})
    server=result.metrics.get("loss:sum")
    assert server is not None and math.isclose(server,weighted,rel_tol=1e-4,abs_tol=1e-4),(server,weighted)
    return {"server":result.metrics,"verified_loss_sum":weighted,"examples":examples,"by_token_kind":categories,
            "supervised_tokens":kept}


def plan():
    verify_frozen()
    rows,training,validation=data()
    inputs={arm:{i:datum(dr[i]) for i in training} for arm,dr in rows.items()}
    schedule=[]
    for epoch in range(1,EPOCHS+1):
        perm=training.copy()
        random.Random(SEED+epoch).shuffle(perm)
        schedule.append([perm[j:j+BATCH] for j in range(0,len(perm),BATCH)])
    assert all(len(j)==5 and len(j[-1])==1 for j in schedule)
    spec={"model":MODEL,"lora_rank":16,"train_attn":True,"train_mlp":True,"train_unembed":False,
          "seed":SEED,"effort":.7,"epochs":EPOCHS,"batch_size":BATCH,
          "optimizer":tinker.types.AdamOptimizerConfig().model_dump(),
          "adam_params":tinker.types.AdamParams(learning_rate=5e-5).model_dump(),
          "loss":"cross_entropy","normalization":"Cookbook reduction=mean per example",
          "train_ids":training,"validation_ids":validation,"schedule":schedule,
          "arms":{arm:{i:{"tokens":len(rows[arm][i]["input_ids"]),
                         "supervised_tokens":len(rows[arm][i]["input_ids"])-rows[arm][i]["loss_mask_from"],
                         "first_supervised_target":rows[arm][i]["input_ids"][rows[arm][i]["loss_mask_from"]],
                         "loss_weight_sum":sum(inputs[arm][i].loss_fn_inputs["weights"].tolist())} for i in training}
                  for arm in FILES}}
    save(HERE/"training-plan.json",spec)
    return rows,inputs,spec


def train():
    rows,inputs,spec=plan()
    if any((HERE/f"arm-{arm}").exists() for arm in FILES):
        raise RuntimeError("Existing arm directories prevent a duplicate paid run")
    svc=tinker.ServiceClient()
    handles={a:svc.create_lora_training_client(base_model=MODEL,rank=16,seed=SEED,
             train_mlp=True,train_attn=True,train_unembed=False,optimizer=tinker.types.AdamOptimizerConfig(),
             user_metadata={"experiment":"minimal-action-sft","arm":a,"seed":str(SEED)}) for a in FILES}
    clients={a:f.result(timeout=180) for a,f in handles.items()}
    stop_id="humanize-native-01"; long_id="humanize-native-11"
    audit={}
    a_forwards={}
    for arm in FILES:
        pair=[inputs[arm][i] for i in (stop_id,long_id)]
        a_forwards[arm]=metrics(clients[arm].forward(pair,"cross_entropy").result(timeout=240),pair)
    for reduction in ("mean","none"):
        pair=[datum(rows["B"][i],reduction) for i in (stop_id,long_id)]
        audit[reduction]=metrics(clients["B"].forward(pair,"cross_entropy").result(timeout=240),pair)
    save(HERE/"preflight.json",{"checked_before_optimizer":True,"stop_example":stop_id,"multi_call_example":long_id,
         "forward_per_arm":a_forwards,"raw_vs_normalized_B":audit,
         "comparison":"Server loss:sum verified against negative sum of returned token logprobs times supplied weights.",
         "alignment_verified_for_all_training_rows":True})
    print("Mask alignment and server normalization verified. Starting optimizer updates.",flush=True)
    def arm_worker(arm):
        client=clients[arm]
        directory=HERE/f"arm-{arm}"; directory.mkdir()
        checkpoints=[]
        for epoch,batches in enumerate(spec["schedule"],1):
            for step,ids in enumerate(batches,1):
                started=perf_counter()
                batch=[inputs[arm][i] for i in ids]
                forward=client.forward_backward(batch,"cross_entropy")
                update=client.optim_step(tinker.types.AdamParams(learning_rate=5e-5))
                f=forward.result(timeout=360); u=update.result(timeout=360)
                save(directory/f"epoch-{epoch}-step-{step}.json",{"ids":ids,"forward":metrics(f,batch),
                     "optimizer":u.metrics,"seconds":perf_counter()-started})
                print(arm,epoch,step,"complete",flush=True)
            state=client.save_state(f"action-sft-{arm}-epoch-{epoch}")
            sampler=client.save_weights_for_sampler(f"action-sft-{arm}-epoch-{epoch}")
            entry={"epoch":epoch,"state":state.result(timeout=360).path,"sampler":sampler.result(timeout=360).path}
            checkpoints.append(entry)
            save(directory/"checkpoints.json",checkpoints)
            print(arm,"saved epoch",epoch,flush=True)
        return arm,checkpoints
    with ThreadPoolExecutor(max_workers=2) as pool:
        combined=dict(pool.map(arm_worker,FILES))
    verify_frozen()
    save(HERE/"checkpoints.json",combined)


if __name__=="__main__":
    import sys
    if "--train" in sys.argv:train()
    else:plan()
