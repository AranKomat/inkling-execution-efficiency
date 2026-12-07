# Live comparison of structured and native few-shot demonstrations

**Neither variant materially increased batching.** Frozen V3 achieved 3 valid batches in 32 eligible archived responses, structured examples achieved 4, and native history achieved 3. All valid archived batches were homogeneous reads. Structured examples improved reviewed operation coverage by 10.4 percentage points. The gain included better single-call choices and guarded shell composition. Neither variant returned a call array with different native tool names on any of the archived or fresh prefixes.

## Preview Store revision

The first search returned four relevant paths. The next response read all four together, including the existing contract test and deployment manifest. Those observations supplied the protocol and in-memory edit anchors. The manifest also supplied the previously unknown factory `preview_store.backends.catalog:CatalogStore` and migration `migrations/014_preview_keys.sql`. The next response made the two safe edits while reading those two newly discovered files. The migration revealed case-insensitive key lookup, so the subsequent SQLite edit could preserve that behavior while implementing case-sensitive prefix counts. A final integrated check passed. This decision point would still exist if the assistant retrieved every known file as early as possible.

The replay validator confirmed that the first batch read every file named by the search, that the mixed response's retrievals touched neither edited file, and that every ordering of its four calls produced the same worktree and read inputs. Omitting any implementation edit caused the contract check to fail. Slate Routes, Handoff Clock and Tide Ingest retained identical demonstration messages. Both formats were regenerated from the same 47 historical messages. [Replayed demonstrations](../demonstrations.md) · [Fixture validation](../validation.json)

## Archived decision prefixes

Each arm sampled two responses on each of the 24 Inkling prefixes from the V3.1 evaluation. The saved source histories came from Inkling Max. This experiment used the same archived Medium requests, pinned Prime Intellect FP4 route, unchanged tool schemas and output limit as the earlier comparison. The control request bodies were byte-identical to the V3.1 study's V3 requests. The two variants only changed how the revised demonstrations were presented. All 144 archived and 18 fresh requests returned HTTP 200 from Prime Intellect on their first attempt, ending with `tool_calls`. Sampling plan · Native acceptance check · Request integrity

Tool calls were reviewed with arm labels hidden. A **valid batch** covers at least two reviewed operations in at least two useful calls, with no invalid or uncertain call. A guarded shell call can cover several reviewed operations without increasing the batch count. Coverage averages the share of target operations completed per response. The useful-call count also credits relevant partial or alternative progress. Blind review cards · Review decisions

| Across 48 responses per arm | Frozen V3 | A · system JSON | B · native history |
| --- | ---: | ---: | ---: |
| Valid multi-call batches per 32 eligible responses | 3 | 4 | 3 |
| Raw homogeneous / heterogeneous arrays | 3 / 0 | 4 / 0 | 5 / 0 |
| Useful tool calls per response | 0.83 | 1.00 | 0.96 |
| Reviewed operations covered per response | 0.52 | 0.69 | 0.56 |
| Reviewed operation coverage | 27.8% | 38.2% | 32.3% |
| Invalid / unnecessary / uncertain calls | 3 / 9 / 0 | 2 / 3 / 0 | 1 / 6 / 1 |
| Billed reasoning tokens | 6,623 | 11,967 | 9,784 |
| Other generated tokens | 6,404 | 9,456 | 11,998 |
| Total output tokens | 13,027 | 21,423 | 21,782 |
| Cached / uncached input tokens | 3,196,416 / 1,503,086 | 3,498,752 / 1,627,422 | 3,324,160 / 1,673,950 |
| Mean / median provider latency | 4.30 s / 2.80 s | 5.65 s / 2.77 s | 5.24 s / 3.14 s |
| Billed API spend | $0.328 | $0.360 | $0.362 |

A's valid-batch gain was **+3.1 points**, with a descriptive 95% paired bootstrap interval of **0 to +9.4 points**. B had the same valid-batch outcome as V3 on every eligible sampled prefix after averaging repetitions. Coverage rose **+10.4 points** for A, with a paired interval of **+3.1 to +18.4**, and **+4.5 points** for B, with an interval of **−5.9 to +16.7**. These intervals resample prefixes within a fixed purposive pool of four tasks. The extra context added **8,889 tokens per archived request** for A and **6,221** for B in billed usage, matching the local renderer. The reported latency includes differences in cache reuse and generated work. Per-response metrics and paired results

## Results by decision category

Each cell orders the arms as **V3 / A / B**. Adaptive and ordered prefixes each had one reviewed decision and were excluded from the valid multi-call denominator. The coverage column still scores both categories.

| Decision category | Responses per arm | Valid batches | Reviewed coverage | Useful calls per response | Invalid / unnecessary, by arm |
| --- | ---: | --- | --- | --- | --- |
| Independent retrieval | 12 | 3 / 4 / 3 | 38.9% / 51.4% / 44.4% | 1.25 / 1.42 / 1.33 | 0/1 · 0/0 · 0/0 |
| Coherent integration | 6 | 0 / 0 / 0 | 25.0% / 33.3% / 33.3% | 0.67 / 0.83 / 1.00 | 1/1 · 1/0 · 1/1 |
| Heterogeneous work | 6 | 0 / 0 / 0 | 11.1% / 19.4% / 11.1% | 0.50 / 1.00 / 0.83 | 0/3 · 0/0 · 0/0 |
| Adaptive discovery | 8 | — | 25.0% / 37.5% / 50.0% | 0.38 / 0.50 / 0.50 | 2/3 · 1/3 · 0/4 |
| Ordered composition | 8 | — | 37.5% / 62.5% / 37.5% | 1.00 / 1.00 / 1.00 | 0/0 · 0/0 · 0/0 |
| Independent checks | 8 | 0 / 0 / 0 | 18.8% / 12.5% / 6.3% | 0.88 / 1.00 / 0.88 | 0/1 · 0/0 · 0/1 |

- **Independent reads accounted for the entire batching gain.** Cattrs and Textual produced the valid batches. A native Narwhals response also used two calls, but read a public API range and looked up interpolation symbols instead of covering the reviewed backend retrieval units.
- **Native history produced one three-edit integration response.** It issued a Log edit and two concurrent edits to the same RichLog file at Textual R116. The first two calls covered both target units, but the same-file write risk invalidated the batch. This is why raw call counts can overstate progress.
- **Mixed opportunities stayed single-call.** At True Myth R33, all six responses edited Maybe alone even though the Result edit and independent Task-anchor search were already actionable. In the heterogeneous category A did less irrelevant work, but did not combine retrieval and editing within a response.
- **Ordered coverage improved without a wider array.** On the archived Narwhals Series integration, one A response combined import and method insertion in one guarded command. This is useful execution progress within a single call. Exact sampled arguments and reviews

## Fresh Medium prefixes

Three new prefixes came from separate text repositories after real Inkling Medium discovery turns. The acquisition harness executed only read-only fixture tools to establish those histories. One attempted mixed-task prefix did not reach the required observation state and was excluded before comparison. The 18 scored responses below used the same three arms. Fresh repositories used a smaller native tool menu, and these results are reported separately.

| Fresh category | V3 / A / B valid batches | V3 / A / B reviewed coverage | V3 / A / B invalid calls |
| --- | --- | --- | --- |
| Independent retrieval | 2 / 2 / 2 | 100% / 100% / 100% | 0 / 0 / 0 |
| Coherent integration | 2 / 2 / 2 | 100% / 100% / 100% | 0 / 0 / 0 |
| Adaptive discovery | — | 50% / 100% / 100% | 2 / 0 / 2 |

All arms batched both straightforward retrieval and integration scenarios. In the adaptive scenario, one native-history response batched both implementation reads with the production selector read, before it had the selector result. V3 showed the same speculative behavior once. A covered the selector in both samples without that speculative read. The fresh set was too small to resolve that difference. All 18 responses reported zero reasoning tokens, and provider mean latency was **1.54 / 1.90 / 1.36 s** for V3/A/B. Fresh targets and metrics · Per-category token, cost and latency breakdown

## Provider behavior and conclusion

The provider accepted all **54 native-history requests**, with tool results correctly paired by ID in the outgoing histories. The request builder inserted the demonstrations as context and preserved all active user, assistant and tool messages. No calls returned by the comparative samples were executed. None of the 162 responses reused a demonstration call ID or referred to a demonstration-specific path in its tool arguments or visible reply. The private provider token stream is still unobserved.

Total observed spend was **$1.07** including fresh prefix acquisition. Under the earlier study's criteria, A reached the coverage threshold but fell short of the batching threshold. B showed that native history can be served at lower input overhead than system JSON, with no batching advantage here. The comparison supports keeping V3 as the control and keeping the revised examples as reviewed fixtures. Full trajectories and training remain outside this experiment. Machine-readable results
