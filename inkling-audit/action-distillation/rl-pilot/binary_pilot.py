"""Native binary StableReinforce pilot, with cold-cache budget admission."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
from pathlib import Path
import statistics
import sys
import time

import numpy as np
import tinker
from tinker import types

HERE = Path(__file__).resolve().parent
DIST = HERE.parent
sys.path[:0] = [str(DIST/"harvest"), str(DIST/"curriculum")]
from collect import dump, load, v3
from curriculum import isolate
from evaluate import pack, rows, seed_for
from few_shot_fixture import fixtures
from harvest import request
from environment import unpack
from native import END, SMALL, STOP, parse, tokens
from binary_reward import EXCLUDED, binary_grade

OUT = HERE/"binary-results"
CAP = 12.0
RESERVE = .35
PRIOR_PREFLIGHT = .0886
PAIR_GB_BOUND = 40
MAX_OUTPUT = 2304
TTL = 2*86400
FINAL_TTL = 7*86400
WAIT = 260
INIT = 18441
EVAL_DRAWS = 2
DRAW_GROUP = 8
MAX_UPDATES = 10
METRICS = ("binary", "coverage", "native_multi", "valid_batch", "single_call_composition",
           "homogeneous", "heterogeneous", "appropriate_stop", "premature_continue",
           "invalid", "conflicts", "redundant", "uncredited", "speculative",
           "retrieval_unconfirmed", "scope_mismatches", "reasoning_tokens",
           "action_tokens", "other_generated_tokens", "truncated", "parse_error")

class Budget:
    def __init__(self,storage_rate=0):
        self.storage_rate=storage_rate
        self.path=OUT/"ledger.json"
        if self.path.exists():
            raise RuntimeError("A paid run already has a ledger. Inspect its status before retrying.")
        self.entries={}

    def storage(self,seconds):
        return self.storage_rate * PAIR_GB_BOUND * seconds / (30*86400)

    def total(self):
        return PRIOR_PREFLIGHT+sum(row.get("actual",row["maximum"]) for row in self.entries.values())

    def can(self, charge, future=0):
        return self.total()+charge+future+RESERVE <= CAP

    def start(self, key, charge, future=0):
        if key in self.entries or not self.can(charge,future):
            raise RuntimeError(f"Budget admission failed for {key}")
        self.entries[key]={"maximum":charge,"time":time.time()}
        dump(self.path,self.entries)

    def end(self,key,actual):
        maximum=self.entries[key]["maximum"]
        self.entries[key]["actual"]=actual
        dump(self.path,self.entries)
        if actual>maximum+1e-6:
            raise RuntimeError(f"Actual token charge exceeded admitted ceiling for {key}")


def rate_sample(n,k,y):
    return ((n-k)*.30+k*.03+y)/1e6


def rate_train(n):
    return n*1.50e-6


def cost_samples(states,draws):
    return sum(rate_sample(len(state[2]),0,MAX_OUTPUT) for state in states)*draws


def cost_train(states):
    return rate_train(sum(len(state[2])+MAX_OUTPUT-1 for state in states)*DRAW_GROUP)


def prepare(case,prompt):
    req=request(case)
    def system_parts(m):
        value=m["content"]
        if isinstance(value,str):
            return [value]
        return [part.get("text","") for part in value if isinstance(part,dict)]
    assert any(prompt.strip() in field for m in req["messages"] if m["role"]=="system"
               for field in system_parts(m)),case["id"]
    p,parser=tokens(req)
    assert p and len(p)+MAX_OUTPUT<=65536,case["id"]
    return case,req,p,parser


def token_types(suffix):
    mode=None
    reasons=actions=0
    for token in suffix:
        if token==200008:
            mode="reason"
        elif token==200049:
            mode="action"
        elif token in (END,STOP,200001):
            mode=None
        elif mode=="reason":
            reasons+=1
        elif mode=="action":
            actions+=1
    return reasons, actions


def inspect_sample(state, raw):
    case,req,_,parser=state
    tokens_=raw["sampled"]
    try:
        calls,reason,visible=parse(parser,tokens_)
        parse_error=None
    except (ValueError,RuntimeError,TypeError,AttributeError,KeyError,IndexError) as error:
        calls,reason,visible=[],[],[]
        parse_error=f"{type(error).__name__}: {str(error)[:180]}"
    complete=not parse_error and raw["stop_reason"]=="stop"
    scored=binary_grade(case,req,calls,visible,complete)
    reason_n,action_n=token_types(tokens_)
    return dict(**scored,reasoning_text=reason,visible_text=visible,tool_calls=calls,
                parse_error=parse_error,reasoning_tokens=reason_n,action_tokens=action_n,
                other_generated_tokens=len(tokens_)-reason_n-action_n,
                truncated=raw["stop_reason"]=="length")


def stats(records):
    if not records:
        return {}
    d={}
    for key in METRICS:
        d[key]=sum((bool(row.get(key)) if key=="parse_error" else row.get(key,0))
                   for row in records)/len(records)
    return dict(n=len(records),**d)


def bucket_stats(records):
    keys=sorted({row["category"] for row in records})
    return dict(overall=stats(records),by_category={
        k:stats([r for r in records if r["category"]==k]) for k in keys})


def sample_phase(budget,label,sampler,states,draws,seed_base,future=0):
    budget.start(label,cost_samples(states,draws),future)
    pack(OUT/label/"requests.json.gz",{
        c["id"]:{"messages":r["messages"],"tools":r["tools"],"input":p} for c,r,p,_ in states})
    def draw(job):
        state,rep=job
        c,_,p,_=state
        seed=seed_for(c,seed_base+rep)
        began=time.monotonic()
        params=types.SamplingParams(max_tokens=MAX_OUTPUT,temperature=.7,seed=seed,stop=[STOP])
        value=sampler.sample(types.ModelInput.from_ints(p),num_samples=1,sampling_params=params).result(timeout=WAIT)
        seq=value.sequences[0]
        raw=dict(id=c["id"],repository=c["repository"],category=c["category"],split=c["split"],
                 initialized=began,seconds=time.monotonic()-began,seed=seed,replicate=rep,
                 sequence_id=seq.sequence_id,sampled=seq.tokens,logprobs=seq.logprobs,
                 input=len(p),cache=value.prompt_cache_hit_tokens,output=len(seq.tokens),
                 stop_reason=seq.stop_reason)
        raw["cost"]=rate_sample(raw["input"],raw["cache"],raw["output"])
        file=OUT/label/f"{c['id']}-{rep}.json.gz"
        pack(file,raw)
        raw.update(inspect_sample(state,raw))
        pack(file,raw)
        return raw
    with ThreadPoolExecutor(max_workers=8) as pool:
        records=list(pool.map(draw,((s,r) for s in states for r in range(draws))))
    budget.end(label,sum(row["cost"] for row in records))
    dump(OUT/label/"summary.json",bucket_stats(records))
    print(label, "records",len(records),"wins",sum(r["binary"] for r in records),
          "truncated",sum(r["truncated"] for r in records),
          "parse errors",sum(bool(r["parse_error"]) for r in records),
          "billed estimate",round(budget.total(),4),flush=True)
    return records


def mask_and_datum(prefix,r,advantage):
    sampled=r["sampled"]
    logs=r["logprobs"]
    sid=r["sequence_id"]
    if not sid or not sampled or logs is None or len(logs)!=len(sampled):
        raise RuntimeError("Missing recorded sampled tokens, log probabilities or sequence ID")
    if not all(math.isfinite(x) for x in logs):
        raise RuntimeError("Non-finite rollout log probability")
    n=len(prefix)
    x=np.array(prefix+sampled[:-1],dtype=np.int32)
    y=np.array([0]*(n-1)+sampled,dtype=np.int32)
    l=np.array([0.]*(n-1)+logs,dtype=np.float32)
    a=np.array([0.]*(n-1)+[advantage]*len(sampled),dtype=np.float32)
    assert len(x)==len(y)==len(l)==len(a)
    assert not np.any(a[:n-1]) and np.array_equal(x[n:],y[n-1:-1])
    assert y[n-1]==sampled[0] and y[-1]==sampled[-1]
    tensor=types.TensorData.from_numpy
    inp=[types.PromptProvenanceSpan(sequence_id=sid,length=n)]
    if len(sampled)>1:
        inp.append(types.SampledProvenanceSpan(sequence_id=sid,length=len(sampled)-1))
    d=types.Datum(model_input=tinker.ModelInput.from_ints(x.tolist()),
                  loss_fn_inputs=dict(target_tokens=tensor(y),logprobs=tensor(l),advantages=tensor(a)))
    return d.with_provenance(model_input=inp,loss_fn_inputs=[
        types.PromptProvenanceSpan(sequence_id=sid,offset=1,length=n-1),
        types.SampledProvenanceSpan(sequence_id=sid,length=len(sampled))])


def audit(groups, dev_and_held):
    audited=[]
    for state in [s for group in groups for s in group]+dev_and_held:
        case, req, p, _=state
        actions=case["reviewed_target"]
        visible=["Done."] if case["category"]=="appropriate-completion" else []
        def judge(calls,comment=visible):
            return binary_grade(case,req,calls,comment,True)
        exact=judge(actions)
        clean = judge([],[])["binary"]==0
        duplicate=judge(actions+actions[:1])["binary"]==0 if actions else True
        omission=[judge(actions[:i]+actions[i+1:])["binary"] for i in range(len(actions))]
        entry=dict(id=case["id"],category=case["category"],context=len(p),gold=exact,
                   rejects_empty=clean,rejects_duplicate=duplicate,omission_passes=omission)
        audited.append(entry)
    # Review both archived full-coverage failures from the deliberately narrow Slate retrieval scope.
    slate=fixtures({c["id"]:c for c in rows()})["fixture-slate-routes-csv-cli-renderer"]
    req=request(slate)
    examples=[]
    for file in sorted((DIST/"curriculum/results/screen").glob("fixture-slate-routes-csv-cli-renderer-*.json.gz")):
        raw=unpack(file)["attempts"][-1]["response"]["choices"][0]
        cs=raw["message"]["tool_calls"]
        before=binary_grade(slate,req,cs,[],True)
        reduced=binary_grade(slate,req,cs[:2],[],True)
        examples.append(dict(file=file.name,actual=before,without_surplus_reads=reduced))
    dump(OUT/"validator-audit.json",dict(rows=audited,slate=examples))
    bad={e["id"] for e in audited if not e["gold"]["binary"] or not e["rejects_empty"]
         or not e["rejects_duplicate"] or any(e["omission_passes"])}
    scheduled={s[0]["id"] for group in groups for s in group}
    print("Audit rejected",sorted(bad),flush=True)
    if scheduled & bad:
        raise RuntimeError(f"Scheduled states failed strict target audit: {sorted(scheduled&bad)}")
    return [s for s in dev_and_held if s[0]["id"] not in bad]


def checkpoint(train,step):
    state=train.save_state(f"binary-local-step-{step:02}",ttl_seconds=TTL).result(timeout=WAIT)
    sampler=train.save_weights_for_sampler(f"binary-local-step-{step:02}",ttl_seconds=TTL).result(timeout=WAIT)
    dump(OUT/f"checkpoint-{step:02}.json",dict(state=state.path,sampler=sampler.path))
    return sampler.path


def summarize_groups(states,records):
    overview=[]
    for state in states:
        group=[r for r in records if r["id"]==state[0]["id"]]
        assert len(group)==DRAW_GROUP and len({r["sequence_id"] for r in group})==DRAW_GROUP
        rewards=[r["binary"] for r in group]
        mean=statistics.mean(rewards)
        overview.append(dict(id=state[0]["id"],category=state[0]["category"],
                        rewards=rewards,advantages=[r-mean for r in rewards],
                        variance=statistics.pvariance(rewards),unique_suffixes=len({tuple(r["sampled"]) for r in group}),
                        metrics=stats(group)))
    return overview


def divergence(entries, outputs):
    all_ratios=[]
    for (_,raw,_),result in zip(entries,outputs,strict=True):
        if "logprobs" not in result:
            continue
        learner=result["logprobs"].to_numpy().reshape(-1)[-len(raw["sampled"]):]
        log_ratios=np.asarray(learner,dtype=np.float64)-np.asarray(raw["logprobs"],dtype=np.float64)
        all_ratios.extend(log_ratios.tolist())
    if not all_ratios:
        return {}
    lr=np.array(all_ratios)
    return dict(tokens=len(lr),mean_log_ratio=float(lr.mean()),
                mean_absolute_log_ratio=float(np.abs(lr).mean()),
                p95_absolute_log_ratio=float(np.percentile(np.abs(lr),95)),
                k3_kl=float(np.mean(np.expm1(np.clip(lr,-30,30))-lr)))


def fetch_billing(sid):
    now=datetime.now(timezone.utc)
    client=tinker.AdminClient()
    hour=now.replace(minute=0,second=0,microsecond=0)
    first=hour-timedelta(hours=3)
    try:
        response=client.get_billing_usage(first,hour+timedelta(hours=1)).result(timeout=45)
    except tinker.BadRequestError:
        response=client.get_billing_usage(first,hour).result(timeout=45)
    data=response.model_dump(mode="json")
    events=[r for r in data.get("data",[]) if r.get("session_id")==sid]
    dump(OUT/"billing.json",dict(session_id=sid,events=events,
                                 gross_provider_estimate=sum(r.get("estimated_cost_usd") or 0 for r in events),
                                 returned_event_count=len(data.get("data",[]))))


def billing(service):
    fetch_billing(service.holder.get_session_id())

def train_experiment(groups, eval_states, config):
    storage=tinker.AdminClient().get_current_checkpoint_storage_usage().result(timeout=45)
    rate=storage.effective_rate_usd_per_gigabyte_month
    dump(OUT/"storage-rate.json",{"rate_per_gb_month":rate})
    if rate is None or not 0<=rate<=.10:
        raise RuntimeError("Unpriced or higher-than-expected checkpoint storage")
    budget=Budget(rate)
    final_extension=budget.storage(FINAL_TTL-TTL)
    per_checkpoint=budget.storage(TTL)
    flat_train=[s for g in groups for s in g]
    eval_reserve=cost_samples(eval_states+flat_train,EVAL_DRAWS)+final_extension
    svc=tinker.ServiceClient(display_name="inkling-local-binary-pilot",
                             user_metadata={"experiment":"inkling-local-binary-pilot"})
    train=svc.create_lora_training_client(SMALL,rank=16,seed=INIT,
          train_attn=True,train_mlp=True,train_unembed=False).result(timeout=WAIT)
    budget.start("storage-checkpoint-00",per_checkpoint,eval_reserve)
    path=checkpoint(train,0)
    dump(OUT/"run.json",dict(config,session_id=svc.holder.get_session_id(),eval_reserve=eval_reserve,
                   storage_rate=rate,storage_assumed_pair_gb=PAIR_GB_BOUND,
                   initial_cost_superbound=cost_samples(flat_train,DRAW_GROUP)+cost_train(flat_train)))
    step=0
    attempted=0
    initial_eval_done=False
    end_reason="reached ten optimizer updates"
    used=[]
    try:
        for epoch in range(1,MAX_UPDATES+1):
            if step>=MAX_UPDATES:
                break
            n_update=0
            group_order=groups[(epoch-1)%len(groups):]+groups[:(epoch-1)%len(groups)]
            wave=[]
            for batch in group_order[:MAX_UPDATES-step]:
                proposed=wave+[batch]
                states=[state for g in proposed for state in g]
                remaining=eval_reserve+(0 if initial_eval_done else cost_samples(eval_states,EVAL_DRAWS))
                if budget.can(cost_samples(states,DRAW_GROUP)+cost_train(states)+len(proposed)*per_checkpoint,remaining):
                    wave=proposed
            if not wave:
                end_reason="next frozen-sampler wave would exceed the budget with the final evaluation reserved"
                break
            if epoch==1 and len(wave)!=len(groups):
                raise RuntimeError("First native preflight must include all twelve scheduled states")
            sampler=train.save_weights_and_get_sampling_client(record_stability_info=True).result(timeout=WAIT)
            prepared=[state for g in wave for state in g]
            reserve=eval_reserve+cost_train(prepared)+len(wave)*per_checkpoint+(0 if initial_eval_done else cost_samples(eval_states,EVAL_DRAWS))
            generation=84000 if epoch==1 else 90000+100*epoch
            samples=sample_phase(budget,f"epoch-{epoch:02}-rollouts",sampler,prepared,DRAW_GROUP,generation,reserve)
            overview=summarize_groups(prepared,samples)
            informative=[s for s in overview if s["variance"]>0]
            dump(OUT/f"epoch-{epoch:02}-groups.json",overview)
            print("Epoch",epoch,"informative",len(informative),"/",len(overview),flush=True)
            retrieval=sum(r["variance"]>0 and r["category"] in ("independent-retrieval","heterogeneous-retrieval",
                                      "command-composition") for r in overview)
            if epoch==1 and (len(informative)<4 or retrieval<2):
                end_reason="native preflight did not show sufficient reward variation, including retrieval and composition"
                break
            if epoch>1 and len(informative)<max(2,len(wave)):
                end_reason="later native wave was predominantly flat"
                break
            if not initial_eval_done:
                base=svc.create_sampling_client(model_path=path).result(timeout=WAIT)
                sample_phase(budget,"baseline-held-dev",base,eval_states,EVAL_DRAWS,84000,
                             eval_reserve+cost_train(prepared)+len(wave)*per_checkpoint)
                initial_eval_done=True
            for batch in wave:
                attempted+=1
                summary=summarize_groups(batch,samples)
                passed_groups={o["id"]:o for o in summary if o["variance"]>0}
                entries=[(s,r,passed_groups[s[0]["id"]]["advantages"][r["replicate"]])
                         for s in batch if s[0]["id"] in passed_groups for r in samples if r["id"]==s[0]["id"]]
                info=dict(epoch=epoch,attempt=attempted,starting_step=step,groups=summary,
                          informative=len(passed_groups),datums=len(entries),optimizer_steps=0)
                record=OUT/f"attempt-{attempted:02}.json"
                dump(record,info)
                if not entries:
                    continue
                datums=[mask_and_datum(s[2],r,a) for s,r,a in entries]
                count=sum(len(s[2])+len(r["sampled"])-1 for s,r,a in entries)
                key=f"train-update-{step+1:02}"
                budget.start(key,rate_train(count),eval_reserve+per_checkpoint)
                fwd=train.forward_backward(datums,loss_fn="stable_reinforce",
                                           loss_fn_config=config["loss_config"]).result(timeout=WAIT)
                try:
                    drift=divergence(entries,fwd.loss_fn_outputs)
                except (ValueError,TypeError,AttributeError) as error:
                    drift={"diagnostic_error":str(error)[:180]}
                info.update(training_tokens=count,forward=fwd.metrics,divergence=drift)
                budget.end(key,rate_train(count))
                dump(record,info)
                optim=train.optim_step(types.AdamParams(**config["adam"])).result(timeout=WAIT)
                step+=1
                n_update+=1
                used.extend(passed_groups)
                info.update(optimizer_steps=1,step=step,optimizer=optim.metrics,
                            expenditure_total=budget.total())
                dump(record,info)
                budget.start(f"storage-checkpoint-{step:02}",per_checkpoint,eval_reserve)
                path=checkpoint(train,step)
                print("Optimizer",step,"active groups",len(passed_groups),
                      "metrics",optim.metrics,flush=True)
            if not n_update:
                end_reason="no update in the most recent native wave"
                break
        if step:
            budget.start("storage-final-extension",final_extension,eval_reserve-final_extension)
            saved=load(OUT/f"checkpoint-{step:02}.json")
            rest=svc.create_rest_client()
            retention_error=None
            try:
                for uri in saved.values():
                    rest.set_checkpoint_ttl_from_tinker_path(uri,FINAL_TTL).result(timeout=WAIT)
            except Exception as e:
                retention_error=f"{type(e).__name__}: {str(e)[:150]}"
            dump(OUT/"final-retention.json",{"step":step,"ttl_seconds":FINAL_TTL,
                       "intermediate_ttl_seconds":TTL,"error":retention_error})
            current=svc.create_sampling_client(model_path=path).result(timeout=WAIT)
            sample_phase(budget,f"final-{step:02}-held-dev",current,eval_states,EVAL_DRAWS,84000,
                         cost_samples(flat_train,EVAL_DRAWS))
            sample_phase(budget,f"final-{step:02}-train",current,flat_train,EVAL_DRAWS,84000)
        dump(OUT/"outcome.json",dict(step=step,attempts=attempted,why=end_reason,
                                    trained_state_ids=sorted(set(used)),metered_usd=budget.total(),
                                    evaluation_completed=bool(step)))
    finally:
        try:
            inventory=svc.create_rest_client().list_checkpoints(train.model_id).result(timeout=45)
            dump(OUT/"checkpoint-inventory.json",inventory.model_dump(mode="json"))
        except Exception as e:
            print("Checkpoint inventory unavailable",type(e).__name__,str(e)[:150],flush=True)
        try:
            billing(svc)
        except Exception as e:
            print("Provider billing report unavailable",type(e).__name__,str(e)[:150],flush=True)


def base_preflight(groups, config):
    states=[s for group in groups for s in group]
    budget=Budget()
    svc=tinker.ServiceClient(display_name="inkling-binary-base-preflight",
                             user_metadata={"experiment":"inkling-binary-base-preflight"})
    dump(OUT/"run.json",dict(config,session_id=svc.holder.get_session_id(),
        mode="base preflight only",training_blocker="Tinker HTTP 402 free checkpoint storage quota"))
    sample_client=svc.create_sampling_client(base_model=SMALL,record_stability_info=True).result(timeout=WAIT)
    records=sample_phase(budget,"epoch-01-rollouts",sample_client,states,DRAW_GROUP,84000)
    overview=summarize_groups(states,records)
    dump(OUT/"epoch-01-groups.json",overview)
    validated=0
    for state in states:
        samples=[r for r in records if r["id"]==state[0]["id"]]
        mean=statistics.mean(r["binary"] for r in samples)
        for r in samples:
            mask_and_datum(state[2],r,r["binary"]-mean)
            validated+=1
    dump(OUT/"provenance-mask-audit.json",dict(rows=validated,
          note="Recorded native base sampler provenance and causal mask staging verified locally; no forward was submitted"))
    dump(OUT/"outcome.json",dict(step=0,attempts=0,trained_state_ids=[],
        why="Tinker rejected creation of a training client with HTTP 402 because organization checkpoint storage exceeds the free limit.",
        metered_usd=budget.total(),evaluation_completed=False))
    try:
        billing(svc)
    except Exception as e:
        print("Billing report unavailable",type(e).__name__,str(e)[:150],flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=("audit","preflight","run","billing"))
    args=parser.parse_args()
    assert sys.platform=="linux","Replay uses the dedicated CPU worker"
    if args.mode=="billing":
        fetch_billing(load(OUT/"run.json")["session_id"])
        return
    isolate()
    original={c["id"]:c for c in rows()}
    idx=original|load(DIST/"curriculum/results/new-states.json")|fixtures(original)
    plan=load(DIST/"curriculum/results/pilot-plan.json")
    prompt=v3()
    groups=[[prepare(idx[key],prompt) for key in batch] for batch in plan["updates"]]
    dev=plan["evaluation"]["fixed_dev"]
    held=plan["evaluation"]["held_states"]
    assert len(held)==25 and len(dev)==6 and len(groups)==3
    train_states=[s for group in groups for s in group]
    assert len(train_states)==12 and not EXCLUDED & {s[0]["id"] for s in train_states}
    extra=["fixture-preview-store-memory-catalog","fixture-preview-store-api-memory-schema"]
    validation=[prepare(idx[k],prompt) for k in held+dev+extra]
    assert {s[0]["repository"] for s in train_states}.isdisjoint(s[0]["repository"] for s in validation)
    validation=audit(groups,validation)
    config=dict(model=SMALL,rank=16,attention=True,mlp=True,unembedding=False,seed=INIT,
                renderer="Inkling2",effort=.7,prompt_sha256=sha256(prompt.encode()).hexdigest(),
                cap=CAP,infra_storage_reserve=RESERVE,max_output=MAX_OUTPUT,temperature=.7,
                eval_draws=EVAL_DRAWS,rollouts_per_problem=DRAW_GROUP,maximum_updates=MAX_UPDATES,
                loss="stable_reinforce",loss_config=plan["loss_config"],adam={
                    k:v for k,v in plan["optimizer"].items() if k!="name"},
                reward="binary semantic local correctness",ttl_seconds=TTL,final_ttl_seconds=FINAL_TTL,
                existing_paid_plan_charges_excluded=True,prior_screening_preflight_in_cap=PRIOR_PREFLIGHT)
    dump(OUT/"prepared.json",dict(config,validation=[s[0]["id"] for s in validation],
                    groups=[[s[0]["id"] for s in g] for g in groups],
                    input_train={s[0]["id"]:len(s[2]) for s in train_states},
                    first_wave_cold_usd=cost_samples(train_states,DRAW_GROUP)+cost_train(train_states),
                    matched_eval_cold_usd=cost_samples(validation,EVAL_DRAWS)*2+
                    cost_samples(train_states,EVAL_DRAWS)))
    if args.mode=="run":
        train_experiment(groups,validation,config)
    elif args.mode=="preflight":
        base_preflight(groups,config)


if __name__=="__main__":
    main()
