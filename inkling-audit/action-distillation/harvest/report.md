# Inkling trajectory harvest and execution-efficiency diagnostics


## DigitalOcean continuation

The CPU worker completed the originally pending sampling. **All 94 reviewed states now have eight successful original-history draws.** The combined results contain **960 successful draws** across 120 decision/condition pairs, including 752 ordinary draws. The four failed earlier transport attempts were preserved and replaced at the same seeds. All resumed OpenCode, replay, and test execution ran on the dedicated DigitalOcean CPU worker. Model inference remained on the pinned external providers. Complete sampled results · Archived retry attempts · Worker record

| Original-history category | Draws | Valid batches |
| --- | ---: | ---: |
| Independent retrieval | 40 | 8 |
| Heterogeneous retrieval | 136 | 17 |
| Predetermined command composition | 72 | 15 |
| Multi-file editing | 104 | 8 |
| Same-file consolidation | 112 | 0 |
| Mixed implementation and retrieval | 152 | 0 |

There were **48 valid batches**, including **30** that covered the reviewed operations in a single call. All eight valid multi-file batches came from a single ItsDangerous decision, which batched in all eight draws. The gates for ordinary RL therefore differ by category and state. In the mixed-work category there were **57 draws with a useful edit** and no verified batch combining that edit with the independent operation. This is evidence of partial implementation readiness with an unresolved scheduling problem. Complete sampled results

The forward history comparison merged a prior pair of grounded, independent retrieval calls while preserving their exact observations. Across five matched states, **0/40** responses produced a valid batch with original serialized history and **0/40** with the earlier operations batched. Mean reviewed coverage over the five states was 20.0% with the original history and 16.25% after merging. The reverse control remained supplementary. The forward result gives no reason to treat earlier serialized examples as the main bottleneck on these integration decisions. Archived history changes

| Full continuation from matching worktrees | Ordinary | Reviewed start |
| --- | --- | --- |
| pathspec model requests | 22, limit reached | 16, ended normally |
| pathspec first passing request | 1 | 0, after the supplied operations |
| pathspec upstream regression | 226 passed, 106 skipped | 230 passed, 105 skipped |
| tomli-w model requests | 15, ended normally | 15, ended normally |
| tomli-w first passing request | 2 | 0, after the supplied operations |
| tomli-w upstream regression | 277 passed, 2 expected failures | 277 passed, 2 expected failures |

All four final branches also passed their feature probes. Pathspec's reviewed start lowered the request count in this pair, but generated more tokens (6,184 versus 5,913). Tomli-w reached a passing worktree sooner with the supplied edit, then used the same number of model requests. The reviewed alternatives include externally supplied work. A lower count in one guided branch does not measure a learned or fully autonomous efficiency gain. Full branches and regression logs

The native Platformdirs rerun produced a passing worktree. Its first passing snapshot was available **before gateway request 28**. I ended the run after 58 gateway requests while it was still attempting checks. The final Platformdirs API suite had **425 passing tests and four failures**. The untouched base failed the same four named tests in the same sandbox. The separate bounded recovery reached its limit without a passing worktree. This brings the acquisition to **12 of 12 Inkling tasks with a feature-passing worktree**, across native and recovered runs. Platformdirs feature probe · First passing snapshot · Final API suite · Base API suite

The continuation added **$0.291** in recorded API expenditure and approximately **$0.013** in DigitalOcean compute at the published hourly rate. The dedicated worker was removed after downloading and verifying the artifacts. No weight updates were made. Cost breakdown · Retirement record

The historical acquisition and original subset analysis below document how the experiment was assembled. The full-cohort values above supersede the initial sampling counts and the open sampling and branch items listed at the end of that analysis.

The harvest produced **94 replay-reviewed decision states across 18 repositories**, including **66 new states**. Inkling passed the behavior probes on **11 of 12 new tasks**. Four passed on completed native OpenCode runs. Seven passed after continuing saved OpenCode histories with the repository replay adapter. Ten passed worktrees also had a terminal assistant response. The remaining passing worktree, ItsDangerous, reached the adapter's request limit. All four GPT references produced passing worktrees after recovery. The initial Platformdirs attempts failed their behavior probe. The DigitalOcean rerun is documented above. Decision dataset · Acquisition and usage ledger

Useful retrieval batches and composed commands appeared in ordinary generation. **No valid edit batch or edit-plus-retrieval batch appeared in the 135 scored original-history draws across the three edit categories.** Useful partial edits did occur, especially in multi-file states. The most promising initial RL distribution therefore combines grounded retrieval and shell composition with implementation cases where a useful alternative can already be sampled. The harder edit cases need richer action targets and a penalty for conflicting writes.

## Compute and provider configuration

The acquisition ran OpenCode 1.19.6, repository operations, Git snapshots, and local verifiers on the MacBook. Model inference ran through OpenRouter or Tinker. Parallel native OpenCode sessions did contribute to local CPU and filesystem load. Some stalled between model calls and remained active without making provider requests. I stopped the outstanding experiment OpenCode processes and preserved their artifacts when the slowdown was reported. The remaining review used saved traces and low-priority local replay. A read-only DigitalOcean check found one existing active 1 GB droplet. This experiment incurred no DigitalOcean compute charges. Local resource record

OpenRouter returned HTTP 404 for the free Inkling 2 Small slug. All new Small acquisition and primary next-action sampling used the pinned `primeintellect/flex` route at Medium effort with frozen V3. A regular Prime Intellect route succeeded in a probe and was available as fallback. GPT references used pinned OpenAI Flex at Medium with the native GPT-specific OpenCode prompt and the existing tool-parity alias. The archive records requested and returned model IDs, actual routes, available tool schemas, cache usage, and spend. Tinker used native Inkling rendering for the base Small versus free Mini comparison and token-prefix interventions. Provider probes · Archive and harness · Native sampling

OpenCode versions and model-facing schema definitions were preserved in capture. The recovery adapter replays a documented subset of those tools and does not exactly reproduce OpenCode shell behavior or latency. Native acquisition retries disabled the internal watcher and snapshot feature while retaining gateway worktree snapshots. The recovery and native arms should not be pooled as a clean end-to-end speed comparison. Replay adapter · Recovery procedure

## Acquisition sources and decisions

The new tasks use pinned repositories and purpose-written feature requests with regression probes. They include CLI and API validation, cache expiration, async queue behavior, interpolation, formatting, documentation, public typing, and tests. Capture includes Python and JavaScript. The repository license and provenance are recorded for every trial. I verified the public MiMo Code split's metadata and schema. It lists **2,602** Apache-2.0 dataset rows and references prebuilt execution images. Local Git worktrees were the executable source for this run. The MiMo dataset license alone does not establish the upstream code license for each instance. No MiMo instances were added to the corpus. MiMo metadata · MiMo split size · MiMo schema · [MiMo dataset and environment instructions](https://huggingface.co/datasets/XiaomiMiMo/MiMo-V2.6-RL-oss)

| Decision category | Count |
| --- | ---: |
| Independent retrieval | 5 |
| Heterogeneous retrieval | 17 |
| Predetermined command composition | 9 |
| Multi-file editing | 13 |
| Same-file consolidation | 14 |
| Mixed implementation and retrieval | 19 |
| Necessary sequential execution | 13 |
| Appropriate completion | 4 |

There are **69 development and 25 repository-disjoint held-out decisions**. Archived context lengths span **6,832–34,763 tokens**, with a median of **19,719**. The DeepSWE evaluation tasks are outside the dataset. Earlier implementation is represented in the mixed and already-grounded edit categories. Artifact reuse and redundant retrieval are tracked in review and trajectory metrics. Levels 0–4 are encoded in the dataset. The tabulate write-conflict case and multi-turn native branches serve as separate level 5 and 6 probes.

The decision records link the exact request, available tools, pinned revision, repository snapshot, and review evidence. In newly harvested pairs, a later edit was accepted only when its exact anchor was present before the decision. Compatible read/write alternatives were checked in both orders. Same-file consolidation had to produce the same worktree effect as applying the reviewed edits in sequence. Necessary sequential decisions included cases where a search first exposed a path used by a later read. The **55** candidate saved requests are a sum across reviewed windows. Some windows overlap and some come from recovered trajectories, so this count is a shortlist for local replay rather than a projected episode-level saving. Machine-readable inventory · Grounding and validation

## Exploratory sampling and history

The saved Flex comparison has **460 successful samples** and four transport failures across 58 state/condition pairs. It includes **364 original-history samples on 46 decisions**. The remaining 48 dataset decisions lack eight-draw empirical measurements. Scores require grounded effects on the pinned snapshot and accept verified equivalent action sequences. Executable alternatives whose effects could not be confirmed receive no coverage credit.

| Original-history decision | Draws | Valid batches | Correct stops | Draws with a useful edit |
| --- | ---: | ---: | ---: | ---: |
| Independent retrieval | 38 | 8 | — | — |
| Heterogeneous retrieval | 48 | 6 | — | — |
| Command composition | 32 | 7 | — | — |
| Same-file consolidation | 24 | 0 | — | 7 |
| Multi-file editing | 63 | 0 | — | 18 |
| Mixed edit and retrieval | 48 | 0 | — | 1 |
| Necessary sequential execution | 95 | — | 64 | — |
| Appropriate completion | 16 | — | 15 | — |

Across these original histories, 21 valid responses covered at least two reviewed operations. Eleven did so with one tool call. The data reports within-state reward variation, first-action quality, reasoning and action tokens, conflicting writes, and correct stopping separately. Failed commands and wrong discovery actions can reduce reward even when the model correctly emits one call and waits. Per-state results · Scoring implementation

- **Light simplification.** The current harvest did not yield a fresh matched comparison after conservative evidence-preserving pruning. The prior controlled trimming results remain available separately. [Earlier trim experiment](../exploration/report.md)
- **Narrowed tasks.** The two local Humanize variants each produced 0/8 valid batches. On R11, reviewed coverage moved from 18.8% to 31.2%. The narrower objectives change the user instruction while retaining the broader preceding history. Narrowed sample results
- **Preceding grouping.** I used a reverse control for two traces with an authentic earlier batch. The serialized variant split that batch into distinct assistant turns while preserving the same calls and all observations. On tomli-w R11 both histories produced 0/8 valid batches and 50% coverage. On tabulate R13 both produced 0/8, while coverage fell from 50% to 37.5% and conflicting or invalid calls increased. Two states support a targeted follow-up, and the traces here cannot isolate an overall imitation effect. Paired history interventions · Per-state results
- **Native few-shot.** The separate Preview Store example was presented on eight decisions. It yielded one valid batch in 64 draws. There was no valid batch on the three focal integration or mixed-work decisions with this demonstration. This was a single relevant demonstration comparison. Few-shot results

## Native guidance, Mini and short branches

The matched native guidance retained exported tokens and separated sampled reasoning, the useful first call, supplied headers, and generated suffixes. On Humanize R11 and pathspec R21, a reviewed first call or header alone yielded **0/8** valid complete batches in each tested condition. A partial second-call prefix still yielded **0/8** in each. In Humanize, repeating the supplied source edit or reading the just-written file in the same turn was a common failure. On pathspec, ordinary generation supplied no first call suitable for the natural-first intervention. This is direct evidence that forcing continuation alone can fail in ready integration states. It leaves open whether better expert prefixes or targets that change the first action would help. Native draws and grades · Raw native sequences

Mini was useful for checking the sampling and replay pipeline. Its behavior differed in consequential ways. On the adaptive Boltons search, Mini selected the correct actionable stop in **1/8**, versus **8/8** for Small. On the Click read pair it batched **1/8**, versus **2/8**. Both produced **0/8** valid batches in the high-conflict tabulate decision. In the bounded multi-turn mixed-work branches, Small passed both tasks in two rounds apiece. Mini passed Pluggy in four rounds and did not pass tomli-w in six. These are small matched probes. Use Small for decisions about reward and curriculum placement. Native group outcomes · Native episode records

Three repositories also had controlled Flex branches from identical snapshots. Each state received two ordinary and two externally started branches, and each branch allowed five model requests. **All twelve passed their feature probes.** The externally started pathspec branches used **1,911** generated tokens across two draws versus **6,539** for ordinary execution, with both making ten requests. They incurred three failed tool calls versus one and saw more cumulative input. Pluggy and tomli-w showed little generated-token reduction. Starting earlier can change where the model spends tokens. These bounded branches did not demonstrate a request saving or a reduction in global episode length. Branch traces and exact interventions · Branch aggregates

## What to carry into the training design

The matched GPT captures contain strategies worth copying, especially reading several known anchors together and collecting independent source, documentation, and test observations before editing. In recovered portions, GPT produced native heterogeneous turns, whereas several Small attempts serialized comparable reads or retried failed shell commands. Differing initial requests, patch strategies, and native versus adapter histories complicate total request comparisons. Prefer replayed alternatives where shorter operation sequences preserve the same facts or patch effects. The usable patterns are combining predictable reads, starting a grounded edit while retrieving independent evidence, applying compatible same-file replacements together, reusing a previously read anchor, and avoiding checks that merely repeat a recent tool result. Matched capture evidence

For a later pilot, start with roughly **240 training states and 48 held-out states**, split by repository and task, with **8 rollouts per state**. Favor retrieval, command composition, and straightforward multi-file decisions where free samples show useful variation. Include adaptive search and completed cases so models learn when to stop. Reward verified operation coverage and subtask progress, and penalize conflicts, speculation, and unnecessary requests. Give a composed command the same credit as an equivalent parallel batch. Use selective guidance after a useful first call only when it repeatedly yields valid additional work. For hard mixed integration, first collect reviewed alternatives that establish what is ready to implement and what still needs an observation.

An initial rank-16 attention/MLP LoRA with frozen unembedding is the comparable configuration. Keep the optimizer fixed during reward-design comparisons. At 240 states, eight rollouts and an average 19.7K input tokens, a full replay or training sweep would process roughly **38M input tokens**. At $1.50 per million training tokens that is approximately **$57** for one sweep, before sampling, generated tokens, validation and compute. Actual cost depends on prefix sharing and how the training implementation accounts for prefixes. Use the lower-cost Mini tier for infrastructure checks, since the current behavioral matches are too weak to substitute Mini for Small.

## Costs and remaining evidence

Provider archives show **$0.7164** in billed acquisition inference and **$0.1688** for completed Flex next-action samples. The Flex branches cost **$0.0292**. Native Small next-action and episode usage at the published rates comes to approximately **$0.183**, bringing the known and estimated total to **about $1.10**. The stopped gateway ledgers retain **$0.0850** in uncertain reservations, which are not confirmed charges. There were no rented environment charges, and MacBook power was not separately metered. Detailed metering · [Tinker pricing](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/)

When local CPU load became a concern, the pending work included sampling the additional 48 states, the forward history intervention, the native Platformdirs rerun, and longer matched branches. The DigitalOcean continuation above provides the results for all four. All prompt hashes were verified against the frozen manifest. This phase performed inference and replay only. Frozen prompt manifest
