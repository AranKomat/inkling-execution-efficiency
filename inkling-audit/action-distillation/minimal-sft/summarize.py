"""Aggregate the saved training, next-action and probability comparisons."""
from collections import Counter
import math
from pathlib import Path
from statistics import mean, median

from train import BOUNDARY, FILES, HERE, STOP, data, load, save
from evaluate import alternative, native, N_SAMPLES

MODELS=("base","A1","B1","A2","B2")


def ratio(n,d):
    return n/d if d else None


def sample_row(example, grades, sample, index):
    tags=Counter(j["label"] for j in grades)
    coverage={unit for j in grades if j["label"]=="useful" for unit in j["covers"]}
    useful_names={call["name"] for j,call in zip(grades,sample["calls"],strict=True) if j["label"]=="useful"}
    errors=tags["invalid"]+tags["conflict"]+int(sample["error"] is not None)
    eligible=len(example["reviewed_target"])>1
    valid_batch=eligible and len(coverage)>1 and tags["useful"]>1 and not errors
    first_covers_1=(bool(grades) and 1 in grades[0]["covers"] and grades[0]["label"]=="useful")
    return {"id":example["id"],"kind":example["kind"],"split":example["split"],"draw":index,
            "raw_calls":len(sample["calls"]),"valid_batch":valid_batch,
            "eligible":eligible,"valid_homogeneous":valid_batch and len(useful_names)==1,
            "valid_heterogeneous":valid_batch and len(useful_names)>1,
            "raw_multi":len(sample["calls"])>1,"target_units":len(example["reviewed_target"]),
            "covered_units":len(coverage),"coverage":len(coverage)/len(example["reviewed_target"]),
            "first_covers_unit_1":first_covers_1,
            "useful_calls":tags["useful"],"invalid_calls":tags["invalid"],"conflicts":tags["conflict"],
            "redundant_calls":tags["redundant"],"unneeded_calls":tags["unneeded"],
            "unreviewed_alternative_calls":tags["unreviewed"],"format_failure":bool(sample["error"]),
            "appropriate_adaptive_stop":not eligible and len(sample["calls"])==1 and first_covers_1 and not errors,
            "extra_call_at_stop_target":not eligible and len(sample["calls"])>1,
            "reasoning_tokens":sample["reasoning_tokens"],"other_tokens":sample["other_tokens"]}


def free_summary(rows):
    eligible=sum(r["eligible"] for r in rows)
    adaptive=len(rows)-eligible
    names=("valid_batch","valid_homogeneous","valid_heterogeneous","raw_multi","invalid_calls","conflicts",
           "redundant_calls","unneeded_calls","unreviewed_alternative_calls","format_failure",
           "appropriate_adaptive_stop","extra_call_at_stop_target","first_covers_unit_1")
    return {"samples":len(rows),"eligible":eligible,"adaptive":adaptive,
            **{name:sum(r[name] for r in rows) for name in names},
            **{key:mean(r[key] for r in rows) for key in ("coverage","covered_units","useful_calls","reasoning_tokens","other_tokens")}}


def teacher_summary(rows):
    p=[x["teacher_forced"] for x in rows]
    outcomes={"states":len(p)}
    for name,select in (("adaptive",[t for t in p if t["gold_next_token"]==STOP]),
                        ("batch",[t for t in p if t["gold_next_token"]!=STOP])):
        outcomes[name]={"states":len(select)}
        if not select:
            continue
        for key in ("p_stop","p_header","p_stop_after_batch"):
            outcomes[name][f"mean_{key}"]=mean(t[key] for t in select)
        gold="log_p_stop" if name=="adaptive" else "log_p_header"
        outcomes[name]["mean_gate_nll"]=-mean(t[gold] for t in select)
        if name=="batch":
            key="log_p_exact_reviewed_calls_given_header"
            outcomes[name]["median_log_p_reviewed_calls_given_header"]=median(t[key] for t in select)
            outcomes[name]["mean_log_p_reviewed_calls_given_header"]=mean(t[key] for t in select)
            alts=[(t[key],t["equivalent_json_alternative"]["log_p_calls_given_header"]) for t in select
                  if "equivalent_json_alternative" in t]
            if alts:
                outcomes[name]["equivalent_argument_example_count"]=len(alts)
                outcomes[name]["median_alternative_delta_nats"]=median(b-a for a,b in alts)
    for region in ("all_action_suffix_losses","continuation_focused_losses"):
        outcomes[region]={}
        for k in ("boundary","stop","header","other_boundary","ordinary"):
            num=sum(t[region][k]["tokens"] for t in p)
            outcomes[region][k]={"tokens":num,"nll":ratio(math.fsum(t[region][k]["sum_nll"] for t in p),num)}
    return outcomes


def training():
    result={}
    for arm in FILES:
        result[arm]={}
        for epoch in (1,2):
            runs=[load(p) for p in sorted((HERE/f"arm-{arm}").glob(f"epoch-{epoch}-step-*.json"))]
            if not runs:continue
            cells=[r["forward"] for r in runs]
            groups={}
            for key in ("stop","other_boundary","ordinary"):
                parts=[c["by_token_kind"][key] for c in cells]
                w=sum(p["weight"] for p in parts)
                groups[key]={"weight":w,"tokens":sum(p["tokens"] for p in parts),
                             "weighted_nll":ratio(sum(p["weighted_nll"] for p in parts),w),
                             "raw_nll":ratio(sum(p["raw_nll"] for p in parts),sum(p["tokens"] for p in parts))}
            result[arm][str(epoch)]={"steps":len(runs),"seconds":sum(r["seconds"] for r in runs),
                                     "weighted_nll":ratio(sum(r["verified_loss_sum"] for r in cells),sum(len(r["examples"]) for r in cells)),
                                     "records":[{"ids":r["ids"],"weighted_nll":c["verified_loss_sum"]/len(c["examples"])}
                                                for r,c in zip(runs,cells)],"token_losses":groups}
    return result


def costs(plan, evaluation, rows):
    accum={"training_input_tokens":0,"evaluation_prefill_tokens":0,"evaluation_cached_tokens":0,
           "evaluation_output_tokens":0,"evaluation_unknown_cache_requests":0,"discarded_duplicate_tokens":0}
    for v, items in evaluation.items():
        for item in items:
            ids = rows["A"][item["id"]]["input_ids"]
            b = rows["B"][item["id"]]["loss_mask_from"]
            losses=item["teacher_forced"]
            calls=[(len(ids),losses.get("full_score_prompt_cached")),(b+1,losses.get("alternative_gate_cached"))]
            if "equivalent_json_alternative" in losses:
                req,normalized,prefix,parser=native(rows["A"][item["id"]])
                alt=alternative(rows["A"][item["id"]],req,normalized,parser,ids[len(prefix):])
                calls.append((len(alt),losses["equivalent_json_alternative"].get("cached")))
            accum["evaluation_output_tokens"]+=len(calls)
            for s,c in zip(item["free"],item.get("free_prompt_cached",[])):
                calls.append((item["prefill_tokens"],c))
                accum["evaluation_output_tokens"]+=len(s["sample_tokens"])
            if "legacy_same_seed_duplicate" in item:
                accum["discarded_duplicate_tokens"]+=len(item["legacy_same_seed_duplicate"])
            for length,cache in calls:
                accum["evaluation_prefill_tokens"]+=length
                accum["evaluation_cached_tokens"]+=cache or 0
                accum["evaluation_unknown_cache_requests"]+=int(cache is None)
    for a in FILES:
        accum["training_input_tokens"]+=sum(
            plan["arms"][a][i]["tokens"]-1 for epoch in plan["schedule"] for b in epoch for i in b)
    audited=load(HERE/"preflight.json")
    accum["normalization_preflight_input_tokens"]=4*sum(
        plan["arms"]["B"][audited[k]]["tokens"]-1 for k in ("stop_example","multi_call_example"))
    alternative_path=HERE/"equivalent-argument-scores.json"
    if alternative_path.is_file():
        for item in load(alternative_path):
            accum["evaluation_prefill_tokens"]+=item["tokens"]
            accum["evaluation_cached_tokens"]+=item["cached"] or 0
            accum["evaluation_unknown_cache_requests"]+=int(item["cached"] is None)
            accum["evaluation_output_tokens"]+=1
    accum["training_rate_estimate_usd"]=1.5*accum["training_input_tokens"]/1e6
    accum["normalization_preflight_at_training_rate_usd"]=1.5*accum["normalization_preflight_input_tokens"]/1e6
    accum["evaluation_rate_estimate_usd"]=(
        (accum["evaluation_prefill_tokens"]-accum["evaluation_cached_tokens"])*.30
        +accum["evaluation_cached_tokens"]*.03
        +accum["evaluation_output_tokens"]+accum["discarded_duplicate_tokens"])/1e6
    return accum


def main():
    rows,train,valid=data()
    expected=set(train+valid)
    all_output={}
    all_teacher={}
    all_free={}
    for v in MODELS:
        evaluated=[load(p) for p in sorted((HERE/"evaluation"/v).glob("*.json")) if p.name!="checkpoint.json"]
        if not evaluated:continue
        all_output[v]=evaluated
        all_teacher[v]={split:teacher_summary([e for e in evaluated if e["split"]==split])
                        for split in ("train","validation")}
        all_free[v]=[]
        for e in evaluated:
            p=HERE/"graded"/v/(e["id"]+".json")
            if not p.exists():continue
            for i,(g,s) in enumerate(zip(load(p)["actions"],e["free"],strict=True),1):
                all_free[v].append(sample_row(rows["A"][e["id"]],g,s,i))
    by_split={v:{split:{"teacher_forced":all_teacher[v][split],
                        "free":free_summary([r for r in all_free[v] if r["split"]==split])}
                 for split in ("train","validation") if any(r["split"]==split for r in all_free[v])}
              for v in all_teacher}
    by_category={v:{split:{k:free_summary([r for r in all_free[v] if r["split"]==split and r["kind"]==k])
                           for k in sorted({r["kind"] for r in all_free[v] if r["split"]==split})}
                    for split in ("train","validation")} for v in all_teacher}
    summary={"fully_evaluated":all({e["id"] for e in all_output.get(v,[])}==expected
                                  and all(e["free_seed_protocol"]=="per-draw" for e in all_output[v])
                                  and len(all_free[v])==len(expected)*N_SAMPLES for v in MODELS),
             "by_split":by_split,"by_category":by_category,"free_samples":all_free,"training_curves":training()}
    if summary["fully_evaluated"]:
        summary["rate_estimates"]=costs(load(HERE/"training-plan.json"),all_output,rows)
    alternative_path=HERE/"equivalent-argument-scores.json"
    if alternative_path.is_file():
        variants=load(alternative_path)
        summary["equivalent_argument_scores"]={}
        for v in MODELS:
            deltas=[r["delta_nats"] for r in variants if r["model"]==v]
            summary["equivalent_argument_scores"][v]={
                "states":len(deltas),"median_delta_nats":median(deltas),"range_delta_nats":[min(deltas),max(deltas)]}
    save(HERE/"results.json",summary)
    for v,splits in by_split.items():
        for split,region in splits.items():
            f=region["free"]; t=region["teacher_forced"]
            print(v,split,"coverage",round(f["coverage"],3),"batches",f["valid_batch"],"/",f["eligible"],
                  "stops",f["appropriate_adaptive_stop"],"/",f["adaptive"],
                  "extra",f["extra_call_at_stop_target"],"invalid",f["invalid_calls"],"p(header)",round(t["batch"]["mean_p_header"],3))
    print("Complete:",summary["fully_evaluated"])


if __name__=="__main__":
    main()
