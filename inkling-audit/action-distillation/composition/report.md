# Mini atomic-operation capability and compositional curriculum

The experiment used frozen V3, the exact free Mini Tinker ID, and the existing native renderer at Medium. No demonstration was inserted, changed or added. Isolated fixture grading ran on a two-vCPU DigitalOcean worker. No training or checkpoint creation ran.

The screen completed **364** draws. Mini did not issue any native write in 40 atomic edit attempts. Isolated shell replay recovered nine correct atomic patches, five with a clean exit. On the matched Slate Routes edit-and-read follow-up, Mini did the read alone in all four draws even though each operation worked individually.

## Atomic operations

| Operation | Kind | Strict passes | Native writes attempted | Correct shell patches | Clean shell rescues |
| --- | --- | ---: | ---: | ---: | ---: |
| clock-helper | edit | 0/4 | 0 | 0 | 0 |
| clock-caller | edit | 0/4 | 0 | 0 | 0 |
| clock-export | edit | 0/4 | 0 | 3 | 1 |
| store-interface | edit | 0/4 | 0 | 1 | 1 |
| store-memory | edit | 0/4 | 0 | 0 | 0 |
| store-catalog-read | read | 3/8 | — | — | 1 |
| store-schema-read | read | 3/8 | — | — | 5 |
| route-zone-help | edit | 0/4 | 0 | 0 | 0 |
| route-csv-header | edit | 0/4 | 0 | 3 | 3 |
| route-zone-test-read | read | 4/4 | — | — | 0 |
| route-zone-help-mixed | edit | 0/4 | 0 | 2 | 0 |
| clock-program-name | edit | 0/4 | 0 | 0 | 0 |
| clock-metavar | edit | 0/4 | 0 | 0 | 0 |
| cmd-cli | command | 2/8 | — | — | 0 |
| cmd-export | command | 0/4 | — | — | 0 |
| cmd-tests | command | 3/8 | — | — | 0 |
| cmd-loader | command | 0/4 | — | — | 0 |
| cmd-production-backend | command | 0/4 | — | — | 0 |
| cmd-production-schema | command | 3/8 | — | — | 3 |

The original reward accepts native editing tools and read-only shell operations. Mini emitted no native edit calls in the 40 atomic edit samples. A second pass replayed the observed shell commands in isolated copies of the same synthetic fixtures. It did not run sampled shell code on the real repositories. It verified exact or AST-equivalent file changes and required a clean exit to rescue a strict failure. A patch match can survive a later shell error, so patches and clean rescues are separate columns. The schedule still uses the existing strict reward.

Caller and package-export atoms use a staged copy with the existing helper already installed. The earlier source read was regenerated from that copy. The unmodified full integration task begins with the original repository. This measures the separately achievable caller and export work while keeping the real prerequisite explicit. The other atoms retain the original snapshot and observations. Alternate Handoff implementations can earn credit by passing an isolated behavioral check. Validity still requires the intended worktree scope.

## Combined operations and dependency controls

| Decision | Atomic prerequisites that met 75% | Result | Mean coverage |
| --- | ---: | ---: | ---: |
| handoff-clock-imitation | 0/3 | 0/4 | 0% |
| preview-store-imitation | 0/4 | 0/4 | 6% |
| preview-store-memory-catalog | 0/2 | deferred | — |
| preview-store-api-memory-schema | 0/3 | deferred | — |
| slate-routes-cli-and-csv-changed-arguments | 0/2 | 0/4 | 0% |
| slate-routes-help-and-test-changed-arguments | 1/2 | 0/4 | 50% |
| pair-cli-identity | 0/2 | 0/4 | 0% |
| compose-cli-export | 0/2 | deferred | — |
| compose-loader-tests | 0/2 | deferred | — |
| compose-export-tests | 0/2 | deferred | — |
| compose-production-backend-schema | 0/2 | deferred | — |
| dependent-production-discovery | dependency control | 0/4 | 0% |
| dependent-preview-backend-discovery | dependency control | 3/8 | 38% |
| compose-csv-edit-test-read | 2/2 including Bash | 0/4 | 50% |

Slate Routes is the cleanest matched composition probe. The CSV-header edit succeeded through Bash in 3/4 atomic draws. The independent test read passed 4/4. In the mixed follow-up, all four responses performed the test read alone and stopped. This isolates a scheduling failure for an edit Mini had shown it could make. On a separate two-file Slate Routes parent, one shell response produced both correct changes, even though the stricter replay scored that parent 0/4.

A state reached the promotion threshold at three of four or six of eight correct atomic attempts. The follow-up counted rescue passes when deciding which combinations to submit. Runs with one to three passes in the first four were extended selectively. Parent controls distinguish a combined failure explained by a missing atomic capability from a failure to combine working actions. The dependency controls must stop after discovery rather than guessing an unseen path. The denominator is small and success-rate intervals are wide.

## Unseen real-repository development states

Audited **54** archival development states and screened **53**. **5** yielded both reward values. Earlier extensively measured Mini decisions were reused for curriculum estimates and kept separate from new results. The preflight rejected targets whose replay, binary grading, omission or duplicate-call control failed.

| Category | Distinct informative candidates | Newly screened all-pass | Newly screened all-fail |
| --- | ---: | ---: | ---: |
| command-composition | 0 | 0 | 1 |
| heterogeneous-retrieval | 2 | 0 | 7 |
| independent-retrieval | 8 | 1 | 3 |
| mixed-implementation-retrieval | 0 | 0 | 18 |
| multi-file-edit | 0 | 0 | 12 |
| necessary-sequential | 5 | 1 | 5 |
| same-file-consolidation | 0 | 0 | 11 |
| single-edit | 0 | 0 | 10 |

## Throughput and cost

| Phase | Draws | Sampling/min | Sampling wall | Replay wall | p95 latency |
| --- | ---: | ---: | ---: | ---: | ---: |
| atoms-4 | 76 | 157.2 | 29.0s | 3.9s | 4.3s |
| real-4 | 212 | 116.5 | 109.1s | 25.2s | 8.1s |
| selective-8 | 40 | 172.5 | 13.9s | 3.8s | 3.4s |
| combinations-4 | 28 | 144.6 | 11.6s | 1.2s | 3.7s |
| combinations-8 | 4 | 69.5 | 3.5s | 0.2s | 3.3s |
| follow-up-4 | 4 | 64.3 | 3.7s | 0.2s | 3.7s |

Measured **127.8 rollouts/minute** across sampling phases. The estimated CPU rental was **$0.0061**. The Tinker billing export contained 0 session events at review time. The exact free ID has a published zero token rate. Previously saved checkpoints remained outside this session. [Tinker pricing](https://thinkingmachines.ai/tinker/pricing/)

## Proposed 50-update curriculum

The draft has **15 distinct informative states across 7 repositories or fixture families**. At 8 problems per update it populates 50 steps with 1,924 sampled training responses and a 20,530,016-token prompt ceiling before flat groups are skipped. The plan uses four rollouts by default and eight only for the low-success states identified in screening. The schedule balances state reuse and repository mix. With 15 states, an eight-problem schedule reuses each state roughly 26 to 27 times. All eligible states currently involve retrieval or necessary stopping. Cases repeated across steps are fresh native samples, and only within-group contrasts contribute to StableReinforce.

At today's screening rate and the previous Mini optimizer and sampler-refresh timings, 50 updates with all four-draw groups project to **57 minutes at eight problems** or **81 minutes at sixteen problems**, including baseline and checkpoint evaluation. Wider-batch forward time is scaled from the earlier four-problem measurements and needs a timed pilot. The exact schedule may be slower because of eight-rollout exceptions and colder prefixes. Prefer eight problems first. Consider sixteen after enlarging the real-repository pool. Keep the existing repository-disjoint set for baseline and steps 10, 25, and 50. Review binary success, complete coverage, clean batches, write conflicts, and appropriate stopping. Use a short-lived checkpoint at the scheduled evaluations.

The schedule is a proposal for review. Use it as a retrieval-focused learning check. Keep implementation promotion separate until shell edits and native edits have a consistent executable reward. [Machine-readable schedule](schedule.json)

The public release contains the [aggregate metrics](public-metrics.json) and the proposed schedule. The runner also uses the archived requests and fixture snapshots in the research workspace. Raw completions, provider session IDs and cloud configuration remain local.
