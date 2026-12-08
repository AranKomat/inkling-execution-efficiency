# Genre-aware Work-humanizer ablation

This experiment tests whether a short genre-specific addition improves precision-oriented documents produced by GPT-6.2 Sol Medium. The primary comparison is the original Work-humanizer against the genre-aware version. Stock provides a reference.

## Experimental design

The original adapter is byte-for-byte identical to the adapter in `ec933d0`. The supplied new adapter begins with those same 2,091 bytes and adds only the `Genre-specific priorities` section. The full new file is 3,161 bytes. Both hashes are recorded in [provenance.json](../experiments/enterprise-artifacts/provenance.json). The pinned skill, tells file, checker and fixtures were preserved.

The two treatment arms appended the skill, tells, and one complete adapter after the captured OpenCode instructions. All arms used the synchronous file-only harness from the replication, the same five tool schemas, OpenRouter's pinned OpenAI route with fallback disabled, an 8,192-token cap per response, a 20-request ceiling, and fresh isolated workspaces. Task briefs and sources were present during generation. The original fidelity evaluation, additional genre evaluation, Decider, and mechanical checker ran after generation.

The precision stage used two new draws for each of six tasks per arm. The marketing stage used one new draw for each of two tasks per arm. The three approvals PRD smoke runs counted as the first draw for that task after all three passed the delivery and settings check. Remaining runs were shuffled within each stage using seed 32051 and dispatched on eight concurrent slots. The seed controls dispatch order. The provider supplied independent draws.

## Review of the previous replication

| Artifact | Observation and source evidence |
|---|---|
| Document operations landing page | Both arms filled the copy slots. The supplied scaffold offered labels for the calls to action without a destination. The writing could clarify the next step in the copy. The fixture did not authorize adding an endpoint. |
| Inference routing landing page | Both arms previously changed the fixed scaffold outside the copy slots. That was a delivery-format issue shared by both arms. |
| Inference research report | Both arms retained rare-prompt p95 TTFT of 930 → 1,120 ms and the 10% release gate. The original humanizer put the regression and recommendation near the top without dropping the comparison table. |
| Financial memo | Both arms computed 7.2 quarters of runway under the proposed hires and recommended deferral against the eight-quarter threshold. The humanizer kept the conditional nature of the decision. |
| Approvals PRD | The humanizer wrote “For the pilot, require a different user to decide the request.” The engineering notes leave requester/approver role overlap open, and the source gives no separate interim policy. The stock PRD said “A pending request expires 24 hours after creation” where R3 specifies that requests expire after 24 hours. The time-base detail is plausible and the source is less explicit. The humanizer also replaced the R1–R5 labels, making source-to-output comparison harder. |
| Runtime documentation | Both guides retained the liveness/readiness distinction, including readiness 200 after load and 503 before load. The shorter original-humanizer output preserved exact identifiers and useful reference structure. |
| Strategy memo | Stock treated “only reconciliation has two informal paid-pilot offers” as “only reconciliation has informal paid-pilot offers,” then framed the one contract-review offer as conflicting. The original humanizer retained the contract-review offer, the lack of signatures, and founder-contact selection bias. |
| Postmortem | The original humanizer used 220 words versus 468 for stock. Both preserved the distinction between the reproduced concurrency defect and unresolved replica-lag involvement. Shortening alone did not establish a loss of fidelity. |

These are examples from one prior draw per arm. They establish what to look for in the new samples. The individual writing errors offer no causal evidence about the original style instructions.

## Matched results

The genre-aware adapter improved how the research report expressed limitations. It did not establish an overall improvement in professional usefulness or specification quality. The original adapter remains the stronger default on the evidence from this ablation. Keep the genre-aware version available for research reports or review of precision-writing cases.

| Arm | Delivered | Clean exits | Frozen fixture format pass | Genre rubric mean / 16 | Mean Decider / 100 | Mean words |
|---|---:|---:|---:|---:|---:|---:|
| Stock | 14/14 | 14/14 | 13/14 | 15.71 | 45.5 | 497.7 |
| Original | 14/14 | 14/14 | 13/14 | 15.57 | 52.5 | 386.1 |
| Genre-aware | 14/14 | 14/14 | 13/14 | 15.50 | 55.2 | 450.6 |

All 42 artifacts were saved by executed file operations. All 42 agent sessions stopped cleanly. The three Relayline pages each filled all ten copy slots and changed the fixed HTML title from `Product overview`. These violations are included in the results. All frozen source files and task instructions matched their originals.

The separate genre rubric uses eight 0–2 axes. Every artifact scored 15 or 16. It gave stock, original and genre-aware the same mean for accuracy, coverage, reference structure and register. Compared with the original adapter, the genre-aware arm gained 0.07 on qualifications and lost 0.14 on information density. The original fidelity rubric flagged omissions in 3 stock, 2 original and 4 genre-aware artifacts. Each arm had one artifact with a qualification flag, and none was flagged for an unsupported claim. Some flags reflected fixture constraints or underspecified behavior. Both automated evaluators used the generation model with condition identities omitted. The near-ceiling scores and the two draws per precision task limit resolution. Human review is pending.

Each cell below gives mean **genre score / Decider score / words** over the task's new draws.

| Task | Draws per arm | Stock | Original | Genre-aware |
|---|---:|---:|---:|---:|
| Document operations landing page | 1 | 15 / 69.7 / 245 | 15 / 81.1 / 226 | 15 / 74.7 / 213 |
| Inference routing landing page | 1 | 15 / 75.4 / 256 | 15 / 76.4 / 198 | 15 / 76.5 / 196 |
| Inference research report | 2 | 16 / 33.9 / 487 | 15 / 41.5 / 396 | 16 / 59.0 / 508 |
| Quarterly finance memo | 2 | 16 / 16.5 / 376 | 16 / 32.6 / 334 | 16 / 33.7 / 381 |
| Approvals PRD | 2 | 15 / 50.6 / 801 | 16 / 54.0 / 530 | 15 / 51.4 / 612 |
| Runtime configuration guide | 2 | 16 / 73.7 / 220 | 16 / 68.1 / 214 | 16 / 80.9 / 262 |
| Startup strategy memo | 2 | 16 / 28.3 / 920 | 15.5 / 22.8 / 774 | 15.5 / 23.5 / 914 |
| Software incident postmortem | 2 | 16 / 42.9 / 430 | 15.5 / 69.9 / 244 | 15 / 62.0 / 274 |

| Subset | Pairs | Genre-aware minus original Decider, mean / median pp | Genre-aware minus stock Decider, mean / median pp | Genre-aware minus original words, mean / median |
|---|---:|---:|---:|---:|
| All | 14 | +2.6 / +3.3 | +9.7 / +9.5 | +64.5 / +53.5 |
| Precision | 12 | +3.6 / +6.8 | +10.8 / +12.3 | +76.5 / +59.5 |
| Marketing | 2 | −3.1 / −3.1 | +3.1 / +3.1 | −7.5 / −7.5 |

The genre-aware arm scored higher on Decider in 8/14 pairs against the original and 11/14 against stock. Within each precision task, the average two-draw sample SD was 4.2 points for stock, 8.8 for original and 8.9 for genre-aware. The corresponding word-count SDs were 39, 46 and 26 words. The PRD moved +6.6 points in the first matched draw and −11.8 in the second. Research (+11.9, +23.2) and runtime docs (+11.6, +14.0) were more consistent within this sample. The genre-aware arm was 16.7% longer than the original and 9.5% shorter than stock overall.

The mechanical checker flagged semicolons in 13/14 stock artifacts and 0/14 in either humanizer arm. The broad heading/transition pattern fired on 10 stock, 8 original and 10 genre-aware artifacts. This pattern catches useful labels as well as filler, including “Recommendation: H” in an inference report. Marketing vocabulary triggered in two artifacts in each humanizer arm and zero stock artifacts. These counts describe surface patterns.

## What changed in the artifacts

- **Research.** In draw 1 the genre-aware report explicitly explained the limits of matched aggregate quality results: “The aggregate results do not show which matched requests changed outcome or how timeouts were handled in the TTFT percentiles.” In draw 2 it wrote, “With 400 rare inputs per arm in one window on one pool, the observed result fails the gate, but it does not tell us how repeatable the regression is.” The original preserved the design, rare-load regression and rollout gate in both draws. It was less explicit about external validity. This was the clearest quality gain from the new arm.
- **PRD.** All six new PRDs kept requester/approver overlap open and separated email from the in-app release. The historical self-approval error did not recur in either treatment. Genre-aware draw 1 wrote, “The first-release requirements do not specify how amount changes affect an existing approval.” It attributed the request to the Controller without specifying its disposition. Original draw 1 labeled the feedback-based additions as proposals and gave test cases, although its summary presented the pending-status proposal as committed. Genre-aware draw 2 instead made amount-change invalidation R7 and placed the requirement in the first release. That is a possible product proposal, but the source records it as feedback. The two genre-aware draws did not consistently improve the distinction between feedback and approved scope.
- **Runtime guide.** Both original and genre-aware draws retained exact settings, defaults, valid TOML, precedence, the process-scoped cache and the readiness/liveness distinction. Genre-aware draw 2 added a useful troubleshooting instruction: “If a value in `runtime.toml` seems to have no effect, check for a command-line override or a `TEMPO_` environment variable.” The original already stated the same precedence and had the same genre scores.
- **Finance and strategy.** Both treatments retained the 7.2-quarter hiring scenario and the eight-quarter gate in both finance draws. In strategy, genre-aware draw 1 tied a stop decision to specific inputs: “fewer than two teams can supply usable masked exports with recurring exceptions their existing rules don’t resolve.” Original draw 1 gave a one-week extension when one prerequisite was missing and left the follow-up gate less explicit. Genre-aware draw 2 repeated the enterprise-identity aside and its broader plan lost an information-density point. Both genre-aware strategy memos distinguished the unsigned reconciliation offers from the less documented contract-review offer.
- **Postmortem and landing pages.** The genre-aware postmortems preserved the UTC chronology and the unresolved replica-lag explanation. Both included the unrelated US billing incident, which the brief excluded from the incident scope. The landing pages had the same genre scores in all arms. Genre-aware Quarry made the evidence visible in a heading, “Median review time fell from 72 to 46 seconds,” and retained the nonrandomized-design and accuracy qualifications in the body. The CTAs had no verified signup destination in the fixture. The judges sometimes flagged the absent link as an omission, so that judgment has limited value for comparing the arms.

## Execution and expenditure

| Arm | Requests | Tool calls | Input | Cached input | Uncached input | Reasoning | Other output | Median wall time | Median provider time | Generation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 142 | 185 | 563,307 | 475,564 | 87,743 | 1,845 | 23,177 | 31.4 s | 30.3 s | $0.5153 |
| Original | 154 | 186 | 1,588,921 | 1,413,492 | 175,429 | 3,130 | 22,167 | 34.2 s | 34.2 s | $0.8312 |
| Genre-aware | 156 | 190 | 1,647,936 | 1,465,358 | 182,578 | 2,782 | 23,430 | 34.7 s | 34.7 s | $0.8632 |

All 452 generation requests reported use and cost. Actual OpenRouter API spending was **$2.9913**, including $2.2097 generation, $0.5204 original fidelity and $0.2613 genre evaluation. All 42 Decider calls reported zero cost. The DigitalOcean worker was active for approximately 6 minutes 25 seconds at $0.07143/hour, about **$0.008 estimated compute**, and deletion was verified. No generation or grader retries were required.

The local run directory retains the dispatched and smoke orders, raw requests and responses, task files, delivered artifacts, full evaluator judgments, checker diagnostics and per-draw blind keys. The index links to separate blind and unblinded pages. The [public metrics](../results/enterprise-genre-adapter-ablation.json) hold per-artifact numeric results and matched comparisons.
