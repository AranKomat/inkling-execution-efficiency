# V3 vs V3.1 next-action batching

**Recommendation: move to local action distillation on separate tasks.** V3.1 produced one valid Inkling batch in 32 eligible responses, the same as V3. It met neither the pre-set batching threshold nor the coverage threshold. It also produced one invalid action where V3 produced none. The raw batch count gives the same conclusion without relying on the action review.

## Design

Section 1 is the supplied V3.1 replacement. The introduction and Sections 2–5 are unchanged. The 36 prefixes cover all four DeepSWE development tasks and seven categories. They include 24 Inkling histories and 12 GPT histories, with the same number from each task. Selection and reviewed targets were frozen before sampling.

Each prefix used the archived messages and tool schemas exactly as captured at the gateway boundary. We appended V3 or V3.1 to the native OpenCode system message. Both versions used Medium reasoning and the same 16,384-token output limit, tools and provider route. Inkling sampled on Prime Intellect FP4 and GPT‑6.1 Sol on OpenAI Flex. The historical Inkling turns were from Max runs. The replayed decision in both versions used Medium. GPT histories retained their original encrypted reasoning fields. These are two matched prompt comparisons with different model-native base prompts. A cross-model causal comparison would require a different design.

Two samples per prompt per prefix yielded 144 successful, single-response completions. Every response used tools and had complete reasoning usage. No tools in the sampled responses were executed. The sample set contains 26 prefixes with multiple independently useful reference operations, ten others for constraints such as ordered shell composition or adaptive discovery. Action review used masked prompt labels, counted semantically equivalent operations, and marked useful partial progress separately from completed reference units. Coverage averages the fraction of reference operations completed per response. The review tested plausibility and dependencies from the observed prefix rather than executable correctness.

## Results

| Across all 36 prefixes | V3 | V3.1 |
| --- | ---: | ---: |
| Responses | 72 | 72 |
| Useful calls per response | 1.72 | 1.67 |
| Reviewed operation coverage | 46.1% | 41.9% |
| Valid batching on eligible responses | 16/52 (30.8%) | 14/52 (26.9%) |
| Homogeneous / heterogeneous batches by tool name | 10 / 8 | 5 / 11 |
| Valid semantic heterogeneous batches | 9 | 10 |
| Invalid / unnecessary / uncertain calls | 0 / 9 / 0 | 1 / 10 / 1 |
| Billed reasoning / other generated tokens | 6,977 / 11,463 | 10,959 / 13,044 |
| API expenditure | $0.764 | $0.805 |
| Mean / median provider latency | 4.16s / 2.84s | 4.42s / 2.85s |

| Model | Metric | V3 | V3.1 |
| --- | --- | ---: | ---: |
| Inkling Medium | Useful calls per response | 0.88 | 0.85 |
| Inkling Medium | Reviewed operation coverage | 34.0% | 31.6% |
| Inkling Medium | Valid batching on eligible responses | 1/32 | 1/32 |
| Inkling Medium | Homogeneous / heterogeneous batches by tool name | 1 / 0 | 1 / 0 |
| Inkling Medium | Invalid / unnecessary / uncertain calls | 0 / 7 / 0 | 1 / 7 / 0 |
| Inkling Medium | Billed reasoning / other generated tokens | 6,350 / 7,622 | 10,282 / 7,072 |
| Inkling Medium | API expenditure | $0.342 | $0.380 |
| Inkling Medium | Mean / median provider latency | 4.63s / 2.95s | 4.94s / 2.67s |
| GPT Flex Medium | Useful calls per response | 3.42 | 3.29 |
| GPT Flex Medium | Reviewed operation coverage | 70.2% | 62.5% |
| GPT Flex Medium | Valid batching on eligible responses | 15/20 | 13/20 |
| GPT Flex Medium | Homogeneous / heterogeneous batches by tool name | 9 / 8 | 4 / 11 |
| GPT Flex Medium | Invalid / unnecessary / uncertain calls | 0 / 2 / 0 | 0 / 3 / 1 |
| GPT Flex Medium | Billed reasoning / other generated tokens | 627 / 3,841 | 677 / 5,972 |
| GPT Flex Medium | API expenditure | $0.422 | $0.426 |
| GPT Flex Medium | Mean / median provider latency | 3.23s / 2.74s | 3.38s / 2.92s |

A valid batch covers at least two reviewed operations with at least two useful calls and no known invalid or uncertain call in the response. Composed shell actions can cover multiple reviewed operations in one call. Provider latency is elapsed HTTP time for the complete response. Total billed spend was **$1.56925**. All requests returned HTTP 200 on the first attempt.

On Inkling, the valid-batching delta was 0 percentage points. Its operation coverage delta was −2.4 points, with a descriptive paired bootstrap interval of −9.7 to +5.2 points. Across both models, the valid-batching delta was −3.8 points, with a descriptive interval of −15.4 to +7.7 points. Intervals resample prefixes with repeats averaged within a prefix. The examples were selected from four tasks, so these intervals do not estimate benchmark-wide uncertainty.

## What changed in the actual responses

- **Textual independent reads** were the sole Inkling multi-call case. On each version one sample read Log alone and one sample read Log and RichLog together. Across all 48 responses under each version, 47 emitted a single tool call. The equality holds before any subjective review. Paired samples s017, s018, s089 and s090
- **cattrs integration** remained fragmented. GPT usually emitted just the converter import at the integration prefix. Inkling also emitted single calls, mostly import edits, without wiring the converter method and public exports in the same response. The reviewed targets contain guarded, disjoint per-file action bundles based on already visible anchors. cattrs integration prefixes and targets
- **Narwhals mixed work** showed an example of V3.1 helping GPT. At GPT R12, V3 gathered more backend context. Both V3.1 samples emitted concrete Polars edits while retrieving independent Arrow, DuckDB or pandas-like context. Their reviewed coverage rose in that slice. At the separate R26 check prefix, V3.1 omitted the independent API-reference check in both samples, while V3 ran it in both. More heterogeneous GPT batches overall did not translate into better coverage or more valid batches. Paired samples s021–s022, s093–s094, s051–s052 and s123–s124
- **Known shell dependencies** were already composed in some serial-looking responses. At True Myth R102, all four samples guarded formatting on a successful stash restoration. At Narwhals R139, all four edited only the import. None coupled it with the known public-method wiring. This distinction is lost if a single shell call is marked inefficient by default. Ordered targets
- **The invalid Inkling call** retried the same failed native grep mechanism in Textual. We marked direct shell `rg` attempts after native failure as unnecessary retries under this prefix's rubric, since the next-response model had not yet seen shell `rg` itself fail. The GPT uncertain case was a guessed test configuration path. Counting either borderline class more leniently leaves the raw Inkling batching result unchanged. Reviewed call labels

## Decision and preserved evidence

The action examples are useful as reviewed patterns. Implement them on **separate local tasks** with grounded before-turn evidence. Start with the cattrs integration pattern, Textual's two known widget reads, and the Narwhals pattern of known writes plus independent lookup. Include negative examples for a missing edit anchor, conflicting writes, redundant checks and an unavailable search tool. Score coverage and invalid operations along with batching so the target is executable progress. Keep these four benchmark tasks held out and keep V3 as the prompt control. No training occurred in this evaluation.

The original prefix captures and both request variants are in `prefixes/`. Each sampled request, response, usage record and timing record is in `samples/<id>/`. The response-to-arm mapping is in the sampling plan. Request and response checksums are in the integrity manifest. V3.1 prompt · Reviewed targets · Sampling plan · Metrics and paired intervals · Response integrity
