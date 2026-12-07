"""Create a shareable report from the local binary RL run without opening credentials."""
from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import statistics

HERE = Path(__file__).resolve().parent
OUT = HERE / "binary-results"


def load(p):
    return json.loads(p.read_text())


def read_phase(name):
    rows=[]
    for p in sorted((OUT/name).glob("*.json.gz")):
        if p.name == "requests.json.gz":
            continue
        with gzip.open(p,"rt") as f:
            row=json.load(f)
        if "binary" in row:
            rows.append(row)
    return rows


def cross(before, after):
    b={(r["id"],r["seed"]):r for r in before}
    a={(r["id"],r["seed"]):r for r in after}
    return [(b[k],a[k]) for k in sorted(b.keys() & a.keys())]


def fmt(rows):
    if not rows:
        return "—"
    return f"{sum(r['binary'] for r in rows)}/{len(rows)}"


def main():
    record=load(OUT/"prepared.json")
    run=load(OUT/"run.json") if (OUT/"run.json").exists() else {}
    outcome=load(OUT/"outcome.json") if (OUT/"outcome.json").exists() else {}
    ledger=load(OUT/"ledger.json") if (OUT/"ledger.json").exists() else {}
    billing=load(OUT/"billing.json") if (OUT/"billing.json").exists() else {}
    worker=load(HERE/("paid-worker.json" if (HERE/"paid-worker.json").exists() else "binary-worker.json"))
    audits=load(OUT/"validator-audit.json")
    failed=[r["id"] for r in audits["rows"] if not r["gold"]["binary"] or any(r["omission_passes"])]
    pre=read_phase("epoch-01-rollouts")
    first_stats=load(OUT/"epoch-01-groups.json") if (OUT/"epoch-01-groups.json").exists() else []
    attempted=[load(p) for p in sorted(OUT.glob("attempt-*.json"))]
    updates=[a for a in attempted if a["optimizer_steps"]]
    n=outcome.get("step",len(updates))
    train_ids=set(outcome.get("trained_state_ids",[]))
    later_train=read_phase(f"final-{n:02}-train")
    later_held=read_phase(f"final-{n:02}-held-dev")
    baseline=read_phase("baseline-held-dev")
    matched_train=cross([r for r in pre if r["id"] in train_ids],later_train)
    matched_other_train=cross([r for r in pre if r["id"] not in train_ids],later_train)
    fixture_ids={r["id"] for r in baseline if r["repository"].startswith("fixture-")}
    fixed_dev={r["id"] for r in baseline if r["split"]=="development" and r["id"] not in fixture_ids}
    matched_held=cross([r for r in baseline if r["split"]=="held-out"],later_held)
    matched_dev=cross([r for r in baseline if r["id"] in fixed_dev],later_held)
    matched_fixture=cross([r for r in baseline if r["id"] in fixture_ids],later_held)
    rows=[("Actually trained",matched_train),("Scheduled, never updated",matched_other_train),
          ("Repository-disjoint held-out",matched_held),("Development validation",matched_dev),
          ("Unseen Preview Store fixture",matched_fixture)]
    categories=sorted({b["category"] for _,pairs in rows for b,_ in pairs})
    metrics=["binary","coverage","native_multi","single_call_composition","appropriate_stop",
             "premature_continue","invalid","conflicts","redundant","uncredited","reasoning_tokens",
             "action_tokens","truncated"]
    meter=sum(x.get("actual",x["maximum"]) for x in ledger.values())
    actual_inference=sum(x.get("actual",0) for key,x in ledger.items()
                         if not key.startswith(("train-update","storage-")))
    reserved_storage=sum(x.get("actual",x["maximum"]) for key,x in ledger.items()
                         if key.startswith("storage-"))
    prior=record.get("prior_screening_preflight_in_cap",0)
    inventory=load(OUT/"checkpoint-inventory.json") if (OUT/"checkpoint-inventory.json").exists() else {}
    storage_checkpoints=inventory.get("checkpoints",[])
    size_gb=sum((c["size_bytes"] or 0)/1e9 for c in storage_checkpoints)
    actual_training=sum(x["maximum"] for key,x in ledger.items() if key.startswith("train-update"))
    est_10_rate_card=(record["first_wave_cold_usd"]*10/3+record["matched_eval_cold_usd"]+
                      record["infra_storage_reserve"])
    est_8_rate_card=(record["first_wave_cold_usd"]*8/3+record["matched_eval_cold_usd"]+
                     record["infra_storage_reserve"])
    final_time=worker.get("retired",worker["created"])
    infra=(final_time-worker["created"])*worker["rate"]/3600
    quality=record["loss_config"]
    lines=[
        "# Inkling binary execution-efficiency RL pilot",
        "",
        f"**Optimizer updates completed: {n}.** {outcome.get('why','The run stopped before producing a complete outcome record.').rstrip('.')}.",
        "",
        "The approved objective was approximately eight to ten updates within $12. Evaluation was reserved before admitting training. The same 12 scheduled states were reused across frozen-sampler waves, with fresh independent native samples at each wave.",
        "",
        "## Configuration and preflight",
        "",
        f"Inkling 2 Small 64K, native Inkling2 rendering with Medium effort 0.7 and frozen V3. Rank-16 LoRA trained attention and MLP with unembedding frozen. AdamW used learning rate 4e-5, betas 0.9 and 0.95, epsilon 1e-8, weight decay 0 and global gradient clip 1.0. StableReinforce used {quality['kl_estimator']} with KL coefficient {quality['kl_coeff']}. Each group had eight independent draws at temperature 0.7 and a {record['max_output']:,}-token output cap. Each update scheduled four states. Causal alignment kept history at zero advantage and training used recorded sampled targets and native provenance spans.",
        "",
        f"The target audit reviewed {len(audits['rows'])} states. It excluded {', '.join(failed) if failed else 'no states'} from evaluation because the target or an omission control failed. The two Slate Routes full-coverage responses included additional out-of-scope reads. Removing those reads preserved the required observations and produced passing responses. Both excluded curriculum states from the historical file-path audit stayed out.",
        "",
        "| Native preflight state | Reward-1 draws | Draws | Unique suffixes |",
        "| --- | ---: | ---: | ---: |",
    ]
    lines += [f"| {g['id']} | {sum(g['rewards'])} | {len(g['rewards'])} | {g['unique_suffixes']} |" for g in first_stats]
    if pre:
        lines += ["",f"The first native preflight retained {len(pre)} samples, with {sum(r['truncated'] for r in pre)} truncated and {sum(bool(r['parse_error']) for r in pre)} with decoding errors. It found {sum(g['variance']>0 for g in first_stats)} informative groups."]
    if first_stats:
        lookup={g["id"]:sum(g["rewards"]) for g in first_stats}
        retrieval=sum(g["variance"]>0 and g["category"] in
                      {"independent-retrieval","heterogeneous-retrieval","command-composition"}
                      for g in first_stats)
        lines += ["",f"{retrieval} retrieval or composition states had nonflat rewards. "
                  f"The small same-file Handoff Clock fixture passed {lookup['fixture-handoff-clock-help-format']}/8. "
                  f"Slate Routes multi-file editing passed {lookup['fixture-slate-routes-cli-help-and-csv-header']}/8 "
                  f"and mixed editing/retrieval passed {lookup['fixture-slate-routes-zone-help-and-test-read']}/8. "
                  "The first is a useful native contrast, while the latter two would be flat in this preflight. "
                  "Some distinct seeds returned identical suffixes. All responses remained in the dataset."]
    wave_files=sorted(OUT.glob("epoch-*-groups.json"))
    lines += ["", "## Training", "",
              "| Wave | Binary passes | Informative groups | Groups sampled |", "| ---: | ---: | ---: | ---: |"]
    for i,file in enumerate(wave_files,1):
        wave=load(file)
        wins=sum(sum(g["rewards"]) for g in wave)
        draws=sum(len(g["rewards"]) for g in wave)
        lines.append(f"| {i} | {wins}/{draws} | {sum(g['variance']>0 for g in wave)} | {len(wave)} |")
    lines += ["", "| Update | Wave | Informative groups | Trained rollouts | Training tokens | Unclipped gradient L2 | Mean k3 KL |",
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    public_updates=[]
    for a in updates:
        grad=next((v for k,v in a.get("optimizer",{}).items() if ("grad" in k and ("norm" in k or "l2" in k))),None)
        kl=a.get("divergence",{}).get("k3_kl")
        lines.append(f"| {a['step']} | {a['epoch']} | {a['informative']}/4 | {a['datums']} | {a.get('training_tokens',0):,} | {round(grad,3) if grad is not None else '—'} | {format(kl,'.5g') if kl is not None else '—'} |")
        public_updates.append(a)
    training_state=("Each completed update saved a training-state and sampler checkpoint. The raw artifacts retain reward vectors, mean-centered advantages, token usage, and provider metrics."
                    if updates else "The provider rejected training-client creation, so no weights changed and no new checkpoints were saved. The base-only preflight cannot establish that the backend accepts a StableReinforce training request.")
    lines += ["", training_state, "",
              "## Matched evaluation", "", "| Cohort | Baseline | Final | Gained passes | Lost passes |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for name,pairs in rows:
        lines.append(f"| {name} | {fmt([b for b,_ in pairs])} | {fmt([a for _,a in pairs])} | "
                     f"{sum(a['binary']>b['binary'] for b,a in pairs)} | {sum(a['binary']<b['binary'] for b,a in pairs)} |")
    lines += ["","| Unseen decision category | Baseline | Final | Coverage baseline → final |",
              "| --- | ---: | ---: | ---: |"]
    for cat in categories:
        pairs=[(b,a) for b,a in matched_dev+matched_held+matched_fixture if b["category"]==cat]
        if pairs:
            cb,ca=[statistics.mean(pair[i]["coverage"] for pair in pairs) for i in (0,1)]
            lines.append(f"| {cat} | {fmt([b for b,_ in pairs])} | {fmt([a for _,a in pairs])} | {cb:.1%} → {ca:.1%} |")
    with (HERE/"binary-evaluation-summary.csv").open("w",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(["cohort","state","repository","category","seed","condition"]+metrics)
        for name,pairs in rows:
            for b,a in pairs:
                for condition,record_ in [("baseline",b),("final",a)]:
                    w.writerow([name,record_["id"],record_["repository"],record_["category"],
                                record_["seed"],condition]+[record_.get(k,0) for k in metrics])
    changes=[(b,a) for b,a in matched_held+matched_dev+matched_train if b["binary"]!=a["binary"]]
    lines += ["","| Outcome per final response | Held-out baseline | Held-out final |",
              "| --- | ---: | ---: |"]
    if matched_held:
        for metric in metrics:
            vals=[statistics.mean(p[i].get(metric,0) for p in matched_held) for i in (0,1)]
            lines.append(f"| {metric.replace('_',' ')} | {vals[0]:.3f} | {vals[1]:.3f} |")
    lines += ["","### Representative changes",""]
    for gain in (True,False):
        candidates=[(b,a) for b,a in changes if (a["binary"]>b["binary"])==gain]
        for b,a in candidates[:3]:
            def shape(row):
                return ", ".join(f"{c['name']} ({c['label']})" for c in row["calls"]) or "no tool calls"
            lines.append(f"- **{b['id']}** · {('gain' if gain else 'regression')}. Baseline used {shape(b)}. "
                         f"Final used {shape(a)}. Coverage changed from {b['coverage']:.0%} to {a['coverage']:.0%}.")
    if not changes:
        lines.append("There are no matched pass-to-fail or fail-to-pass pairs in the available records.")
    events=len(billing.get("events",[]))
    gross=billing.get("gross_provider_estimate") if events else None
    lines += ["","## Expenditure","",
              f"Recorded rate-card estimate and unresolved reservations total **${meter:.4f}** for this run, plus **${infra:.4f}** for estimated DigitalOcean runtime and **${prior:.4f}** for the preceding base-only preflight. Sampling accounts for ${actual_inference:.4f}, training accounts for ${actual_training:.4f}, and up to ${reserved_storage:.4f} is reserved for the new checkpoints. Legacy checkpoint storage is outside the incremental pilot accounting.",
              f"The in-window billing response contained {events} session events"+(f" totaling ${gross:.4f} in estimated gross usage." if gross is not None else ".")
              +" Provider billing can lag and is separate from a settled invoice.","",
              "Scheduled training states, real held-out states and fixture variants remain separate. Small per-state sample counts make isolated gains exploratory. The public snapshot omits raw provider payloads, session identifiers, checkpoint paths, and credentials.", ""]
    (HERE/"binary-report.md").write_text("\n".join(lines))
    if not updates and "HTTP 402" in outcome.get("why",""):
        lines += ["## Storage blocker and next decision","",
                  f"Tinker reported a zero effective storage rate and 124.16 GB across eight existing checkpoint objects. The free-plan creation limit is 100 GB or 100 checkpoints. Creating a training client returned HTTP 402. Existing checkpoints were preserved and the account storage plan was kept unchanged.",
                  f"The published paid rate of $0.10 per GB-month would apply to the entire stored inventory. At the provider's reported size this is about $12.42 per month for the existing objects alone. The cold-cache native projection is about ${est_8_rate_card:.2f} for eight updates and ${est_10_rate_card:.2f} for ten before paid storage and actual reward filtering. The ledger admits only waves that leave room for the final matched evaluation. [Tinker checkpoint storage](https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/) · [Tinker model rates](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/)",
                  "After resolving storage access, collect fresh native rollouts in the training session. Provenance in this base-only preflight belongs to a separate session. These results diagnose base-policy exploration and cannot be used to update the new learner.",""]
        (HERE/"binary-report.md").write_text("\n".join(lines))
    if updates:
        lines += [f"Tinker listed {len(storage_checkpoints)} saved artifacts totaling {size_gb:.2f} decimal GB. The intended retention is 48 hours for intermediate checkpoint pairs and seven days for the final pair.", ""]
        (HERE/"binary-report.md").write_text("\n".join(lines))
    public=dict(configuration={k:v for k,v in record.items() if k!="validation"},
                evaluation_ids=record["validation"],native_preflight=first_stats,
                updates=public_updates,outcome=outcome,
                spending=dict(rate_card_tinker=meter,estimated_infrastructure=infra,
                              provider_events=events,provider_estimated_gross=gross,prior_preflight=prior,
                              new_checkpoint_storage_reserved=reserved_storage),
                checkpoints=sum(1 for _ in OUT.glob("checkpoint-*.json")))
    (HERE/"binary-public-metrics.json").write_text(json.dumps(public,indent=2)+"\n")
    print(n,len(pre),len(matched_train),len(matched_held),len(matched_dev),round(meter+infra+prior,4))


if __name__=="__main__":
    main()
