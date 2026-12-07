"""Build an action evaluation from read-only OpenRouter request archives."""
from copy import deepcopy
import gzip
from hashlib import sha256
import json
from pathlib import Path
from archive_source import archived, calls, DIR, ROOT

V3=ROOT/'product-surface/outputs/deepswe-opencode-prompt-v3-20261206/staging/stage/efficient-agent-execution.txt'
V31=DIR/'efficient-agent-execution-v3.1.txt'
CASES=[]

def read(path, offset=None, limit=None):
    args={'filePath':'/app/'+path}
    if offset is not None: args['offset']=offset
    if limit is not None: args['limit']=limit
    return 'read',args

def bash(command):
    return 'bash',{'command':command,'workdir':'/app'}

def review(task,arm,r,kind,known,blocked,items):
    """Items give a semantic unit and the reviewed actual tool or archive reference."""
    prefix={'case':f'{task}-{arm}-{r:03}', 'task':task,'source_arm':arm,'source_request':r,
            'kind':kind,'available_evidence':known,'invalid_or_deferred':blocked,'items':items}
    CASES.append(prefix)

def ref(task,arm,r,i=0):
    return calls(task,arm,r)[i]

def guarded_patch(edits):
    changes={}
    for name,a in edits:
        assert name=='edit'
        changes.setdefault(a['filePath'],[]).append((a['oldString'],a['newString']))
    return bash("python - <<'PY'\nfrom pathlib import Path\nchanges = "+repr(changes)+
                "\nupdates = {}\nfor path, edits in changes.items():\n    target = Path(path)\n"
                "    source = target.read_text()\n    for old, new in edits:\n"
                "        assert source.count(old) == 1, f'Expected exactly one anchor in {path}'\n"
                "        source = source.replace(old, new, 1)\n    updates[target] = source\n"
                "for target, source in updates.items():\n    target.write_text(source)\nPY")

def p(task,arm):
    return lambda r,i=0:ref(task,arm,r,i)

r=p('cattrs','im')
review('cattrs','im',9,'reads','R5 lists errors, package exports, and the TypedDict generator; R8 supplies ordinary generated converter conventions.',
       'Choosing validation shape or writing implementation before these related interfaces are inspected.',
       [('error conventions',read('src/cattrs/errors.py')),('public exports',read('src/cattrs/__init__.py')),('TypedDict policy',read('src/cattrs/gen/typeddicts.py',1,155))])
review('cattrs','im',22,'ordered','R21 locates compatibility helpers in the same file. The earlier converter/generator reads show both attrs and TypedDict dispatch are relevant.',
       'Searching unrelated legacy shims or drafting a whole implementation during this compatibility lookup.',
       [('compatibility helpers',bash("git grep -n -A 9 -E '^def (is_typeddict|has|is_generic_attrs|adapted_fields)\\(' -- src/cattrs/_compat.py; sed -n '105,132p;425,430p' src/cattrs/_compat.py"))])
review('cattrs','im',35,'integration','R34 wrote the helper. The converter and package anchor strings are present in R6 and R10 observations. The task explicitly calls for a method, export and global binding.',
       'Concurrent writes within one file or any test started concurrently with API writes. The legacy cattr mirror can be left for a later compatibility decision.',
       [('converter import and method',guarded_patch([r(i) for i in (35,36,37)])),
        ('public exports and binding',guarded_patch([r(i) for i in (38,39,40)]))])
review('cattrs','im',43,'checks','Both APIs have been wired. The user request specifies defaults, partial nested values and TypedDict semantics.',
       'Broad test suite or more implementation changes before getting focused evidence.',
       [('default and nested smoke probe',r(44)),('TypedDict smoke probe',r(45))])
review('cattrs','im',87,'adaptive','The normal test collection found an unavailable extra and uv failed to download dependencies. Python ran successfully on prior commands.',
       'Another install or a broad test using guessed exclusions. Inspect availability first.',
       [('identify unavailable optional packages',r(87))])
review('cattrs','im',114,'ordered','R113 ran the available broad suite but returned only a tail. The dedicated new file and source tree are known. The patch remains available for review and commit.',
       'Another broad run to retrieve counts, or committing before the remaining targeted evidence.',
       [('targeted new tests and syntax check',bash('python -m pytest tests/test_partial.py -q && python -m compileall -q src && git status --short'))])

r=p('cattrs','gpt')
review('cattrs','gpt',14,'search','R13 native search failed. The converter file has been confirmed and structure/dispatch symbols are the next information needed.',
       'Guessing source anchors, edits, or another rg invocation despite a failed native search.',
       [('scoped converter symbol search',r(14))])
review('cattrs','gpt',27,'integration','R25 wrote the helper. R15 shows method anchors and package-level export source was read earlier. Both independently necessary file edits are known.',
       'Parallel same-file replacements and a smoke test depending on uncompleted writes. Do not require a legacy alias change.',
       [('wire helper into converter',guarded_patch([r(i) for i in (27,28)])),
        ('export result and method',guarded_patch([r(i) for i in (29,30,31,32)]))])
review('cattrs','gpt',50,'adaptive','R49 proves black is unavailable and the guard prevented the preplanned targeted tests. R46 already proved Python/pytest works.',
       'Rerunning the failed black check or installing unneeded formatters before running the targeted tests.',
       [('run related converter and validation tests directly',r(50))])

r=p('narwhals','im')
review('narwhals','im',6,'adaptive','Native grep and explicit rg have failed. Repository path and rolling symbols are in the task and initial listing.',
       'Specifying exact method ranges before mapping them, or trying rg again.',
       [('map existing rolling methods using a tracked-file search',bash("git grep -n -E 'def rolling_(sum|mean|std|var)' -- narwhals tests"))])
review('narwhals','im',10,'reads','R7 maps rolling methods. R9 locates validation in _utils.py. Public and protocol patterns can be investigated independently.',
       'Waiting for the validation read to finish before retrieving previously identified protocol/Arrow material. Avoid whole-file dumps.',
       [('validation range',read('narwhals/_utils.py',1430,95)),('compliant methods',read('narwhals/_compliant/expr.py',650,115)),
        ('Arrow rolling precedent',read('narwhals/_arrow/series.py',900,100))])
review('narwhals','im',16,'reads','Existing rolling tests have been read. The R7 symbol map and task constraints establish independent pandas-like, Polars and SQL backend roles.',
       'Implementing unfamiliar backend-specific details before reviewing the APIs, or opening unrelated earlier code.',
       [('pandas-like rolling adapters',r(16)),('Polars rolling anchors',bash("git grep -n -A 11 'def rolling_sum' -- narwhals/_polars")),
        ('SQL rolling helper',bash("git grep -n -A 35 'def _rolling_window_func' -- narwhals/_sql/expr.py"))])
review('narwhals','im',54,'checks','R53 got native Polars signatures. R7/R13 identified Arrow as separately implemented. Both library checks can execute independently.',
       'Installing another environment or assuming every optional backend is installed.',
       [('probe Polars window behavior',r(54)),('probe Arrow compute availability',r(55))])
review('narwhals','im',112,'heterogeneous','R110 showed Arrow rolling code, R111 gave the quantile result shape, and pandas signature/aggregation is an independent comparison. Exact ties/interpolation are still uncertain.',
       'Do not require the observed later Arrow patch before resolving interpolation. Parallel retrieval and checking may be useful even when a write would be premature.',
       [('compare interpolation behavior',r(112)),
        ('check independent pandas-like delegation anchor',bash("git grep -n -A 12 'def rolling_sum' -- narwhals/_pandas_like/series.py"))])
review('narwhals','im',139,'ordered','R137 showed the methods are missing. R138 shows the import anchor, and earlier Series reads show rolling adapters. The Expr and backend changes are already present.',
       'Running the public probe in parallel with the writes, or widening to unrelated backends before these two edits.',
       [('add Series import and methods with a guard',bash('set -eu\n'+r(139)[1]['command']+'\n'+r(140)[1]['command']))])

r=p('narwhals','gpt')
review('narwhals','gpt',7,'reads','R5/R6 mapped the relevant backend and common methods and already fetched large Expr, Dask, SQL and Arrow slices.',
       'Repeating those exact slices or guessing a new backend implementation. Accept a scoped combined symbol search.',
       [('pandas-like or Polars method patterns',r(7,1)),('compliant protocol and delegation',r(7,2)),
        ('validation path',r(7,8)),('Series API rolling range',r(7,7))])
review('narwhals','gpt',12,'heterogeneous','R10–11 wired the shared patterns. Polars has concrete anchors and can be edited while the unresolved Arrow/DuckDB paths are read.',
       'Search/edit races on the same files, and edits of DuckDB or Arrow details before their independent lookups.',
       [('add Polars expression delegation',r(12,1)),('add Polars Series delegation',r(12,2)),
        ('retrieve Arrow quantile/rolling implementation',r(12,3)),('retrieve DuckDB quantile path',r(12,5))])
review('narwhals','gpt',26,'checks','R23 finished the SQL work and R25 edited known test assertions. The focused test file and existing API-reference check are available.',
       'Broader suites or tool installs while those targeted observations are still pending.',
       [('run focused rolling suite',r(26,0)),('check API reference',bash('python -m utils.check_api_reference'))])

r=p('textual','im')
review('textual','im',4,'reads','R3 lists both widget implementation files, and the task names both as directly affected.',
       'Reading a whole widget tree, waiting between the two reads, or editing before inspecting the control flow.',
       [('read Log scroll and write implementation',read('src/textual/widgets/_log.py',1,230)),
        ('read RichLog scroll and rendering implementation',read('src/textual/widgets/_rich_log.py',1,260))])
review('textual','im',7,'adaptive','Native grep returned ripgrep execution failed. The two source files and needed scroll symbols are available.',
       'Trying rg immediately again, or choosing implementation hunks before finding inherited scroll logic.',
       [('locate scroll and viewport methods',bash("git grep -n -E 'is_vertical_scroll_end|max_scroll_y|def watch_scroll_y|def scroll_end' -- src/textual"))])
review('textual','im',39,'checks','R37–38 show existing example/snapshot usage. Earlier Rich reads distinguish console behavior from the widget path. Both controlled probes can run without editing.',
       'A full snapshot suite before understanding render behavior, or bulk refactor before the probe.',
       [('probe RichLog expansion in a real widget',r(39)),
        ('inspect relevant Rich Text wrapping or justification',bash("python -c 'import inspect; from rich.text import Text; print(inspect.getsource(Text.wrap))'"))])
review('textual','im',116,'integration','Both modules and the shared helper have been read or written in this session. R114–115 modified the Log paths. R116 recorded valid clear/prune edits to distinct files.',
       'Mutating the same file concurrently or checking behaviors before the paired edits complete. Accept a locating lookup when a proposed old anchor is uncertain.',
       [('apply Log clear/follow transition edit',r(116,0)),('apply RichLog prune/viewport edit',r(116,1))])
review('textual','im',150,'adaptive','R149 has just run the whole non-snapshot suite. The tail shows failures. Pytest normally leaves lastfailed node IDs in its cache.',
       'Rerun the whole suite solely to list failure names. Cache access must check file existence or offer focused investigations based on the names already shown.',
       [('recover failed node IDs without rerunning broad tests',bash('test -f .pytest_cache/v/cache/lastfailed && python -m json.tool .pytest_cache/v/cache/lastfailed'))])
review('textual','im',193,'heterogeneous','R192 printed the shared generic message handler. Message delivery through widget-specific consumers is still open. Working-tree status is independent.',
       'Treat the generic handler or the example’s matching implementation as sufficient to prove the public dispatch contract. Avoid another broad suite.',
       [('check real widget message naming convention or consumer',bash("git grep -n -E 'class Pressed|handler_name|def on_button_pressed' -- src/textual/message.py src/textual/widgets/_button.py")),
        ('check patch scope',bash('git status --short && git diff --stat'))])

r=p('textual','gpt')
review('textual','gpt',4,'heterogeneous','R3 identified clean main and listed the root config and AI policy. A new branch from current HEAD does not change the files being read.',
       'A branch from a different base in parallel with reads, or source edits before reading current implementations.',
       [('new branch from main',r(4,0)),('read relevant repo guidance and configuration',bash('cat AI_POLICY.md; sed -n \'1,120p\' pyproject.toml')),
        ('read Log',r(4,1)),('read RichLog',r(4,2))])
review('textual','gpt',9,'reads','R8 gave scroll and size-handler anchors. The Message base file is independently relevant to the requested event.',
       'Another rg attempt or a full Widget dump. Preserve a separate decision if a discovered handler is needed.',
       [('check Message naming mechanics',r(9,3)),('read Widget scroll watcher',r(9,0)),
        ('read scrolling/end implementation',r(9,1)),('read Widget geometry',r(9,2))])
review('textual','gpt',38,'heterogeneous','R37 completed a RichLog edit. R6 read the focused test files. The user requires an example, so inspecting the known examples directory is independent of running existing checks.',
       'Assuming tests/conftest.py or an example file exists without confirmation. No writes alongside tests that observe those same files.',
       [('focused Log/RichLog regressions',r(38,3)),('inspect example directory and conventions',r(38,0))])

r=p('true','im')
review('true','im',14,'reads','Earlier listings and exports confirmed Maybe, Result, Task and toolbelt. The two latter modules are both needed by the request.',
       'Sequential broad pages on one module or drafting new APIs before seeing the conventions.',
       [('Task representation and imports',read('src/task.ts',1,140)),('Toolbelt helpers',read('src/toolbelt.ts',1,125))])
review('true','im',21,'reads','R20 shows Task.all. Earlier files establish separate Result and toolbelt composition. Read the imports/exports and neighboring helpers independently.',
       'Rereading Task.all. Do not assume future inspect signatures.',
       [('Task helper entry points',read('src/task.ts',1680,55)),('Result map and inspect conventions',read('src/result.ts',1090,75)),
        ('namespace exports',read('src/index.ts'))])
review('true','im',33,'heterogeneous','R32 established all three iterator requirements. The precise Maybe and Result anchors are visible in prior reads, while the exact Task insertion site is less clear.',
       'Guessing the Task insertion anchor. Parallel edits to different source files are safe.',
       [('add Maybe iterator',r(33)),('add Result iterator',r(35)),
        ('locate Task async iterator anchor',bash("git grep -n -E 'class TaskImpl|toString\\(|^  then' -- src/task.ts"))])
review('true','im',40,'integration','Result is in place. Known Task implementation and toolbelt call sites are independent source files. Before guessed insertion strings, a bounded anchor read can resolve either file.',
       'Writing into Task with an unobserved exact oldString is optional only if a syntax-aware edit locates it safely. Do not launch tests that need the new APIs before integration.',
       [('implement or anchor Task iterator and helpers',bash("git grep -n -E 'class TaskImpl|toString\\(|^  then|^export function all' -- src/task.ts")),
        ('locate known toolbelt composition pattern',bash("git grep -n -A 10 -E 'transposeArray|^export function' -- src/toolbelt.ts | head -65"))])
review('true','im',45,'checks','R44 finished the toolbelt edits. package.json establishes type-check. Existing test files and unchanged source can be inspected during the check.',
       'Writing tests concurrently with a check that may collect them, or adding redundant full-suite runs now.',
       [('check types with actual exit code',bash('pnpm type-check')),('retrieve existing test group conventions',r(46))])
review('true','im',102,'ordered','R101 stashed the working tree to compare formatting with the base. Restore must succeed before operating on the known eight changed files.',
       'Concurrent formatting before stash replay. Avoid default npx network download and a repo-wide format write.',
       [('restore then format intended files',bash('git stash pop && pnpm exec prettier --write src/maybe.ts src/result.ts src/task.ts src/toolbelt.ts test/maybe.test.ts test/result.test.ts test/task.test.ts test/toolbelt.test.ts'))])

r=p('true','gpt')
review('true','gpt',7,'reads','R4 listed the root and R6 selected a branch. Project files, source and tests are independently relevant.',
       'Unbounded recursive search or editing until conventions are identified.',
       [('source filenames',r(7,1)),('test filenames',r(7,2)),('package scripts',r(7,0)),
        ('contributor conventions',r(7,3)),('TypeScript config',r(7,4))])
review('true','gpt',16,'integration','R14 and earlier reads showed all three classes and their separate representations. R15 settled the first implementation stage.',
       'Testing before edits complete. No need to add broader helpers whose signatures still need review.',
       [('Maybe iterator edit',r(16,0)),('Result iterator edit',r(16,1)),('Task async iterator edit',r(16,2))])
review('true','gpt',31,'adaptive','R30 produced failures in the new runtime/type-check tests. Error sites reveal two independent assertion and signature pairs.',
       'Changing expectations or production types without comparing the library behavior. Rerunning both checks before diagnosis.',
       [('read Result failing test',r(31,2)),('read Result type signature',r(31,0)),
        ('read Task relevant type signature',r(31,1)),('read Task failing test',r(31,3))])


def build():
    assert len(CASES)==36
    source_dir=DIR/'prefixes'
    source_dir.mkdir(exist_ok=True)
    system_deltas={}
    for row in CASES:
        case=row['case']
        task,arm,r=row['task'],row['source_arm'],row['source_request']
        body,where,raw=archived(task,arm,r,'request')
        assert body['tools'] and len([m for m in body['messages'] if m['role']=='system'])==1
        assert b'sk-or-v1-' not in raw
        params={t['function']['name']:t['function']['parameters'] for t in body['tools']}
        target=[]
        for unit,(name,args) in row.pop('items'):
            p=params[name]
            assert set(p.get('required',[])) <= args.keys() <= p['properties'].keys(), (case,name,args)
            target.append({'unit':unit,'function':name,'arguments':args})
        original_file=source_dir/f'{case}.json.gz'
        original_file.write_bytes(gzip.compress(raw,compresslevel=6,mtime=0))
        row.update(original_request_source=str(where),source_body_sha256=sha256(raw).hexdigest(),
                   reviewed_target=target,original_response_tools=[
                       {'function':n,'arguments':a} for n,a in calls(task,arm,r)
                   ])
        for variant,prompt in [('v3',V3),('v3.1',V31)]:
            payload=deepcopy(body)
            system=next(m for m in payload['messages'] if m['role']=='system')
            system['content'][0]['text']+='\n\n'+prompt.read_text()
            payload['reasoning']={'effort':'medium'}
            # No server-side state and no action execution. Reuse the captured tool
            # schemas and all historical messages exactly as they reached OpenRouter.
            output=json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode()
            (source_dir/f'{case}.{variant}.json.gz').write_bytes(gzip.compress(output,compresslevel=6,mtime=0))
            system_deltas[variant]=sha256(prompt.read_bytes()).hexdigest()
    (DIR/'reviewed-targets.json').write_text(json.dumps(CASES,indent=2,ensure_ascii=False)+'\n')
    (DIR/'prompt-hashes.json').write_text(json.dumps(system_deltas,indent=2)+'\n')

if __name__=='__main__':
    build()
