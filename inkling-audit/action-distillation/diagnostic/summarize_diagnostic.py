"""Audit the raw provider arrays captured by the fixed-V3 diagnostic."""
import json
import gzip
from hashlib import sha256
from pathlib import Path
from collections import Counter
from statistics import mean

P=Path(__file__).resolve().parent
rows=[]
for item in json.loads((P/"plan.json").read_text()):
    folder=P/"samples"/item["blind_id"]
    meta=json.loads((folder/"result.json").read_text())
    rq=gzip.decompress((folder/"request.json.gz").read_bytes())
    rs=gzip.decompress((folder/f"response-{meta['attempt']}.json.gz").read_bytes())
    q=json.loads(rq)
    r=json.loads(rs)
    choice=next(iter(r.get("choices") or []),{})
    m=choice.get("message") or {}
    c=m.get("tool_calls") or []
    types=[t["function"]["name"] for t in c]
    assert len({t["id"] for t in c})==len(c)
    for tool in c: assert isinstance(json.loads(tool["function"]["arguments"]),dict)
    rows.append({**item,"http_status":meta["http_status"],
                 "declared_parallel_tool_calls":q.get("parallel_tool_calls","omitted"),
                 "require_parameters":q["provider"]["require_parameters"],
                 "provider":r.get("provider"),"finish_reason":choice.get("finish_reason"),
                 "native_finish_reason":choice.get("native_finish_reason"),"tool_names":types,
                 "tool_call_ids":[i["id"] for i in c], "cost_usd":meta["known_cost_usd"],
                 "seconds":meta["provider_elapsed_seconds"],"usage":meta["usage"],
                 "request_sha256":sha256(rq).hexdigest(),"response_sha256":sha256(rs).hexdigest(),
                 "error_message":(r.get("error") or {}).get("message")})
summary={}
for k in sorted({x["variant"] for x in rows}):
    a=[x for x in rows if x["variant"]==k]
    ok=[x for x in a if x["http_status"]==200]
    summary[k]={"http_status":dict(Counter(i["http_status"] for i in a)),
                "multi_call_responses":sum(len(i["tool_names"])>1 for i in ok),
                "heterogeneous_responses":sum(len(set(i["tool_names"]))>1 for i in ok),
                "total_calls":sum(len(i["tool_names"]) for i in ok),
                "reasoning":sum(i["usage"]["completion_tokens_details"]["reasoning_tokens"] for i in ok),
                "other_output":sum(i["usage"]["completion_tokens"]-i["usage"]["completion_tokens_details"]["reasoning_tokens"] for i in ok),
                "observed_cost_usd":sum(i["cost_usd"] or 0 for i in a),
                "prompt_tokens":sum(i["usage"]["prompt_tokens"] for i in ok),
                "cache_read":sum((i["usage"].get("prompt_tokens_details") or {}).get("cached_tokens",0) for i in ok),
                "mean_seconds":mean(i["seconds"] for i in ok) if ok else None}
(P/"diagnostic-results.json").write_text(json.dumps({"summary":summary,"rows":rows},indent=2)+"\n")
