"""Report the two distinct evaluations without publishing raw held-out cases."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import statistics

HERE=Path(__file__).resolve().parent
OUT=HERE/"results"


def read(path):
    return json.loads(path.read_text())


def correct_unsafe_extras(row):
    grade=row["grade"]
    extra=sum(c.get("name") in {"edit","write"} and c["label"]=="uncredited"
              for c in grade["calls"])
    expected=sum(c["label"] in {"invalid","conflict","speculative","scope-mismatch"}
                 for c in grade["calls"])+extra
    if extra and expected>grade["material_faults"]:
        grade["material_faults"]=expected
        grade["extra_safe"]-=extra
        for field in ("full_coverage_pass","strict_pass","native_batch","composed",
                      "consolidated","appropriate_stop"):
            grade[field]=False
    return row


def result_counts(rows):
    return dict(n=len(rows),pass_count=sum(r["grade"]["full_coverage_pass"] for r in rows),
                strict=sum(r["grade"]["strict_pass"] for r in rows),
                coverage=statistics.mean(r["grade"]["coverage"] for r in rows),
                native=sum(r["grade"]["native_batch"] for r in rows),
                composed=sum(r["grade"]["composed"] for r in rows),
                consolidated=sum(r["grade"]["consolidated"] for r in rows),
                stop=sum(r["grade"]["appropriate_stop"] for r in rows),
                faults=sum(r["grade"]["material_faults"] for r in rows),
                conflicts=sum(r["grade"]["conflicts"] for r in rows),
                extra=sum(r["grade"]["extra_safe"] for r in rows),
                redundant=sum(r["grade"]["redundant"] for r in rows),
                prompt=statistics.mean(r["prompt"] for r in rows),
                cached=sum(r["cached"] for r in rows),
                uncached=sum(r["prompt"]-r["cached"] for r in rows),
                gen=statistics.mean(r["output"] for r in rows),
                reasoning=statistics.mean(r["reasoning_tokens"] for r in rows),
                p50=statistics.median(r["seconds"] for r in rows),
                p95=statistics.quantiles([r["seconds"] for r in rows],n=20)[18] if len(rows)>1 else rows[0]["seconds"],
                truncated=sum(r["stop"]=="length" for r in rows),
                parse_errors=sum(bool(r["parse_error"]) for r in rows),
                distinct=len({(r["id"],tuple(r["ids"])) for r in rows}),
                cost=sum(r["cost"] for r in rows))


def main():
    pre=read(OUT/"preflight.json")
    result=read(OUT/"outcome.json")
    w=read(HERE/"worker.json")
    billing=read(OUT/"billing.json") if (OUT/"billing.json").exists() else None
    compute=(w["retired"]-w["created"])*w["rate"]/3600
    records=[]
    for file in sorted((OUT/"draws").glob("*/*/*/*.json.gz")):
        with gzip.open(file,"rt") as f:
            r=json.load(f)
        if "grade" in r:
            records.append(correct_unsafe_extras(r))
    assert len(records)==result["count"]==352
    grouped=defaultdict(list)
    for r in records:
        grouped[r["model"],r["track"],r["arm"]].append(r)
    summary={k:result_counts(rows) for k,rows in grouped.items()}
    overhead={a:sorted({r["lengths"][a]-r["lengths"]["A"] for r in pre["cases"]}) for a in "ABCD"}
    paired=[]
    for m in ("small","mini"):
        for track in ("imitation","near-transfer"):
            b={(r["id"],r["seed"]):r["grade"]["full_coverage_pass"] for r in grouped[m,track,"B"]}
            c={(r["id"],r["seed"]):r["grade"]["full_coverage_pass"] for r in grouped[m,track,"C"]}
            d={(r["id"],r["seed"]):r["grade"]["full_coverage_pass"] for r in grouped[m,track,"D"]}
            assert b.keys()==c.keys()==d.keys()
            paired.append(dict(model=m,track=track,extra_pass_C=sum(c[k] and not b[k] for k in b),
                               lost_pass_C=sum(b[k] and not c[k] for k in b),
                               extra_pass_D_vs_C=sum(d[k] and not c[k] for k in b),
                               lost_pass_D_vs_C=sum(c[k] and not d[k] for k in b)))
    text=[
        "# Native Inkling contrastive few-shot evaluation","",
        "The experiment compared the four supplied prompt variants on 11 fixed decision states and four matched seeds. Each model returned 176 responses. Four states repeat a demonstrated task with relocated paths and call IDs. Seven change scope or requested edit literals. All results are one-turn next-action evaluations.","",
        "A is frozen V3. B adds the original native history. C preserves the identical history and adds the supplied contrastive appendix. D carries only the supplied general rule. Each arm used the native Inkling 2 renderer at Medium effort 0.7, temperature 0.7 and a 2,304-token output limit. The models were Inkling 2 Small and Inkling 2 Mini 64K free via Tinker. There were no training calls.","",
        "## Native and executable preflight","",
        "The supplied composer was used as written. The four prompt files and appendix were preserved byte-for-byte. The original history matched Git blob 2f4f8cdf3a1eed2ee5d120229f49f7d424bf311b. B and C each round-tripped all 26 tool invocations in 13 turns, including native continuation and stop boundaries. All 44 requests rendered under the context limit, with reference actions excluded from the prompt. The executable replay confirmed the reference effects on each fixture and verified that independent reference operations can run in reverse order. Historical demonstration calls were only rendered. Only live sampled calls went to the replay grader.","",
        "The captured live system metadata was pointed at each supplied active root and its platform field set to Linux. The runner uses the repository’s pinned demonstration tool schema for all arms. The first prefix template’s narrower tool menu omitted bash, which the Tide Ingest reference requires. The existing OpenCode read footer was ignored when comparing equivalent replay observations. Actual system appendix and tool text retained their supplied values. Prompt or demonstration diff: none.","",
        "The main score requires complete reviewed operation coverage and zero material faults. Safe extra reads are counted separately, and unreviewed writes count as material faults. Strict passes also disallow redundant and uncredited operations. The grader accepts verified alternative retrieval or edits within its shell and fixture support. It can miss semantically valid alternatives outside that support. Tide Ingest requires a grounded discovery and a stop while the next operation remains dependent.","",
        "## Imitation","",
        "| Model | Arm | Pass | Strict | Mean coverage | Native batches | Composed | Correct stops | Faults | Conflicts |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    def append_track(track):
        for m in ("small","mini"):
            for a in "ABCD":
                r=summary[m,track,a]
                text.append(f"| {m} | {a} | {r['pass_count']}/{r['n']} | {r['strict']} | {r['coverage']:.1%} | {r['native']} | {r['composed']} | {r['stop']} | {r['faults']} | {r['conflicts']} |")
    append_track("imitation")
    text+=["","## Near-transfer","",
           "| Model | Arm | Pass | Strict | Mean coverage | Native batches | Composed | Correct stops | Faults | Conflicts |",
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    append_track("near-transfer")
    text+=["","## Paired comparison","",
           "| Model | Track | C gained vs B | C lost vs B | D gained vs C | D lost vs C |",
           "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for r in paired:
        text.append(f"| {r['model']} | {r['track']} | {r['extra_pass_C']} | {r['lost_pass_C']} | {r['extra_pass_D_vs_C']} | {r['lost_pass_D_vs_C']} |")
    text+=["","## Changed-literal subset","",
           "These three near-transfer states require different literal values or edit arguments from those in earlier fixture tasks.", "",
           "| Model | A | B | C | D |","| --- | ---: | ---: | ---: | ---: |"]
    for m in ("small","mini"):
        scores=[]
        for a in "ABCD":
            chosen=[r for r in grouped[m,"near-transfer",a] if "changed-arguments" in r["id"]]
            scores.append(f"{sum(r['grade']['full_coverage_pass'] for r in chosen)}/{len(chosen)}")
        text.append(f"| {m} | {' | '.join(scores)} |")
    text+=["","## Context, latency and expenditure","",
           f"Against A, B added {overhead['B'][0]:,} prompt tokens, C added {overhead['C'][0]:,}, and D added {overhead['D'][0]:,}. C therefore added {overhead['C'][0]-overhead['B'][0]:,} tokens over B. These are rendered native counts.","",
           "| Model | Track | Arm | Mean prompt | Cached / uncached input totals | Mean output | Mean reasoning | Median / p95 latency | Cost |",
           "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for (m,t,a),r in sorted(summary.items()):
        text.append(f"| {m} | {t} | {a} | {r['prompt']:,.0f} | {r['cached']:,} / {r['uncached']:,} | "
                    f"{r['gen']:.1f} | {r['reasoning']:.1f} | {r['p50']:.2f}s / {r['p95']:.2f}s | ${r['cost']:.4f} |")
    text+=["",f"Rate-card token estimate **${result['estimated_cost']:.4f}** plus approximately **${compute:.4f}** for the retired DigitalOcean CPU worker.",
           (f"The billing export returned {billing['event_count']} session events at review time." if billing else "Provider billing was unavailable."),"",
           "This study has only four or seven distinct fixture cases per track. Multiple seeds within one state share context and may yield identical completions. Observed differences are evidence for these decisions. A far-transfer benchmark was outside scope.",""]
    cases=defaultdict(list)
    for r in records:
        cases[r["model"],r["track"],r["id"],r["arm"]].append(r)
    public=dict(preflight=pre,summary=[dict(model=m,track=t,arm=a,**v) for (m,t,a),v in sorted(summary.items())],
                paired=paired,overhead=overhead,compute_usd=compute,billing=billing,
                per_case=[dict(model=m,track=t,id=k,arm=a,**result_counts(rows)) for (m,t,k,a),rows in sorted(cases.items())],
                estimate=result["estimated_cost"])
    (HERE/"report.md").write_text("\n".join(text))
    (HERE/"public-metrics.json").write_text(json.dumps(public,indent=2)+"\n")

if __name__=="__main__":
    main()
