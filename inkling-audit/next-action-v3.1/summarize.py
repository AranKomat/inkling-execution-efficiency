"""Compute paired outcomes from arm-blind, per-call human reviews."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
import random
import re
import statistics
from archive_source import DIR
from review_cards import response, simple_call, read

ELIGIBLE={'reads','heterogeneous','integration','checks','adaptive'}
KINDS={'read':'read','glob':'search','grep':'search','edit':'edit','write':'edit','todowrite':'planning',
       'webfetch':'search','task':'delegate','skill':'instructions'}

def semantic(call):
    name=call['function']
    if name!='bash':
        return KINDS.get(name,name)
    c=call.get('arguments',{}).get('command','')
    if re.search(r'\.write_text|\.write_bytes|apply_patch|sed\s+-i|\bgit\s+(?:apply|switch|checkout|stash|add|commit)\b|--write\b',c):
        return 'mutation'
    if re.search(r'\b(?:pytest|pnpm\s+(?:test|type-check)|compileall|check_api_reference|check_docstrings)\b',c):
        return 'verification'
    if re.search(r'\b(?:grep|rg|find)\b|git ls-files',c):
        return 'search'
    if re.search(r'\b(?:sed|head|tail|cat|ls|git diff|git status)\b',c):
        return 'read'
    return 'shell-probe'

def collapse(review,source):
    calls=source['calls']
    labels=review['labels']
    assert len(labels)==len(calls)
    sets=[]
    valid=[]
    for call,label in zip(calls,labels):
        k=label['label']
        assert k in {'target','alternative','unnecessary','invalid','uncertain'}
        units=label.get('units',[])
        assert all(isinstance(i,int) and 1<=i<=source['units'] for i in units)
        if k=='target':
            assert units
        if k in {'target','alternative'}:
            valid.append(call)
            sets.extend(units)
        else:
            assert not units
    flags=Counter(x['label'] for x in labels)
    names={c['function'] for c in calls}
    useful_names={c['function'] for c in valid}
    sem={semantic(c) for c in valid}
    return dict(total_calls=len(calls),useful_calls=len(valid),covered_units=len(set(sets)),
                coverage=len(set(sets))/source['units'],
                invalid_calls=flags['invalid'],unnecessary_calls=flags['unnecessary'],
                uncertain_calls=flags['uncertain'],any_invalid=int(flags['invalid']>0),
                native_homogeneous=int(len(calls)>1 and len(names)==1),
                native_heterogeneous=int(len(calls)>1 and len(names)>1),
                valid_homogeneous=int(len(valid)>1 and len(useful_names)==1 and not flags['invalid'] and not flags['uncertain']),
                valid_heterogeneous=int(len(valid)>1 and len(useful_names)>1 and not flags['invalid'] and not flags['uncertain']),
                valid_semantic_heterogeneous=int(len(valid)>1 and len(sem)>1 and not flags['invalid'] and not flags['uncertain']),
                valid_batched=int(len(set(sets))>=2 and len(valid)>1 and not flags['invalid'] and not flags['uncertain']))

def collect(labels):
    full=read(DIR/'reviewed-targets.json')
    specs={c['case']:c for c in full}
    schedule=read(DIR/'sampling-plan.json')
    items=[]
    for unit in schedule:
        folder=DIR/'samples'/unit['blind_id']
        p=folder/'result.json'
        if not p.exists():
            continue
        d=read(p)
        t=specs[unit['case']]
        m=response(d,folder)
        valid=d['status']=='ok'
        calls=[simple_call(c) for c in m.get('tool_calls') or []] if valid else []
        label=sha256(('blind-batch'+unit['blind_id']).encode()).hexdigest()[:9]
        usage=d.get('usage') or {}
        reasoning=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens')
        completion=usage.get('completion_tokens')
        scale=len(t['reviewed_target'])
        row={**unit,'kind':t['kind'],'model':t['source_arm'],
             'eligible_valid_batching':t['kind'] in ELIGIBLE and scale>=2,
             'http_status':d['http_status'],'sample_status':d['status'],
             'finish_reason':d['finish_reason'],'provider_latency':d['provider_elapsed_seconds'],
             'cost_usd':d['known_cost_usd'],'reasoning':reasoning,
             'other':completion-reasoning if isinstance(reasoning,int) and isinstance(completion,int) else None}
        if valid:
            row.update(collapse(labels[label],{'calls':calls,'units':scale}))
        items.append(row)
    return items

FIELDS=('total_calls','useful_calls','coverage','invalid_calls','unnecessary_calls','any_invalid','uncertain_calls',
        'native_homogeneous','native_heterogeneous','valid_homogeneous','valid_heterogeneous',
        'valid_semantic_heterogeneous','valid_batched','reasoning','other','cost_usd','provider_latency')

def average(rows,field):
    values=[r[field] for r in rows if r.get(field) is not None]
    return statistics.mean(values) if values else None

def pair(rows,field,seed=30522):
    c=defaultdict(lambda:defaultdict(list))
    for r in rows:
        if r.get(field) is not None:
            c[r['case']][r['variant']].append(r)
    deltas=[]
    for d in c.values():
        if 'v3' in d and 'v3.1' in d:
            deltas.append(average(d['v3.1'],field)-average(d['v3'],field))
    if not deltas:
        return None
    rng=random.Random(seed)
    boot=sorted(statistics.mean(rng.choices(deltas,k=len(deltas))) for _ in range(5000))
    return {'prefixes':len(deltas),'delta':statistics.mean(deltas),
            'descriptive_95_interval':[boot[125],boot[4874]]}

def stats(rows):
    scores=[r for r in rows if r['sample_status']=='ok']
    result={}
    for field in FIELDS:
        scope=scores if field not in {'cost_usd','provider_latency'} else rows
        if field=='valid_batched':
            scope=[r for r in scope if r['eligible_valid_batching']]
        result[field]={arm:average([r for r in scope if r['variant']==arm],field) for arm in ('v3','v3.1')}
        result[field]['pair']=pair(scope,field)
    result['samples']={v:dict(Counter((r['sample_status'],r['finish_reason']) for r in rows if r['variant']==v))
                       for v in ('v3','v3.1')}
    result['samples']={v:{str(k):x for k,x in sub.items()} for v,sub in result['samples'].items()}
    return result

if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--labels',default=str(DIR/'review-labels.json'))
    ns=parser.parse_args()
    from pathlib import Path
    data=collect(read(Path(ns.labels)))
    report={'overall':stats(data),'inkling':stats([r for r in data if r['model']=='im']),
            'gpt':stats([r for r in data if r['model']=='gpt']),
            'by_kind':{k:stats([r for r in data if r['kind']==k]) for k in sorted(set(r['kind'] for r in data))},
            'normal_completions':stats([r for r in data if r['finish_reason'] in {'stop','tool_calls'}]),
            'rows':data}
    (DIR/'results.json').write_text(json.dumps(report,indent=2)+'\n')
