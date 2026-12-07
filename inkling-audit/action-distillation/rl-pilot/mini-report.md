# Inkling 2 Mini free-tier throughput and RL feasibility

**240 completed screening rollouts and 3 optimizer updates.**

This experiment used the exact free ID **thinkingmachines/Inkling-2-Mini:peft:65536:free** throughout, with one Tinker session. It used Medium effort, frozen V3, the native Inkling2 renderer, a 2,304-token output ceiling, and the existing binary replay grader. There was no paid-model fallback. Grading used a two-vCPU DigitalOcean worker, separately from timed model generation. Small checkpoints were preserved. [Tinker pricing](https://thinkingmachines.ai/tinker/pricing/) · [Session metrics](https://tinker-docs.thinkingmachines.ai/tinker/session-metrics/) · [Checkpoint storage pricing](https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/)

## Sampling throughput

| Stage | Completed | Concurrent requests | Rollouts/min | Prompt tokens | Cached | Uncached | Output tok/s | p50 / p95 / p99 seconds | Exact unique suffixes | Replay elapsed |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| sampling-016 | 16/16 | 4 | 63.1 | 202,132 | 131,200 | 70,932 | 174.1 | 2.51 / 4.28 / 5.27 | 14 | 1.8s |
| sampling-032 | 32/32 | 8 | 168.8 | 469,042 | 377,472 | 91,570 | 304.6 | 2.30 / 4.32 / 4.35 | 29 | 4.0s |
| sampling-064 | 64/64 | 8 | 173.0 | 938,084 | 933,888 | 4,196 | 369.3 | 2.37 / 3.62 / 4.96 | 54 | 7.1s |
| sampling-128 | 128/128 | 8 | 163.2 | 1,876,168 | 1,867,776 | 8,392 | 350.5 | 2.32 / 4.50 / 7.45 | 99 | 14.3s |

The latency columns measure SDK submission to completed response. They include model service, network transit and provider waiting. Admission wait in the aggregate JSON is the delay in the local concurrency queue. It is separate from per-request latency. Output speed is aggregate over the sampling stage. Replay time is measured independently. Stages reused the same prefixes, which warmed the cache. A larger curriculum will have colder prefixes.

The provider trace was exported and inspected. It reports session-wide server spans and counters separately from the client measurements. The server rate-limit counter was zero at all 157 recorded points. The trace included placeholder in-flight spans and omitted separate provider queue timing, so it cannot reliably split queue time from executing time. An overly broad local log pattern was excluded from rate-limit counts. The client scheduler enforced concurrency independently.

| Context cohort in last completed stage | Draws | Actual prefix range | Median / p95 seconds |
| --- | ---: | ---: | --- |
| around 10K | 56 | 8,567–15,021 | 2.31 / 3.57 |
| around 20–25K | 48 | 21,916–25,301 | 2.45 / 5.41 |
| around 7K | 24 | 6,850–7,771 | 2.24 / 2.49 |

## Binary-reward variation

| Decision | Skill | Split | Prefix | Passes | Unique suffixes | Informative groups of four | Informative groups of eight |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| click-native-03 | independent-retrieval | development | 7,309 | 3/16 | 10 | 2/4 | 1/2 |
| humanize-native-01 | necessary-sequential | development | 6,850 | 0/16 | 12 | 0/4 | 0/2 |
| fixture-slate-routes-zone-help-and-test-read | mixed-implementation-retrieval | development | 8,777 | 0/16 | 2 | 0/4 | 0/2 |
| fixture-slate-routes-cli-help-and-csv-header | multi-file-edit | development | 9,060 | 0/16 | 16 | 0/4 | 0/2 |
| fixture-handoff-clock-help-format | same-file-consolidation | development | 9,042 | 0/16 | 16 | 0/4 | 0/2 |
| iniconfig-r007 | heterogeneous-retrieval | development | 15,021 | 7/16 | 10 | 4/4 | 2/2 |
| tomli-w-r015 | same-file-consolidation | development | 21,916 | 0/16 | 14 | 0/4 | 0/2 |
| tabulate-continued-12 | multi-file-edit | held-out | 23,091 | 0/16 | 16 | 0/4 | 0/2 |
| pluggy-r003 | command-composition | development | 8,567 | 14/14 | 1 | 0/3 | 0/1 |
| pluggy-r004 | command-composition | development | 9,879 | 0/14 | 2 | 0/3 | 0/1 |
| more-itertools-native-03 | independent-retrieval | development | 10,355 | 5/14 | 13 | 3/3 | 1/1 |
| more-itertools-native-04 | independent-retrieval | development | 25,301 | 0/14 | 9 | 0/3 | 0/1 |
| prettytable-native-02 | necessary-sequential | development | 7,771 | 2/14 | 12 | 2/3 | 1/1 |
| dotenv-r017 | same-file-consolidation | development | 24,390 | 0/14 | 14 | 0/3 | 0/1 |
| narrow-pluggy-r015 | mixed-implementation-retrieval | development | 23,506 | 0/14 | 10 | 0/3 | 0/1 |
| pathspec-r014 | command-composition | development | 23,686 | 0/14 | 14 | 0/3 | 0/1 |

In the development split, 11/52 disjoint four-draw groups and 5/22 eight-draw groups had both a pass and a failure. Four-draw groups offer more contexts per rollout budget and can miss rare passes. These descriptive counts come from repeated sampled states and reuse the same underlying draws for the two group sizes. Keep four for states with reliable contrast and use eight selectively for lower-probability skills. Held-out states were profiled only for throughput and grading.

On the same 176 underlying development draws, paired four-draw blocks yielded 9/44 informative groups versus 5/22 for eight draws. This supports screening with four, then admitting only states with Mini-specific contrast. The measured training path used eight; four has not yet been tested for updates.

## Disposable training

| Update | Rollouts | Informative groups | Trained tokens | Forward/backward | Training tok/s | Optimizer | Sampler refresh |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 32 | 3/4 | 263,943 | 6.6s | 40,195 | 11.09s | 47.7s |
| 2 | 32 | 3/4 | 264,129 | 12.2s | 21,572 | 6.31s | 20.2s |
| 3 | 32 | 4/4 | 326,726 | 11.9s | 27,363 | 11.17s | 12.1s |

A fresh ephemeral sampler at step 3 produced **8/8** verification responses, with 1 of them passing the binary grader. This checks compatibility of the updated sampler. It is a small functionality probe.

No durable training-state or sampler checkpoint was requested. Awaits, retries, and sampling from the updated snapshot were limited to the same session. The software and raw replay artifacts were kept separately.

## Cost and projection

The dedicated worker cost approximately **$0.0061** at its hourly rate. Storage before and after was measured for the whole organization because old Small checkpoints can expire independently. It reported 8 checkpoints before and 8 afterward. Any organization-wide storage change should be kept separate from this probe.

The provider billing export contained 0 events attributed to the session. It had no settled session events at the time of export. The exact free ID has a published zero token rate for training and sampling. The invoice may lag this report.

| Updates × rollouts/group | Training rollouts | Sampling | Replay | Forward/backward | Optimizer + refresh | Evaluation | CPU upper estimate |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 25 × 8 | 800 | 0.08 h | 0.02 h | 0.07 h | 0.25 h | 0.03 h | $0.02 |
| 50 × 8 | 1,600 | 0.16 h | 0.05 h | 0.14 h | 0.50 h | 0.03 h | $0.03 |
| 100 × 8 | 3,200 | 0.33 h | 0.10 h | 0.28 h | 1.01 h | 0.03 h | $0.06 |
| 50 × 4 | 800 | 0.08 h | 0.02 h | 0.07 h | 0.50 h | 0.03 h | $0.03 |

These serial projections use the largest completed sampling stage and measured free-training phases. They include 256 evaluation draws. They extrapolate the observed mix of informative and flat groups. Requiring a fixed number of successful optimizer updates could require more attempted groups. Four-rollout estimates assume roughly linear forward compute per sampled rollout, which has not been measured.

For durable checkpoints at steps 10, 25 and 50, a two-day TTL would cost up to about **$0.67** using the larger Small checkpoint-pair size of 33.33 GB as a planning placeholder. The Mini durable checkpoint size was not measured in this disposable run. With measured Mini size B GB per pair, three two-day saves cost 3 × B × $0.10 × 2/30. Existing paid storage remains a separate account cost.

## Interpretation

Mini free can support a 50–100-update throughput experiment at the measured rates. Reward coverage is the constraint. Only four development states showed contrast, and the tested multi-file, same-file and mixed implementation states produced zero binary successes. The Pluggy command-composition state was already flat at 14/14. A longer schedule on the current panel would mostly train retrieval and stopping. Hold the proposed larger training run until Mini-specific screening finds implementation positives.

The earlier native Mini diagnostics showed the same pattern. One of eight Click independent-retrieval responses fully covered the target, while the two tabulate multi-file states and the Tomli-W consolidation state produced no full-coverage responses in eight draws each. Those cases used the earlier coverage grader and are kept out of the new binary aggregates.

Prefer adding repository-disjoint implementation variants with intermediate difficulty, plus closely matched DAG counterexamples that require a new observation. Sample easy retrieval and commanded composition across more repositories. Keep same-file conflicts and validity gates visible when testing reward changes. Backend throughput and local rewards do not establish downstream agent efficiency.

The [aggregate artifact](mini-public-metrics.json) includes measured throughput, per-state difficulty, training diagnostics and budget projections. Raw requests and responses, the private session trace, and credentials stay outside this repository.
