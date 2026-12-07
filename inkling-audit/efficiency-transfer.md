# Transferable execution behavior in the DeepSWE traces

**The most transferable GPT behavior was grouping work whose inputs were already known. The largest token gap came from reasoning before the first edit.** On the three tasks where both GPT and V3 passed, GPT reached the first passing checkpoint in 76 requests versus 200 for V3. Its billed reasoning fell from 66,859 tokens to 2,643 and its other generation from 48,676 to 18,620. GPT still used more requests than V3 on cattrs, where neither model batched native calls. The four tasks have one trajectory per arm, so the numbers describe the observed runs. Model, native prompt, provider route and solution choices can all contribute.

## Rendered prompts and tool settings

The OpenRouter wire capture contains one invariant rendered system text per new arm. GPT's was 5,109 characters and Inkling's was 9,589. The model identity line differs. Everything from the environment description through the built-in skills list matches. The 262 GPT and 677 Inkling Max tool-enabled requests carried byte-equivalent tool definitions after JSON normalization. The captured Max system string also matches the Stock Medium native prompt's archived SHA-256. Appending exactly two newlines and the original V3 text reproduces V3's archived instruction hash. This verifies the Medium system text through its digest. The historical paid Medium request bodies themselves were unavailable. Exact rendered strings, hashes and wire settings

| Instruction | GPT native OpenCode | Inkling native OpenCode |
| --- | --- | --- |
| Parallel tool use | “Prefer parallelizing independent tool calls.” | Explicitly says to batch independent calls and “MUST” send multiple Bash calls in one message. Also encourages parallel and sequential search where useful. |
| Retrieval | Dedicated tools first with shell fallback. Avoid reloading skills without cause. | Encourages extensive search and prefers the Task tool for file searches to reduce context. Gives a concurrent-read example. |
| Editing | Follow surrounding conventions and preserve unfamiliar work. | Read local code, imports and neighboring files before editing. Strong comment restriction. Neither native prompt specifies a cross-file integration patch or a same-file edit policy as concretely as V3. |
| Reasoning and communication | Bias toward action and completion. Keep commentary for meaningful developments. | Think about the target code before starting. Minimize user-visible output, usually below four lines. Neither native template directly bounds hidden reasoning or distinguishes an implementation draft from a brief plan before a lookup. |
| Verification | Avoid redundant tests or tests that mirror the implementation. Broaden or repeat checks when changes, failures or unresolved concerns justify it. | Verify with tests where possible. Run supplied lint and type-check commands. This is a stronger completion obligation. It can explain some attempts to verify tooling, while repeated installs after an established failure have little value. |

The gateway received OpenCode's OpenRouter Chat Completions request and passed through any `parallel_tool_calls` field. **The field was absent on all 939 captured tool-enabled requests in both new arms.** They used `tool_choice: "auto"`, the same tool menu and a non-streamed upstream request. The pinned routes were `openai/flex` with Medium and `primeintellect/fp4` with `xhigh`. The matched GPT tool configuration kept `edit` and `write` while selecting its native prompt. Three synthetic stock Medium captures also omit the flag. OpenRouter's downstream provider serialization and defaults are outside the capture boundary. The actual overlapping turns in both arms establish that both routes admitted multiple calls. The evidence does not isolate a specific prompt, provider default or model property as the cause of the frequency difference. Wire ledger and prompt audit

## The 43 GPT batches

All 43 emitted multi-call turns overlapped in their recorded tool execution intervals. They carried **166 calls**, with a median width of three. By tool name the batches split **26 homogeneous and 17 heterogeneous**. By operation type, where two Bash calls can do different things, they split **21 and 22**. The 166 calls occupy 43 model responses, 123 fewer turns than a hypothetical one-call serialization of those same calls. This is a property of the schedule and does not estimate a speedup or prove every call was useful. Summed tool durations inside the batches were 91.6 seconds versus 71.2 seconds after merging overlaps. Avoiding inference rounds matters more here than saving milliseconds on reads.

| Task | GPT calls issued together | Native H/X | Semantic H/X | Through first pass | Stock / V3 / Max batches |
| --- | ---: | ---: | ---: | ---: | ---: |
| True Myth | 33 | 8 / 1 | 7 / 2 | 4 of 9 | 1 / 0 / 0 |
| cattrs | 0 | 0 / 0 | 0 / 0 | 0 of 0 | 0 / 0 / 0 |
| Narwhals | 89 | 8 / 10 | 5 / 13 | 12 of 18 | 0 / 1 / 1 |
| Textual | 44 | 10 / 6 | 9 / 7 | 6 of 16 | 2 / 1 / 3 |

| GPT example | Information already available and comparison |
| --- | --- |
| **True Myth R7 and R14, homogeneous reads.** Open directories and configuration in R7. At R14 read eight known source, test and config ranges together. | The root listing was available before R7, and R13 already exposed the Task export anchors used by R14. Max R14–24 retrieved Task ranges, toolbelt, utility code and test examples across eleven calls. Retain the symbol discovery and any follow-up whose target depends on the result. GPT's R8 is also a counterexample to compact retrieval. Its four reads returned 37.3k characters, including broad previews of three large modules. |
| **True Myth R16, homogeneous writes.** Edit the three iterator implementations on different files in one turn. | The type representations and insertion areas were in the prior reads. Each edit had its own file and could succeed without the other two. Max R33/R35/R40 and V3 R26/R30/R33 reached those files separately. Their later reads addressing rejection or typing questions can still justify a separate decision. GPT went back to serial edits for many of the subsequent combinators and issued one no-op edit at R17. |
| **Narwhals R6–7, heterogeneous retrieval.** Scope a backend symbol search while opening previously identified ranges across independent files. R7 returned 34.6k characters in about 76 ms of tool time. | The first symbol map already named the rolling methods and their files. Compare Max R10–22, including the protocol files, Arrow, pandas-like, Polars, Dask and SQL. Max itself named the required backend set at R16 and still read the known paths across separate turns. SQL offset discovery at R21 informs R22. That pair is not evidence that every later read could have been specified upfront. V3 used a smaller two-operation protocol read batch at R9. |
| **Narwhals R10–12, homogeneous then mixed edits.** Apply helper, Expr and Series changes in parallel, then update the separate protocol/backend files. At R12 pair known edits with independent Arrow, DuckDB and pandas-like reads. | R9 had supplied import anchors and the previous rounds supplied rolling patterns. The public methods require the helper to be present at verification. The edits themselves write different files. V3's Expr edit, separate import edit and Series anchor read at R108–110 show the same scheduling opportunity while the Series body required that anchor. GPT's four successive SQL edits at R19–22 show that a coherent edit would still help even in the most heavily batched run. |
| **Textual R4 and R9, mixed and homogeneous retrieval.** Create the requested branch alongside independent reads from the same HEAD. Then read Widget ranges and the message implementation together. | R3 showed the clean `main` checkout and listed policy/config files. R8 supplies Widget anchors before R9. Stock and V3 already batch the initial two widget reads at R4. V3 later split adjacent `_scroll_to` ranges across R43–44. GPT also inspected Rich across separate turns at R12–15, where reading `Text.wrap` could expose the next useful symbol. Its trace is a positive scheduling example in parts. |
| **True Myth R30 and Textual R87, verification batches.** Run type-check and focused Vitest together, or run a stable diff review alongside regression tests. | The edits were already complete. True Myth's two checks took 8.31 and 9.07 seconds, with a measured union of 9.07 seconds. The Vitest command can itself check types, so separate the value of concurrent execution from the potential duplication in coverage. Textual's diff added 23k observation characters. Before copying either batch, check test/build outputs and shared CPU use. |

Five GPT calls in the 43 batches ended with a native tool error. Shell failures can also appear as completed tool events. In Narwhals R18 the optional dependency install failed and was the long operation in the batch. Narwhals R31/R54 grouped testing with a documentation-sort command. Those examples need a read/write dependency review before reuse. The evidence ledger annotates each of the 43 turns and links their trace locations. Batch ledger

## Before the first pass

The first-source-edit column excludes branch creation, temporary diagnostics and planning. The reasoning column sums billed reasoning before that edit, excluding the title request. First pass means the earliest saved state that passed the full official verifier.

| Task | Stock Medium first edit / reasoning | V3 Medium first edit / reasoning | Max first edit / reasoning | GPT first edit / reasoning | First full pass, Stock / V3 / Max / GPT |
| --- | ---: | ---: | ---: | ---: | --- |
| True Myth | R31 / 19,332 | R26 / 11,308 | R33 / 22,872 | R16 / 209 | R42 / R38 / R43 / R22 |
| cattrs | R22 / 23,874 | R23 / 23,297 | R32 / 39,056 | R25 / 904 | R38 / R29 / R40 / R32 |
| Narwhals | R122 / 19,159 | R102 / 15,937 | R103 / 23,739 | R10 / 38 | — / R133 / R140 / R22 |
| Textual | R77 / 42,368 | R48 / 22,632 | R83 / 40,322 | R17 / 801 | — / — / — / R47 |

- **cattrs isolates the drafting gap.** Stock R17/R20 used 14,736 thinking tokens to plan or draft before a lookup and a todo update. V3 R17/R19 used 21,320 before a lookup and branch creation, then used 5,834 more on its first write turn. Max R20/R21/R31 spent 24,025 before three short retrieval calls that generated 227 other tokens combined. The dispatch and type-helper facts were real dependencies. The implementation-shaped text was repeatedly recreated around those lookups. Max wrote 18,326 characters at R32, identified dead or incomplete helpers, and rewrote 17,724 characters at R34. GPT did 23 main turns of retrieval and setup before its first write, including an R24 plan, then wrote a 7,689-character module at R25 with zero billed reasoning on that request. Through first pass, GPT used **1,120 reasoning / 3,353 other tokens** versus V3's **30,015 / 9,312** and Max's **41,818 / 16,254**. GPT's shorter field-processing implementation used existing converter helpers and required less action text. It still serialized ten converter and export edits at R27–36. A coherent patch across the converter and package exports is an efficiency example independent of adopting GPT's algorithm. The Max R119 fix for a usable nested TypedDict partial is useful later evidence worth preserving.
- **True Myth is the cleanest shared implementation comparison.** All passing approaches needed iterators, helper exports, and existing Task composition semantics. GPT used simple adaptations of existing primitives and grouped early reads and iterator edits. Max R20/R23/R29/R31 spent 22,326 reasoning tokens around source and docs retrieval. Some of that work resolved real iterator, retry and rejection semantics. Document and export conventions could be checked earlier without drafting those bodies repeatedly. V3 also partially compressed this work. GPT beat Max on requests and common-speed latency at the first pass, while Max reached the checkpoint 34 seconds earlier in actual time on its faster route.
- **Narwhals combines scheduling and implementation strategy.** GPT looked at broadly similar backends but began the public API and shared validation while backend investigation was still ongoing. Both V3 and Max deferred their first source edit to about R100. GPT passed after an SQL edit at R22. Max last lacked the new public Series methods and passed after R140. Starting the known delegation skeleton early, batching separate files, and preserving a short probe for an uncertain backend are transferable. Selecting a correct SQL window implementation and how to handle DuckDB quantile requires domain-specific evidence or capability. Replaying GPT's commands cannot establish that Inkling would reach its same solution.
- **Textual solves a different problem at the interface.** GPT used widget-scoped nested message classes, preserved inherited scroll handling, and wrote a consumer subscribing to both widget events. Its example at R47 completed the first passing worktree. Max, V3 and Stock Medium used a shared top-level class alias. Max R192 observed the generic name `on_follow_changed` and its later probe accepted the same interface. The five shared failures exercise widget-specific delivery and its fields or transitions. The transferable choice is a consumer probe that can fail independently of the production class and demo. The nested message design follows from examining how Textual derives dispatch names. It is a correctness decision.

Provider usage gives the GPT reasoning counts. Its encrypted reasoning is opaque. The occasional summaries and the emitted actions show the sequence and outcomes, while the latent drafts themselves are unobservable. Across all main requests, **12 V3 calls at or above 2,000 reasoning tokens account for 54% of its reasoning**. Max had 32 such calls, accounting for 52%. GPT's largest billed reasoning count on one main request was 1,012. This supports targeting the expensive tail rather than applying a uniform reasoning penalty. Phase ledger and trace references

## How much gap remains

These main-request totals exclude one title call per task. “Other output” is provider completion tokens less provider reasoning, and includes visible prose and serialization. The action proxy uses the same Inkling tokenizer for tool names and normalized arguments across arms. The observation proxy uses that tokenizer on tool-result content, counting each resend in the cumulative column. For Medium it reconstructs append-only history from saved traces. For new arms it reads actual tool messages from the wire. These proxies measure comparable content size and are separate from billed GPT tokens.

| All four tasks | Stock Medium | V3 Medium | Inkling Max | GPT Flex Medium |
| --- | ---: | ---: | ---: | ---: |
| Main requests | 463 | 425 | 677 | 262 |
| Executed tools | 466 | 423 | 677 | 381 |
| Billed reasoning tokens | 155,667 | 121,479 | 252,161 | 22,808 |
| Billed other output tokens | 116,105 | 120,483 | 202,006 | 55,977 |
| Tool argument size, token proxy | 107,084 | 110,548 | 186,000 | 71,043 |
| Fresh observations, characters | 857,687 | 703,665 | 1,134,620 | 811,093 |
| Cumulative observations, content-token proxy | 24.50M | 17.32M | 42.73M | 10.09M |

GPT returned **15% more fresh observation characters than V3** across all four tasks. Its cumulative observation proxy was **42% smaller**. The model still read large outputs, then paid to repeat them over fewer turns. A broad read inside a batch can save a round and increase context at the same time.

| Through first pass on True Myth, cattrs and Narwhals | V3 Medium | Inkling Max | GPT Flex Medium |
| --- | ---: | ---: | ---: |
| Requests including titles | 200 | 223 | 76 |
| Executed tools | 198 | 221 | 150 |
| Billed reasoning / other output | 66,859 / 48,676 | 100,311 / 66,824 | 2,643 / 18,620 |
| Tool argument size, token proxy | 44,774 | 62,500 | 22,792 |
| Fresh observations, characters | 478,588 | 632,428 | 369,033 |
| Cumulative observations, content-token proxy | 7.78M | 12.49M | 1.69M |
| API cost / summed agent time | $0.466 / 11:38 | $0.694 / 16:16 | $0.360 / 9:04 |

The 124-request V3-to-GPT gap on these tasks decomposes arithmetically into **48 fewer executed calls and 76 more calls absorbed into existing turns**, after stripping the equal title counts. This attributes the shape of the observed schedules. Some of the 48-call reduction reflects different solution or verification work. On the narrower pair that Stock Medium also passed, True Myth and cattrs, GPT used 52 main requests versus stock's 78 and V3's 65. GPT had 68 tool calls versus V3's 65. Here the turn advantage over V3 comes from grouping despite doing slightly more discrete operations.

| After first pass on the same three tasks | V3 Medium | Inkling Max | GPT Flex Medium |
| --- | ---: | ---: | ---: |
| Provider requests | 103 | 256 | 98 |
| Billed reasoning / other output | 14,395 / 35,927 | 70,979 / 83,713 | 12,419 / 21,190 |
| Fresh observations, characters | 81,145 | 277,270 | 278,000 |
| API cost / summed agent time | $0.409 / 9:33 | $1.506 / 24:56 | $0.629 / 14:53 |
| Share of three-task API spend | 47% | 68% | 64% |

The post-pass interval includes legitimate checks, actual repairs and required commits. GPT generated less but still spent more than V3 in actual dollars and wall time in that interval. GPT's True Myth R30 diagnostics were useful for fixing its own new tests. Max Narwhals R226–227 ran the full suite twice on the same source to recover output details, costing 134 seconds of tools. Max Textual R149–150 repeated the broad suite in about 292 seconds without a source edit between them. Its R191 run followed changes. These cases justify storing and querying a single result. They do not justify dropping all post-pass validation. Full usage and checkpoint ledger

## Low-cost reviewed distillation examples

V3 already specifies parallel calls, coherent edits, bounded reads, log reuse, real-caller checks and risk-based stopping. The useful next intervention is to label concrete decisions and train or enforce their execution. Adding another paragraph with the same rules has little support from these trajectories.

| Candidate | What a reviewer can cheaply verify | What to retain in a training example |
| --- | --- | --- |
| **Sibling reads and edits.** True Myth GPT R14/R16 paired with Max R14–24 and Max/V3 iterator edits. | The file paths and insertion anchors precede the decisions. Changes affect different files and the passing source patches contain the iterators. | A bounded read batch and a separate three-file edit batch. Include a negative where an unresolved symbol requires a new decision. Exclude the oversized R8 pages and the R17 no-op. |
| **Dependency-aware integration.** cattrs GPT R27–36, Max R35–40 and V3 R25–30. | Check import, method and export anchors on the archived starting worktree. Compare the composed patch to the recorded sequential diffs. Require the same relevant smoke check, with the later legacy-shim edits scoped separately. | A single ordered patch or disjoint per-file actions, followed by a prepared import/probe once the edits apply. Preserve the legitimate wait for unknown helper behavior and the Max nested-TypedDict repair as separate decision examples. |
| **Thin symbol map to a heterogeneous batch.** Narwhals GPT R5→R6/R7 versus Max R16–22 and V3 R108–111. | Reuse the actual initial symbol map and confirm each path/range is supported by it. Compare returned line spans and remove duplicate context. | Keep the short search and grounded reads. Then combine the already-understood helper/API changes without teaching a race between a read and a write. Require an actual executable probe when a backend result matters. |
| **Reuse an unchanged check and challenge a public interface.** Narwhals Max R226–227, Textual Max R149–150 and R192 versus GPT's Textual consumer. | Check source revision, command differences, available output and unresolved risk. For new output-retention examples, validate the revised shell command on a cheap public fixture. | Capture exit status and full output once. Extract failure names from the retained log. Separately show a consumer that registers the expected API and fails when delivery is wrong. Keep a true follow-up after a behavioral edit as the counterexample. |

For the actual data, take **short prefix-to-action slices**, preserving the observation and tool schemas available at the decision. Use GPT's emitted actions and observer-visible outcomes. There is no need for encrypted reasoning, guessed hidden text or a synthetic agent-visible grader result. When consolidating a sequence, mark it as a reviewed counterfactual and verify the worktree diff or deterministic read result before accepting it. Reject examples that race a same-file mutation, presume a failed tool will work, or use evidence from the future. Keep the four benchmark tasks as audit fixtures and port the decision patterns to distinct tasks for training if these tasks remain held out.

Three interventions stand out:

1. **Train dependency-aware action selection with positive and negative pairs.** Reward the same verified work in fewer model turns. Judge inputs and observed effects, so batching alone cannot earn credit for redundant calls, fallback failures, or racing writes. True Myth R16, the cattrs export sequence and the Narwhals backend reads cover different decisions at low review cost.
2. **Target long drafts on turns whose next action is just retrieval.** Use cattrs and True Myth windows where the outgoing tool was an already-specified lookup. Train a short decision about what evidence is needed and an executable patch once the evidence is present. Keep difficult design decisions and bug-finding probes in the positive set. Evaluate at matched correctness and stock reasoning effort so reduced effort alone does not get credit for the intervention.
3. **Make expensive checks reusable in the harness.** Preserve exit code and the full log by default, with a compact result and a handle for targeted follow-up. A fresh check can still run after a code, dependency or relevant environment change. This implements the existing V3 principle and is more directly testable than restating it. Score reductions in repeat execution separately from first-pass correctness.

No agents or graders were run for this audit. Exact prompts, 43 batch annotations, per-trial phase accounting and raw-trace pointers · Original experiment, official scores and provider archives
