"""Sample one next response per paired decision prompt. All returned calls are data."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
import math
import sys
from threading import Condition
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from archive_source import DIR, ROOT, archived
sys.path.insert(0,str(ROOT/'product-surface'))
from evals.shared.runner.docker import load_key

ENDPOINT='https://openrouter.ai/api/v1/chat/completions'
CREDENTIAL=Path('/path/to/research-home/Developer/random/gpu/.env')
# Conservative posted regular rates for GPT, even though the selected endpoint is Flex.
RATE={'im':(Decimal('.00000015'),Decimal('.00000050')),
      'gpt':(Decimal('.0000025'),Decimal('.0000075'))}
OUT=DIR/'samples'


def read(path):
    return json.loads(path.read_text())

def write(path,data):
    swap=path.with_suffix(path.suffix+'.tmp')
    swap.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
    swap.replace(path)

def cost_bound(raw,body,arm):
    if any(isinstance(m.get('content'),list) and any(p.get('type')=='image_url' for p in m['content'])
           for m in body['messages']):
        raise ValueError('The text-only budget does not cover image prompts')
    inp,out=RATE[arm]
    return (len(raw)+4096+64*len(body['messages']))*inp+body['max_tokens']*out

def payload(case,variant):
    raw=gzip.decompress((DIR/'prefixes'/f"{case['case']}.{variant}.json.gz").read_bytes())
    body=json.loads(raw)
    return raw,cost_bound(raw,body,case['source_arm'])

def verify_pair(case):
    b={}
    original,_path,raw=archived(case['task'],case['source_arm'],case['source_request'],'request')
    assert sha256(raw).hexdigest()==case['source_body_sha256']
    for variant in ('v3','v3.1'):
        bare=json.loads(payload(case,variant)[0])
        s=next(m for m in bare['messages'] if m['role']=='system')
        before=next(m for m in original['messages'] if m['role']=='system')
        text=s['content'][0]['text']
        start=before['content'][0]['text']+'\n\n'
        assert text.startswith(start)
        s['content'][0]['text']=before['content'][0]['text']
        b[variant]=text[len(start):]
        assert {k:v for k,v in bare.items() if k!='reasoning'}=={k:v for k,v in original.items() if k!='reasoning'}
        assert bare['reasoning']=={'effort':'medium'}
    assert b['v3']!=b['v3.1']
    pattern='\n## 2. Efficient tool selection and editing\n'
    assert b['v3'].split(pattern,1)[1]==b['v3.1'].split(pattern,1)[1]


class Spend:
    def __init__(self,cap,prior):
        self.cap=cap
        self.charged=sum((Decimal(str(r['known_cost_usd'])) for r in prior if r.get('known_cost_usd') is not None),Decimal(0))
        self.held=sum((Decimal(str(r['reserved_usd'])) for r in prior if r.get('known_cost_usd') is None),Decimal(0))
        self.in_flight=Decimal(0)
        self.lock=Condition()

    def reserve(self,amount):
        with self.lock:
            while self.charged+self.held+amount<=self.cap:
                if self.charged+self.held+self.in_flight+amount<=self.cap:
                    self.in_flight+=amount
                    return True
                self.lock.wait(3)
            return False

    def settle(self,amount,charge):
        with self.lock:
            self.in_flight-=amount
            if charge is None:
                self.held+=amount
            else:
                self.charged+=Decimal(str(charge))
            self.lock.notify_all()


def run(item,spend,key):
    blind,case,variant,repl=item
    request,bound=payload(case,variant)
    folder=OUT/blind
    folder.mkdir(exist_ok=True)
    record=folder/'result.json'
    if record.exists():
        return
    if not spend.reserve(bound):
        print(f'{blind}: budget admission stopped',flush=True)
        return
    (folder/'request.json.gz').write_bytes(gzip.compress(request,compresslevel=3,mtime=0))
    base={'blind_id':blind,'case':case['case'],'replicate':repl,'reserved_usd':float(bound)}
    # Write an in-flight marker first so an interruption preserves the reservation.
    write(record,{**base,'known_cost_usd':None,'status':'in-flight'})
    amount=None
    start_all=time.monotonic()
    for retry in range(4):
        status=None
        raw=b''
        start=time.monotonic()
        attempt={**base,'attempt':retry}
        try:
            req=Request(ENDPOINT,data=request,headers={'Authorization':'Bearer '+key,'Content-Type':'application/json',
                                                       'X-Title':'Next-action batching evaluation'})
            with urlopen(req,timeout=200) as res:
                status=res.status
                raw=res.read(8*1024*1024+1)
        except HTTPError as error:
            status=error.code
            raw=error.read(8*1024*1024+1)
        except OSError as error:
            attempt['transport_error']=type(error).__name__
        attempt.update(http_status=status,provider_elapsed_seconds=time.monotonic()-start)
        raw=raw.replace(key.encode(),b'[REDACTED_CREDENTIAL]')
        if raw:
            (folder/f'response-{retry}.json.gz').write_bytes(gzip.compress(raw,compresslevel=3,mtime=0))
        try: detail=json.loads(raw) if raw else {}
        except ValueError: detail={}
        err=(detail.get('error') or {}).get('metadata') or {}
        shared_limited=(status==429 and err.get('provider_error_code')=='rate_limited'
                         and err.get('limit_source')=='upstream_provider_shared_pool')
        usage=detail.get('usage') or {}
        known=usage.get('cost')
        if type(known) in (int,float) and math.isfinite(known) and known>=0:
            amount=known
        elif shared_limited:
            amount=0
        attempt['known_cost_usd']=amount
        write(folder/f'attempt-{retry}.json',attempt)
        if not shared_limited or retry==3:
            break
        amount=None
        delay=err.get('retry_after_seconds')
        time.sleep((max(3,min(delay,20)) if isinstance(delay,(int,float)) else 5)*(retry+1))
    choice=next(iter(detail.get('choices') or []),{})
    message=choice.get('message') or {}
    for n in ('prompt_tokens','completion_tokens','completion_tokens_details'):
        if status==200 and n not in usage:
            attempt['missing_usage']=True
    final={**attempt,'status':'ok' if status==200 and choice and not choice.get('error') and choice.get('finish_reason')!='error' else 'provider-error',
           'elapsed_with_backoff_seconds':time.monotonic()-start_all,
           'finish_reason':choice.get('finish_reason'),'usage':usage,'generation_id':detail.get('id'),
           'response_model':detail.get('model'),'provider':detail.get('provider'),
           'tool_calls':len(message.get('tool_calls') or [])}
    write(record,final)
    spend.settle(bound,amount)
    if status!=200:
        print(f'{blind}: HTTP {status} / attempt {retry+1}',flush=True)


def main():
    parser=ArgumentParser()
    parser.add_argument('--samples',type=int,choices=[1,2],default=2)
    parser.add_argument('--concurrency',type=int,default=12)
    parser.add_argument('--budget',type=Decimal)
    options=parser.parse_args()
    cases=read(DIR/'reviewed-targets.json')
    for c in cases: verify_pair(c)
    rng=random.Random(6012026)
    schedule=[]
    tasks=cases[:]
    rng.shuffle(tasks)
    for replicate in range(1,options.samples+1):
        for c in tasks:
            variants=['v3','v3.1'];rng.shuffle(variants)
            schedule.extend((c,v,replicate) for v in variants)
    indexed=[(f's{n:03}',*row) for n,row in enumerate(schedule,1)]
    metadata=[{'blind_id':i,'case':c['case'],'variant':v,'replicate':r} for i,c,v,r in indexed]
    worst=defaultdict(Decimal)
    for _,c,v,_ in indexed:
        worst[c['source_arm']]+=payload(c,v)[1]
    print('Verified',len(cases),'prefixes and',len(indexed),'scheduled responses',flush=True)
    print('Sum of independent conservative request reservations', {k:round(v,3) for k,v in worst.items()},flush=True)
    if options.budget is None:
        return
    assert Decimal(0)<options.budget<=Decimal(8)
    plan=DIR/'sampling-plan.json'
    if plan.is_file():
        assert read(plan)==metadata
    else:
        write(plan,metadata)
    OUT.mkdir(exist_ok=True)
    prior=[read(p) for p in OUT.glob('*/result.json')]
    spend=Spend(options.budget,prior)
    key=load_key(CREDENTIAL)
    with ThreadPoolExecutor(max_workers=options.concurrency) as pool:
        for _ in pool.map(lambda item:run(item,spend,key),indexed):pass
    records=[read(p) for p in OUT.glob('*/result.json')]
    print('Saved',len(records),'responses. Known spend',float(spend.charged),'unsettled reserve',float(spend.held),flush=True)
if __name__=='__main__':
    main()
