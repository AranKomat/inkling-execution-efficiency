"""Measure native free Inkling Mini sampling and disposable StableReinforce updates."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import logging
import math
import re
from pathlib import Path
import statistics
import time
from urllib.request import urlretrieve

import tinker
from tinker import types

from binary_pilot import (DIST, MAX_OUTPUT, STOP, divergence, inspect_sample, mask_and_datum,
                          prepare, seed_for)
from binary_reward import binary_grade
from collect import dump, load, v3
from curriculum import isolate
from evaluate import pack, rows
from few_shot_fixture import fixtures

HERE=Path(__file__).resolve().parent
OUT=HERE/"mini-results"
MODEL="thinkingmachines/Inkling-2-Mini:peft:65536:free"
LIMIT_SECONDS=720
WAIT=180
MIN_RATE=4.
ADAM=dict(learning_rate=4e-5,beta1=.9,beta2=.95,eps=1e-8,weight_decay=0.,grad_clip_norm=1.)
LOSS_CONFIG=dict(kl_coeff=.01,kl_estimator="k3")
PANEL=(
    "click-native-03","humanize-native-01","fixture-slate-routes-zone-help-and-test-read",
    "fixture-slate-routes-cli-help-and-csv-header","fixture-handoff-clock-help-format",
    "iniconfig-r007","tomli-w-r015","tabulate-continued-12",
    "pluggy-r003","pluggy-r004","more-itertools-native-03","more-itertools-native-04",
    "prettytable-native-02","dotenv-r017","narrow-pluggy-r015","pathspec-r014",
)
SHORTEST=set(PANEL[:8])
CAPACITY_TIERS=((16,4),(32,8),(64,8),(128,8))
BINDINGS=("https://thinkingmachines.ai/tinker/pricing/",
          "https://tinker-docs.thinkingmachines.ai/tinker/session-metrics/",
          "https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/")
REJECTED={"dotenv-r012","pathspec-r009","markupsafe-r005"}


class Events(logging.Handler):
    def __init__(self):
        super().__init__()
        self.items=[]

    def emit(self,rec):
        msg=rec.getMessage().lower()
        rate_limited=bool(re.search(r"http/\d(?:\.\d)?\s+429\b|status code 429\b|too many requests",msg))
        provider_paused=" is paused." in msg or "sampling is paused" in msg
        capacity=provider_paused and ("rate limit" in msg or "capacity" in msg)
        if rate_limited or capacity or "retrying in" in msg:
            self.items.append((time.time(),rec.name,
                               "rate_limit" if rate_limited else "queue_or_retry"))


def monitor():
    events=Events()
    for name in ("tinker","httpx"):
        log=logging.getLogger(name)
        log.addHandler(events)
        log.setLevel(logging.INFO if name=="httpx" else logging.DEBUG)
    return events


def quantile(a,p):
    if not a:return None
    b=sorted(a); i=(len(b)-1)*p; k=int(i); t=i-k
    return b[k]*(1-t)+b[min(k+1,len(b)-1)]*t


def contexts(n):
    if n<8200:return "around 7K"
    if n<17000:return "around 10K"
    return "around 20–25K"


def wave(label,svc_sampler,states,reps,concurrency,seed_base,events):
    folder=OUT/label
    pack(folder/"requests.json.gz", {c["id"]:dict(input=p,messages=req["messages"],tools=req["tools"])
                                      for c,req,p,_ in states})
    stamp=time.time()
    start=time.monotonic()
    jobs=[(s,r) for r in range(reps) for s in states]
    def draw(job):
        state,r=job
        c,_,p,_=state
        begun=time.monotonic()
        seed=seed_for(c,seed_base+r)
        try:
            params=types.SamplingParams(max_tokens=MAX_OUTPUT,temperature=.7,seed=seed,stop=[STOP])
            result=svc_sampler.sample(types.ModelInput.from_ints(p),num_samples=1,
                                      sampling_params=params).result(timeout=WAIT)
            end=time.monotonic()
            seq=result.sequences[0]
            row=dict(id=c["id"],repository=c["repository"],split=c["split"],category=c["category"],
                     seed=seed,replicate=r,sequence_id=seq.sequence_id,sampled=seq.tokens,logprobs=seq.logprobs,
                     input=len(p),cache=result.prompt_cache_hit_tokens,output=len(seq.tokens),
                     stop_reason=seq.stop_reason,client_start=time.time()-(end-begun),
                     seconds=end-begun,admission_wait=begun-start)
            f=folder/f"{c['id']}-{r:02}.json.gz"
            pack(f,row)
            return job,row,f
        except Exception as e:
            return job,dict(id=c["id"],replicate=r,error=type(e).__name__,status=getattr(e,"status_code",None),
                            seconds=time.monotonic()-begun),None
    records, errors=[],[]
    # Schedule up to exactly the measured concurrency. If the phase stalls,
    # never admit the remaining jobs, and let the SDK finish its in-flight work.
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        it=iter(jobs)
        pending={pool.submit(draw,item) for item in [next(it,None) for _ in range(concurrency)] if item}
        while pending:
            done=next(as_completed(pending))
            pending.remove(done)
            record=done.result()
            if record[2] is not None:
                records.append(record)
            else:
                errors.append(record[1])
            if time.monotonic()-start<LIMIT_SECONDS and len(errors)<3:
                job=next(it,None)
                if job:
                    pending.add(pool.submit(draw,job))
    sampling=time.monotonic()-start
    finish=time.time()
    def score(item):
        (s,_),row,f=item
        began=time.monotonic()
        row.update(inspect_sample(s,row))
        row["grade_seconds"]=time.monotonic()-began
        pack(f,row)
        return row
    grade_begin=time.monotonic()
    with ThreadPoolExecutor(max_workers=2) as pool:
        scored=list(pool.map(score,records))
    grading=time.monotonic()-grade_begin
    l=[r["seconds"] for r in scored]
    signals=Counter(e[2] for e in events.items if stamp<=e[0]<=finish)
    buckets={}
    for key in sorted({contexts(r["input"]) for r in scored}):
        part=[r for r in scored if contexts(r["input"])==key]
        buckets[key]=dict(n=len(part),prompt_min=min(r["input"] for r in part),
                          prompt_max=max(r["input"] for r in part),median_seconds=quantile([r["seconds"] for r in part],.5),
                          p95_seconds=quantile([r["seconds"] for r in part],.95))
    report=dict(label=label,planned=len(jobs),completed=len(scored),concurrency=concurrency,
                sampling_seconds=sampling,grading_wall_seconds=grading,
                per_rollout_grade_seconds=quantile([r["grade_seconds"] for r in scored],.5),
                rollouts_per_minute=len(scored)*60/sampling,
                prompt_tokens=sum(r["input"] for r in scored),cache_tokens=sum(r["cache"] for r in scored),
                uncached_tokens=sum(r["input"]-r["cache"] for r in scored),
                output=sum(r["output"] for r in scored),
                output_per_wall_second=sum(r["output"] for r in scored)/sampling,
                p50=quantile(l,.50),p95=quantile(l,.95),p99=quantile(l,.99),
                admission_wait_p95=quantile([r["admission_wait"] for r in scored],.95),
                context_buckets=buckets,client_signal_count=signals,errors=errors,
                unique_sequences=len({(r["id"],tuple(r["sampled"])) for r in scored}),
                unique_action_shapes=len({(r["id"],json.dumps(r["tool_calls"],sort_keys=True)) for r in scored}),
                truncated=sum(r["truncated"] for r in scored),wins=sum(r["binary"] for r in scored))
    dump(folder/"summary.json",report)
    print(label,"completed",report["completed"],"/",len(jobs),"rate",round(report["rollouts_per_minute"],1),
          "p95",round(report["p95"] or 0,1),"wins",report["wins"],
          "client signals",dict(signals),flush=True)
    return scored,report


def group_stats(states,records):
    result=[]
    for c,_,p,_ in states:
        r=[r for r in records if r["id"]==c["id"]]
        vals=[x["binary"] for x in r]
        # Disjoint consecutive groups provide a descriptive four vs eight comparison.
        four=[vals[i:i+4] for i in range(0,len(vals)-3,4)]
        eight=[vals[i:i+8] for i in range(0,len(vals)-7,8)]
        stats=lambda g: {"groups":len(g),"informative":sum(0<sum(x)<len(x) for x in g)}
        result.append(dict(id=c["id"],repo=c["repository"],category=c["category"],
                           split=c["split"],tokens=len(p),draws=len(r),wins=sum(vals),
                           unique=len({tuple(x["sampled"]) for x in r}),
                           coverage=statistics.mean(x["coverage"] for x in r) if r else None,
                           four=stats(four),eight=stats(eight),
                           variance=statistics.pvariance(vals) if vals else None))
    return result


def store_billing(service):
    sid=service.holder.get_session_id()
    hour=datetime.now(timezone.utc).replace(minute=0,second=0,microsecond=0)
    a=tinker.AdminClient()
    response=a.get_billing_usage(hour-timedelta(hours=3),hour+timedelta(hours=1)).result(timeout=45)
    events=[e for e in response.data if e.session_id==sid]
    dump(OUT/"billing.json",dict(events=[e.model_dump(mode="json") for e in events],
         gross=sum(e.estimated_cost_usd or 0 for e in events)))
    return events


def export(service):
    rest=tinker.RestClient()
    locate=rest.export_session_trace(service.holder.get_session_id())
    url=locate.result(timeout=60)
    urlretrieve(url,OUT/"session.pftrace")


def refresh(train):
    started=time.monotonic()
    sampler=train.save_weights_and_get_sampling_client(record_stability_info=True).result(timeout=WAIT)
    return sampler,time.monotonic()-started


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--audit-only",action="store_true")
    a=parser.parse_args()
    isolate()
    p=v3()
    standard={c["id"]:c for c in rows()}
    idx=standard|load(DIST/"curriculum/results/new-states.json")|fixtures(standard)
    states=[]
    rejected=[]
    for k in PANEL:
        assert k not in REJECTED
        state=prepare(idx[k],p)
        case,req,_,_=state
        if binary_grade(case,req,case["reviewed_target"],[],True)["binary"]:
            states.append(state)
        else:
            rejected.append(k)
    assert len({s[0]["category"] for s in states})==7
    assert {contexts(len(s[2])) for s in states}=={"around 7K","around 10K","around 20–25K"}
    dump(OUT/"setup.json",dict(model=MODEL,max_output=MAX_OUTPUT,effort=.7,temperature=.7,
                              rank=16,optimizer=ADAM,loss_config=LOSS_CONFIG,
                              rejected=rejected,cases=group_stats(states,[]),cited_documents=BINDINGS,
                              frozen_prompt_sha256=sha256(p.encode()).hexdigest()))
    print("Mini panel",[(s[0]["id"],len(s[2])) for s in states],"rejected",rejected,flush=True)
    if a.audit_only:
        return
    if (OUT/"session.json").exists():
        raise RuntimeError("One authorized Mini session has already launched")
    events=monitor()
    admin=tinker.AdminClient()
    before=admin.get_current_checkpoint_storage_usage().result(timeout=45)
    dump(OUT/"storage-before.json",dict(rate=before.effective_rate_usd_per_gigabyte_month,
                               count=sum(r.checkpoint_count for r in before.data),
                               gb=sum(r.size_gigabytes for r in before.data)))
    service=tinker.ServiceClient(display_name="inkling-mini-free-throughput",
                                   user_metadata={"experiment":"mini-free-throughput"})
    dump(OUT/"session.json",dict(id=service.holder.get_session_id(),started=time.time()))
    from tinker.lib.retry_handler import RetryConfig
    sampler=service.create_sampling_client(base_model=MODEL,
                      retry_config=RetryConfig(max_connections=8,progress_timeout=150),
                      record_stability_info=True).result(timeout=WAIT)
    totals=[]
    phases=[]
    updates=[]
    reason="completed requested free-tier probe"
    try:
        for i,(size,width) in enumerate(CAPACITY_TIERS):
            panel=[s for s in states if s[0]["id"] in SHORTEST] if size==16 else states
            reps=max(1,math.ceil(size/len(panel)))
            # Keep complete groups and use the full panel in each tier.
            result,summary=wave(f"sampling-{size:03}",sampler,panel,reps,width,100000+100*i,events)
            totals+=result
            phases.append(summary)
            dump(OUT/"screen.json",group_stats(states,totals))
            if summary["completed"]<.95*summary["planned"] or summary["rollouts_per_minute"]<MIN_RATE:
                reason="sampling phase did not meet the completion or throughput minimum"
                break
        groups=group_stats(states,totals)
        candidates=[g for g in groups if g["split"]=="development" and 0<g["wins"]<g["draws"]]
        candidates.sort(key=lambda g:(abs(.5-g["wins"]/g["draws"]),g["tokens"]))
        training=[]
        for item in candidates:
            if item["repo"] not in {s[0]["repository"] for s in training}:
                training.append(next(s for s in states if s[0]["id"]==item["id"]))
            if len(training)==4:
                break
        if len(training)<2 or phases[-1]["rollouts_per_minute"]<MIN_RATE or phases[-1]["errors"]:
            reason="too few Mini-specific development states with contrast or insufficient throughput"
            return
        # Never admit another phase if provider already reports paid token usage.
        bills=store_billing(service)
        if any((e.estimated_cost_usd or 0)>0 for e in bills):
            reason="provider reported paid usage for the free-tier session"
            return
        started=time.monotonic()
        train=service.create_lora_training_client(MODEL,rank=16,seed=18371,
                        train_attn=True,train_mlp=True,train_unembed=False).result(timeout=WAIT)
        dump(OUT/"trainer.json",dict(model=MODEL,create_seconds=time.monotonic()-started,
                                     candidates=[s[0]["id"] for s in training]))
        latest=None
        for step in range(1,4):
            active,refresh_seconds=refresh(train)
            r,phase=wave(f"training-{step:02}-rollouts",active,training,8,8,200000+step*100,events)
            if phase["completed"]!=phase["planned"]:
                reason="fresh training rollout phase was incomplete"
                break
            summary=group_stats(training,r)
            entries=[]
            for s in training:
                rr=[row for row in r if row["id"]==s[0]["id"]]
                if not rr:
                    continue
                avg=statistics.mean(row["binary"] for row in rr)
                if 0<avg<1:
                    entries.extend((s,row,row["binary"]-avg) for row in rr)
            if not entries:
                reason="fresh training groups were flat"
                break
            data=[mask_and_datum(s[2],row,adv) for s,row,adv in entries]
            count=sum(len(s[2])+len(row["sampled"])-1 for s,row,_ in entries)
            began=time.monotonic()
            f=train.forward_backward(data,loss_fn="stable_reinforce",loss_fn_config=LOSS_CONFIG).result(timeout=WAIT)
            forward=time.monotonic()-began
            try:
                diag=divergence(entries,f.loss_fn_outputs)
            except (AttributeError,TypeError,ValueError) as e:
                diag={"diagnostic_error":type(e).__name__}
            began=time.monotonic()
            o=train.optim_step(types.AdamParams(**ADAM)).result(timeout=WAIT)
            update=dict(step=step,period=phase,sampler_refresh_seconds=refresh_seconds,
                         trained_rollouts=len(data),tokens=count,forward_seconds=forward,
                         optimizer_seconds=time.monotonic()-began,forward_metrics=f.metrics,
                         optim_metrics=o.metrics,drift=diag,groups=summary,
                         rewards=[{"id":row["id"],"seed":row["seed"],"reward":row["binary"],"advantage":adv}
                                  for _,row,adv in entries])
            updates.append(update)
            dump(OUT/"updates.json",updates)
            print("Mini update",step,"datums",len(entries),"tokens",count,"forward",round(forward,2),flush=True)
        if updates:
            latest,elapsed=refresh(train)
            verify,report=wave("verify-updated-sampler",latest,training,2,4,300000,events)
            dump(OUT/"updated-sampler.json",dict(refresh_seconds=elapsed,wave=report,
                                                 observed_step=updates[-1]["step"]))
    except Exception as e:
        reason=f"{type(e).__name__}: {str(e)[:270]}"
        print(reason,flush=True)
        raise
    finally:
        dump(OUT/"outcome.json",dict(why=reason,steps=len(updates),phases=phases,model=MODEL))
        dump(OUT/"client-queue-events.json",events.items)
        try:
            store_billing(service)
        except Exception as e:
            print("Billing query",type(e).__name__,str(e)[:130],flush=True)
        try:
            export(service)
        except Exception as e:
            print("Trace export",type(e).__name__,str(e)[:130],flush=True)
        after=admin.get_current_checkpoint_storage_usage().result(timeout=45)
        dump(OUT/"storage-after.json",dict(rate=after.effective_rate_usd_per_gigabyte_month,
                              count=sum(r.checkpoint_count for r in after.data),
                              gb=sum(r.size_gigabytes for r in after.data)))


if __name__=="__main__":
    main()
