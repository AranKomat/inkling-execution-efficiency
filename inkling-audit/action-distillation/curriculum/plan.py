"""Build a no-network, no-training curriculum and spending projection."""
import json
from pathlib import Path
from collections import Counter
import statistics

HERE = Path(__file__).resolve().parent
OUT = HERE / "results"
DIST = HERE.parent

def load(p):
    return json.loads(p.read_text())

def represent(row, values, origin):
    return dict(id=row["id"], repository=row["repository"], category=row["category"],
                revision=row["revision"], wins=values["wins"], n=values["n"],
                context=max(values["contexts"],default=row["history_tokens"]),
                evidence=origin, provider=values["providers"])

def main():
    original={c["id"]:c for c in map(json.loads, (DIST/"harvest/dataset/decisions.jsonl").read_text().splitlines())}
    new=load(OUT/"new-states.json")
    hist=load(OUT/"historical.json")["states"]
    screen=load(OUT/"screen-summary.json")
    all_cases=original|new
    held={r["repository"] for r in original.values() if r["split"]=="held-out"}
    audit={r["id"]:r for r in load(OUT/"validator-audit.json")}
    verified={key for key,r in audit.items() if r["target"] and not r["empty"]
              and not r["duplicated_first"] and not any(r["omissions"])}
    proposed={}
    def keep(id,s,origin):
        if id in verified and 0<s["wins"]<s["n"]:
            r=all_cases[id]
            assert r["split"]=="development" and r["repository"] not in held
            proposed[id]=represent(r,s,origin)
    for id,h in hist.items():
        if h["split"]=="development" and id in audit:
            r=audit[id]
            measured={**h["screen"],"wins":r["raw_historical_wins"],"n":r["raw_historical_n"]}
            keep(id,measured,"archived original-history ordinary Flex, replayed")
    for id,s in screen.items():
        keep(id,s,"new ordinary Flex, 1024 output cap")
    candidates=sorted(proposed.values(),key=lambda r:(
        abs(r["wins"]/r["n"]-.5),r["context"],r["id"]))
    quotas={"independent-retrieval":7,"heterogeneous-retrieval":7,"command-composition":6,
            "multi-file-edit":4,"same-file-consolidation":2,"mixed-implementation-retrieval":2,
            "necessary-sequential":4}
    counts=Counter()
    selected=[]
    overflow=[]
    for state in candidates:
        cat=state["category"]
        if counts[cat]<quotas[cat]:
            selected.append(state)
            counts[cat]+=1
        else:
            overflow.append(state)
    # Prefer distinct repositories per update and mix categories where possible.
    groups=[]
    availability=Counter(s["category"] for s in selected)
    remaining=sorted(selected,key=lambda s:availability[s["category"]])+overflow
    while remaining:
        batch=[]
        for state in remaining:
            if state["repository"] not in {x["repository"] for x in batch}:
                batch.append(state)
            if len(batch)==4:
                break
        if len(batch)<4:
            break
        groups.append(batch)
        used={state["id"] for state in batch}
        remaining=[s for s in remaining if s["id"] not in used]
    # Cost admission treats all input as uncached and every rollout as reaching the output cap.
    held_rows=[r for r in original.values() if r["split"]=="held-out"]
    train_repositories={r["repository"] for r in candidates}
    preferred=("pathspec-r014","packaging-r025","cachetools-r011","itsdangerous-r019",
               "dotenv-r017","tomli-w-r008","tomli-w-r016","cachetools-r021",
               "packaging-r018","pathspec-r020","itsdangerous-r020","dotenv-r027")
    dev_ids=[key for key in preferred if key in original and
             original[key]["repository"] not in train_repositories][:6]
    dev=[original[id] for id in dev_ids]
    assert train_repositories.isdisjoint(r["repository"] for r in held_rows+dev)
    def infer_cap(input_tokens,draws):
        return (input_tokens*.30+1024)*draws/1e6
    # Historical provider counts are a projection. Render exact Tinker input IDs before admission.
    evaluation=4*sum(infer_cap(r["history_tokens"],1) for r in held_rows+dev)
    evaluation+=2*sum(infer_cap(r["history_tokens"],1) for r in dev)
    def costs(contexts):
        return dict(groups=len(contexts),inference=sum(infer_cap(n,8) for n in contexts),
                    max_training=sum((n+1024-1)*1.50e-6*8 for n in contexts),
                    validation=evaluation,compute_and_storage_reserve=.35)
    pool=[s for g in groups for s in g]
    selected_cost=costs([r["context"] for r in pool])
    nominal_cost=costs([19700]*32)
    for cost in (selected_cost,nominal_cost):
        cost["estimated_total_upper"]=sum(cost[k] for k in
             ("inference","max_training","validation","compute_and_storage_reserve"))
    scheduled=Counter(s["category"] for s in pool)
    composition={"target":quotas,"reviewed_contrastive_selected":counts,
                 "scheduled":scheduled,
                 "shortfall":{k:quotas[k]-counts[k] for k in quotas}}
    config=dict(status="prepared; no paid weight updates authorized in this phase",
                model="thinkingmachines/Inkling-2-Small",training_context_limit=65536,
                effort=.7,prompt="frozen V3",loss="stable_reinforce",
                loss_config={"kl_coeff":.01,"kl_estimator":"k3"},
                reward="binary-complete-grounded-no-extra-operations",
                rank=16,attention=True,mlp=True,unembedding=False,
                optimizer={"name":"AdamW","learning_rate":4e-5,"beta1":.9,"beta2":.95,
                           "eps":1e-8,"weight_decay":0,"grad_clip_norm":1.0},
                sampling={"max_tokens":1024,"temperature":.7,"group":8,"problems_per_update":4,
                          "provenance":"frozen snapshot, native Tinker sampler, record_stability_info=True"},
                training={"maximum_updates":8,"checkpoints":[0,4,8],"budget_usd":10,
                          "reserve_evaluation_first":True,"checkpoint_ttl_days":14,
                          "require_native_group_contrast":True},
                evaluation={"draws_per_state":2,"fixed_dev":dev_ids,
                            "held_repositories":sorted(held),"held_states":[r["id"] for r in held_rows]},
                candidates=candidates,composition=composition,
                excluded_failed_target_audit=sorted(set(audit)-verified),updates=[[s["id"] for s in g] for g in groups],
                provisional_unassigned=[s["id"] for s in remaining],price_projection={
                "reserved_initial_batches":selected_cost,"nominal_full_epoch_19700_input":nominal_cost})
    (OUT/"pilot-plan.json").write_text(json.dumps(config,indent=2)+"\n")
    print("Contrasting states",len(candidates),"ready groups of four",len(groups), "composition",dict(counts))
    print("Selected costs",selected_cost,"nominal",nominal_cost)

if __name__=="__main__":
    main()
