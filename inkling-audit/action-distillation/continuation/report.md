# Inkling continuation scores and real-repository action pilot

**The first-call stop boundary is a real bottleneck on the selected integration and mixed-work states.** It behaves differently on straightforward retrieval. The official Tinker scorer assigned high probability to the next correct file read when it was serialized with ordinary arguments, and very low probability to some equivalent argument spellings. The smallest useful training comparison is therefore between the two loss masks on the same examples, with separate scores for valid continuation and appropriate stopping.

Frozen V3 and both demonstration variants were preserved. Variant A stays available for a later small end-to-end comparison because its reviewed operation coverage improved by 10.4 points in the earlier next-response study. This work used inference and validation only. Frozen candidate hashes · [Earlier few-shot results](../few-shot/experiment/report.md)

## Direct continuation probabilities

Tinker scored the original Inkling 2 Small checkpoint, `thinkingmachines/Inkling-2-Small`, using `compute_logprobs` on actual token IDs supplied by `tml-renderers 0.5.0`. For each decision, the input includes the exact captured messages and schema and the first original call through its `end_message` token (200010). The verified local rendering ends immediately before an original stop (200006) or, for the genuine two-edit response, the observed second model header (200001). The scoring requests append each candidate suffix and read its teacher-forced token log probabilities. The matched V3, A and B conditions hold the first call and any captured current reasoning fixed at Medium effort 0.7. The separate original-Max condition uses the captured stock instructions and 0.99 effort. A few locally rendered lengths differ slightly from Prime Intellect's reported input counts. The exact private provider token stream and its decoding rules were unavailable. [Tinker scoring interface](https://tinker-docs.thinkingmachines.ai/tinker/api-reference/samplingclient/) · Boundary and provenance audit · Exact token inputs

Each cell orders conditions **V3 / A / B**. Conditional exact-call log probability is the sum after the first model header through the end of the reviewed calls, before the stop. It measures a particular token sequence. The data files provide both probability and natural log probability for every measurement.

| Archived decision | Stop after first call | Next model header after first call | ln P(exact reviewed continuation given header) | Stop after reviewed batch |
| --- | --- | --- | --- | --- |
| Textual R4, bounded second widget read | 21.48% / 5.53% / 14.14% | 78.52% / 94.47% / 85.86% | −30.62 / −31.22 / −23.14 | 99.80% / 99.73% / 99.50% |
| cattrs R9, two further reads | 28.57% / 16.70% / 0.0024% | 71.43% / 83.30% / 99.998% | −34.35 / −33.83 / −28.71 | 99.98% / 99.96% / 99.78% |
| Textual R116, exact original second edit | 99.51% / 99.40% / 92.85% | 0.489% / 0.605% / 7.146% | −9.15 / −9.31 / −8.00 | 52.97% / 49.54% / 39.98% |
| True Myth R33, Result edit and independent Task search | 99.968% / 99.964% / 99.390% | 0.0320% / 0.0359% / 0.6102% | −104.06 / −94.83 / −77.72 | 99.66% / 99.80% / 99.92% |
| Textual R35, search result required | 99.9995% / 99.9999% / 99.9992% | 0.000461% / 0.000106% / 0.000834% | — | — |

- **Argument choices matter.** In Textual R4, scoring the actual path-only RichLog read instead of the bounded read raised its conditional exact probability given continuation to at least **99.994%** in all three variants. For cattrs R9, the next path-only package read reached **99.8–99.9%** conditional probability. These are alternative serializations or prefixes of a valid plan. The low probabilities for the longer strings cannot stand in for total probability of performing the work.
- **The mixed-work bottleneck survives the first call.** On True Myth R33, removing the captured current reasoning while keeping the same first call and prior history raised header probability from **0.032% to 1.66%** with V3 and from **0.610% to 12.96%** with B. The particular edit-plus-search sequence remained extremely unlikely. This intervention changes current reasoning content and its token count together, and the result comes from one state.
- **Native history can change a narrow decision without fixing the policy.** For the Textual R116 edit pair, B raised the header probability from **0.489% to 7.146%**, while the probability of stopping after the exact second edit fell from **53.0% to 40.0%**. The original Prime Intellect response did produce both edits. One realized action on that route does not measure the Tinker checkpoint's probability. The earlier live diagnostic showed OpenCode can parse multiple calls and a strict routing request rejected the explicit parallel-tool flag. The Tinker scores use no OpenCode execution loop or provider tool-call finish labels. Primary Tinker scores · Argument and reasoning controls · Serving-path diagnostic

## Why the simple prefixes batched

| V3 input before the sampled response | Archived decisions | Fresh Medium decisions |
| --- | ---: | ---: |
| Prefixes | 24 | 3 |
| Median input tokens | 95,923 | 5,902 |
| Input token range | 10,965–202,631 | 5,899–6,051 |
| Median previous tool-bearing assistant turns | 37.5 | 1 |
| Previous single-call turns / tool-bearing turns, pooled across prefixes | 1,353 / 1,363 | 3 / 4 |
| Tool menu | 10 tools | 4 tools |
| Effort of recorded histories / replayed decisions | Max / Medium | Medium / Medium |

The two eligible fresh tasks already exposed their relevant file paths or exact short replacement anchors. All arms batched those tasks. The third fresh task was adaptive. It sometimes read both implementations before the production selector established which file mattered. Tinker gave the header more than **99.998%** probability on that fresh adaptive state, while assigning the archived adaptive decision an almost certain stop. The task needs a dependency-sensitive decision rather than a higher continuation rate everywhere.

The matched tool-menu experiment restored all ten archived tools to each fresh V3 prefix without changing the live history or effort. Both menus yielded **4/4 valid batches** on the two eligible tasks. The larger schema also brought these contexts to about **10.1K tokens**, close to Textual R4 at 11.0K, where batching was also frequent. In a separate matched replay of six archived decisions, changing requested effort from Medium to Max increased reasoning from **795 to 1,818 tokens** across 12 responses each, while the number of multi-call responses moved from **1 to 2**, all at Textual R4. The three integration or mixed-work prefixes still produced zero multi-call responses at either effort.

The available matches weaken a tool-count-only or effort-only explanation. They do not isolate the effect of context length, the preceding single-call pattern or task complexity. Those factors travel together in this sample. Cattrs R9 still batched at roughly 45K tokens when sibling reads were straightforward. Narwhals R10 emitted no valid batches at roughly 19K tokens while the agent was mapping separate backends. Context measurements · Matched replays · Matched Tinker tool-menu scores

## Real-repository action pilot

The pilot produced **28 reviewed decisions**, with **19 training and 9 repository-disjoint validation** decisions. The repositories were Humanize, PrettyTable, more-itertools, Boltons, Click and python-tabulate. Each task has a pinned commit, its source URL and the original MIT or BSD license notice. Boltons and python-tabulate are held out from the pilot's training split. True Myth, cattrs, Narwhals and Textual were kept outside the dataset. The collection used real Inkling Medium responses with the pinned OpenCode prompt and compatible tool schemas. There are **24 native OpenCode decision states and 4 fallback capture states**. The fallback used the same provider model and a bounded read/edit adapter against the real repositories when local capture stalled. Three completed checkpoints passed functional probes and focused real tests. The read-only rows make no claim about eventual task completion. Repository provenance and reviewed targets · Native and fallback capture

| Pilot measurement | Result |
| --- | ---: |
| Adaptive or check-after-write stops | 12 |
| Homogeneous / heterogeneous batches | 5 / 5 |
| Coherent multi-file edits / same-file consolidations | 4 / 2 |
| Rows retaining captured current reasoning as masked context | 11 |
| Rows preserving the original first call | 26 |
| Mutating rows matching the archived relevant worktree checkpoint | 7 |
| Historical context min / median / p90 / max | 6,832 / 10,637 / 26,486 / 34,763 tokens |
| Loss-bearing tokens across both splits, full action / continuation-focused | 9,977 / 6,161 |

The validator required later paths and edit anchors to be available in the starting prefix. It replayed the original and reviewed actions on isolated checkouts, checked scoped reads and searches, rejected conflicting writes, and compared results across action orderings. For example, the more-itertools `nth_or_last` implementation edit can run with the already-read type stub edit in a separate file. In Humanize, the source formatter and previously read regression anchor can be edited together without the intervening source reread. The same-file merge cases produce one coherent edit and retain full loss on that replacement. Ripgrep matches were put in a deterministic order for replay equivalence.

The **full-action** representation supervises the complete reviewed action suffix and final turn stop. The **continuation-focused** representation also masks the preserved first call through its `end_message`, leaving the next framing token or the correct stop as the first supervised token. On an adaptive single-call row, this supervises just the stop at that boundary. Both formats store `loss_mask_from` as a zero-based offset into the unshifted `input_ids`. For causal cross-entropy, align the weights for original token indices 1 onward with the shifted target sequence. Neither representation applies loss to captured reasoning. The raw model-visible histories, schemas, revisions and license notices remain in the local capture. Full action data · Continuation-focused data · Functional checks

The repository licenses were verified locally. Prime Intellect's published terms assign Output to the customer subject to third-party terms, OpenRouter points to the model terms for outputs, and the Inkling 2 Small release lists Apache 2.0. Preserve those provenance records with derived examples. [Prime Intellect terms](https://www.primeintellect.ai/terms-of-service) · [OpenRouter terms](https://openrouter.ai/terms/) · [Inkling 2 Small license](https://huggingface.co/thinkingmachines/Inkling-2-Small)

## Cost and minimal training comparison

The six-repository collection accrued **$0.129** in billed model calls, including the fallback. The 36 matched OpenRouter diagnostic responses added **$0.169**. The 34 Tinker boundary states represent about **3.71M input tokens** if every scoring request misses cache, or **about $1.11** at the published uncached input price. That last figure is a cold-input estimate. Tinker scoring can reuse shared prefixes.

A 280-example corpus at the pilot yield implies roughly **60 repository tasks** and **$1.29** in collection inference if the pilot mix and cache conditions hold. Budget independent review and isolated tests separately. For 240 training examples at about 14K tokens each, budget **$5.04 per epoch per arm** at $1.50/M tokens, before evaluation. A comparison using the pilot's **17 shared training rows with preserved first calls** processes 221,552 tokens per epoch, or **$0.33 per arm per epoch**.

Use Inkling 2 Small 64K at fixed effort 0.7, rank-16 attention and MLP LoRA, unembedding off, AdamW at a provisional learning rate of `5e-5`, and four examples per update. Start both masks from the same weights and use the same 17 rows and order. Score before training and after each of two proposed passes using the nine repository-disjoint validation decisions. Record next-header and stop calibration, valid continuation, equivalent applied edits, and premature continuation on adaptive states. Compare against frozen V3 and keep Variant A available as a separate prompt-only reference. No LoRA run has started. [Published model pricing](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/)
