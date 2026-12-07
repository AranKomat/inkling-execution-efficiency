"""Load concise arm-blind review labels and validate alignment with saved actions."""
from hashlib import sha256
import json
from pathlib import Path
from archive_source import DIR
from review_cards import cards

LABELS={'a':'alternative','n':'unnecessary','i':'invalid','?':'uncertain'}
available={r['review_id']:r for case in cards() for r in case['responses']}
out={}
path=DIR/'review-labels.txt'
for raw in path.read_text().splitlines():
    raw=raw.strip()
    if not raw or raw.startswith('#'):
        continue
    label,*bits=raw.split()
    assert label in available and label not in out,label
    call_count=len(available[label]['calls'])
    assert len(bits)==call_count,(label,len(bits),call_count)
    out[label]={'labels':[{'label':LABELS[bit],'units':[]} if bit in LABELS
                          else {'label':'target','units':[int(u) for u in bit]}
                          for bit in bits]}
missing=set(available)-set(out)
print(f'Reviewed {len(out)} of {len(available)} responses.')
assert not missing,sorted(missing)
(DIR/'review-labels.json').write_text(json.dumps(out,indent=2)+'\n')
