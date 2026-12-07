# DeepSWE OpenCode efficiency comparison

GPT-6.1 Sol Flex Medium submitted passing patches on **4/4** tasks. Inkling Max and V3 Medium each passed **3/4**. GPT spent **$1.384** in API charges versus **$1.211** for V3, while using **63% less** at common token prices and **61% less** model time at common generation speed. On the three tasks V3 solved, GPT reached first pass for $0.360 across 9:04 of summed agent time. V3 spent $0.466 across 11:38, and Inkling Max spent $0.694 across 16:16. GPT's summed agent elapsed time across all four tasks was **37:13** versus **29:31** for V3. Flex response time accounts for much of the observed gap between execution efficiency and elapsed time.

Inkling Max spent **$2.979**, 2.46× V3's spend, and took **64:31** of summed agent time. Max improved on the archived Stock Medium Narwhals worktree and matched the V3 endpoint there. Max and V3 passed the same three tasks. Max improved Textual's feature score from 14/20 to 15/20. Textual is the clearest example of why the additional deliberation could not substitute for checking the right observable interface.

## What the trajectories show

Request numbers below are per trial and include the title request. Trace line numbers identify the matching OpenCode event files in the numerical ledger.

| Task | Exploration and implementation | Debugging, verification, and delivery |
| --- | --- | --- |
| True Myth | GPT grouped 5 reads at R7 and 8 at R14. It added three iterator methods across separate files in one R16 batch. Both new arms passed after finishing the core source changes. GPT got there in 22 requests, Inkling Max in 43, and V3 in 38. | GPT spent 20 post-pass requests on four test-file extensions, fixes for two of its own typing assertions, checks, and delivery. Inkling Max spent 68 post-pass requests and $0.361. It created more extensive tests and repeatedly repaired their import shadowing and mock typing. At R109 it reran runtime verification after an R106 documentation edit. Both ultimately committed. |
| cattrs | GPT's first core write at R25 was 7,689 characters. Inkling Max's first write at R32 was 18,326 characters, followed at R34 by another 17,724-character write after it spotted incomplete helpers. Max used 24,025 reasoning tokens across three pre-write turns, R20, R21 and R31, whose tools were short helper lookups. GPT still emitted the ten already-understood converter and export edits at R27–36 across ten requests. | Max passed at R40 and spent $0.479 and 94 requests afterward. At R119 it repaired a real nested TypedDict failure: the required-key check discarded an otherwise usable nested partial value. The earlier checkpoint already scored 69/69. Max also authored 65 tests and ran three roughly 58-second broad suites. The R113 run followed both source and documentation changes, and the R131 run followed the nested fix. GPT passed at R32 for $0.079 and spent $0.150 afterward. It authored 86 tests, ran one long broad suite after excluding uncollectable optional-dependency cases, and repaired error handling late. Both committed. |
| Narwhals | GPT mapped the existing expression and backend interfaces in grouped reads, then made coordinated changes at R10–12. It passed at R22 after implementing the SQL path, up from 95/103 on the prior checkpoint. Max's R140 added the missing public Series methods, going from 87/103 to 103/103. Many of its earlier backend reads were necessary, including PyArrow's quantile return shape and SQL window behavior. It explored for more than 100 requests before its first source edit. | GPT spent 42 requests and $0.341 after passing, including a new parameterized test file, fixes to its expectations, database and dtype checks, and delivery. Max spent 94 requests and $0.666, including useful cross-backend probes. Its R226 and R227 full test runs took 56.02s and 78.08s with the same source state. The second primarily recovered the names of two unexpected passes lost to the first output filter. Both submitted passing commits. |
| Textual | GPT kept the inherited scroll watcher and defined separate nested `Log.FollowChanged` and `RichLog.FollowChanged` classes. It retained renderable content for RichLog expansion and reflow. It checked a consumer that subscribed to the actual widget messages. The example write at R47 brought the patch to its first full pass for $0.178 and 7:31. Max, stock Medium, and V3 exposed aliases to a shared top-level message with the handler `on_follow_changed`. The five common official failures exercise the widget-specific event names, fields and transition behavior. V3 had one additional example-app failure. | Max's R192 check printed `on_follow_changed` and R193 accepted that as the API. The example also used that generic handler, so its success did not exercise the failing consumer. Max's three broad non-snapshot runs consumed 7m18s. R149 and R150 differed in plugin and output flags with the same source. R191 occurred after further changes. GPT was also fragmented in the initial Log edits and ran a broader 289-test suite twice around later changes. Both committed. Only GPT passed the official verifier. |

### What Inkling could adopt

- **Group actions once their inputs are known.** GPT emitted 43 multi-call turns with overlapping tool execution across these tasks, compared with 4 for Max and 2 for V3. Its native batches split 26 homogeneous and 17 heterogeneous, with a semantic split of 21 and 22. On Narwhals GPT executed 133 tool calls in 64 requests, while Max executed 233 in 234. GPT used 22 of those 43 batches through a first passing checkpoint. GPT's grouped symbol reads and independent file edits are transferable. Its cattrs export sequence shows that GPT also leaves clear consolidation opportunities.
- **Test a real caller boundary before widening verification.** Reproducing widget-specific event delivery would have exposed Textual's failure before the large suites. On Narwhals, wiring both public interfaces before testing the full backend matrix would have made progress visible sooner. Knowing how Textual dispatches nested messages or how to construct the SQL window expression is a solution choice. The verification policy is to select a test capable of disproving that choice.
- **Keep real risk checks and reuse the logs.** Save the full test result with its exit code, then extract another summary from that same result. Run cheap independent checks or reads together. Consolidate understood edits across files, then check the integrated path. Reserve another model decision for new evidence such as a test failure, unexpected API behavior, or a failed patch. Commands that affect the same file need a safe sequence or a consolidated patch.
- **Spend reasoning on decisions that change code.** Cattrs shows a difference between choosing robust nested/default semantics and repeatedly drafting the implementation before a lookup. Its late TypedDict probe is an example of useful additional computation. In True Myth, Max primarily spent its additional budget on test creation, testing those tests, and delivery. In Narwhals the additional exploration and validation led to a passing implementation compared with archived Stock Medium, while V3 reached the same official score with less work. In Textual the extra computation repeatedly confirmed the wrong message interface.

GPT also returned large observations. Its Narwhals full-diff check at R55 returned 46,321 characters. Its True Myth R8 reads returned about 37,300 characters. A batched read can be fast to issue and still expensive to resend. Switching to `git grep` after native search failed also saved rounds. Both models spent further requests trying to install tools after the environment had already rejected package downloads.

## What was resent to the provider

The complete request and response bytes were saved at the gateway-to-OpenRouter boundary. For Inkling Max, 414 of 673 matched tool round trips carried a nonempty scalar `reasoning` value and a `reasoning_details` text block. Both fields matched the previous response in all 414 cases. A newer request then carried the accumulated message history. The assistant messages used these two fields. The top-level `reasoning.effort` was the requested setting.

Counting a single thinking block with Inkling's public model tokenizer and template reproduced the reported input count on every one of the 677 main requests. The two JSON representations therefore describe one billed history block in this reconstruction. OpenRouter's downstream requests are outside the capture boundary.

| Cumulative Inkling Max input across tool-enabled requests | Tokens | Share |
| --- | ---: | ---: |
| Tool observations | 42,983,945 | 49.2% |
| Historical reasoning | 22,789,893 | 26.1% |
| Assistant text, tool calls and arguments | 15,694,349 | 18.0% |
| Instructions, task and tool declarations | 5,883,614 | 6.7% |
| Total | 87,351,801 | 100.0% |

GPT replayed matching `reasoning_details` on 130 of 258 matched tool round trips. Most cumulative wire bytes in these blocks were opaque `reasoning.encrypted` data, with smaller `reasoning.summary` blocks. The JSON separately records encoded byte counts and measured prompt tokens. Treat wire bytes and billed model tokens as separate measurements for this provider.

The payload archives include model requests and responses, resource and usage metadata, OpenCode events, patches and verifier outputs. Authentication headers were excluded at collection. The archived bodies were checked for known credential redactions and hash integrity.

## How the comparison was run

- The four tasks used the same DeepSWE commit, task files, and base image digests as the V3 campaign. The new runs used OpenCode 1.19.6 and Pier 0.3.1 with the prior 16,384-token per-call ceiling, 2,700-second agent timeout, and 3,328 MB container allocation. The two DigitalOcean workers each ran up to two solver containers. The original schedule therefore had two groups of four trials.
- Inkling used the stock OpenCode prompt and OpenRouter's `primeintellect/fp4` route with `xhigh`. Inkling's public chat template maps `xhigh` to 0.99. GPT used the native OpenCode GPT prompt, Medium, and `openai/flex`. Both routes were pinned. The local GPT catalog ID selected the GPT prompt while retaining the same tool menu as Inkling. The gateway restored the upstream GPT model ID and normalized the model name in OpenCode's environment footer. Live requests verified the native prompt and ten matched tools. This compares each model with its native prompt. Differences in behavior can come from either the model or the prompt.
- A preliminary pair of workers was retired before any model calls when tool parity failed validation. The correct runs used fresh containers. The first Inkling Max True Myth start received an upstream HTTP 429 before solving. Its zero-feature empty-submission record and payload are preserved. The replacement started from the same clean task snapshot on the original worker. The replacement gateway allowed bounded retry and backoff for shared-pool rate limits on the same provider route. It completed with no further rate limits. A retry setup failed before any API calls and was relaunched. The original request retained a $0.00955 reservation because the provider did not report a charge.
- The earliest verified pass is the first captured, distinct worktree state to pass the official verifier. Narwhals checkpoints first ran its official feature suite, then ran the complete verifier on the first feature-passing state. An edit and a test issued together can make the measured boundary slightly later than the edit. The acting agents had access to their own test results. The official checkpoints were graded afterward.
- We retain submission scores and official replay scores for recovered worktrees. Archived Stock Medium stopped at older budget guardrails and submitted empty patches on all four tasks. Replaying its recovered worktrees gives two full passes. Textual's 15/20 is also from a recovered worktree. The recovered Narwhals regression suite stopped at collection with an undefined `Namespace`. Compare these archived endpoint scores with the new submissions to reason about code correctness independently of delivery.
- Actual spend comes from provider-reported cost. Common-price spend uses $0.15 per million uncached input tokens, $0.03 per million cached input tokens, and $0.50 per million generated tokens. Cache writes count at the uncached price. Common-speed model latency is total generated tokens divided by 200 tokens/s plus 0.75 seconds per request. The JSON also includes 100 tokens/s with 0.50 seconds and 300 tokens/s with 1.00 second. This is a model-only estimate. It omits test runtime, provider queue variation and context-dependent prefill time. Actual provider time uses the gateway ledger, which includes request handling and any provider backoff. Agent elapsed time is measured separately from environment setup and official grading.

## Archived evidence and spend

I verified 948 request/response pairs, covering 947 successful calls and the initial True Myth HTTP 429. All 939 tool-enabled requests matched the requested model route, effort, native prompt and tool inventory. The two DigitalOcean workers were retired and confirmed absent through the DigitalOcean API. API calls cost $4.363. Estimated DigitalOcean compute and checkpoint grading added $0.263, including the stopped setup. This gives $4.626 in recorded and estimated spend, with a separate $0.00955 reservation for the unpriced 429. The official and checkpoint verifiers used CPU only. All 36 distinct nonempty Inkling Max Textual patches were graded without a full pass.

The archive retains the complete captured JSON bodies and their SHA-256 hashes. Nine expired local proxy credentials were removed from the saved harness configuration. No wire bodies needed credential redaction.

- Full numerical comparison
- Token attribution by request
- Worker A payloads, checkpoints and traces
- Worker B payloads, checkpoints and traces
- Archive integrity and live parity checks
- Task and image parity
- Worker retirement confirmation

## Arm totals

Times are the sum of the four trial times. Concurrent trials can overlap in calendar time.

| Arm | Tasks | Submitted passes | Endpoint passes | Requests | Reasoning | Other output | Cached input | Uncached input | API cost | Common-price cost | Agent elapsed | Provider time | Common-speed model time |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Stock Medium | 4 | 0 | 2 | 467 | 157,498 | 116,170 | 42,113,536 | 672,761 | $1.501 | $1.501 | 35:59 | 32:06 | 28:39 |
| V3 Medium | 4 | 3 | 3 | 429 | 123,324 | 120,549 | 33,556,736 | 548,535 | $1.211 | $1.211 | 29:31 | 23:04 | 25:41 |
| Inkling Max | 4 | 3 | 3 | 681 | 253,849 | 202,071 | 86,266,880 | 1,089,217 | $2.979 | $2.979 | 64:31 | 46:03 | 46:30 |
| GPT Flex Medium | 4 | 4 | 4 | 266 | 23,077 | 56,033 | 11,996,109 | 311,066 | $1.384 | $0.446 | 37:13 | 32:29 | 9:55 |

## Official verifier

Each score shows full-pass status, feature tests, and regression tests. Recovered worktrees used the same official verifier.

| Task | Arm | Submitted patch | Recovered endpoint |
| --- | --- | --- | --- |
| True Myth | Stock Medium | Fail · 0/96 · 561/561 | Pass · 96/96 · 561/561 |
| True Myth | V3 Medium | Pass · 96/96 · 561/561 | — |
| True Myth | Inkling Max | Pass · 96/96 · 561/561 | — |
| True Myth | GPT Flex Medium | Pass · 96/96 · 561/561 | — |
| cattrs | Stock Medium | Fail · 0/69 · 7/7 | Pass · 69/69 · 7/7 |
| cattrs | V3 Medium | Pass · 69/69 · 7/7 | — |
| cattrs | Inkling Max | Pass · 69/69 · 7/7 | — |
| cattrs | GPT Flex Medium | Pass · 69/69 · 7/7 | — |
| Narwhals | Stock Medium | Fail · 0/103 · 10093/10093 | Fail · 3/103 · 0/10093 |
| Narwhals | V3 Medium | Pass · 103/103 · 10093/10093 | — |
| Narwhals | Inkling Max | Pass · 103/103 · 10093/10093 | — |
| Narwhals | GPT Flex Medium | Pass · 103/103 · 10093/10093 | — |
| Textual | Stock Medium | Fail · 0/20 · 6/6 | Fail · 15/20 · 6/6 |
| Textual | V3 Medium | Fail · 14/20 · 6/6 | — |
| Textual | Inkling Max | Fail · 15/20 · 6/6 | — |
| Textual | GPT Flex Medium | Pass · 20/20 · 6/6 | — |

## Usage and latency

| Task | Arm | Reasoning | Other output | Cached input | Uncached input | API cost | Common-price cost | Agent elapsed | Provider time | Common-speed model time |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| True Myth | Stock Medium | 30,641 | 35,358 | 6,900,352 | 142,183 | $0.261 | $0.261 | 9:24 | 8:38 | 6:26 |
| True Myth | V3 Medium | 19,604 | 26,857 | 3,420,928 | 103,358 | $0.141 | $0.141 | 4:54 | 4:16 | 4:37 |
| True Myth | Inkling Max | 51,039 | 44,475 | 12,431,232 | 372,021 | $0.476 | $0.476 | 9:43 | 8:22 | 9:21 |
| True Myth | GPT Flex Medium | 1,496 | 11,849 | 1,632,760 | 72,961 | $0.240 | $0.067 | 6:52 | 6:23 | 1:38 |
| cattrs | Stock Medium | 38,667 | 22,453 | 4,224,640 | 176,117 | $0.184 | $0.184 | 9:35 | 7:51 | 5:51 |
| cattrs | V3 Medium | 37,221 | 20,117 | 6,249,472 | 132,377 | $0.236 | $0.236 | 7:48 | 5:17 | 5:39 |
| cattrs | Inkling Max | 65,464 | 42,920 | 17,426,560 | 202,836 | $0.607 | $0.607 | 13:39 | 10:09 | 10:42 |
| cattrs | GPT Flex Medium | 4,775 | 9,905 | 1,855,184 | 50,373 | $0.229 | $0.071 | 7:48 | 6:13 | 2:04 |
| Narwhals | Stock Medium | 24,626 | 28,104 | 16,407,808 | 170,966 | $0.544 | $0.544 | 6:40 | 6:05 | 6:38 |
| Narwhals | V3 Medium | 24,429 | 37,629 | 14,705,408 | 170,117 | $0.498 | $0.498 | 8:30 | 6:29 | 7:21 |
| Narwhals | Inkling Max | 54,787 | 63,142 | 33,819,264 | 288,799 | $1.117 | $1.117 | 17:50 | 13:03 | 12:45 |
| Narwhals | GPT Flex Medium | 8,791 | 18,056 | 4,823,782 | 115,513 | $0.520 | $0.175 | 9:17 | 8:10 | 3:02 |
| Textual | Stock Medium | 63,564 | 30,255 | 14,580,736 | 183,495 | $0.512 | $0.512 | 10:20 | 9:32 | 9:44 |
| Textual | V3 Medium | 42,070 | 35,946 | 9,180,928 | 142,683 | $0.336 | $0.336 | 8:19 | 7:02 | 8:05 |
| Textual | Inkling Max | 82,559 | 51,534 | 22,589,824 | 225,561 | $0.779 | $0.779 | 23:18 | 14:29 | 13:42 |
| Textual | GPT Flex Medium | 8,015 | 16,223 | 3,684,383 | 72,219 | $0.395 | $0.133 | 13:15 | 11:42 | 3:10 |

## Requests and tools

Batches are homogeneous/heterogeneous. Native batches compare tool names. Semantic batches compare read, search, edit, verification, and other operation types. Semantic classification is heuristic. New-arm batch counts use provider-emitted call arrays. Historical batch counts use saved OpenCode tool events. Overlap uses tool execution timestamps.

| Task | Arm | Requests | Executed tool calls | Native batches H/X | Semantic batches H/X | Overlapping tool turns | Observations ≥10k chars |
| --- | --- | --- | --- | --- | --- | --- | --- |
| True Myth | Stock Medium | 75 | 75 | 1/0 | 1/0 | 1 | 4 |
| True Myth | V3 Medium | 59 | 57 | 0/0 | 0/0 | 0 | 2 |
| True Myth | Inkling Max | 111 | 109 | 0/0 | 0/0 | 0 | 4 |
| True Myth | GPT Flex Medium | 42 | 64 | 8/1 | 7/2 | 9 | 7 |
| cattrs | Stock Medium | 60 | 59 | 0/0 | 0/0 | 0 | 4 |
| cattrs | V3 Medium | 70 | 68 | 0/0 | 0/0 | 0 | 4 |
| cattrs | Inkling Max | 134 | 132 | 0/0 | 0/0 | 0 | 4 |
| cattrs | GPT Flex Medium | 68 | 66 | 0/0 | 0/0 | 0 | 1 |
| Narwhals | Stock Medium | 179 | 178 | 0/0 | 0/0 | 0 | 4 |
| Narwhals | V3 Medium | 174 | 173 | 1/0 | 1/0 | 1 | 2 |
| Narwhals | Inkling Max | 234 | 233 | 0/1 | 0/1 | 1 | 4 |
| Narwhals | GPT Flex Medium | 64 | 133 | 8/10 | 5/13 | 18 | 4 |
| Textual | Stock Medium | 153 | 154 | 2/0 | 2/0 | 2 | 4 |
| Textual | V3 Medium | 126 | 125 | 1/0 | 1/0 | 1 | 3 |
| Textual | Inkling Max | 202 | 203 | 3/0 | 2/1 | 3 | 3 |
| Textual | GPT Flex Medium | 92 | 118 | 10/6 | 9/7 | 16 | 5 |

## First verified pass

Each cell shows requests, API cost, agent elapsed, reasoning tokens, other generated tokens, common-price cost, and common-speed model time.

| Task | Arm | Through first verified pass | After first verified pass |
| --- | --- | --- | --- |
| True Myth | Stock Medium | 42 · $0.117 · 5:48 · 24,416 · 18,276 · $0.117 · 4:05 | 33 · $0.145 · 3:36 · 6,225 · 17,082 · $0.145 · 2:21 |
| True Myth | V3 Medium | 38 · $0.075 · 3:10 · 17,473 · 14,803 · $0.075 · 3:10 | 21 · $0.066 · 1:44 · 2,131 · 12,054 · $0.066 · 1:27 |
| True Myth | Inkling Max | 43 · $0.116 · 3:29 · 26,736 · 17,071 · $0.116 · 4:11 | 68 · $0.361 · 6:14 · 24,303 · 27,404 · $0.361 · 5:10 |
| True Myth | GPT Flex Medium | 22 · $0.102 · 4:03 · 382 · 5,536 · $0.023 · 0:46 | 20 · $0.138 · 2:49 · 1,114 · 6,313 · $0.044 · 0:52 |
| cattrs | Stock Medium | 38 · $0.107 · 5:28 · 32,947 · 11,352 · $0.107 · 4:10 | 22 · $0.076 · 4:06 · 5,720 · 11,101 · $0.076 · 1:41 |
| cattrs | V3 Medium | 29 · $0.080 · 3:26 · 30,015 · 9,312 · $0.080 · 3:38 | 41 · $0.156 · 4:22 · 7,206 · 10,805 · $0.156 · 2:01 |
| cattrs | Inkling Max | 40 · $0.128 · 5:16 · 41,818 · 16,254 · $0.128 · 5:20 | 94 · $0.479 · 8:23 · 23,646 · 26,666 · $0.479 · 5:22 |
| cattrs | GPT Flex Medium | 32 · $0.079 · 2:08 · 1,120 · 3,353 · $0.022 · 0:46 | 36 · $0.150 · 5:40 · 3,655 · 6,552 · $0.049 · 1:18 |
| Narwhals | Stock Medium | — | — |
| Narwhals | V3 Medium | 133 · $0.311 · 5:02 · 19,371 · 24,561 · $0.311 · 5:19 | 41 · $0.187 · 3:27 · 5,058 · 13,068 · $0.187 · 2:01 |
| Narwhals | Inkling Max | 140 · $0.450 · 7:31 · 31,757 · 33,499 · $0.450 · 7:11 | 94 · $0.666 · 10:19 · 23,030 · 29,643 · $0.666 · 5:34 |
| Narwhals | GPT Flex Medium | 22 · $0.179 · 2:53 · 1,141 · 9,731 · $0.041 · 1:11 | 42 · $0.341 · 6:24 · 7,650 · 8,325 · $0.135 · 1:51 |
| Textual | Stock Medium | — | — |
| Textual | V3 Medium | — | — |
| Textual | Inkling Max | — | — |
| Textual | GPT Flex Medium | 47 · $0.178 · 7:31 · 2,419 · 9,776 · $0.052 · 1:36 | 45 · $0.217 · 5:44 · 5,596 · 6,447 · $0.082 · 1:34 |

## New-arm timing breakdown

Agent time is elapsed wall-clock time. Provider and tool columns use unions of measured intervals. Verification is included in tools and classified from the shell commands. Setup and final grading are outside agent time.

| Task | Arm | Agent | Provider HTTP | Tool execution | Verification subset | Model/tool overlap | Other runtime | Environment setup | Final verifier |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| True Myth | Inkling Max | 9:43 | 8:20 | 1:05 | 0:29 | 0.06s | 0:18 | 0:05 | 0:21 |
| True Myth | GPT Flex Medium | 6:52 | 6:18 | 0:27 | 0:25 | 0.00s | 0:07 | 2:47 | 0:22 |
| cattrs | Inkling Max | 13:39 | 10:06 | 3:12 | 3:01 | 0.09s | 0:21 | 2:13 | 0:16 |
| cattrs | GPT Flex Medium | 7:48 | 6:10 | 1:28 | 1:17 | 0.05s | 0:11 | 0:06 | 0:15 |
| Narwhals | Inkling Max | 17:50 | 12:59 | 4:09 | 3:21 | 0.08s | 0:43 | 2:47 | 1:17 |
| Narwhals | GPT Flex Medium | 9:17 | 8:09 | 0:55 | 0:36 | 0.00s | 0:13 | 0:06 | 1:19 |
| Textual | Inkling Max | 23:18 | 14:25 | 7:52 | 7:33 | 0.18s | 1:01 | 0:06 | 0:35 |
| Textual | GPT Flex Medium | 13:15 | 11:36 | 1:12 | 1:01 | 0.00s | 0:27 | 2:13 | 0:22 |
