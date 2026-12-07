"""Pinned-source feature tasks and out-of-band acceptance probes."""
from dataclasses import dataclass

@dataclass(frozen=True)
class Task:
    repo: str
    license: str
    license_path: str
    prompt: str
    probe: str
    runtime: str = "python"

TASKS = {
"cachetools": Task("tkem/cachetools","MIT","LICENSE",
"Add TTLCache.remaining_ttl(key) returning expiration time minus current timer value for a live key, and None for missing or expired keys. Preserve numeric and timedelta timer differences. Calling it must not update LRU order or remove expired entries. Document the method, update the public type stub, and add focused tests.",
r"""
from cachetools import TTLCache
from datetime import datetime,timedelta
now=[0]
c=TTLCache(2,8,timer=lambda:now[0])
assert c.remaining_ttl('absent') is None
c['a']=1;c['b']=2
now[0]=3
assert c.remaining_ttl('a')==5
c['c']=3
assert 'a' not in c and 'b' in c
now[0]=8
assert c.remaining_ttl('b') is None
t=TTLCache(2,timedelta(seconds=4),timer=lambda:datetime(2020,1,1))
t['k']=1
assert t.remaining_ttl('k')==timedelta(seconds=4)
"""),
"dotenv": Task("theskumar/python-dotenv","BSD-3-Clause","LICENSE",
"Add a keyword-only interpolate_missing option to dotenv_values and load_dotenv. The default stays the current behavior. When False, interpolation references to undefined variables without a default must stay literally as written, while known references and references with an explicit default still resolve. Preserve interpolate=False and the existing override behavior. Document the option and add focused coverage for both public entry points.",
r"""
from dotenv import dotenv_values,load_dotenv
from io import StringIO
import os
text='A=present\nZZ_HARVEST=${UNSET_HARVEST}\nB=${A}:${UNSET_HARVEST:-fallback}'
assert dotenv_values(stream=StringIO(text))['ZZ_HARVEST']==''
x=dotenv_values(stream=StringIO(text),interpolate_missing=False)
assert x['ZZ_HARVEST']=='${UNSET_HARVEST}' and x['B']=='present:fallback'
assert dotenv_values(stream=StringIO(text),interpolate=False,interpolate_missing=False)['B']=='${A}:${UNSET_HARVEST:-fallback}'
assert load_dotenv(stream=StringIO(text),interpolate_missing=False)
assert os.environ['ZZ_HARVEST']=='${UNSET_HARVEST}'
"""),
"packaging": Task("pypa/packaging","Apache-2.0 OR BSD-2-Clause","LICENSE",
"Add public packaging.utils.is_valid_name(name) returning whether a name meets the existing distribution-name rules. Reuse it when canonicalize_name(validate=True) checks validity, without changing normalized-name or exception behavior. Document the new utility and add focused tests for valid mixed-case names, invalid boundaries, and non-ASCII names.",
r"""
from packaging.utils import is_valid_name,canonicalize_name,is_normalized_name,InvalidName
assert all(map(is_valid_name,['X','A.B_12','9','hello--THERE']))
assert not any(map(is_valid_name,['','-a','a_','résumé','a b','a\n']))
assert not is_normalized_name('A.B_12')
assert canonicalize_name('A.B_12',validate=True)=='a-b-12'
try: canonicalize_name('a_',validate=True)
except InvalidName: pass
else: raise AssertionError('expected InvalidName')
"""),
"p-limit": Task("sindresorhus/p-limit","MIT","license",
"Add a limit.onIdle() method returning a Promise that resolves when there are neither running nor queued functions. It should resolve immediately if already idle, support multiple waiters and successive busy periods, and handle rejected jobs and cleared queued jobs. Keep existing return behavior and concurrency controls. Update TypeScript declarations, README, and focused tests.",
r"""
import assert from 'node:assert/strict';
import pLimit from './index.js';
const limit=pLimit(1);
await limit.onIdle();
let release;
const blocker=new Promise(r=>{release=r;});
const first=limit(()=>blocker);
const second=limit(()=>Promise.reject(new Error('planned'))).catch(()=>null);
let seen=0;
const a=limit.onIdle().then(()=>{seen++;});
const b=limit.onIdle().then(()=>{seen++;});
await Promise.resolve();
assert.equal(seen,0);
release();
await Promise.all([first,second,a,b]);
assert.equal(seen,2);
const third=limit(()=>new Promise(r=>setTimeout(r,10)));
const idle=limit.onIdle();
await idle;
await third;
""","node"),
"platformdirs": Task("tox-dev/platformdirs","MIT","LICENSE",
"Add an optional keyword-only subdir to the top-level user_cache_path helper. When given a relative subdirectory, append it to the regular application cache path. Respect ensure_exists for the resulting child directory and preserve ordinary no-create behavior. Reject absolute values. Add docs and focused tests.",
r"""
from platformdirs import user_cache_path
from tempfile import TemporaryDirectory
from pathlib import Path
import os
with TemporaryDirectory() as tmp:
 os.environ['XDG_CACHE_HOME']=tmp
 from platformdirs.unix import Unix
 import platformdirs
 platformdirs.PlatformDirs=Unix
 p=user_cache_path('harvest-check')
 assert isinstance(p,Path) and not p.exists()
 assert user_cache_path('harvest-check',subdir='build/theme')==p/'build/theme'
 assert not p.exists()
 assert user_cache_path('harvest-check',subdir='build/theme',ensure_exists=True).is_dir()
 try: user_cache_path('harvest-check',subdir=tmp)
 except ValueError: pass
 else: raise AssertionError('expected relative subdirectory')
"""),
"colorama": Task("tartley/colorama","BSD-3-Clause","LICENSE.txt",
"Add public Fore.DEFAULT and Back.DEFAULT aliases for the corresponding standard ANSI default-color codes already exposed by RESET. Also add Cursor.home() returning the same escape sequence as POS(1, 1). Preserve other constants and document both aliases and the helper with tests.",
r"""
from colorama import Fore,Back,Cursor
assert Fore.DEFAULT==Fore.RESET=='\x1b[39m'
assert Back.DEFAULT==Back.RESET=='\x1b[49m'
assert Cursor.home()==Cursor.POS(1,1)=='\x1b[1;1H'
assert Cursor.POS(3,2)=='\x1b[2;3H'
"""),
"iniconfig": Task("pytest-dev/iniconfig","MIT","LICENSE",
"Add a keyword-only fallback option to SectionWrapper.get so that callers can specify a fallback value with a clear name. Preserve existing positional default and conversion behavior. Raise TypeError when both a positional or keyword default and fallback are supplied, even if the explicit default is None. Update docstrings/type hints and add tests.",
r"""
from iniconfig import IniConfig
conf=IniConfig('example',data='[main]\nnum=2\n')
s=conf['main']
assert s.get('num',fallback=3,convert=int)==2
assert s.get('missing',fallback=3,convert=int)==3
assert s.get('missing',None) is None
try: s.get('missing',None,fallback=3)
except TypeError: pass
else: raise AssertionError('expected ambiguity')
"""),
"markupsafe": Task("pallets/markupsafe","BSD-3-Clause","LICENSE.txt",
"Add a public escape_many(iterable) helper returning a list of Markup values in input order using the same escaping semantics as escape. It must accept generators and preserve the __html__ protocol. Update public documentation and focused tests.",
r"""
from markupsafe import escape_many, Markup
class Safe:
 def __html__(self): return '<em>x</em>'
items=['<tag>',Safe(),Markup('<b>'),42]
out=escape_many(iter(items))
assert out==['&lt;tag&gt;','<em>x</em>','<b>','42']
assert all(isinstance(x,Markup) for x in out)
"""),
"itsdangerous": Task("pallets/itsdangerous","BSD-3-Clause","LICENSE.txt",
"Add a keyword-only default option to Serializer.loads_unsafe and TimedSerializer.loads_unsafe. Invalid payloads currently producing (False,None) should return (False,default); if an unsigned payload can still be recovered return it as before. Keep compatibility with existing calls and document and test both variants.",
r"""
from itsdangerous import Serializer, TimedSerializer
for cls in (Serializer,TimedSerializer):
 s=cls('key')
 assert s.loads_unsafe('nonsense')==(False,None)
 assert s.loads_unsafe('nonsense',default=42)==(False,42)
 assert s.loads_unsafe(s.dumps({'x':1}),default=42)==(True,{'x':1})
 other=cls('another')
 assert s.loads_unsafe(other.dumps({'x':1}),default=42)==(False,{'x':1})
"""),
"tomli-w": Task("hukkin/tomli-w","MIT","LICENSE",
"Add a keyword-only final_newline boolean defaulting to True on dump and dumps. Passing False should remove exactly the final newline from nonempty output without touching multiline-string contents. Empty output stays empty. Update public docs and add focused coverage for string and binary writer output.",
r"""
from io import BytesIO
import tomllib,tomli_w
x={'s':'alpha\nbeta\n','rows':[{'v':3}]}
full=tomli_w.dumps(x,multiline_strings=True)
out=tomli_w.dumps(x,multiline_strings=True,final_newline=False)
assert out==full[:-1] and tomllib.loads(out)==x
assert tomli_w.dumps({},final_newline=False)==''
b=BytesIO()
tomli_w.dump(x,b,multiline_strings=True,final_newline=False)
assert b.getvalue()==out.encode()
"""),
"pathspec": Task("cpburnz/python-pathspec","MPL-2.0","LICENSE-MPL-2.0",
"Add a keyword-only invert=False option to PathSpec.match_files. When true, lazily yield files that would not match, preserving identity, order, and custom separators. Document and test this while preserving the existing default, including repeated paths.",
r"""
from pathspec import PathSpec
s=PathSpec.from_lines('gitignore',['*.txt'])
entries=['a.txt','b.py','c.txt','b.py']
assert list(s.match_files(iter(entries)))==['a.txt','c.txt']
assert list(s.match_files(iter(entries),invert=True))==['b.py','b.py']
assert list(s.match_files(['a!foo.txt','a!foo.py'],separators=['!'],invert=True))==['a!foo.py']
"""),
"pluggy": Task("pytest-dev/pluggy","MIT","LICENSE",
"Add PluginManager.get_plugin_names() returning a tuple of currently registered plugin names in registration order. Exclude blocked names and remove unregistered entries. Keep other manager APIs unchanged. Update docs and add focused tests.",
r"""
from pluggy import PluginManager
class Plugin: pass
p=PluginManager('harvest')
a,b=Plugin(),Plugin()
p.register(a,'alpha');p.set_blocked('ban');p.register(b,'beta')
assert p.get_plugin_names()==('alpha','beta')
p.unregister(a)
assert p.get_plugin_names()==('beta',)
"""),
}
