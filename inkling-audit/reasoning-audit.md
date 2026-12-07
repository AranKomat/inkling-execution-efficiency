# Inkling reasoning and execution audit

V3 reduced inference spend **19% versus stock** across the same four DeepSWE tasks. It used **22% less reasoning output** and **4% more non-reasoning output**. Most of the dollar savings came from **shorter cached context across fewer requests**. V3's long pre-implementation deliberation, late disposable probes and repeated verification still leave room for improvement.

This audit uses fourteen saved trajectories, 1,557 provider requests, and existing verifier records. No agents or verifiers ran for this audit. V1 covers cattrs and True Myth only. Stock for those two tasks comes from the original pilot, and the budget and harness limits differed across pilots. R denotes the per-trial request ordinal, including the title request. The trace paths, per-request distribution summaries, replay cutoffs and savings ledger are in the numerical audit. The first-pass boundary is a retrospective grading result. It is used to measure expenditure, never as evidence about what the acting agent knew.

## 1. Generated tokens and cost

| Arm | Tasks | Requests | Reasoning | Other output | Reasoning share of output | Reasoning cost | Other output cost | Total inference |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 4 | 467 | 157,498 | 116,170 | 57.6% | $0.0787 | $0.0581 | $1.501 |
| V1 | 2 | 155 | 68,074 | 67,635 | 50.2% | $0.0340 | $0.0338 | $0.537 |
| V2 | 4 | 506 | 145,108 | 146,885 | 49.7% | $0.0726 | $0.0734 | $1.594 |
| V3 | 4 | 429 | 123,324 | 120,549 | 50.6% | $0.0617 | $0.0603 | $1.211 |

On V1's two-task cohort, stock, V1, V2 and V3 spent $0.445, $0.537, $0.713 and $0.377 respectively. Their reasoning counts were 69.3k, 68.1k, 68.7k and 56.8k. Across all four tasks, V3's reasoning savings were concentrated in Textual (−21.5k) and True Myth (−11.0k). cattrs generated nearly as much reasoning as stock (−1.4k) over ten more requests. Narwhals used almost the same reasoning (−197 tokens).

### Allocation within non-reasoning output

Provider completion counts include reasoning. The allocation below subtracts the provider's reasoning count first and partitions the remaining tokens exactly once. Category estimates use lexical weights on logged text and arguments, rescaled to each request's recorded remainder. Replacement text and repository-writing script bodies count as implementation. Edit anchors and shell wrappers count as tool arguments. Test bodies, diagnostics and user-visible prose are allocated separately. Mixed scripts are imperfectly classified. These are estimates of billed generation, not exact tokenizer counts or lines of code added.

| Category | Stock | V1 | V2 | V3 | V3 share of all generation | V3 estimated cost |
|---|---:|---:|---:|---:|---:|---:|
| Tool arguments, commands and edit anchors | 31,914 | 10,542 | 36,851 | 24,227 | 9.9% | $0.0121 |
| Implementation and patch payloads | 42,419 | 23,570 | 59,151 | 51,929 | 21.3% | $0.0260 |
| Diagnostic scripts and probes | 22,645 | 15,825 | 26,939 | 37,968 | 15.6% | $0.0190 |
| Agent-authored tests, including temporary test bodies | 18,662 | 17,008 | 21,157 | 4,283 | 1.8% | $0.0021 |
| Intermediate commentary | 464 | 662 | 1,634 | 323 | 0.13% | $0.00016 |
| Final assistant responses | 0 | 0 | 1,090 | 1,754 | 0.72% | $0.00088 |
| Unallocated title output | 65 | 29 | 63 | 66 | 0.03% | $0.00003 |

The archived stock and V1 episodes stopped at their budget boundaries and have no final response. Every request has a provider reasoning-usage field. The title request for each episode has no reasoning or assistant text in the OpenCode trajectory, leaving **1,831 stock, 403 V1, 1,058 V2 and 1,845 V3 reasoning tokens** with counts but no text. All 1,543 main tool or answer requests matched OpenCode step counts exactly. Provider reasoning-detail text was retained and matched the displayed reasoning on all 852 reasoning segments.

| Per-request distribution | Stock mean / p50 / p90 / max | V1 | V2 | V3 |
|---|---|---|---|---|
| Reasoning tokens | 337 / 25 / 646 / 15,950 | 439 / 36 / 633 / 7,978 | 287 / 18 / 625 / 6,673 | 287 / 40 / 536 / 12,069 |
| Other output tokens | 249 / 72 / 461 / 6,104 | 436 / 89 / 993 / 5,616 | 290 / 83 / 527 / 7,639 | 281 / 75 / 621 / 6,488 |
| Provider seconds | 4.12 / 1.58 / 8.21 / 87.83 | 6.50 / 2.09 / 16.08 / 55.85 | 3.38 / 1.52 / 7.53 / 40.57 | 3.23 / 1.44 / 6.03 / 67.59 |

The average reasoning decline reflects both fewer calls and cheaper thinking on average. Holding stock's average reasoning per call constant, removing 38 calls would save about 12.8k tokens. The remaining 21.4k of the 34.2k observed decline is the lower V3 average at its observed call count. The median actually rose. V3 reduced the expensive tail, while large drafts still occur. Estimated **test generation moved into probes and implementation**, and non-reasoning expenditure rose slightly. Log output is a separate input-side quantity.

### Before and after first full pass

Each cell shows requests, reasoning/other output in thousands and inference spend. No Textual arm has a verified pass. Narwhals V2 has a passing recovered endpoint but lacks an earlier graded boundary.

| Task and arm | Through first pass | After first pass |
|---|---|---|
| cattrs stock | 38 · 32.9k/11.4k · $0.107 | 22 · 5.7k/11.1k · $0.076 |
| cattrs V1 | 38 · 32.2k/12.0k · $0.127 | 47 · 9.5k/21.6k · $0.195 |
| cattrs V2 | 69 · 31.3k/21.8k · $0.164 | 86 · 14.6k/22.2k · $0.365 |
| cattrs V3 | 29 · 30.0k/9.3k · $0.080 | 41 · 7.2k/10.8k · $0.156 |
| True Myth stock | 42 · 24.4k/18.3k · $0.117 | 33 · 6.2k/17.1k · $0.145 |
| True Myth V1 | 42 · 20.0k/18.6k · $0.107 | 28 · 6.4k/15.4k · $0.109 |
| True Myth V2 | 28 · 17.2k/14.7k · $0.086 | 23 · 5.7k/12.9k · $0.097 |
| True Myth V3 | 38 · 17.5k/14.8k · $0.075 | 21 · 2.1k/12.1k · $0.066 |
| Narwhals V3 | 133 · 19.4k/24.6k · $0.311 | 41 · 5.1k/13.1k · $0.187 |

cattrs V3 had **1,035 reasoning tokens per request** before passing, versus 867 for stock. Its cheaper first pass came despite higher reasoning density and larger returned observations (173k versus 125k characters), chiefly from requiring nine fewer turns. True Myth V3 and V2 used almost the same first-pass reasoning and action generation. V3 spent ten more turns, but its smaller accumulated context made it cheaper.

## 2. Where shorter reasoning helps

I selected short, medium and long requests across all four arms, with both passing and unsuccessful runs. Counts apply to the complete request's reasoning, including any useful analysis outside the excerpt. Alternatives are concise summaries of decisions supported by the information the agent had at the time.

| Trace | Observed behavior and useful core | Concise alternative |
|---|---|---|
| cattrs stock R37, L126 · 71 tokens | “attrs.field doesn't take compare.” This is useful recovery from a newly observed import error. A targeted declaration search would also avoid missing multiline calls. | Keep the diagnosis. Locate affected field declarations, remove the keyword and smoke-test the import. |
| True Myth V1 R17, L57 · 70 | “array helpers” and the existing result tests identify relevant examples. This is proportionate short planning. | Read both named test sections in one turn. |
| Narwhals V3 R80, L276 · 310 | “pc.min(window, min_count=min_samples) works.” Checking Arrow's quantile return shape, null behavior and minimum sample handling is a real dependency for the backend design. | Verify the return shape and underfilled window in one Arrow probe. Keep the result. |
| Textual V3 R42, L147 · 27 | The agent looked for “a widget-defined message with namespace” and read Button.Pressed. This is a useful analogy. The later implementation moved to a shared unnamespaced message while its probes listened for the same shared event. | Verify that a normal consumer receives a widget-namespaced event and observes its fields. |
| True Myth V3 R42–43, L156–161 · 181 combined | “did tests pass?” led to two executions of the same suite with tighter filters. The initial command had discarded the desired summary. | Capture the exit status and full log once, then inspect the counts and per-file coverage from that log. |
| True Myth V2 R44, L161 · 1,196 | “100% branch coverage, interesting” led to speculation about what the coverage number meant before running formatting. Coverage did not settle whether the new branches had been exercised. Checking formatting is reasonable. | Check formatter once. If behavior coverage matters, run one direct assertion of the uncertain branch. |
| cattrs stock R51, L179 · 1,205 | “Wait — 'b' absent for NotRequired TD” revisits the existing absent-field rule several times while reasoning through constructor errors and extra keys. The constructor-error case has distinct value. | Keep one raising-validator case and one present-versus-absent TypedDict case in the same probe. |
| True Myth V3 R21–22, L71–76 · 10,464 | “I have a good picture” is followed by a second broad plan. The actual actions were narrow repository inspection and an export-snapshot search. Iterable short-circuit and Task rejection timing still merit thought. | Preserve the short-circuit and rejection invariants. Check the export convention once and move into the patch. |
| cattrs V3 R17, R19, R23, L57/65/80 · 27,154 | The agent drafted the module as part of reasoning, redrafted after reading a few more details, and drafted again before emitting the write. R19 spent 12,069 reasoning tokens before a 52-token branch command. Type dispatch, missing defaults and refine invariants matter. Repeating the implementation in three scratch drafts adds little. | Record invariants and open questions. Inspect the missing helper signatures together. Write the implementation once. |
| Textual stock R71, L251 · 15,950, and V3 R45, L158 · 9,197 | Both explored genuine layout/animation and event-dispatch questions. Both also expanded long hypothetical paths before a narrow source check. V3's shorter episode still missed event delivery through the namespace a consumer used. | Separate resize from message delivery. Inspect dispatch naming, then validate a real consumer and animation interruption with a focused probe. |

cattrs V3 R41–50 is a useful contrast. It spent many rounds recovering from a partly created environment even though the system interpreter could already import dependencies. Most of those turns generated zero reasoning tokens. The fix is an early decision to use the working interpreter, not a more concise explanation. Narwhals' final 925-token testing decision at R169 similarly mixed one reasonable broad regression run with repeated reconsideration of already-established API details.

I would conservatively budget **about 7.2k V3 reasoning tokens** for verbal compression on surviving requests, and **19.5k** in an optimistic scenario. These are judgmental budgets for the reviewed long plans, repeated semantics and completion deliberation, not scored deletion spans or a random-sample estimate. They preserve the design and diagnosis core. Deleting unnecessary decisions and their subsequent actions is accounted for separately.

## 3. Batching and the execution boundary

The archive has the decoded assistant tool calls, call IDs and execution intervals in the OpenCode events. It does not have raw provider response JSON. Grouping by provider-aligned tool turn, **all eight multi-call turns overlapped in execution** (stock 3, V1 0, V2 3, V3 2). Narwhals V3 R9 and Textual V3 R4 are explicit parallel examples. The missed groups below were emitted as single-call turns. The local config allowed multiple calls, and the gateway forwards the parallel-tool flag when present. No evidence shows provider or harness serialization of emitted batches. The traces cannot reveal un-emitted tool intents.

| Example | Information already available | Composition |
|---|---|---|
| cattrs V3 R11–13 | The reasoning at R11 names TypedDicts, errors and _compat. | Retrieve three bounded sections concurrently. Retain deliberation prompted by the contents. |
| cattrs V3 R19–21 | The agent has chosen the new branch and already named the docs and changelog checks. | Branch and inspect known paths in one shell execution. Keep the follow-up if the original docs path is absent. |
| cattrs V3 R25–30 | The integration plan already includes import, method and package export. R30 already demonstrates a script followed by a smoke test. | Keep one anchor lookup, apply a coherent cross-file patch, then run the prepared smoke check. Keep the discovery and fix at R24 separate. |
| True Myth V3 R28–29 and R33–34 | After naming the Result insertion anchor, the search can return its body. Task's async-iterator edit and reading the module-level combinator anchor can use stable symbols. | Search with context in one result. Sequence the edit and targeted anchor read, then retain the decision about Task rejection and return types. |
| Textual V3 R43–44 and R47–48 | The agent already knows it needs the animation implementation and has settled the helper module design. | Merge overlapping ranges. Compose the branch creation and first write with a success guard. |
| Narwhals V3 R108–110 and R132–133 | The plan already names Expr and Series. The SQL helper and new methods share a decided interface. | Apply the Expr patch and concurrently read the separate Series file. Consolidate the two SQL edits, with no concurrent writes to the same file. |
| Narwhals V3 R98–99 and Textual V3 R71–73 | The pandas groups use a related rolling API. Textual can enumerate available tests before invoking them. | Query both pandas signatures in one Python process. Compose test-file discovery and a guarded pytest invocation. Preserve a separate decision when a test exposes new behavior. |

A request-level ledger of **new V3 opportunities** identifies **17 homogeneous** and **10 heterogeneous** removable turns. Their source requests carried about **$0.037 and $0.029** of recorded inference and **43 and 17 seconds** of provider time. A surviving request still needs to produce the useful code and consume context. The ledger counts each removed turn once, with separate entries for purely redundant decisions. It does not add the previous stock/V2 batching estimates to the new V3 totals.

## 4. Retrieval

| Recorded retrieval, heuristic classification | Stock calls / characters | V3 calls / characters | Median stock → V3 |
|---|---:|---:|---:|
| Search | 152 / 177k | 134 / 166k | 598 → 414 |
| Ranged retrieval | 128 / 405k | 112 / 261k | 2,417 → 1,276 |
| Full-file or unbounded retrieval | 17 / 227k | 18 / 197k | 7,435 → 3,556 |
| All tool results | 466 / 858k | 423 / 704k | Mean 1,841 → 1,664 |

Both frequency and size moved. The largest change came from shorter ranged reads. Full-file attempts did not decline, and 10k-character outputs fell only from 16 to 11. A search result can be more expensive than a range if it prints broad, repeated hits. The classifier assigns one category to a mixed shell tool call, so these are call-level estimates.

- **True Myth** traded the stock/early V2 large reads for a symbol and range strategy. V3 still returned 19k characters from an export scan and split several tail sections across requests. Those tails contained new information. The waste was the delivery in fragmented pages and broad index output.
- **cattrs** explored the legacy cattr package before finding the active implementation. A scoped class and helper search would have identified converters, dispatch, errors and TypedDict behavior earlier. The first converter read was capped at 50 KB. The next two broad reads supplied real helper semantics alongside unrelated code. The separate errors and compat requests could have followed their earlier named plan in one bounded batch.
- **Textual** repeated the same _scroll_to lookup with overlapping ranges. Its full git diff returned 18.6k characters when the pending question concerned follow-state transitions and the example. A file-scoped diff would have retained those hunks.
- **Narwhals** performed multiple narrow searches for essentially the same backend map, followed by a 15.4k-character repo-wide rolling-method dump at R138 after the SQL behavior was settled. The query returned many established cumulative and rolling methods. A scoped symbol list would have identified any API index omissions with much less output.

## 5. Work after the first pass

Post-pass labels describe the dominant purpose of each request. Mixed calls and repeated thinking inside them remain multi-purpose. The table should not be read as an avoidable-cost total.

| Run | Useful verification and repairs | Delivery and review | Temporary probes or new tests | Environment, repeated checks or scope extension |
|---|---:|---:|---:|---:|
| cattrs stock | $0.030 | — | $0.046 | — |
| cattrs V3 | $0.011 | $0.039 | $0.037 | $0.069 |
| True Myth stock | $0.024 | $0.008 | $0.113 | — |
| True Myth V3 | $0.005 | $0.009 | $0.041 | $0.011 |
| Narwhals V3 | $0.032 | $0.065 | $0.064 | $0.026 |

Some probes deserve to survive. cattrs found a registered hook compatibility question. Narwhals verified cross-backend behavior and corrected doctest output. Stock True Myth's type-check reported real TS narrowing errors after the runtime verifier passed, so the repair and retest were reasonable. User-requested commits and a final diff review are delivery. These checks do not become waste merely because the hidden verifier passed earlier.

Other cases violate an instruction whose preconditions were already met. True Myth V3 reran pnpm test for different output filters without a source change, then created and debugged disposable tests that asserted display formatting. cattrs V3 reran the same **61s and 63s** broad suite around docstring-only implementation changes and tried a broken environment after a viable system interpreter had been identified. Narwhals V3 spent several rounds correcting a NaN comparison in a random parity probe, then retried unavailable tooling. Textual V3, which never passed, repeatedly tested with the same missing snapshot fixture and used substantial verification effort on its own shared-message handler. Its example passed that self-consistent probe while missing widget-namespaced consumers. An evidence-based stop rule should preserve an actual caller check for that interface.

The traces suggest three causes. The instruction is advisory, and the agent often prefers an acknowledgement after an edit. Logs piped through tail or grep create an artificial need to rerun commands. Fresh issues such as typing diagnostics, unavailable tools and unfamiliar backend behavior sometimes require real follow-up. These cases need different responses. Captured logs and explicit risk-based stopping criteria address the first two without banning justified checks.

## 6. Provider economics and scenarios

| Arm | Uncached input price paid | Cached input price paid | Reasoning output | Other output |
|---|---:|---:|---:|---:|
| Stock | $0.101 | $1.263 | $0.079 | $0.058 |
| V1 | $0.079 | $0.390 | $0.034 | $0.034 |
| V2 | $0.094 | $1.354 | $0.073 | $0.073 |
| V3 | $0.082 | $1.007 | $0.062 | $0.060 |

Every record reconciles to $0.15 per million uncached input tokens, $0.03 per million cache-read tokens and $0.50 per million output tokens, with no cache-write charge. Cached reads account for **$0.257 of the $0.290** observed savings, or 88%. V3 paid for 33.56M cache reads versus 42.11M. Using stock's average context as a reference, the reduction of 38 calls explains about **3.43M** of the cache-read decline. The shorter average prefix on surviving calls explains the remaining **5.13M**. Reasoning-only compression saves little money directly at this price mix. It can save more time than dollars.

The gateway used non-streaming upstream requests and relayed synthetic streaming events after completion. Recorded seconds combine serving, transport and serialization. There is no upstream first-token timestamp or separate prefill, queue or decode measurement. Excluding title requests, Spearman correlation between completion tokens and latency was **0.90 stock and 0.94 V3**, versus **0.14 and 0.17** for uncached input and **0.39 and 0.40** for cached input. V3 median latency across increasing completion bins was **0.89s** (0–127), **1.83s** (128–511), **4.27s** (512–2,047) and **14.93s** (2,048+). The V3 2,048+ bin still had p90 **45.45s**. Generation volume is the strongest measured predictor. Short-call latency suggests a fixed-cost component, and the spread within bins leaves room for serving variability. The records cannot divide elapsed time among those causes.

| Additional V3 savings | Conservative | Optimistic |
|---|---:|---:|
| Verbal reasoning compression on surviving requests | $0.004 | $0.010 |
| Homogeneous batching | $0.026 | $0.032 |
| Heterogeneous batching | $0.019 | $0.024 |
| Redundant pre-completion decisions | $0.007 | $0.007 |
| Unnecessary post-completion work | $0.060 | $0.072 |
| Smaller observations on surviving requests | $0.007 | $0.021 |
| Further conditional deletions | — | $0.082 |
| **Additional savings versus observed V3** | **$0.123** | **$0.247** |
| **Projected total inference, four tasks** | **$1.088** | **$0.963** |
| **Total reduction versus stock** | **27.5%** | **35.8%** |

The budgets use disjoint sets of removed requests. Replacement-work allowances retain 10–35% of their gross recorded costs. The observation scenario only shrinks selected outputs on retained requests, and credits a finite 10- or 26-request retention horizon with 0.22 or 0.30 tokens per removed character. It credits only cached pricing and does not count any future context benefit from removed tool results or shortened reasoning. These are counterfactual budget estimates, not measured time or accuracy. The conservative batching set alone occupied about **60 gross provider seconds**. The large patch-generation requests in those groups still have to generate their code.

A 40% total reduction requires a further **$0.063** beyond the optimistic scenario, equivalent to about **2.1M cached tokens** at the recorded rate. A 50% reduction requires about **$0.213**, or **7.1M cached tokens**. Forty percent is plausible with stronger context and stopping controls if verified at comparable quality. Fifty percent is not supported by the observed prompt-only changes or by reasoning compression alone. Textual's lower feature score is also a reminder that cheaper termination can hide an accuracy tradeoff.

## 7. Distillation readiness and next decision

| V3 trajectory | Median request input | Peak input | Peak input plus output | Main-run reasoning tokens on requests with preserved text | Main-run other generated tokens |
|---|---:|---:|---:|---:|---:|
| cattrs | 111,180 | 127,561 | 128,165 | 36,930 | 20,103 |
| True Myth | 64,913 | 99,059 | 99,466 | 19,065 | 26,840 |
| Narwhals | 86,120 | 158,008 | 158,325 | 23,695 | 37,611 |
| Textual | 81,446 | 133,581 | 134,162 | 41,789 | 35,929 |

V3 preserves about **241,962 main-run assistant tokens** by provider accounting, including reasoning. Comparable upper bounds for stock, V1 and V2 are 271,772, 135,277 and 290,872. They are accounting counts for potentially usable targets, before filtering, retokenization, masking or removing wrapper tokens. Stock peak input reached 173,311. V1 peaked at 142,344 and V2 at 163,122. Some contexts would need deliberate truncation or shorter windows for models deployed at 128k.

The raw trace holds reasoning text and matching provider reasoning details, user-visible prose, normalized tool calls, returned observations, IDs and execution timestamps. The task instructions and exact addenda are on disk. Prompt audits show the same stock system hash across arms. The staged stock template's digest did not match the live expanded system block, and no per-request provider messages, tool schemas, token IDs or logprobs were archived. The reconstructed trajectory JSON starts with a synthesized user step. This is adequate for reviewed, masked action distillation, with context reconstructed and documented. It is insufficient for exact wire replay or teacher-distribution matching.

I found no recorded completion-length stop or explicit compaction event in these twelve episodes. Each has one untraced title call. Explicit cap or saved-output markers occurred in **two stock, one V1, four V2 and one V3** tool results. Additional native read metadata marks normal offset/limit pagination, which I did not count as provider truncation. Any capped observation used for a training example needs to preserve what the agent actually saw and flag the missing remainder.

Prioritize **observable scheduling behavior** for instruction distillation: parallelize independent reads, guard known edit-and-check sequences, use compact symbol retrieval, and read a stored log instead of rerunning a test. Use **verified trajectory selection or cost-aware RL** for the harder choices: deciding how much reasoning a genuinely ambiguous problem needs, recognizing unresolved correctness risk, selecting independently useful checks and deciding when to stop. Preserve examples where a second probe catches a real bug. Filter post-pass work by what was justified by visible evidence rather than stamping the grader's first-pass point as a training label available to the model.

Run **unchanged V3 on unseen tasks** before adding more general prompt prose. The current prompt already states most batching rules that the model missed. If testing one additional intervention, make it a separate arm with retained full test logs and a completion rule that requires a named remaining risk or a changed implementation before another broad check. Keep a normal-consumer check for public interfaces. Compare against matched stock at the same budget, and make quality and cost-to-first-pass the primary outcomes.
