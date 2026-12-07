"""Isolate explicit parallel-tool routing and grounded next-action hints."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import gzip
import json
import random
import sys
from urllib.request import urlopen

HERE=Path(__file__).resolve().parent
PREV=HERE.parents[1]/'next-action-v3.1'
sys.path.insert(0,str(PREV))
import sample

CASES={
'textual-im-004':"The Log and RichLog implementation paths appeared in the listing. Use two native read calls for /app/src/textual/widgets/_log.py and /app/src/textual/widgets/_rich_log.py in the same assistant response. Each read is independent.",
'true-im-014':"Task and Toolbelt source paths are known. In one assistant response issue two read calls, one covering the Task header/representation in src/task.ts and the other the existing composition helpers in src/toolbelt.ts. Use bounded ranges.",
'true-im-021':"The Task helpers, Result conventions, and index export are independently relevant. Issue separate native reads for src/task.ts around lines 1680–1735, src/result.ts around lines 1090–1165, and src/index.ts in one assistant response.",
'true-im-033':"The Maybe and Result iterator anchors are already visible and their edits affect distinct files. Issue the compatible Maybe and Result edits in the same assistant response. In that response, also issue an independent tracked-file search for the TaskImpl iterator insertion anchor in src/task.ts. Leave any Task edit dependent on that result to the next turn.",
'cattrs-im-009':"In one assistant response issue three native reads. Read src/cattrs/errors.py, src/cattrs/__init__.py and the relevant opening portion of src/cattrs/gen/typeddicts.py. All three paths were already listed and these reads are independent.",
'cattrs-im-035':"The helper has been written, and both the converter and package export anchors are available. In one assistant response issue two compatible patch actions, one wiring the import and converter method in src/cattrs/converters.py, the other exposing the result type and module-level method in src/cattrs/__init__.py. Consolidate same-file changes within each action. Run no check concurrently with these writes.",
'cattrs-im-043':"The converter wiring is in place. In one assistant response issue two independent, small read-only Python smoke probes. Cover defaults and partial nested objects in one probe and basic TypedDict recovery in the other. Keep each as a separate tool call.",
'narwhals-im-010':"Earlier symbol searches located validation in narwhals/_utils.py, compliant expression rolling methods, and the Arrow Series implementation. Issue three distinct read calls for these relevant ranges in one assistant response. They do not depend on each other's results.",
'narwhals-im-016':"Use one response to retrieve three known backend patterns via separate calls: pandas-like rolling adapters, Polars rolling anchors and the SQL rolling helper. Scope each search or read to those backend files.",
'narwhals-im-112':"The Arrow quantile output shape is known, but its interpolation behavior needs a focused probe. In the same response issue a separate scoped lookup for the existing pandas-like Series rolling delegation. The probe and lookup are read-only and independent.",
}

sample.OUT=HERE/'samples'
inputs={}

def build(c,arm):
    p=PREV/'prefixes'/f'{c}.v3.json.gz'
    d=json.loads(gzip.decompress(p.read_bytes()))
    if arm in ('flag','both','flag-permissive'):
        d['parallel_tool_calls']=True
    if arm=='flag-permissive':
        d['provider']['require_parameters']=False
    if arm in ('hint','both'):
        s=next(m for m in d['messages'] if m['role']=='system')['content'][0]
        s['text']+='\n\n<system-reminder>\nFor the immediately following response only: '+CASES[c]+'\n</system-reminder>'
    return json.dumps(d,ensure_ascii=False,separators=(',',':')).encode()

def payload(case,arm):
    raw=inputs[case['case'],arm]
    return raw,sample.cost_bound(raw,json.loads(raw),'im')

sample.payload=payload

def main():
    sample.OUT.mkdir(exist_ok=True)
    for k in CASES:
        for arm in ('control','hint','flag','both','flag-permissive'):
            inputs[k,arm]=build(k,arm)
    with urlopen(sample.ENDPOINT.replace('chat/completions','models/thinkingmachines/inkling-2-small/endpoints'),timeout=20) as f:
        d=json.load(f)['data']
    endpoint=next(e for e in d['endpoints'] if e.get('tag')=='primeintellect/fp4')
    sample.write(HERE/'provider-metadata.json',{
        'route':endpoint['tag'],'supported_parameters':endpoint['supported_parameters'],'pricing':endpoint['pricing']})
    sample.write(HERE/'state-hints.json',CASES)
    previous=sum(r['known_cost_usd'] or 0 for r in map(sample.read,(PREV/'samples').glob('*/result.json')))
    key=sample.load_key(sample.CREDENTIAL)
    cap=min(sample.Decimal('2.00'),sample.Decimal('8')-sample.Decimal(str(previous)))
    spend=sample.Spend(cap,[sample.read(p) for p in sample.OUT.glob('*/result.json')])
    plan=[]
    def start(c,arm):
        x={'blind_id':f'{c}--{arm}','case':c,'variant':arm,'replicate':1}
        if x not in plan:
            plan.append(x)
        return (x['blind_id'],{'case':c,'source_arm':'im'},arm,1)
    primary='textual-im-004'
    sample.run(start(primary,'flag'),spend,key)
    probe=sample.read(sample.OUT/f'{primary}--flag'/'result.json')
    strict=probe['status']=='ok'
    print('Explicit flag with pinned strict routing:',probe['http_status'],flush=True)
    # Keep an unsupported parameter comparison to one admission probe. A permissive
    # probe tests acceptance only. It cannot establish the flag reached Prime Intellect.
    arms=('control','hint','flag','both') if strict else ('control','hint')
    queue=[start(c,a) for c in CASES for a in arms]
    if not strict:
        queue.append(start(primary,'flag-permissive'))
    random.Random(619).shuffle(queue)
    sample.write(HERE/'plan.json',plan)
    with ThreadPoolExecutor(max_workers=8) as p:
        list(p.map(lambda item:sample.run(item,spend,key),queue))
    print('Diagnostic spend',float(spend.charged),'unknown hold',float(spend.held),flush=True)
if __name__=='__main__':
    main()
