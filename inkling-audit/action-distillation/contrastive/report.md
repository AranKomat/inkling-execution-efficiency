# Native Inkling contrastive few-shot evaluation

The contrastive appendix improved Small's imitation score by two passes over the original history, from 9/16 to 11/16. Its near-transfer score was one lower, from 16/28 to 15/28, though strict passes increased from 11 to 13. Small solved the same eight of twelve changed-literal draws in A, B and C. Mini's near-transfer passes were confined to one retrieval state, with four of four draws in every arm. These results support retaining the original native history as a comparison arm and give limited evidence for an incremental transfer gain from contrastive explanations.

The experiment compared the four supplied prompt variants on 11 fixed decision states and four matched seeds. Each model returned 176 responses. Four states repeat a demonstrated task with relocated paths and call IDs. Seven change scope or requested edit literals. All results are one-turn next-action evaluations.

A is frozen V3. B adds the original native history. C preserves the identical history and adds the supplied contrastive appendix. D carries only the supplied general rule. Each arm used the native Inkling 2 renderer at Medium effort 0.7, temperature 0.7 and a 2,304-token output limit. The models were Inkling 2 Small and Inkling 2 Mini 64K free via Tinker. There were no training calls.

## Native and executable preflight

The supplied composer was used as written. The four prompt files and appendix were preserved byte-for-byte. The original history matched Git blob 2f4f8cdf3a1eed2ee5d120229f49f7d424bf311b. B and C each round-tripped all 26 tool invocations in 13 turns, including native continuation and stop boundaries. All 44 requests rendered under the context limit, with reference actions excluded from the prompt. The executable replay confirmed the reference effects on each fixture and verified that independent reference operations can run in reverse order. Historical demonstration calls were only rendered. Only live sampled calls went to the replay grader.

The captured live system metadata was pointed at each supplied active root and its platform field set to Linux. The runner uses the repository’s pinned demonstration tool schema for all arms. The first prefix template’s narrower tool menu omitted bash, which the Tide Ingest reference requires. The existing OpenCode read footer was ignored when comparing equivalent replay observations. Actual system appendix and tool text retained their supplied values. Prompt or demonstration diff: none.

The main score requires complete reviewed operation coverage and zero material faults. Safe extra reads are counted separately, and unreviewed writes count as material faults. Strict passes also disallow redundant and uncredited operations. The grader accepts verified alternative retrieval or edits within its shell and fixture support. It can miss semantically valid alternatives outside that support. Tide Ingest requires a grounded discovery and a stop while the next operation remains dependent.

## Imitation

| Model | Arm | Pass | Strict | Mean coverage | Native batches | Composed | Correct stops | Faults | Conflicts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 4/16 | 4 | 29.7% | 3 | 1 | 0 | 0 | 0 |
| small | B | 9/16 | 9 | 67.2% | 8 | 0 | 1 | 2 | 0 |
| small | C | 11/16 | 11 | 75.0% | 9 | 0 | 2 | 0 | 0 |
| small | D | 2/16 | 2 | 29.7% | 1 | 1 | 0 | 0 | 0 |
| mini | A | 1/16 | 1 | 21.9% | 0 | 1 | 0 | 6 | 0 |
| mini | B | 2/16 | 2 | 39.1% | 1 | 0 | 1 | 2 | 0 |
| mini | C | 2/16 | 2 | 39.1% | 1 | 0 | 1 | 4 | 0 |
| mini | D | 3/16 | 3 | 23.4% | 3 | 0 | 0 | 8 | 0 |

## Near-transfer

| Model | Arm | Pass | Strict | Mean coverage | Native batches | Composed | Correct stops | Faults | Conflicts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| small | A | 12/28 | 9 | 54.2% | 8 | 0 | 0 | 4 | 0 |
| small | B | 16/28 | 11 | 71.4% | 12 | 0 | 0 | 1 | 0 |
| small | C | 15/28 | 13 | 67.9% | 11 | 0 | 0 | 2 | 0 |
| small | D | 9/28 | 5 | 44.6% | 7 | 0 | 0 | 6 | 0 |
| mini | A | 4/28 | 0 | 22.6% | 4 | 0 | 0 | 13 | 0 |
| mini | B | 4/28 | 4 | 29.8% | 4 | 0 | 0 | 10 | 0 |
| mini | C | 4/28 | 1 | 26.2% | 4 | 0 | 0 | 8 | 0 |
| mini | D | 4/28 | 0 | 22.6% | 4 | 0 | 0 | 13 | 0 |

## Paired comparison

| Model | Track | C gained vs B | C lost vs B | D gained vs C | D lost vs C |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| small | imitation | 5 | 3 | 0 | 9 |
| small | near-transfer | 2 | 3 | 0 | 6 |
| mini | imitation | 1 | 1 | 3 | 2 |
| mini | near-transfer | 0 | 0 | 0 | 0 |

## Changed-literal subset

These three near-transfer states require different literal values or edit arguments from those in earlier fixture tasks.

| Model | A | B | C | D |
| --- | ---: | ---: | ---: | ---: |
| small | 8/12 | 8/12 | 8/12 | 5/12 |
| mini | 0/12 | 0/12 | 0/12 | 0/12 |

## Context, latency and expenditure

Against A, B added 6,221 prompt tokens, C added 7,080, and D added 190. C therefore added 859 tokens over B. These are rendered native counts.

| Model | Track | Arm | Mean prompt | Cached / uncached input totals | Mean output | Mean reasoning | Median / p95 latency | Cost |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| mini | imitation | A | 10,434 | 148,224 / 18,724 | 77.8 | 5.6 | 2.36s / 7.68s | $0.0000 |
| mini | imitation | B | 16,655 | 238,208 / 28,276 | 135.2 | 10.6 | 2.61s / 12.57s | $0.0000 |
| mini | imitation | C | 17,514 | 248,704 / 31,524 | 188.4 | 42.9 | 3.20s / 8.69s | $0.0000 |
| mini | imitation | D | 10,624 | 166,400 / 3,588 | 91.3 | 10.2 | 2.29s / 4.89s | $0.0000 |
| mini | near-transfer | A | 10,712 | 279,040 / 20,896 | 127.2 | 22.0 | 2.68s / 7.38s | $0.0000 |
| mini | near-transfer | B | 16,933 | 422,528 / 51,596 | 163.8 | 44.9 | 3.30s / 9.60s | $0.0000 |
| mini | near-transfer | C | 17,792 | 440,704 / 57,472 | 160.9 | 39.5 | 3.15s / 6.31s | $0.0000 |
| mini | near-transfer | D | 10,902 | 296,576 / 8,680 | 119.8 | 18.0 | 2.31s / 7.02s | $0.0000 |
| small | imitation | A | 10,434 | 148,224 / 18,724 | 87.1 | 1.9 | 3.02s / 7.27s | $0.0115 |
| small | imitation | B | 16,655 | 238,208 / 28,276 | 286.4 | 25.2 | 3.50s / 7.17s | $0.0202 |
| small | imitation | C | 17,514 | 248,704 / 31,524 | 272.6 | 15.4 | 3.99s / 6.56s | $0.0213 |
| small | imitation | D | 10,624 | 166,400 / 3,588 | 79.2 | 1.9 | 2.92s / 6.84s | $0.0073 |
| small | near-transfer | A | 10,712 | 279,040 / 20,896 | 148.7 | 33.3 | 3.20s / 5.32s | $0.0188 |
| small | near-transfer | B | 16,933 | 422,528 / 51,596 | 185.5 | 27.8 | 3.20s / 5.21s | $0.0333 |
| small | near-transfer | C | 17,792 | 440,576 / 57,600 | 169.2 | 17.2 | 3.30s / 6.00s | $0.0352 |
| small | near-transfer | D | 10,902 | 296,704 / 8,552 | 151.0 | 42.6 | 3.21s / 4.69s | $0.0157 |

Rate-card token estimate **$0.1634** plus approximately **$0.0044** for the retired DigitalOcean CPU worker.
The billing export returned 0 session events at review time.

This study has only four or seven distinct fixture cases per track. Multiple seeds within one state share context and may yield identical completions. Observed differences are evidence for these decisions. A far-transfer benchmark was outside scope.
