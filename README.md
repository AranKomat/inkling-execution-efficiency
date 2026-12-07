# Inkling execution efficiency

Experiments on how Inkling 2 Small schedules tool calls, manages context, and verifies changes in OpenCode. The central question is whether an agent can complete the same work correctly with fewer model requests and lower inference expenditure.

## Findings

| Experiment | Observed result |
| --- | --- |
| Four DeepSWE development tasks | Stock Inkling Medium produced two passing recovered endpoints and zero passing submitted patches. Frozen V3 Medium produced three passing submissions, as did stock Inkling Max. GPT-6.1 Sol Flex Medium passed all four. These are one-run comparisons on four tasks. |
| Scheduling instructions | V3.1 left valid batching unchanged at 1/32 eligible Inkling responses. The structured JSON few-shot variant increased reviewed operation coverage from 27.8% to 38.2%, with valid batching moving from 3/32 to 4/32. |
| Real-repository decision harvest | The reviewed corpus covered 94 states across 18 repositories, split into 69 development and 25 repository-disjoint held-out states. Across eight ordinary draws per state, retrieval and command composition showed more reward variation than mixed implementation and retrieval. |
| Minimal LoRA SFT | Full action-suffix supervision raised held-out operation coverage from 61.1% to 72.2%. Valid batches increased from 2/12 to 3/12, and conflicting calls increased from two to six. The experiment used 17 training examples and nine repository-disjoint validation examples. |
| Binary-reward RL | Nine StableReinforce updates improved matched passes on trained decisions from 7/16 to 14/16. Repository-disjoint passes went from 10/48 to 11/48, with six versus fourteen conflicting calls. |
| Mini free-tier feasibility | The 128-rollout stage sustained 163 rollouts/minute. Three disposable StableReinforce updates and an updated-sampler check completed. None of the screened implementation states passed. |

## Reports and artifacts

- [DeepSWE effort and model comparison](inkling-audit/deepswe-effort-comparison.md), [transferable execution behavior](inkling-audit/efficiency-transfer.md), and [reasoning and context audit](inkling-audit/reasoning-audit.md). See the [gateway attribution](results/gateway-attribution.json) for per-request counts and the distinction between mocked wire captures and historical estimates.
- [V3 vs. V3.1 next-action study](inkling-audit/next-action-v3.1/report.md), [native and system JSON demonstrations](inkling-audit/action-distillation/few-shot/README.md), and the [few-shot comparison](inkling-audit/action-distillation/few-shot/experiment/report.md).
- [Continuation probability analysis](inkling-audit/action-distillation/continuation/report.md), [exploration diagnostics](inkling-audit/action-distillation/exploration/report.md), and the [trajectory harvest](inkling-audit/action-distillation/harvest/report.md). The [corpus inventory](results/harvest-inventory.json) records sources, revisions, licenses and split sizes.
- [Action SFT results](inkling-audit/action-distillation/minimal-sft/report.md), [aggregate metrics](results/sft-aggregate.json), the [original RL pilot plan](reports/rl-pilot-plan.md), the [difficulty-selected curriculum](inkling-audit/action-distillation/curriculum/report.md), and the [nine-update binary RL pilot](inkling-audit/action-distillation/rl-pilot/trained-pilot-report.md).
- [Native contrastive few-shot comparison](inkling-audit/action-distillation/contrastive/report.md), with separate imitation and near-transfer results.
- [Mini free-tier throughput and RL feasibility](inkling-audit/action-distillation/rl-pilot/mini-report.md) and the [atomic-operation study and 50-update curriculum](inkling-audit/action-distillation/composition/report.md).
- [Earlier MBABench pilot](reports/finance-mba-pilot.md) and [aggregate Atlas Finance and MBABench results](results/finance-aggregate.json). These are separate finance evaluations. The Atlas initial grades and Terra regrade come from different recorded cohorts and should be read separately. The MBA hard archive counts recorded rows, including a dependency-diagnostic outcome.

## Reproduce the public checks

Run the offline verifier with Python 3.11 or later. It checks the prompt hashes, compiles the Python sources, confirms that the two demonstration formats contain the same 47 historical messages, and checks that all 26 tool calls pair with the correct results.

```sh
python3 scripts/verify_release.py
```

To replay the four original demonstration fixtures, put OpenCode **1.19.6** on your PATH or set `FEW_SHOT_OPENCODE_BIN` to that binary. The fixture uses a loopback mock provider and disposable Git worktrees. The authored calls are replayed against the fixtures, and it requires no inference credentials. Set `FEW_SHOT_REPLAY_OUTPUT` to save a separate evidence file.

```sh
python3 inkling-audit/action-distillation/few-shot/replay.py
```

[Prompts](prompts/) contains the exact V1 through V3.1 addenda. Append frozen V3 to the appropriate live OpenCode system prompt. Use the [structured appendix](inkling-audit/action-distillation/few-shot/variant-a-appendix.txt) or the [native history file](inkling-audit/action-distillation/few-shot/variant-b-native.json) for the two demonstration variants.

The experimental runners document the original methods and retain their private input layouts. Full reproduction of the historical paid runs requires the archived trajectories, repository snapshots and provider access. This release contains aggregate results and the original demonstration fixtures. Raw request archives, benchmark answers and workbooks, trained checkpoints, and cloud setup files are kept outside the public tree.
