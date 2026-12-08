# Work-humanizer in OpenCode

This enterprise pilot pairs stock OpenCode with the complete pinned
Work-humanizer skill, tells file, and supplied adapter. Both arms use
GPT-6.2 Sol at Medium. The eight frozen synthetic fixtures cover two
landing pages, an inference report, a finance memo, a PRD, a runtime
guide, a strategy memo, and an incident postmortem. The rubric is
held out from both agents, and only the writing brief and source files
are staged in each workspace.

OpenCode 1.19.6 uses its built-in OpenRouter provider with the native
GPT prompt and GPT tool selection. The gateway buffers the provider
Chat Completions response and relays it in OpenCode's streaming format. The loopback gateway records the original and
transmitted JSON for each request. It lengthens the existing developer
message only for skill-arm agent requests, preserving the whole
original developer message. OpenCode's auxiliary title-generation
request is captured and treated the same in both conditions. OpenCode
gets a disposable credential-free home. Read, search, patch and task
planning tools are available to both arms. Shell and external files,
network retrieval and delegation are denied. The cloud batch used
a clean Git workspace, disabled background watchers and snapshots,
and disabled Bun JIT to avoid runtime stalls. GPT's provider route
is restricted to OpenAI through OpenRouter without fallback.

The output limit is 8,192 tokens per response. Each trial has at most
20 requests and 10 minutes. Captures and run files are local. A failed
trial keeps its original logs. On Linux, `watchdog.py "$OPENCODE_BIN"
"$RUN_ROOT"` can release a stalled trial after a terminal reply or
three idle minutes after a provider response. Interventions retain the
exit status and a delivery marker. `recover.py "$RUN_ROOT"` can extract
a captured but unexecuted document patch as a separately labeled draft. Use a new output directory for a retry so
that prior evidence remains intact.

## Reproduction

Install OpenCode in a local toolchain directory using
`npm install --prefix "$TOOLCHAIN" opencode-ai@1.19.6`. Set `OPENCODE_BIN`
to its executable and use distinct absolute run directories.

```sh
python3 experiment.py "$OPENCODE_BIN" "$LOCAL_PREFLIGHT" --task 01
python3 verify.py "$LOCAL_PREFLIGHT"
```

The local capture returns a deliberately synthetic HTTP 400 after recording
the request. Its event log is evidence for serialization, not for artifact
generation or live provider acceptance.

With a funded OpenRouter key in `OPENROUTER_API_KEY`, start with task 01
only. Inspect the complete artifacts, extraction, tool calls, provider
usage and billing before setting a budget for the remaining seven pairs.

```sh
python3 experiment.py "$OPENCODE_BIN" "$PAID_SMOKE" --task 01 --live
uv run --no-project --with markdown-it-py==4.3.0 python assess.py "$PAID_SMOKE" --live
```

Then launch the remaining pairs into the same output root using
`--task 02 --task 03 --task 04 --task 05 --task 06 --task 07 --task 08 --live`.
Keep the two smoke artifacts as the primary task-01 pair if the smoke
passes. Repeat assessment using the same command. The assessor saves
detector inputs, agent metrics, checker outputs, factual judgments, a
blind preference form with a separate key, and an unblinded view.
Run `python3 summarize.py "$PAID_SMOKE"` for the paired results.
GPT-6.2 Sol judges all artifacts and is also the generation model.

Prepare the manual detector manifest with:

```sh
uv run --no-project --with markdown-it-py==4.3.0 python pangram.py "$WRITING_DATA" "$PAID_SMOKE"
```

Two long-form SlopBench cases and three enterprise documents are
preselected independently of scores. The two human controls are
public-domain passages from PEP 405 and PEP 387. The manifest has 12
slots and reserves two daily evaluations. The script makes zero
Pangram requests. Missing artifacts stay explicitly pending.

The exact adapter and upstream files are hash-verified and included
with the upstream MIT notice. Decider and factual judgments remain
separate from human preference. The mechanical checker runs
externally on extracted prose.

## Reliability replication

`audit.py` classifies archived run boundaries from provider replies, OpenCode
events and saved files. `replay.py` serves archived replies to a single OpenCode
process without provider credentials. Replay preserves captured responses and
can relocate fixture paths. It checks whether the captured operation can be
parsed and executed, rather than claiming a deterministic model rerun.
`experiment.py --streaming --workers 1` passes through the provider's
native Chat Completions stream for comparison with the buffered path.

`serial_agent.py` is a separate harness. It takes the initial stock OpenCode
capture, with its workspace path replaced by `WORKSPACE_PATH`. It reuses the
system and user messages, the five tool schemas, and the treatment appendix.
It makes synchronous nonstreaming provider calls and executes file tools
directly. Tool responses, exact patch matching, sequential execution of calls
within a batch, and the absence of OpenCode background requests are harness
differences. New outputs must be reported as a separate condition.
The `--seed` freezes a randomized dispatch order, and `--budget` reserves for
calls before submitting them. Review the historical report separately.

## Genre-aware adapter ablation

`AGENT-ADAPTER-genre.md` contains the supplied complete adapter. The stock
arm has no writing appendix. The original and genre-aware arms each append
the pinned skill, tells file, and one complete adapter. All three arms use
the synchronous runner and the same captured native OpenCode messages and
tool schemas.

Start with one matched approvals PRD triplet, inspect the saved
`request-01/provider.json` files and artifacts, and save `order.json` as
`smoke-order.json` before launching the full staged run.

```sh
python3 serial_agent.py serial-template.json "$GENRE_ROOT" \
  --genre-ablation --smoke --task 05 --workers 3 --seed 32051 --budget 0.45
cp "$GENRE_ROOT/order.json" "$GENRE_ROOT/smoke-order.json"
python3 serial_agent.py serial-template.json "$GENRE_ROOT" \
  --genre-ablation --task 01 --task 02 --task 03 --task 04 \
  --task 05 --task 06 --task 07 --task 08 --workers 8 --seed 32051 --budget 2.7
uv run --no-project --with markdown-it-py==4.3.0 python genre_eval.py "$GENRE_ROOT" --live
```

The full launcher retains the smoke results, dispatches two draws for each
precision task, then one draw for each landing page. `genre_eval.py` keeps
the original fidelity rubric and Decider scores alongside a separate
source-grounded genre rubric. `review-index.html` links to the two draw
pages for each blind comparison and the separate unblinded views. Raw
captures, grader responses, artifacts and blind keys stay in the run root.
