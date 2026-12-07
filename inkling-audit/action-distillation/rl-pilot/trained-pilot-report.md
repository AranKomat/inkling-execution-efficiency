# Inkling binary execution-efficiency RL pilot

**The model learned the scheduled actions, with little held-out gain.** Matched passes on the eight states that actually trained improved from 7/16 to 14/16. Repository-disjoint passes moved from 10/48 to 11/48. Held-out conflicts rose from six to fourteen and valid native batches fell from two to one.

**Optimizer updates completed: 9.** later native wave was predominantly flat.

The approved objective was approximately eight to ten updates within $12. Evaluation was reserved before admitting training. The same 12 scheduled states were reused across frozen-sampler waves, with fresh independent native samples at each wave.

## Configuration and preflight

Inkling 2 Small 64K, native Inkling2 rendering with Medium effort 0.7 and frozen V3. Rank-16 LoRA trained attention and MLP with unembedding frozen. AdamW used learning rate 4e-5, betas 0.9 and 0.95, epsilon 1e-8, weight decay 0 and global gradient clip 1.0. StableReinforce used k3 with KL coefficient 0.01. Each group had eight independent draws at temperature 0.7 and a 2,304-token output cap. Each update scheduled four states. Causal alignment kept history at zero advantage and training used recorded sampled targets and native provenance spans.

The target audit reviewed 45 states. It excluded markupsafe-r005 from evaluation because the target or an omission control failed. The two Slate Routes full-coverage responses included additional out-of-scope reads. Removing those reads preserved the required observations and produced passing responses. Both excluded curriculum states from the historical file-path audit stayed out.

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

The first native preflight retained 96 samples, with 1 truncated and 1 with decoding errors. It found 6 informative groups.

3 retrieval or composition states had nonflat rewards. The small same-file Handoff Clock fixture passed 6/8. Slate Routes multi-file editing passed 8/8 and mixed editing/retrieval passed 0/8. The first is a useful native contrast, while the latter two would be flat in this preflight. Some distinct seeds returned identical suffixes. All responses remained in the dataset.

## Training

| Wave | Binary passes | Informative groups | Groups sampled |
| ---: | ---: | ---: | ---: |
| 1 | 31/96 | 6 | 12 |
| 2 | 42/96 | 8 | 12 |
| 3 | 49/96 | 5 | 12 |
| 4 | 19/32 | 1 | 4 |

| Update | Wave | Informative groups | Trained rollouts | Training tokens | Unclipped gradient L2 | Mean k3 KL |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 1 | 3/4 | 24 | 278,236 | 72.349 | 0 |
| 2 | 1 | 1/4 | 8 | 68,882 | 22.948 | 0.00070067 |
| 3 | 1 | 2/4 | 16 | 151,298 | 124.015 | 0.0032396 |
| 4 | 2 | 3/4 | 24 | 381,226 | 332.957 | 0 |
| 5 | 2 | 2/4 | 16 | 151,298 | 122.532 | 0.0029515 |
| 6 | 2 | 3/4 | 24 | 278,330 | 156.176 | 0.0014691 |
| 7 | 3 | 2/4 | 16 | 151,091 | 107.23 | 0 |
| 8 | 3 | 2/4 | 16 | 194,274 | 124.332 | 0.0010666 |
| 9 | 3 | 1/4 | 8 | 109,177 | 484.771 | 0.0063576 |

Each completed update saved a training-state and sampler checkpoint. The raw artifacts retain reward vectors, mean-centered advantages, token usage, and provider metrics.

## Matched evaluation

| Cohort | Baseline | Final | Gained passes | Lost passes |
| --- | ---: | ---: | ---: | ---: |
| Actually trained | 7/16 | 14/16 | 7 | 0 |
| Scheduled, never updated | 2/8 | 2/8 | 0 | 0 |
| Repository-disjoint held-out | 10/48 | 11/48 | 3 | 2 |
| Development validation | 0/12 | 0/12 | 0 | 0 |
| Unseen Preview Store fixture | 0/4 | 0/4 | 0 | 0 |

| Unseen decision category | Baseline | Final | Coverage baseline → final |
| --- | ---: | ---: | ---: |
| appropriate-completion | 3/4 | 4/4 | 75.0% → 100.0% |
| command-composition | 0/10 | 0/10 | 5.0% → 10.0% |
| heterogeneous-retrieval | 1/14 | 1/14 | 39.3% → 39.3% |
| independent-retrieval | 2/2 | 1/2 | 100.0% → 75.0% |
| mixed-implementation-retrieval | 0/14 | 0/14 | 28.6% → 33.3% |
| multi-file-edit | 0/8 | 0/8 | 12.5% → 18.8% |
| necessary-sequential | 4/6 | 5/6 | 66.7% → 83.3% |
| same-file-consolidation | 0/6 | 0/6 | 25.0% → 41.7% |

| Outcome per final response | Held-out baseline | Held-out final |
| --- | ---: | ---: |
| binary | 0.208 | 0.229 |
| coverage | 0.406 | 0.469 |
| native multi | 0.042 | 0.021 |
| single call composition | 0.021 | 0.021 |
| appropriate stop | 0.146 | 0.188 |
| premature continue | 0.000 | 0.000 |
| invalid | 0.000 | 0.021 |
| conflicts | 0.125 | 0.292 |
| redundant | 0.146 | 0.083 |
| uncredited | 0.292 | 0.312 |
| reasoning tokens | 91.750 | 62.792 |
| action tokens | 188.688 | 199.979 |
| truncated | 0.000 | 0.000 |

### Representative changes

- **boltons-native-03** · gain. Baseline used grep (uncredited). Final used grep (useful). Coverage changed from 0% to 100%.
- **p-limit-r028** · gain. Baseline used bash (uncredited). Final used no tool calls. Coverage changed from 0% to 100%.
- **tabulate-native-07** · gain. Baseline used read (uncredited). Final used grep (useful). Coverage changed from 0% to 100%.
- **tabulate-native-03** · regression. Baseline used read (useful), read (useful). Final used read (useful), read (uncredited). Coverage changed from 100% to 50%.
- **tabulate-native-07** · regression. Baseline used grep (useful). Final used read (uncredited). Coverage changed from 100% to 0%.

All 14 final held-out conflicts were same-file edit collisions. Six came from three tabulate responses that issued three edits to the same README. Baseline conflicts were confined to Colorama consolidation states.

## Expenditure

Recorded rate-card estimate and unresolved reservations total **$6.5218** for this run, plus **$0.0117** for estimated DigitalOcean runtime and **$0.0886** for the preceding base-only preflight. Sampling accounts for $0.5428, training accounts for $2.6457, and up to $3.3333 is reserved for the new checkpoints. Legacy checkpoint storage is outside the incremental pilot accounting.
The in-window billing response contained 0 session events. Provider billing can lag and is separate from a settled invoice.

The [per-state evaluation](binary-evaluation-summary.csv) preserves both outcomes for every matched seed. The [metrics record](trained-pilot-metrics.json) includes group rewards, advantages, optimizer statistics and divergence. Small per-state sample counts make isolated gains exploratory. The public snapshot omits raw provider payloads, session identifiers, checkpoint paths, and credentials.

Tinker listed 20 saved artifacts totaling 333.30 decimal GB. The final training state and sampler checkpoint were verified to expire December 13 at 9:49 p.m. Pacific. Intermediate checkpoint pairs have a 48-hour lifetime. The existing checkpoints from earlier experiments were preserved.

At the paid rate and actual saved sizes, estimated lifetime storage for the new checkpoints is **$2.78**. That puts the incremental pilot at **$6.07** including the preceding base-only preflight. The total is **$6.62** using the more conservative storage reserve. Recent provider usage was still pending in the billing export. [Tinker checkpoint pricing](https://tinker-docs.thinkingmachines.ai/administration/checkpoint-storage-pricing/)

## Next experiment

Keep this checkpoint for analysis and pause further updates on the same 12 states. The paired held-out result is three gains and two losses. Neither Preview Store fixture nor the six-state development set gained a binary pass. The added same-file write conflicts reproduce a failure seen in the earlier SFT experiment. Before scaling RL, expand the real-repository set with intermediate-difficulty consolidation and mixed work plus matched examples that require stopping. Use conflicts, clean batches and verified completion as gates alongside coverage. The drop in reasoning tokens is worth measuring in a later end-to-end evaluation. The present experiment measured only local decisions.
