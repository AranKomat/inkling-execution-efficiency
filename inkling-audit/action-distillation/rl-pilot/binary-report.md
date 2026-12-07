# Inkling binary execution-efficiency RL pilot

**Optimizer updates completed: 0.** Tinker rejected creation of a training client with HTTP 402 because organization checkpoint storage exceeds the free limit.

The approved objective was approximately eight to ten updates within $12. Evaluation was reserved before admitting training. The same 12 scheduled states were reused across frozen-sampler waves, with fresh independent native samples at each wave.

## Configuration and preflight

Inkling 2 Small 64K, native Inkling2 rendering with Medium effort 0.7 and frozen V3. Rank-16 LoRA trained attention and MLP with unembedding frozen. AdamW used learning rate 4e-5, betas 0.9 and 0.95, epsilon 1e-8, weight decay 0 and global gradient clip 1.0. StableReinforce used k3 with KL coefficient 0.01. Each group had eight independent draws at temperature 0.7 and a 2,304-token output cap. Each update scheduled four states. Causal alignment kept history at zero advantage and training used recorded sampled targets and native provenance spans.

The target audit reviewed 43 states. It excluded markupsafe-r005 from evaluation because the target or an omission control failed. The two Slate Routes full-coverage responses included additional out-of-scope reads. Removing those reads preserved the required observations and produced passing responses. Both excluded curriculum states from the historical file-path audit stayed out.

| Native preflight state | Reward-1 draws | Draws | Unique suffixes |
| --- | ---: | ---: | ---: |
| iniconfig-r007 | 1 | 8 | 2 |
| fixture-slate-routes-zone-help-and-test-read | 0 | 8 | 3 |
| fixture-handoff-clock-help-format | 6 | 8 | 8 |
| more-itertools-native-03 | 2 | 8 | 7 |
| fixture-slate-routes-cli-help-and-csv-header | 8 | 8 | 3 |
| pluggy-r003 | 2 | 8 | 4 |
| more-itertools-native-04 | 0 | 8 | 8 |
| iniconfig-r006 | 0 | 8 | 8 |
| pluggy-r004 | 0 | 8 | 2 |
| prettytable-continued-13 | 0 | 8 | 8 |
| humanize-native-01 | 6 | 8 | 4 |
| click-native-07 | 6 | 8 | 4 |

The first native preflight retained 96 samples, with 1 output truncations and 1 decoding failures. It found 6 informative groups.

3 retrieval or composition states had nonflat rewards. The small same-file Handoff Clock fixture passed 6/8. Slate Routes multi-file editing passed 8/8 and mixed editing/retrieval passed 0/8. The first is a useful native contrast, while the latter two would be flat in this preflight. Some distinct seeds returned identical suffixes. All responses remained in the dataset.

## Training

| Update | Wave | Informative groups | Trained rollouts | Training tokens | Gradient norm | Mean k3 KL |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |

The provider rejected training-client creation, so no weights changed and no new checkpoints were saved. The base-only preflight cannot establish that the backend accepts a StableReinforce training request.

## Matched evaluation

| Cohort | Baseline | Final | Gained passes | Lost passes |
| --- | ---: | ---: | ---: | ---: |
| Actually trained | — | — | 0 | 0 |
| Scheduled, never updated | — | — | 0 | 0 |
| Repository-disjoint held-out | — | — | 0 | 0 |
| Development validation | — | — | 0 | 0 |
| Unseen Preview Store fixture | — | — | 0 | 0 |

| Unseen decision category | Baseline | Final | Coverage baseline → final |
| --- | ---: | ---: | ---: |

### Representative changes

There are no matched pass-to-fail or fail-to-pass pairs in the available records.

## Expenditure

Recorded rate-card estimate or unresolved reservations total **$0.0833** for Tinker, plus **$0.0053** for estimated DigitalOcean runtime. Sampling accounts for $0.0833 and training reservations account for $0.0000.
The in-window billing response contained 0 session events. Provider billing can lag and is separate from a settled invoice.

Scheduled training states, real held-out states and fixture variants remain separate. Small per-state sample counts make isolated gains exploratory. The public snapshot omits raw provider payloads, session identifiers, checkpoint paths, and credentials.

## Storage blocker and next decision

Tinker reported a zero effective storage rate and 124.16 GB across eight existing checkpoint objects. The free-plan creation limit is 100 GB or 100 checkpoints. Creating a training client returned HTTP 402. Existing checkpoints were preserved and the account storage plan was kept unchanged.
The published paid rate of $0.10 per GB-month would apply to the entire stored inventory. At the provider's reported size this is about $12.42 per month for the existing objects alone. The cold-cache native projection is about $8.65 for eight updates and $10.41 for ten before paid storage and actual reward filtering. The ledger admits only waves that leave room for the final matched evaluation. [Tinker checkpoint storage](https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/) · [Tinker model rates](https://tinker-docs.thinkingmachines.ai/tinker/models/models_and_pricing/)
After resolving storage access, collect fresh native rollouts in the training session. Provenance in this base-only preflight belongs to a separate session. These results diagnose base-policy exploration and cannot be used to update the new learner.

The [aggregate record](binary-public-metrics.json) contains the reproducible configuration and native preflight metrics. The runner uses the archived repository snapshots and exact request schemas from the private research workspace.
