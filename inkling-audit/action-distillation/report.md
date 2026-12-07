# Inkling next-action batching diagnostic and distillation pilot

The tested Prime Intellect route can return multiple tool calls, and the pinned OpenCode stack processed both same-tool and mixed-tool arrays. Naming the actions explicitly helped on one familiar read pair but did not improve batching overall in ten paired decisions. Keep V3 frozen. The separate-task pilot verified the path from a captured Inkling decision to an executable, native-rendered training target. The next step is to validate that pipeline on real repositories before committing to the full dataset or starting LoRA training.

## Ten-prefix diagnostic

Each pair used the same archived messages, tool schemas, Inkling Medium settings and pinned Prime Intellect FP4 route. The comparison added a privileged, state-specific message identifying operations that could be attempted with the evidence already available. There was one sample per arm per prefix. The sampled actions were inspected without execution. State-specific hints · Per-response metrics and raw payload checksums

| Measured | Frozen V3 | V3 with state-specific hint |
| --- | ---: | ---: |
| Responses with multiple calls | 2/10 | 1/10 |
| Same-tool / mixed-tool arrays | 1 / 1 | 1 / 0 |
| Raw tool calls | 13 | 11 |
| Reasoning / other generated tokens | 1,689 / 1,208 | 2,980 / 1,224 |
| Input tokens / cache reads | 700,667 / 700,160 | 701,487 / 62,592 |
| Mean provider response time | 3.38 s | 6.40 s |
| Billed API cost | $0.02253 | $0.09981 |

- On **Textual**, the control read Log and the hint returned two native reads, one each for Log and RichLog. On **cattrs**, both arms returned one converter edit even when the hint explicitly named the independent package export edit. On **True Myth**, one hinted response retrieved Task and the index in a single shell command. The last example improved composition in that response without widening the tool-call array. The table measures array width. Raw diagnostic samples
- With `parallel_tool_calls: true` and strict parameter routing, the route returned HTTP 404 because no endpoint matched the requested parameters. The route metadata omits the flag. A permissive request returned two reads, which shows that the request was accepted but leaves forwarding of the flag unconfirmed. Successful requests reported `tool_calls` as both their normal and native finish reason. The successful diagnostic calls cost **$0.12272501**, including the permissive probe. The strict failure had no usage quote, and the ledger retained a **$0.01534475** reservation. Route metadata · Raw flag probes
- Synthetic `read + read` and `read + todowrite` responses passed through the original broker’s SSE conversion and OpenCode 1.19.6. Both operations ran, and both observations were attached to the corresponding calls in the next outgoing request. This verifies downstream parsing for the two tested array shapes. The provider’s private native token stream was unavailable, so the diagnostic cannot separate model preference from possible upstream shaping. Homogeneous replay · Mixed-tool replay

The two arms had very different cache hit rates. Their observed cost and latency include that difference. The ten pairs also support only a descriptive comparison of sampling behavior.

## Separate-task pilot

The pilot collected 35 Inkling Medium requests across nine original virtual text repositories and used 14 GPT-6.1 Sol Medium Flex reviews. All 49 requests succeeded. The tool interpreter executed fixture reads, edits, searches and constrained shell operations. It used captured OpenCode schemas for its tool subset and a fixture-specific Bash description. The four DeepSWE repositories were used only for the earlier diagnostic. Fixture sources · Collected runs and review records

| Pilot measurement | Result |
| --- | ---: |
| Validated, native-rendered targets | 11 |
| Train / task-disjoint validation | 8 / 3 |
| Homogeneous / heterogeneous / coherent edits / ordered / adaptive | 5 / 1 / 1 / 2 / 2 |
| Prefix tokens, min / median / empirical p90 / max | 6,093 / 6,109 / 6,189 / 6,642 |
| Supervised suffix length | 36–128 tokens |
| Supervised tokens across all targets | 880 |
| Billed Inkling collection / GPT review | $0.01329 / $0.11587 |
| Total billed API cost | **$0.12915** |

The reviewed targets preserve what the model could know at the decision point. In **marsh-units**, the initial target is a read batch. Two verified, disjoint edits become available only after both exact anchors have been read and the source edit has succeeded. In **kiln-rotation**, the next assistant turn can edit the already-read schedule and retrieve the independent release-log instructions in the same response. In **tile-inventory**, one guarded shell call normalizes an input and validates its output. In **reading-room**, the initial turn can read the registry, and only the following prefix establishes the active policy path. GPT’s first proposals for the three edit fixtures were read batches. The edit targets were withheld at those prefixes because OpenCode required a prior native read. Coherent edit · Mixed tools · Guarded command · Adaptive lookup

The validator checked schemas, prior-read evidence, successful retrieval and exact worktree equivalence against a fixture reference. It rejected five deliberate bad cases covering a guessed adaptive path, an unread edit, colliding writes, a reversed producer/consumer command and an unrelated write. This demonstrates the checks on a constrained interpreter. Real repository replay, broad search-output equivalence and regression-test coverage remain to be established. The two adaptive examples also come from the same task, so they demonstrate sequencing but provide little evidence about diversity. Negative checks

Every accepted example was rendered and parsed by `tml-renderers==0.5.0` using `Inkling2(0.7)`. The native completion and SFT prefixes had identical local token IDs, and all 11 native prefix lengths equaled reported provider input counts. The latter check compares lengths because provider token IDs were unavailable. Original wire histories preserve reasoning fields and tool schemas. Local rendering canonicalizes duplicate reasoning fields, masks the prefix, then supervises the entire assistant action suffix. That suffix includes the transition from the first call to each later call and exactly one final `ModelEndSampling` token (`200006`). No target adds a fabricated reasoning trace. Renderer report · Tokenized pilot targets and loss masks · [Renderer implementation](https://tinker-docs.thinkingmachines.ai/cookbook/inkling/tml-renderers/) · [Effort conditioning](https://tinker-docs.thinkingmachines.ai/cookbook/inkling/thinking-effort/)

## Proposed 280-example dataset

| Decision class | Train | Validation |
| --- | ---: | ---: |
| Independent searches and reads | 50 | 8 |
| Independent mixed-tool batches | 50 | 8 |
| Coherent multi-file edits | 45 | 8 |
| Predetermined ordered operations | 45 | 8 |
| Adaptive or necessarily sequential decisions | 50 | 8 |
| **Total** | **240** | **40** |

1. **Collect from separate repositories.** Start with a small set of licensed repositories and original maintenance tasks with deterministic checks. Use the pinned OpenCode harness, frozen V3 and Inkling Medium. Capture exact wire histories, schema versions, provider route and effort, worktree snapshots, tool results and usage. Preserve task, repository, task family, and generator-template identifiers. Group related tasks before splitting and deduplicate near-identical action states across splits. Keep True Myth, cattrs, Narwhals and Textual outside the collection pool.
2. **Find grounded opportunities.** Flag multiple known paths, a write with visible anchors plus an independent lookup, disjoint updates to one API, and fixed producer/consumer workflows. Retain prefixes where the right choice is a single retrieval or a stop after enough work. Original later turns can help find candidate prefixes. Provide the GPT reviewer only the exact prefix and tool declarations, with no future tool output, solution patch or test result. Require each target to cite the visible evidence for its arguments, list dependencies and identify deferred actions. Store reviewer rationale as metadata.
3. **Validate on the captured state.** Execute proposed operations in isolated worktrees with pinned dependencies. Compare allowed write sets, meaningful diffs, focused tests and agreed retrieval facts with an independent reference. For concurrent calls, check read and write overlaps and replay alternative orders when warranted. For ordered commands, test both successful execution and a failed prerequisite. Reject or adjudicate ambiguous targets, then sample accepted and rejected records for a second review. Keep alternative valid next actions in the evaluation rubric so scoring does not demand the teacher’s exact command.
4. **Render and audit.** Keep raw histories separate from the renderer derivative and preserve their linkage by hash. Round-trip every candidate through the Inkling-native parser and verify schemas, prefix parity and the single final turn boundary. Log candidate yield, rejection reasons, reviewer disagreement, replay success, distribution by repository and decision class, and context p50, p90 and max. Allocate 112 prefixes through 8K, 112 from 8–16K and 56 from 16–32K. Preserve raw captures that exceed the proposed 48K collection ceiling. These are sampling targets. The pilot itself covered only roughly 6.1–6.6K.

**Construction budget.** A planning range of 50–70 tasks, 15–25 Inkling requests per task, and mean request input/output of 10–16K/0.3–0.7K gives 7.5–28M Inkling input tokens and 0.225–1.225M output tokens. At the observed rates of $0.15/M uncached, $0.03/M cache reads and $0.50/M output, this is **$0.70–$2.80** assuming 60% cache reads, or **$1.24–$4.81** with no cache reads. For 350–500 GPT reviews or adjudications at 12–24K input and 0.5–1K output per review, use **$6.13–$17.50** at observed uncached Flex rates of $1.25/M input and $5/M output. That puts the combined **API-only** forecast at about **$7–$20** with the assumed Inkling cache rate, or **$7–$22** with cold Inkling input. Sandbox compute and manual review time are separate. The assumptions should be replaced with real-repo yield, token, compute and review measurements from the first 20–30 accepted examples. [Machine-readable dataset and training design](dataset-plan.json)

## Minimal LoRA experiment for review

Use Tinker Inkling 2 Small 64K at fixed effort 0.7. Start with rank-16 attention and MLP LoRA, unembedding disabled, AdamW at a provisional `5e-5`, and eight examples per update. Score checkpoints after 30 and 60 updates, with at most two passes through the 240-example training set. Train only on the reviewed assistant suffix. At an assumed mean of 12.4K total tokens per example, each epoch processes about 2.98M tokens and costs about **$4.46** at $1.50/M training tokens, or **$8.93** for two epochs. This estimate excludes evaluation inference and any additional billing due to batching or implementation choices. [Tinker pricing](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) · [Learning-rate guidance](https://tinker-docs.thinkingmachines.ai/changelog/cookbook/)

Compare the adapter and unchanged base weights with the same V3 prompt, native tools, settings and serving route. On the 40 task-disjoint decisions, score useful operation coverage, valid homogeneous and heterogeneous batches, guarded composition, invalid or redundant operations, adaptive waits, and reasoning/output tokens. Take two samples per prefix per checkpoint if affordable and estimate paired uncertainty by task. Advance only if coverage and valid batching improve without increasing invalid actions or degrading adaptive decisions, and inspect regressions by decision class. For a promising checkpoint, use fresh full-trajectory tasks and the four held-out DeepSWE development tasks as a separate end-to-end check of correctness, cost and time to first passing checkpoint. An untuned base effort sweep can show whether the learned gain is available by changing effort alone. Training has not started.
