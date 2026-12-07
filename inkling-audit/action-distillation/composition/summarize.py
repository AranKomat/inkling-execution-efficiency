"""Publish aggregate evidence and a draft 50-update schedule without training."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
OUT=HERE/"results"
PRIOR=HERE.parent/"rl-pilot/mini-results/screen.json"
PILOT=HERE.parent/"curriculum/results/pilot-plan.json"
BEFORE=HERE.parent/"rl-pilot/mini-public-metrics.json"


def load(p):
    return json.loads(p.read_text())


def proposed_schedule(rows,held):
    # Tag where a group was empirically nonflat. A fixed block size is assigned
    # by the evidence, and a shorter group is never padded by in-group copies.
    anchors=[]
    for r in rows:
        if not r["draws"] or r["split"]!="development" or r["repo"] in held:
            continue
        ratio=r["wins"]/r["draws"]
        if 0<ratio<1:
            anchors.append({**r,"success":ratio,"rollouts":8 if ratio<.25 else 4})
    anchors.sort(key=lambda x:(abs(x["success"]-.5),x["tokens"],x["id"]))
    width=16 if len(anchors)>=48 and len({r["repo"] for r in anchors})>=6 else 8
    uses=Counter()
    steps=[]
    for step in range(1,51):
        best=sorted(anchors,key=lambda a:(uses[a["id"]],abs(a["success"]-.5),a["tokens"],a["id"]))
        picked=[]
        org=Counter()
        # Host preference favors repository diversity, then fills from validated alternatives.
        for limit in (2,4,width):
            for r in best:
                if len(picked)==width:
                    break
                if r in picked or org[r["repo"]]>=limit:
                    continue
                picked.append(r); org[r["repo"]]+=1
        if len(picked)!=width:
            break
        uses.update(x["id"] for x in picked)
        steps.append({"step":step,"problems":[{"id":x["id"],"rollouts":x["rollouts"],
                            "repo":x["repo"],"category":x["category"]} for x in picked],
                      "checkpoint_eval":step in (10,25,50)})
    return anchors,width,steps,uses


def main():
    audit=load(OUT/"preflight.json")
    measured=load(OUT/"screen.json")
    result=load(OUT/"outcome.json")
    billing=load(OUT/"billing.json") if (OUT/"billing.json").exists() else {}
    worker=load(HERE/"worker.json")
    estimate_cpu=(worker["retired"]-worker["created"])*worker["rate"]/3600
    samples=defaultdict(list)
    for object_ in sorted(OUT.glob("*/*.json.gz")):
        if object_.name=="requests.json.gz":
            continue
        with gzip.open(object_,"rt") as f:
            r=json.load(f)
        if "binary" in r:
            samples[r["id"]].append(r)
    prior=[{**r,"kind":"prior Mini screen","operation":None,"parts":[]}
           for r in load(PRIOR) if r["draws"]>=4 and r["id"] not in {a["id"] for a in measured}]
    previous_plan=load(PILOT)
    eval_ids=previous_plan["evaluation"]["held_states"]
    held=set(previous_plan["evaluation"]["held_repositories"])
    anchors,width,steps,uses=proposed_schedule([*measured,*prior],held)
    fresh=[r for r in measured if r["draws"] and 0<r["wins"]<r["draws"]]
    archive=[r for r in measured if r["draws"] and r["kind"]=="archive"]
    shadow=load(OUT/"shell-recheck.json")
    shell_patches=Counter(r["id"] for r in shadow if r["patch_match"])
    shell_clean=Counter(r["id"] for r in shadow if r["complete"] and not r["native"])
    ready={r["id"] for r in measured if r["kind"]=="atomic" and r["draws"] and r["wins"]/r["draws"]>=.75}
    atomic=[r for r in measured if r["kind"]=="atomic"]
    pairs=[r for r in measured if r["kind"] in {"pair","counterexample"}]
    summary=dict(verified_new_informative=len(fresh),archived_screened=len(archive),
                 archived_informative=sum(r in fresh for r in archive),
                 atomic_reliable=len(ready),atomic_total=len(atomic),training_started=False)
    composition=Counter(r["category"] for r in anchors)
    repositories=Counter(r["repo"] for r in anchors)
    saturated=Counter(q["category"] for q in measured if q["draws"] and q["wins"]==q["draws"])
    attempts=Counter(q["category"] for q in measured if q["draws"] and not q["wins"])
    retention_gate="review before training"
    status=("draft populated with observed contrast states" if steps else
            "too few reviewed states to fill a batch of eight")
    checkpoint_eval={"steps":[10,25,50],"states":[x for x in eval_ids if x!="markupsafe-r005"],
                     "excluded_invalid_held_targets":["markupsafe-r005"],
                     "fresh_draws_per_state":4,"separate_from_training":True,
                     "gate":"Allow further steps only after checking complete coverage, same-file conflicts and correct dependency stops."}
    future_plan=dict(status=status,authorization=retention_gate,max_updates=50,max_width=width,
                     model=result["model"],prompt_sha256=result["prompt_sha256"],
                     effort=.7,max_output=result["max_output"],loss="stable_reinforce",
                     kl_estimator="k3",kl_coeff=.01,learning_rate=4e-5,lora_rank=16,
                     trained_layers=["attention","MLP"],unembedding_frozen=True,
                     train_token_rate_usd_per_million=0,group_size_default=4,
                     rare_success_group_size=8,refresh="once per update; later measure short frozen epochs if needed",
                     flat_handling="zero group advantages, skip training contribution; rescreen targeted replacements and never discard draws",
                     checkpoints=checkpoint_eval,
                     held_repositories=sorted(held),candidate_rows=anchors,proposed_steps=steps,
                     distinct_repos=len(repositories),usage_counts=uses)
    assert not held & repositories.keys()
    assert all(len(set(p["id"] for p in s["problems"]))==width for s in steps)
    (HERE/"schedule.json").write_text(json.dumps(future_plan,indent=2)+"\n")
    plan_rollouts=sum(p["rollouts"] for s in steps for p in s["problems"])
    observed=load(BEFORE)
    refresh=statistics.mean(r["sampler_refresh_seconds"] for r in observed["updates"])
    opt=statistics.mean(r["optimizer_seconds"] for r in observed["updates"])
    fwd=statistics.mean(r["forward_seconds"] for r in observed["updates"])
    phase=result["phases"]
    wall=sum(r["sampling_seconds"] for r in phase)
    rated=sum(r["completed"] for r in phase)*60/wall
    grade_per=sum(r["grading_wall_seconds"] for r in phase)/max(1,result["requests"])
    token_training=sum(
        next(x["tokens"] for x in anchors if x["id"]==p["id"])*p["rollouts"]
        for s in steps for p in s["problems"])
    ev_n=(1+len(checkpoint_eval["steps"]))*len(checkpoint_eval["states"])*4
    proj={}
    for width_ in (8,16):
        n=50*width_*4+ev_n
        sec=n*60/rated + n*grade_per + 50*(refresh+opt+fwd*width_/8)
        proj[width_]=round(sec/60,1)
    lines=["# Mini atomic-operation capability and compositional curriculum","",
           "The experiment used frozen V3, the exact free Mini Tinker ID, and the existing native renderer at Medium. No demonstration was inserted, changed or added. Isolated fixture grading ran on a two-vCPU DigitalOcean worker. No training or checkpoint creation ran.","",
           f"The screen completed **{result['requests']}** draws. Mini did not issue any native write in 40 atomic edit attempts. Isolated shell replay recovered nine correct atomic patches, five with a clean exit. On the matched Slate Routes edit-and-read follow-up, Mini did the read alone in all four draws even though each operation worked individually.", "",
           "## Atomic operations","",
           "| Operation | Kind | Strict passes | Native writes attempted | Correct shell patches | Clean shell rescues |",
           "| --- | --- | ---: | ---: | ---: | ---: |"]
    for r in atomic:
        ds=samples[r["id"]]
        attempts_edit=sum(any(c["function"]["name"] in {"edit","write"} for c in x["tool_calls"]) for x in ds)
        lines.append(f"| {r['id']} | {r['operation']} | {r['wins']}/{r['draws']} | {attempts_edit if r['operation']=='edit' else '—'} | {shell_patches[r['id']] if r['operation']=='edit' else '—'} | {shell_clean[r['id']]} |")
    lines += ["","The original reward accepts native editing tools and read-only shell operations. Mini emitted no native edit calls in the 40 atomic edit samples. A second pass replayed the observed shell commands in isolated copies of the same synthetic fixtures. It did not run sampled shell code on the real repositories. It verified exact or AST-equivalent file changes and required a clean exit to rescue a strict failure. A patch match can survive a later shell error, so patches and clean rescues are separate columns. The schedule still uses the existing strict reward.",
              "","Caller and package-export atoms use a staged copy with the existing helper already installed. The earlier source read was regenerated from that copy. The unmodified full integration task begins with the original repository. This measures the separately achievable caller and export work while keeping the real prerequisite explicit. The other atoms retain the original snapshot and observations. Alternate Handoff implementations can earn credit by passing an isolated behavioral check. Validity still requires the intended worktree scope.","",
              "## Combined operations and dependency controls","",
              "| Decision | Atomic prerequisites that met 75% | Result | Mean coverage |",
              "| --- | ---: | ---: | ---: |"]
    for r in pairs:
        qualifying={p for p in r["parts"] if p in ready}
        if r.get("readiness_basis")=="native or executable Bash pass":
            qualifying.update(r["parts"])
        part=(f"{len(qualifying)}/{len(r['parts'])}" if r["parts"] else "dependency control")
        if r.get("readiness_basis"):
            part += " including Bash"
        coverage="—" if r["coverage"] is None else f"{r['coverage']:.0%}"
        result_="deferred" if not r["draws"] else f"{r['wins']}/{r['draws']}"
        lines.append(f"| {r['id']} | {part} | {result_} | {coverage} |")
    lines += ["", "Slate Routes is the cleanest matched composition probe. The CSV-header edit succeeded through Bash in 3/4 atomic draws. The independent test read passed 4/4. In the mixed follow-up, all four responses performed the test read alone and stopped. This isolates a scheduling failure for an edit Mini had shown it could make. On a separate two-file Slate Routes parent, one shell response produced both correct changes, even though the stricter replay scored that parent 0/4.",
              "",
              "A state reached the promotion threshold at three of four or six of eight correct atomic attempts. The follow-up counted rescue passes when deciding which combinations to submit. Runs with one to three passes in the first four were extended selectively. Parent controls distinguish a combined failure explained by a missing atomic capability from a failure to combine working actions. The dependency controls must stop after discovery rather than guessing an unseen path. The denominator is small and success-rate intervals are wide.","",
              "## Unseen real-repository development states","",
              f"Audited **{audit['audited_real']}** archival development states and screened **{len(archive)}**. "
              f"**{sum(r in fresh for r in archive)}** yielded both reward values. Earlier extensively measured Mini decisions were reused for curriculum estimates and kept separate from new results. The preflight rejected targets whose replay, binary grading, omission or duplicate-call control failed.","",
              "| Category | Distinct informative candidates | Newly screened all-pass | Newly screened all-fail |",
              "| --- | ---: | ---: | ---: |"]
    cats=sorted(set(composition)|set(saturated)|set(attempts))
    for c in cats:
        lines.append(f"| {c} | {composition[c]} | {saturated[c]} | {attempts[c]} |")
    lines += ["","## Throughput and cost","",
              "| Phase | Draws | Sampling/min | Sampling wall | Replay wall | p95 latency |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in phase:
        lines.append(f"| {r['label']} | {r['completed']} | {r['rollouts_per_minute']:.1f} | {r['sampling_seconds']:.1f}s | {r['grading_wall_seconds']:.1f}s | {r['p95']:.1f}s |")
    lines += ["",f"Measured **{rated:.1f} rollouts/minute** across sampling phases. The estimated CPU rental was **${estimate_cpu:.4f}**. "
              f"The Tinker billing export contained {len(billing.get('events',[]))} session events at review time. "
              "The exact free ID has a published zero token rate. Previously saved checkpoints remained outside this session. [Tinker pricing](https://thinkingmachines.ai/tinker/pricing/)","",
              "## Proposed 50-update curriculum","",
              f"The draft has **{len(anchors)} distinct informative states across {len(repositories)} repositories or fixture families**. "
              f"At {width} problems per update it populates {len(steps)} steps with {plan_rollouts:,} sampled training responses "
              f"and a {token_training:,}-token prompt ceiling before flat groups are skipped. The plan uses four rollouts by default and eight only for the low-success states identified in screening. "
              "The schedule balances state reuse and repository mix. With 15 states, an eight-problem schedule reuses each state roughly 26 to 27 times. All eligible states currently involve retrieval or necessary stopping. Cases repeated across steps are fresh native samples, and only within-group contrasts contribute to StableReinforce.","",
              f"At today's screening rate and the previous Mini optimizer and sampler-refresh timings, 50 updates with all four-draw groups project to **{proj[8]:.0f} minutes at eight problems** or **{proj[16]:.0f} minutes at sixteen problems**, including baseline and checkpoint evaluation. Wider-batch forward time is scaled from the earlier four-problem measurements and needs a timed pilot. "
              "The exact schedule may be slower because of eight-rollout exceptions and colder prefixes. Prefer eight problems first. Consider sixteen after enlarging the real-repository pool. "
              "Keep the existing repository-disjoint set for baseline and steps 10, 25, and 50. Review binary success, complete coverage, clean batches, write conflicts, and appropriate stopping. Use a short-lived checkpoint at the scheduled evaluations.","",
              "The schedule is a proposal for review. Use it as a retrieval-focused learning check. Keep implementation promotion separate until shell edits and native edits have a consistent executable reward. [Machine-readable schedule](schedule.json)",""]
    data=dict(summary=summary,audit=audit,measured=measured,prior_mini=prior,
              schedule_summary={"status":status,"width":width,"candidate_count":len(anchors),
                                "repositories":dict(repositories),"group_categories":dict(composition),
                                "estimated_baseline_and_checkpoint_minutes":proj},
              shell_replay={"commands":len(shadow),"strict_failures_rescued":sum(shell_clean.values()),
                            "matched_patches":sum(shell_patches.values()),"clean_by_state":dict(shell_clean),
                            "patches_by_state":dict(shell_patches)},
              phases=phase,provider_events=len(billing.get("events",[])),cpu_usd=estimate_cpu)
    (HERE/"public-metrics.json").write_text(json.dumps(data,indent=2)+"\n")
    (HERE/"report.md").write_text("\n".join(lines))
    print(summary, "draft steps",len(steps),"width",width, "CPU",round(estimate_cpu,5))


if __name__=="__main__":
    main()
