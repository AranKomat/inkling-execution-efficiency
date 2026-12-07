"""Produce a shareable Mini report from aggregate local measurements."""
from pathlib import Path
import json
import math
import statistics

HERE=Path(__file__).resolve().parent
OUT=HERE/"mini-results"


def optional(name,default):
    p=OUT/name
    return json.loads(p.read_text()) if p.exists() else default


def h(seconds):
    return f"{seconds/3600:.2f} h"


def n(a):
    return "—" if a is None else f"{a:.2f}"


def main():
    setup=optional("setup.json",{})
    result=optional("outcome.json",{"why":"No completed session record","steps":0,"phases":[]})
    phases=[p for p in result["phases"] if p["completed"]]
    screen=optional("screen.json",[])
    updates=optional("updates.json",[])
    refreshed=optional("updated-sampler.json",{})
    before=optional("storage-before.json",{})
    after=optional("storage-after.json",{})
    billing=optional("billing.json",{"events":[],"gross":None})
    trace=optional("trace-summary.json",{})
    matched=optional("matched-group-sizes.json",[])
    worker=json.loads((HERE/"mini-worker.json").read_text())
    rented=(worker.get("retired",worker["created"])-worker["created"])*worker["rate"]/3600
    complete=sum(x["completed"] for x in phases)
    training_rollouts=sum(u["period"]["completed"] for u in updates)
    forwards=sum(u["forward_seconds"] for u in updates)
    train_tokens=sum(u["tokens"] for u in updates)
    rows=[
        "# Inkling 2 Mini free-tier throughput and RL feasibility",
        "",
        f"**{complete} completed screening rollouts and {len(updates)} optimizer updates.**",
        "",
        "This experiment used the exact free ID **thinkingmachines/Inkling-2-Mini:peft:65536:free** throughout, with one Tinker session. It used Medium effort, frozen V3, the native Inkling2 renderer, a 2,304-token output ceiling, and the existing binary replay grader. There was no paid-model fallback. Grading used a two-vCPU DigitalOcean worker, separately from timed model generation. Small checkpoints were preserved. [Tinker pricing](https://thinkingmachines.ai/tinker/pricing/) · [Session metrics](https://tinker-docs.thinkingmachines.ai/tinker/session-metrics/) · [Checkpoint storage pricing](https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/)",
        "",
        "## Sampling throughput",
        "",
        "| Stage | Completed | Concurrent requests | Rollouts/min | Prompt tokens | Cached | Uncached | Output tok/s | p50 / p95 / p99 seconds | Exact unique suffixes | Replay elapsed |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |",
    ]
    for x in phases:
        rows.append(f"| {x['label']} | {x['completed']}/{x['planned']} | {x['concurrency']} | {x['rollouts_per_minute']:.1f} | {x['prompt_tokens']:,} | {x['cache_tokens']:,} | {x['uncached_tokens']:,} | {x['output_per_wall_second']:.1f} | {n(x['p50'])} / {n(x['p95'])} / {n(x['p99'])} | {x['unique_sequences']} | {x['grading_wall_seconds']:.1f}s |")
    rows += ["","The latency columns measure SDK submission to completed response. They include model service, network transit and provider waiting. Admission wait in the aggregate JSON is the delay in the local concurrency queue. It is separate from per-request latency. Output speed is aggregate over the sampling stage. Replay time is measured independently. Stages reused the same prefixes, which warmed the cache. A larger curriculum will have colder prefixes.",""]
    if trace:
        rows += ["The provider trace was exported and inspected. It reports session-wide server spans and counters separately from the client measurements. The server rate-limit counter was zero at all 157 recorded points. The trace included placeholder in-flight spans and omitted separate provider queue timing, so it cannot reliably split queue time from executing time. An overly broad local log pattern was excluded from rate-limit counts. The client scheduler enforced concurrency independently.",""]
    rows += ["| Context cohort in last completed stage | Draws | Actual prefix range | Median / p95 seconds |",
             "| --- | ---: | ---: | --- |"]
    for k,v in (phases[-1]["context_buckets"] if phases else {}).items():
        rows.append(f"| {k} | {v['n']} | {v['prompt_min']:,}–{v['prompt_max']:,} | {n(v['median_seconds'])} / {n(v['p95_seconds'])} |")
    rows += ["","## Binary-reward variation","",
             "| Decision | Skill | Split | Prefix | Passes | Unique suffixes | Informative groups of four | Informative groups of eight |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for x in screen:
        rows.append(f"| {x['id']} | {x['category']} | {x['split']} | {x['tokens']:,} | {x['wins']}/{x['draws']} | {x['unique']} | {x['four']['informative']}/{x['four']['groups']} | {x['eight']['informative']}/{x['eight']['groups']} |")
    f_g=sum(x["four"]["groups"] for x in screen if x["split"]=="development")
    e_g=sum(x["eight"]["groups"] for x in screen if x["split"]=="development")
    f_ok=sum(x["four"]["informative"] for x in screen if x["split"]=="development")
    e_ok=sum(x["eight"]["informative"] for x in screen if x["split"]=="development")
    rows += ["",f"In the development split, {f_ok}/{f_g} disjoint four-draw groups and {e_ok}/{e_g} eight-draw groups had both a pass and a failure. Four-draw groups offer more contexts per rollout budget and can miss rare passes. These descriptive counts come from repeated sampled states and reuse the same underlying draws for the two group sizes. Keep four for states with reliable contrast and use eight selectively for lower-probability skills. Held-out states were profiled only for throughput and grading.",""]
    if matched:
        matched.sort(key=lambda d:d["group"])
        f,e=matched
        rows += [f"On the same {e['groups']*8} underlying development draws, paired four-draw blocks yielded {f['informative']}/{f['groups']} informative groups versus {e['informative']}/{e['groups']} for eight draws. This supports screening with four, then admitting only states with Mini-specific contrast. The measured training path used eight; four has not yet been tested for updates.", ""]
    rows += ["## Disposable training","",
             "| Update | Rollouts | Informative groups | Trained tokens | Forward/backward | Training tok/s | Optimizer | Sampler refresh |",
             "| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for v in updates:
        inform=sum(0<g["wins"]<g["draws"] for g in v["groups"])
        rows.append(f"| {v['step']} | {v['period']['completed']} | {inform}/{len(v['groups'])} | {v['tokens']:,} | {v['forward_seconds']:.1f}s | {v['tokens']/v['forward_seconds']:,.0f} | {v['optimizer_seconds']:.2f}s | {v['sampler_refresh_seconds']:.1f}s |")
    if refreshed:
        x=refreshed["wave"]
        rows += ["",f"A fresh ephemeral sampler at step {refreshed['observed_step']} produced **{x['completed']}/{x['planned']}** verification responses, with {x['wins']} of them passing the binary grader. This checks compatibility of the updated sampler. It is a small functionality probe."]
    rows += ["","No durable training-state or sampler checkpoint was requested. Awaits, retries, and sampling from the updated snapshot were limited to the same session. The software and raw replay artifacts were kept separately.",""]
    rows += ["## Cost and projection","",
             f"The dedicated worker cost approximately **${rented:.4f}** at its hourly rate. Storage before and after was measured for the whole organization because old Small checkpoints can expire independently. "
             + (f"It reported {before.get('count')} checkpoints before and {after.get('count')} afterward. " if before and after else "")
             + "Any organization-wide storage change should be kept separate from this probe.",
             "",f"The provider billing export contained {len(billing['events'])} events attributed to the session. "+
             (f"Their estimated gross was **${billing['gross']:.4f}**. " if billing['events'] else
              "It had no settled session events at the time of export. ")
             +"The exact free ID has a published zero token rate for training and sampling. The invoice may lag this report.",""]
    late=phases[-1] if phases else None
    storage_rate=before.get("rate",0)
    # Small's saved pair sizes are an upper planning placeholder when Mini never writes a durable checkpoint.
    conservative_storage=3*33.33*.10*2/30 if storage_rate else 0
    estimates=[]
    if late and updates:
        rps=late["completed"]/late["sampling_seconds"]
        grade_per=late["grading_wall_seconds"]/late["completed"]
        refresh=statistics.mean(x["sampler_refresh_seconds"] for x in updates)
        opt=statistics.mean(x["optimizer_seconds"] for x in updates)
        fb_per_rollout=forwards/max(1,training_rollouts)
        e_rollouts=128*2
        rows += ["| Updates × rollouts/group | Training rollouts | Sampling | Replay | Forward/backward | Optimizer + refresh | Evaluation | CPU upper estimate |",
                 "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for steps,g in ((25,8),(50,8),(100,8),(50,4)):
            roll=steps*4*g
            s=roll/rps
            grade=roll*grade_per
            f=roll*fb_per_rollout
            o=steps*(refresh+opt)
            e=e_rollouts*(1/rps+grade_per)
            cost=(s+grade+f+o+e)*worker["rate"]/3600
            estimates.append(dict(updates=steps,group=g,rollouts=roll,sampling_seconds=s,replay_seconds=grade,
               forward_seconds=f,optimizer_and_refresh_seconds=o,evaluation_seconds=e,cpu_usd=cost))
            rows.append(f"| {steps} × {g} | {roll:,} | {h(s)} | {h(grade)} | {h(f)} | {h(o)} | {h(e)} | ${cost:.2f} |")
        rows += ["",
            "These serial projections use the largest completed sampling stage and measured free-training phases. They include 256 evaluation draws. They extrapolate the observed mix of informative and flat groups. Requiring a fixed number of successful optimizer updates could require more attempted groups. Four-rollout estimates assume roughly linear forward compute per sampled rollout, which has not been measured.",
            "",f"For durable checkpoints at steps 10, 25 and 50, a two-day TTL would cost up to about **${conservative_storage:.2f}** using the larger Small checkpoint-pair size of 33.33 GB as a planning placeholder. The Mini durable checkpoint size was not measured in this disposable run. With measured Mini size B GB per pair, three two-day saves cost 3 × B × $0.10 × 2/30. Existing paid storage remains a separate account cost.",""]
    rows += ["## Interpretation","",
             "Mini free can support a 50–100-update throughput experiment at the measured rates. Reward coverage is the constraint. Only four development states showed contrast, and the tested multi-file, same-file and mixed implementation states produced zero binary successes. The Pluggy command-composition state was already flat at 14/14. A longer schedule on the current panel would mostly train retrieval and stopping. Hold the proposed larger training run until Mini-specific screening finds implementation positives.", "",
             "The earlier native Mini diagnostics showed the same pattern. One of eight Click independent-retrieval responses fully covered the target, while the two tabulate multi-file states and the Tomli-W consolidation state produced no full-coverage responses in eight draws each. Those cases used the earlier coverage grader and are kept out of the new binary aggregates.", "",
             "Prefer adding repository-disjoint implementation variants with intermediate difficulty, plus closely matched DAG counterexamples that require a new observation. Sample easy retrieval and commanded composition across more repositories. Keep same-file conflicts and validity gates visible when testing reward changes. Backend throughput and local rewards do not establish downstream agent efficiency.",""]
    def sanitize_phase(phase):
        return {k:v for k,v in phase.items() if k!="client_signal_count"}
    result["phases"]=[sanitize_phase(x) for x in result["phases"]]
    for update in updates:
        update["period"]=sanitize_phase(update["period"])
    if refreshed:
        refreshed["wave"]=sanitize_phase(refreshed["wave"])
    data=dict(setup=setup,outcome=result,screen=screen,updates=updates,updated_sampler=refreshed,
              server_trace=trace,matched_group_sizes=matched,storage_before=before,storage_after=after,
              billing=dict(event_count=len(billing["events"]),estimated_gross=billing["gross"]),
              worker_estimated_usd=rented,projections=estimates)
    (HERE/"mini-report.md").write_text("\n".join(rows))
    (HERE/"mini-public-metrics.json").write_text(json.dumps(data,indent=2)+"\n")
    print(complete,len(updates),round(rented,5))


if __name__=="__main__":
    main()
