"""Capture the pinned gateway's actual serialized request bytes with a fake upstream."""
import importlib.util
import io
import json
import os
from pathlib import Path
import socket
import subprocess
import threading
import time
import tempfile
import sys
import urllib.request

HERE=Path(tempfile.mkdtemp(prefix="opencode-batch-fixture-"))
RESULTS=Path(__file__).resolve().parent
MIXED="--mixed" in sys.argv
WORK=HERE/'probe-work'
WORK.mkdir(exist_ok=True)
(WORK/'alpha.txt').write_text('Observation alpha 314159.\n')
(WORK/'beta.txt').write_text('Observation beta 271828.\n')
for folder in ('config','data','state','cache','home'):
    (HERE/folder).mkdir(exist_ok=True)

root=Path.cwd()/'product-surface/outputs/deepswe-opencode-effort-model-20261206'
source=root/'staging/stage/broker.py'
spec=importlib.util.spec_from_file_location('broker',source)
broker=importlib.util.module_from_spec(spec)
spec.loader.exec_module(broker)
broker.MODEL='thinkingmachines/inkling-2-small'
broker.MAX_OUTPUT=16384
broker.MAX_BYTES=6000000
broker.routing_policy=lambda _name: ({"only":["primeintellect/fp4"],"allow_fallbacks":False,"require_parameters":True},.00000015,.00000050)
open_url=urllib.request.urlopen
main_count=0
capture=HERE/'capture'
capture.mkdir(exist_ok=True)

def fake_urlopen(request, *args, **kwargs):
    global main_count
    if not isinstance(request, urllib.request.Request):
        return open_url(request,*args,**kwargs)
    assert request.full_url=='https://openrouter.ai/api/v1/chat/completions',request.full_url
    body=json.loads(request.data)
    main=bool(body.get('tools'))
    if main:
        main_count+=1
        i=main_count
        (capture/f'outgoing-{i}.json').write_bytes(request.data)
        if i>2:
            raise AssertionError('Unexpected extra main request')
        if i==1:
            thinking='Synthetic reasoning before the parallel tool calls.'
            tool_calls=[]
            for seq,name in enumerate(("alpha","beta"),1):
                tool,arg="read",{"filePath":str(WORK/f"{name}.txt")}
                if MIXED and seq==2:
                    tool,arg="todowrite",{"todos":[{"content":"Confirm a harmless fixture","status":"completed","priority":"low"}]}
                tool_calls.append({"id":f"chatcmpl-tool-inklingprobe{seq}","type":"function",
                                   "function":{"name":tool,"arguments":json.dumps(arg)}})
            message={"role":"assistant","content":None,"reasoning":thinking,"reasoning_details":[
                {"type":"reasoning.text","format":"unknown","index":0,"text":thinking}],
                "tool_calls":tool_calls}
            reason='tool_calls'
        else:
            message={'role':'assistant','content':'End of synthetic probe.'}; reason='stop'
    else:
        (capture/'outgoing-title.json').write_bytes(request.data)
        message={'role':'assistant','content':'Synthetic wire audit'}; reason='stop'
        i=0
    reply={'id':'gen-inkling-fixture-'+str(i),'object':'chat.completion','created':int(time.time()),
           'model':broker.MODEL,'provider':'PrimeIntellect','choices':[{'index':0,'message':message,
                   'finish_reason':reason}],'usage':{'cost':0,'prompt_tokens':500,'completion_tokens':35,
                   'total_tokens':535,'completion_tokens_details':{'reasoning_tokens':10}}}
    response=io.BytesIO(json.dumps(reply).encode())
    response.status=200
    return response

broker.urllib.request.urlopen=fake_urlopen
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); port=s.getsockname()[1]
threading.Thread(target=broker.serve, args=(dict(key='fake-never-sent',token='local-probe',cap=1,
    ledger=str(HERE/'fixture-ledger.json')),), kwargs={'address':('127.0.0.1',port)}, daemon=True).start()
for _ in range(50):
    try:
        with open_url(f'http://127.0.0.1:{port}/health', timeout=1): break
    except OSError: time.sleep(.1)

conf={'enabled_providers':['openrouter'],'provider':{'openrouter':{'npm':'@openrouter/ai-sdk-provider',
      'options':{'baseURL':f'http://127.0.0.1:{port}/v1','apiKey':'local-probe'},
      'models':{broker.MODEL:{'name':'Inkling 2 Small','limit':{'context':1048576,'output':16384}}}}},
      'permission':{'*':'deny','read':'allow','todowrite':'allow'}, 'autoupdate':False,'share':'disabled'}
env={k:os.environ[k] for k in ('PATH','LANG','TMPDIR') if k in os.environ}
env.update({'HOME':str(HERE/'home'),'OPENROUTER_API_KEY':'local-probe','OPENCODE_CONFIG_CONTENT':json.dumps(conf),
    'XDG_CONFIG_HOME':str(HERE/'config'),'XDG_DATA_HOME':str(HERE/'data'),
    'XDG_STATE_HOME':str(HERE/'state'),'XDG_CACHE_HOME':str(HERE/'cache'),
    'OPENCODE_FAKE_VCS':'git','OPENCODE_DISABLE_MODELS_FETCH':'1','OPENCODE_DISABLE_AUTOUPDATE':'1',
    'OPENCODE_DISABLE_DEFAULT_PLUGINS':'1'})
cmd=['/tmp/inkling-wire-audit/bin/package/bin/opencode',f'--model=openrouter/{broker.MODEL}','run','--format=json',
     '--thinking','--','Read the two synthetic fixtures.']
proc=subprocess.run(cmd,cwd=WORK,env=env,capture_output=True,timeout=90)
(HERE/'probe-events.jsonl').write_bytes(proc.stdout)
(HERE/'probe-stderr.txt').write_bytes(proc.stderr)
assert proc.returncode==0 and main_count==2,(proc.returncode,main_count,proc.stderr[-300:])
x=json.loads((capture/'outgoing-2.json').read_bytes())
assistant=[m for m in x["messages"] if m["role"]=="assistant"][-1]
tool_messages=[m for m in x["messages"] if m["role"]=="tool"]
actual=[t["function"]["name"] for t in assistant["tool_calls"]]
assert actual==(["read","todowrite"] if MIXED else ["read","read"]),actual
assert {t["id"] for t in assistant["tool_calls"]}=={m["tool_call_id"] for m in tool_messages}
assert len(tool_messages)==2
events=[json.loads(z) for z in proc.stdout.splitlines() if z.startswith(b'{')]
fixture={"mode":"mixed" if MIXED else "homogeneous","tools_in_next_request":actual,
         "observations_in_next_request":len(tool_messages),"assistant_fields":list(assistant),
         "tool_execution_events":sum(e.get("type")=="tool_use" for e in events),"requests":main_count}
(RESULTS/f"opencode-fixture-{fixture['mode']}.json").write_text(json.dumps(fixture,indent=2)+"\n")
print(fixture)
