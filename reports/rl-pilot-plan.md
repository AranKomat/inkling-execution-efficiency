# Run the initial Inkling execution-efficiency RL pilot — $10 budget

This archived partial-credit plan was superseded by the [binary-reward pilot and native preflight](../inkling-audit/action-distillation/rl-pilot/binary-report.md).

**Status:** Paused during setup. The first replay audit stopped because the renderer required PyTorch on the CPU worker. No Tinker sampling, grading or optimizer updates ran. The temporary DigitalOcean worker was deleted and its removal was verified. The code below the research tree is preliminary.

## 1. Objective

Establish whether inexpensive, ordinary on-policy reinforcement learning can improve Inkling 2 Small's execution efficiency on real-repository decision states.

The existing trajectory harvest and exploration experiments are sufficient for this initial pilot. Do not expand the dataset or conduct another large prompting experiment before training.

We are testing basic learnability, not attempting to produce a production-quality checkpoint yet.

## 2. Training configuration

- Model: Inkling 2 Small.
- Reasoning effort: Medium.
- Prompt: Frozen V3.
- Training method: Ordinary on-policy RL using StableReinforce.
- LoRA: Rank 16, attention and MLP, frozen unembedding.
- Problems per optimizer update: 4.
- Rollouts per problem: 8.
- Total rollouts per update: 32.
- Maximum optimizer updates: 8.
- Checkpoints: Steps 0, 4, and 8.
- Total paid pilot budget: $10.

Use the existing Tinker training infrastructure and a conservative learning rate consistent with the established recipe. Record all optimizer settings.

At an average context length of 19.7K tokens and the assumed training rate of $1.50/M tokens, eight updates should cost approximately $7.56 in training compute.

Verify actual pricing and projected total expenditure before launching. Include rollout generation, evaluation, reference scoring if applicable, and rented compute in the budget. Reserve enough budget for the final evaluation. Reduce the number of updates if necessary rather than exceeding $10.

Use free Inkling Mini only for infrastructure checks if needed.

## 3. Training environment selection

Use the existing 69 development states. Keep the 25 repository-disjoint held-out states out of training.

Select easier but nontrivial states where ordinary generation already exhibits meaningful reward variation.

Suggested initial sampling distribution:

| Category | Allocation |
|---|---:|
| Independent retrieval | 25% |
| Heterogeneous retrieval | 25% |
| Predetermined command composition | 25% |
| Straightforward implementation | 15% |
| Necessary sequential execution and stopping | 10% |

Treat these proportions as flexible. Prioritize actual reward variation over rigid quotas.

Do not concentrate training on states that always succeed or always receive identical rewards. In particular, avoid spending substantial compute on the existing difficult mixed-work states that produced no useful batching exploration.

Include necessary sequential decisions and appropriate stopping examples to prevent indiscriminate batching.

Sample fresh responses from the current policy at every update. Do not reuse archived OpenRouter responses as ordinary on-policy rollouts.

## 4. Native exploration preflight

Before launching weight updates, confirm that the selected training states exhibit useful reward variation under native Tinker sampling.

Keep this preflight inexpensive and reuse the existing native diagnostic results where appropriate.

If native sampling differs substantially from Flex, adjust the selected training distribution accordingly.

Do not launch training on a distribution dominated by zero-advantage groups.

## 5. Reward

Reuse the existing replay-validated local reward implementation:

R = clip(0.75 × coverage + 0.25 × valid_batch_or_appropriate_stop − 0.25 × faults, 0, 1)

Review its behavior before training.

- Reward verified useful operation coverage.
- Credit semantically equivalent native batches, composed commands, and consolidated edits.
- Reward necessary sequential execution when further evidence is required.
- Penalize conflicting writes, invalid operations, redundant retrieval, and unsupported speculative actions.
- Ensure materially conflicting or incorrect responses cannot receive a high reward simply by covering several intended operations.
- Do not reward raw tool-call count.

Keep the reward formulation fixed during this initial experiment. Document any necessary corrections made before training.

## 6. Training procedure

Perform up to eight ordinary on-policy optimizer updates.

At each update:

1. Select four development problems.
2. Generate eight independent current-policy rollouts per problem.
3. Execute or replay the responses and calculate verified rewards.
4. Compute group-relative advantages.
5. Apply the StableReinforce update.
6. Record training and sampling metrics.

Track:

- Mean reward and operation coverage.
- Within-group reward variance.
- Fraction of groups with nonzero advantages.
- Valid batching and composition rates.
- Invalid, conflicting, and redundant actions.
- Appropriate stopping and sequential execution.
- Reasoning and action token counts.
- Gradient norms and policy drift.
- Actual billed expenditure.

Distinguish optimizer steps from sampled groups and training passes in the final accounting.

If most groups produce zero advantages, pause and investigate rather than blindly continuing training.

## 7. Evaluation

Evaluate the original checkpoint and the checkpoints at steps 4 and 8 using identical sampling settings and matched evaluation states.

Use a fixed development-validation subset for intermediate diagnostics. Evaluate repository-disjoint held-out states at baseline and the final checkpoint, within the budget.

Report results separately for:

- Independent retrieval.
- Heterogeneous retrieval.
- Command composition.
- Multi-file implementation.
- Same-file consolidation.
- Mixed implementation and retrieval.
- Necessary sequential execution.
- Appropriate stopping.

Measure whether improvements transfer to states not used for training.

Do not interpret a higher training reward alone as evidence of generalization.

Pay particular attention to whether increasing batching causes conflicting writes, premature implementation, unnecessary operations, or incorrect stopping.

Where affordable, run a few existing short multi-turn probes to detect whether improved local actions translate into fewer requests to verified completion.

## 8. Scope restrictions

For this pilot:

- Do not modify V3.
- Do not train on the existing DeepSWE evaluation tasks.
- Do not introduce forced-continuation RL.
- Do not introduce LUFFY or other mixed-policy objectives.
- Do not introduce additional SFT.
- Do not expand to 240 training states.
- Do not start a large synthetic environment generation project.

We want to isolate what ordinary RL can accomplish on the existing realistic curriculum.

Preserve all previous checkpoints.

## 9. Final report and stopping point

Stop after eight optimizer updates or upon reaching the budget limit, whichever occurs first.

Report:

1. Actual training configuration and expenditure.
2. Training curves and per-update reward distributions.
3. Baseline versus step-4 versus step-8 evaluation.
4. Representative behavioral improvements and regressions.
5. Generalization to repository-disjoint states.
6. Changes in batching, operation coverage, conflicts, and appropriate stopping.
7. Evidence of policy drift or behavioral degradation.
8. Recommended next experiment.

Save the trained checkpoints, rollout artifacts, evaluation records, and reproducible configuration.

Do not automatically continue training beyond this pilot. We will review the results and decide whether to increase the training budget, modify the reward, expand the curriculum, or introduce guided exploration.