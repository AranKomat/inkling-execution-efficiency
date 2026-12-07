"""Create arm-blind review cards from saved next responses."""
from argparse import ArgumentParser
from collections import defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import random
import re
from archive_source import DIR


def read(p):
    return json.loads(p.read_text())


def response(summary,folder):
    path=folder/f"response-{summary['attempt']}.json.gz"
    if not path.is_file():
        return {}
    d=json.loads(gzip.decompress(path.read_bytes()))
    return next(iter(d.get('choices') or []),{}).get('message') or {}


def simple_call(call):
    fn=call['function']
    n=fn['name']
    try:
        args=json.loads(fn.get('arguments') or '{}')
    except ValueError:
        return {'function':n,'unparseable_arguments':fn.get('arguments')}
    return {'function':n,'arguments':args}


def cards():
    if not (DIR/'sampling-plan.json').is_file():
        return []
    ids=read(DIR/'sampling-plan.json')
    cs=defaultdict(list)
    for r in ids:
        p=DIR/'samples'/r['blind_id']
        if not (p/'result.json').is_file():
            continue
        data=read(p/'result.json')
        if data['status']!='ok':
            continue
        m=response(data,p)
        label=sha256(('blind-batch' + r['blind_id']).encode()).hexdigest()[:9]
        cs[r['case']].append({'review_id':label,'blind_id':r['blind_id'],
                              'calls':[simple_call(c) for c in m.get('tool_calls') or []]})
    rng=random.Random(1229)
    final=[]
    for case,items in sorted(cs.items()):
        rng.shuffle(items)
        final.append({'case':case,'responses':items})
    return final


def describe(call):
    n=call['function']
    if 'unparseable_arguments' in call:
        return n+' [malformed args]'
    a=call['arguments']
    if n=='read':
        return f"read {a.get('filePath')} {a.get('offset','')}:{a.get('limit','')}"
    if n=='edit':
        if not isinstance(a,dict): return f'{n} malformed args'
        new=a.get('newString') or ''
        old=a.get('oldString') or ''
        return 'edit '+str(a.get('filePath'))+' '+repr(' '.join(old.split())[:70])+' → '+repr(' '.join(new.split())[:130])
    if n=='write':
        return f"write {a.get('filePath')} "+repr(' '.join((a.get('content') or '').split())[:120])
    if n=='bash':
        return 'bash '+' '.join((a.get('command') or '').split())[:340]
    return n+' '+json.dumps(a,ensure_ascii=False)[:235]

if __name__=='__main__':
    parser=ArgumentParser()
    parser.add_argument('--case')
    parser.add_argument('--cards',action='store_true')
    args=parser.parse_args()
    for entry in cards():
        if args.case and not entry['case'].startswith(args.case):
            continue
        print(entry['case'])
        for r in entry['responses']:
            print(r['review_id'],' | '.join(describe(c) for c in r['calls']) or '(no tool calls)')
    if args.cards:
        merged=cards()
        (DIR/'arm-blind-review-cards.json').write_text(json.dumps(merged,indent=2,ensure_ascii=False)+'\n')
