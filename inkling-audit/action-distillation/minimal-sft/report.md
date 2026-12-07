# Inkling action SFT learning check

Full action-suffix supervision (Arm A) was the stronger arm. At epoch two it raised reviewed operation coverage from **48.5% to 70.6%** on training samples and from **61.1% to 72.2%** on repository-disjoint samples. Held-out valid batches rose from **2/12 to 3/12**, with the extra batch coming from one tabulate decision. Both final adapters produced **six conflicting held-out calls**, up from two for the base. The pilot establishes that the pipeline can teach next-action behavior. The small, concentrated batching gain and higher conflict count leave practical scheduling efficiency unproven.

Continuation-focused supervision (Arm B) learned to stop on the training states that required another observation. Its training valid batch count stayed at 2/16, and held-out coverage ended close to the base at 63.9%. Arm A's larger training improvements and narrower held-out changes are consistent with overfitting or insufficient decision diversity.

## Matched dataset and runs

| Split | Repository | Exact IDs |
| --- | --- | --- |
| Train | Humanize | `humanize-native-01`, `humanize-native-02`, `humanize-native-03`, `humanize-native-11`, `humanize-native-13` |
| Train | Click | `click-native-02`, `click-native-03`, `click-native-06`, `click-native-07` |
| Train | PrettyTable | `prettytable-native-02`, `prettytable-native-03`, `prettytable-native-04`, `prettytable-continued-13` |
| Train | more-itertools | `more-itertools-native-02`, `more-itertools-native-03`, `more-itertools-native-04`, `more-itertools-continued-11` |
| Validation | Boltons | `boltons-native-01`, `boltons-native-02`, `boltons-native-03`, `boltons-native-04` |
| Validation | python-tabulate | `tabulate-native-02`, `tabulate-native-03`, `tabulate-native-07`, `tabulate-native-13`, `tabulate-continued-12` |

The shared training subset excludes `humanize-native-10` and `more-itertools-continued-09` because the reviewed action changes the first call. No replacements were added. Training and validation used separate repositories. True Myth, cattrs, Narwhals and Textual were outside this dataset. Rendered prefill lengths ranged from 6,850 to 34,763 tokens in training (median 9,719) and from 6,832 to 26,486 in validation (median 10,918). Eight training states and six validation states called for multiple operations. The remaining nine and three required stopping for an observation. Training manifest · Dataset review

The source manifests record pinned commits and MIT licenses for Humanize, more-itertools and python-tabulate, and BSD-3-Clause licenses for Click, PrettyTable and Boltons. Source manifests

Both independent adapters started from Inkling 2 Small 64K with Medium effort (0.7). They used rank-16 LoRA on attention and MLP, with unembedding disabled, AdamW at 5e-5, betas 0.9 and 0.95, epsilon 1e-12, zero weight decay, and seed 61206. Both arms followed the same ordered batches. Each epoch comprised four four-example updates and a one-example update to retain all 17 examples. Training and sampler checkpoints were saved after each epoch. Below, A1 and B1 denote epoch one, and A2 and B2 denote epoch two. Training manifest · Checkpoint manifest

## Loss-mask audit and training curves

The arms used identical native token sequences, including the input history, effort and reviewed targets. Both mask compatible captured reasoning where present. A supervises the full reviewed tool-action suffix. B starts immediately after the first call's `end_message` (200010), with either `message_model` (200001) for another call or `ModelEndSampling` (200006) for immediate stopping. Every target ends with `end_message` followed by `ModelEndSampling`. Before optimizer updates, both datums were checked against `tokens[:-1]` as inputs, `tokens[1:]` as targets, and the one-position-shifted loss mask. Every example had a nonempty supervised suffix. Preflight · Training implementation

Tinker's built-in cross entropy returned the sum of token losses weighted by the supplied weights. The Cookbook's per-example mean supplied total weight **1.0** each for the one-token adaptive stop `humanize-native-01` and the 1,032-token multi-call `humanize-native-11`. Each supervised token in the latter therefore received about 1/1,032 of the weight of the single-token stop. In the forward-only control, unnormalized weights gave the examples total weights 1 and 1,032, and server `loss:sum` changed from 0.114891 to 85.855185. Both training arms used the per-example mean. Preflight · [Tinker cross entropy](https://tinker-docs.thinkingmachines.ai/tinker/losses/cross-entropy/)

In B, the nine necessary-stop rows supply nine units of weight to the immediate stop token. With the terminal stop tokens from the other eight rows, stop tokens total **9.085 of 17 units (53.4%)**. All other structural boundary tokens together carry **0.254 units (1.5%)**, including the next-message headers on continuation targets. A puts **1.2%** of its weight on stop tokens and **4.3%** on other boundaries. These are objective weights before accounting for loss size and gradients. Training curves and token weights

| Arm and epoch | Per-update weighted NLL per example, in run order | Epoch weighted NLL | Stop NLL | Other boundary NLL | Ordinary action NLL |
| --- | --- | ---: | ---: | ---: | ---: |
| A1 | .06246, .06130, .06242, .02416, .22328 | .06263 | .08532 | .28715 | .05207 |
| A2 | .03546, .01616, .08693, .02289, .01196 | .03869 | .04363 | .19077 | .03168 |
| B1 | .12418, .14358, .06439, .04689, .57548 | .12304 | .08188 | 2.14829 | .10468 |
| B2 | .03841, .01252, .23761, .00203, .00001 | .06837 | .00843 | 1.85511 | .08019 |

Epoch NLL weights each example equally. Token-class NLL divides the weighted class loss by that class's weight. Compare epoch curves within each arm because their supervision masks differ. Full metrics

## Teacher-forced evaluation

All five models used the same Tinker stack, frozen V3, archived tool schemas and native renderer. Each checkpoint was evaluated on all 26 states, for **130 teacher-forced decisions**. The gate is scored immediately after the original first call. The continuation score sums log probabilities of the reviewed additional action tokens given the next header and excluding the terminal stop. The final stop is scored after the complete reviewed batch. Probabilities below are state means, conditional sequence scores are medians in nats, and action losses are token means over the same full suffix for each model. Evaluation implementation · Per-state evidence and aggregates

| Split | Model | Batch gate P(stop / header) | Adaptive gate P(stop / header) | Continuation log P given header | P(stop after batch) | Boundary NLL | Ordinary action NLL |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | Base | 75.88 / 24.12% | 93.12 / 6.88% | −6.33 | 98.91% | .621 | .0437 |
| Train | A1 | 73.00 / 27.00% | 94.72 / 5.28% | −5.22 | 98.58% | .487 | .0377 |
| Train | B1 | 76.62 / 23.38% | 98.28 / 1.72% | −5.07 | 98.82% | .538 | .0411 |
| Train | A2 | 65.85 / 34.15% | 95.76 / 4.24% | −2.74 | 97.44% | .280 | .0252 |
| Train | B2 | 72.76 / 27.24% | 99.95 / 0.05% | −3.21 | 98.90% | .446 | .0338 |
| Validation | Base | 55.67 / 44.33% | 98.54 / 1.46% | −4.60 | 99.66% | .308 | .0356 |
| Validation | A1 | 49.18 / 50.82% | 97.90 / 2.10% | −5.17 | 99.24% | .256 | .0334 |
| Validation | B1 | 56.10 / 43.91% | 98.78 / 1.22% | −5.16 | 99.43% | .319 | .0350 |
| Validation | A2 | 39.45 / 60.55% | 94.35 / 5.65% | −5.09 | 97.39% | .170 | .0340 |
| Validation | B2 | 57.07 / 42.93% | 99.28 / 0.72% | −4.63 | 99.26% | .306 | .0323 |

A2 increased the held-out continuation gate by 16.2 percentage points. Its median score for the exact additional actions did not improve. On adaptive validation states the mean teacher-forced stop probability fell by 4.2 points, even though the sampled count of proper adaptive stops rose by one. B2's training stop gate approached saturation while its held-out batch header stayed near the base. On the narrower continuation mask, held-out boundary NLL was .617 for base, .339 for A2 and .612 for B2. Ordinary continuation NLL was .0578, .0548 and .0517 respectively. Full metrics

Reversing JSON key order through the native renderer left tokens identical. Explicitly spelling or omitting equivalent defaults produced different token sequences. Across eight states, the base median alternative-minus-canonical continuation score was −14.4 nats, ranging from −24.6 to +15.2. The 40 recorded comparisons across checkpoints illustrate why a canonical sequence score estimates only one spelling. No semantic probability was estimated by summing an incomplete set of spellings. Equivalent-argument scores

## Free-sampled behavior and replay

Two separately seeded draws per state started from the original decision prefix with no forced current reasoning or first call. Temperature was 0.7 and the output limit was 4,096 tokens, with the native stopping token. There were **260 retained samples**. Initial two-sample requests duplicated responses for base and B1 under a fixed seed. One draw per affected state was retained and all 52 duplicates were replaced using the same second-seed rule as the other models. A rejected zero-generation scoring request was corrected to the SDK's one-token minimum. Only successful scored responses enter the results. Evaluation implementation · Raw responses · Replay evidence

Coverage is the average fraction of reviewed operations satisfied per draw. A valid batch has at least two useful calls, covers at least two reviewed operations and contains no invalid or conflicting calls or formatting failures. A valid batch may cover only part of a larger target. Homogeneous batches use one tool type among the useful calls. Proper adaptive stopping requires the correct observation-gathering call and no additional calls. “Extra” counts multiple calls on a reviewed stop state, including uncredited alternatives. A changed first action can make the outcome of that turn differ from the teacher-forced gate. Aggregation code

| Split | Model | Operation coverage | Useful calls per draw | Valid batches (homogeneous / heterogeneous) | Proper adaptive stops | Extra at stop states | First call covers unit 1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Train | Base | 48.5% | .71 | 2/16 (2 / 0) | 7/18 | 3 | 19/34 |
| Train | A1 | 60.3% | .82 | 4/16 (4 / 0) | 13/18 | 0 | 24/34 |
| Train | B1 | 55.9% | .79 | 2/16 (2 / 0) | 10/18 | 1 | 21/34 |
| Train | A2 | 70.6% | .97 | 5/16 (5 / 0) | 15/18 | 0 | 28/34 |
| Train | B2 | 55.9% | .76 | 2/16 (2 / 0) | 12/18 | 0 | 21/34 |
| Validation | Base | 61.1% | .89 | 2/12 (0 / 2) | 4/6 | 2 | 12/18 |
| Validation | A1 | 69.4% | 1.06 | 3/12 (1 / 2) | 5/6 | 1 | 15/18 |
| Validation | B1 | 66.7% | 1.00 | 3/12 (1 / 2) | 4/6 | 1 | 15/18 |
| Validation | A2 | 72.2% | 1.11 | 3/12 (1 / 2) | 5/6 | 1 | 16/18 |
| Validation | B2 | 63.9% | 1.00 | 3/12 (1 / 2) | 5/6 | 1 | 14/18 |

| Split | Model | Raw multi-call draws | Invalid / conflicting calls | Redundant / unnecessary calls | Unreviewed alternatives | Mean reasoning / other generated tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Train | Base | 6 | 2 / 0 | 0 / 7 | 7 | 33.2 / 169.6 |
| Train | A1 | 6 | 0 / 0 | 0 / 1 | 11 | 46.1 / 207.0 |
| Train | B1 | 4 | 0 / 0 | 0 / 1 | 10 | 47.6 / 202.4 |
| Train | A2 | 5 | 0 / 0 | 0 / 1 | 5 | 39.0 / 193.2 |
| Train | B2 | 4 | 1 / 0 | 0 / 0 | 11 | 56.5 / 168.5 |
| Validation | Base | 5 | 0 / 2 | 0 / 0 | 7 | 47.4 / 134.9 |
| Validation | A1 | 7 | 1 / 0 | 0 / 0 | 5 | 56.6 / 144.1 |
| Validation | B1 | 7 | 0 / 3 | 0 / 1 | 6 | 69.8 / 180.3 |
| Validation | A2 | 8 | 0 / 6 | 0 / 1 | 5 | 37.3 / 220.7 |
| Validation | B2 | 7 | 1 / 6 | 0 / 0 | 7 | 53.2 / 213.8 |

All retained draws parsed successfully. The replay checks supported, declared tool calls, output evidence, edit anchors and repository effects in isolated copies. Unavailable shell calls were graded invalid before execution. Verified alternative retrieval ranges and equivalent Python edit effects received credit where they established the reviewed facts or effects. Other executable alternatives are recorded as unreviewed and can make coverage conservative. Ten targeted probes passed on sampled more-itertools and tabulate edits. These probes check selected effects, and this pilot does not measure end-to-end coding quality or inference savings across an episode. Replay and scoring code · Functional spot checks

A1 and A2 produced the same number of valid held-out batches and proper adaptive stops. At epoch two, A gained 2.8 points of held-out coverage over epoch one but emitted six conflicting calls and about 77 more non-reasoning tokens per draw. Keep both checkpoints when comparing the trade-off. Full metrics

### What changed in the sampled actions

- **Independent reads, training.** On `prettytable-native-03`, both base draws read only the CSV exporter. Both A2 draws read the dispatcher around line 1980 and the exporter around line 2585 in one response. B2 still read only the exporter in both draws. On `more-itertools-native-04`, one A2 draw searched the tests for `(first|last|nth_or_last)\(` and the implementation for `_marker` in the same response. Neither base draw retrieved both reviewed targets. PrettyTable base · PrettyTable A2 · more-itertools A2
- **Coherent edits, validation.** On `tabulate-continued-12`, the base emitted one search per draw. Every adapter checkpoint produced one successful two-file edit batch touching `tabulate/__init__.py` and `tabulate/cli.py`. The other A2 and B2 draws each issued three independent `edit` calls targeting the same `README.md`. Similar concurrent README replacements appeared on `tabulate-native-13`. Across the four validation edit draws, coherent-edit coverage went from 12.5% to 62.5% for both final arms, alongside the rise from two to six conflicting calls. Base sample · A2 grading · A2 repeated-file conflicts · B2 grading
- **Heterogeneous work, validation.** Every checkpoint retained both of the base's valid draws on `tabulate-native-02`. Each searched `tabulate/__init__.py` for the `pipe` format and read `tabulate/cli.py` in the same response. The broader held-out heterogeneous category stayed at two valid draws out of six for every checkpoint, and there were zero valid training heterogeneous batches. Base mixed batch · Category metrics
- **Stopping for evidence.** On training state `humanize-native-01`, the base tried an unavailable shell in one draw. Both final arms used a single declared `grep` to find the `naturalsize` definition in both draws. At validation state `tabulate-native-07` the second A2 draw added a search for `pipe` in `*.rst` that returned no matches, while the second B2 draw made three reads without satisfying the reviewed discovery step. Necessary stopping improved in aggregate in the retained draws but remained imperfect. Humanize base · Humanize A2 · Tabulate A2 replay · Tabulate B2 replay

## Expenditure and checkpoints

| Component | Recorded metering | Rate estimate |
| --- | --- | ---: |
| Two LoRA arms, two epochs each | 886,140 training input tokens | $1.329 |
| Forward-only preflight | 91,568 input tokens, estimated at the full training rate | $0.137 |
| Scoring and free sampling | 7,625,895 input tokens (6,502,016 cached, 1,123,879 uncached), 60,696 output tokens for retained draws and successful scoring, plus 11,102 output tokens from discarded duplicates | $0.604 |
| **Total** | **Rate-based estimate** | **$2.070** |

The calculation uses $1.50 per million training tokens, $0.30/$0.03 per million uncached/cached inference tokens and $1.00 per million inference output tokens. The total excludes rejected setup requests and comes from recorded token counts and rates rather than a finalized invoice. Tinker's saved inventory lists eight training-state and sampler artifacts totaling 133.3 decimal GB with no expiration recorded. At the storage check, the endpoint returned an effective rate of $0 and an empty usage ledger. The published free tier lists 100 GB and 100 checkpoints. The gross object sizes alone cannot establish billable storage. Metering · [Pricing](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/) · Checkpoint sizes · Storage status · [Storage pricing](https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/)

## Recommended next experiment

Use **240 training decisions and 40 task-disjoint validation decisions**, with repository diversity in validation and results broken out by decision category. Keep full-action supervision as the reference. Prioritize actual coherent multi-file edits, mixed writes and retrieval, and counterexamples where a call needs an observation or concurrent same-file writes must be consolidated. The strongest held-out change was edit coverage, and the most concrete failure was conflicting writes. Pre-register valid batches, conflict counts and proper adaptive stopping alongside coverage so a higher call count cannot pass as better scheduling. At the pilot's context lengths, rates and two-epoch schedule, training two arms on 240 examples would be about **$19** before scoring and storage.

If retaining a continuation-focused arm, use an explicitly matched comparison to test future weighting changes. Balance the loss mass for stop and continue decisions and reserve weight for the immediate next-message header separately from the additional tool arguments. In this run, stop tokens consumed 53.4% of B's nominal weight and its training stop gate saturated. Validate the change through free sampling and replay, particularly same-file conflicts and necessary stops. Only after those metrics improve consistently would a larger dataset or a full-trajectory test establish whether the adapter saves model invocations at matched correctness.

The four frozen prompt file hashes still match the archived manifest. The system-JSON few-shot Variant A remains saved for a later end-to-end comparison and is distinct from LoRA Arm A. This run ended after the two adapters, two epochs and one-response evaluations. Frozen prompt manifest · System-JSON candidate
