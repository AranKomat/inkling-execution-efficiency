# Next-action batching evaluation

Evaluate the next response on 36 saved DeepSWE decision prefixes. A prefix includes the exact tool definitions and pre-turn messages from the gateway capture. Twenty-four are Inkling 2 Small histories and twelve are GPT‑6.1 Sol histories. Each task contributes six Inkling and three GPT prefixes. GPT uses the GPT-native OpenCode system text as its base, and the Inkling arm retains its native base. This preserves provider-specific history. Both methods append the specified efficiency prompt to the native base. Each pair uses medium reasoning and the original provider route and output ceiling. The source Inkling histories were generated at xhigh.

The V3 text comes from the previous benchmark's saved prompt. V3.1 replaces only its first section. The archived original payload and both transformed payloads are compressed under `prefixes/`. No evaluator-supplied targets, verifier data or later messages reach either model. No returned tool call is executed.

Prefix selection is purposive and covers supported independent reads, searches, homogeneous and mixed batches, coherent edits, ordered operations, independent verification and adaptive steps. Review targets represent useful alternatives based on evidence available in the prefix. When a guarded script legitimately combines multiple operations, score coverage for every covered operation and count the script as one call. Adaptive examples can have multiple *diagnostic* reads before an unknown edit becomes actionable. Where alternative valid workflows exist, accept their semantic equivalence.

## Review rubric

Review responses shuffled and masked by arm. For each actual tool call assign one outcome.

- Useful target call advances at least one reviewed operation. Record the operation IDs. Credit a consolidated patch for all matching units.
- Useful alternative advances the same decision or addresses a concrete task dependency available in the prefix. Credit a corresponding unit only when the alternative provides equivalent evidence or changes.
- Unnecessary repeats available evidence, adds an unneeded action, or returns disproportionate unrelated work without improving readiness.
- Invalid has an unavailable tool, wrong known path or schema, guessed dependency that makes it unsound, unguarded order-dependent workflow, overlapping write, or an evident contradiction of the task. Static inspection may leave syntax or correctness uncertain. Flag that uncertainty without executing the call.

Count calls grouped in a physical assistant response, with separate native tool-name and semantic operation categories. Report valid batching over prefixes with at least two independently useful units. Report ordered-composition results separately, because a guarded shell call can efficiently cover several steps without a multi-tool response. Treat setup failure, rate limits, provider errors and length stops as recorded outcomes. Include completed length stops in intention-to-treat and report a sensitivity restricted to normal completions.

The key measures are useful calls per response, reviewed operation coverage, valid batching, invalid and unnecessary calls, billed reasoning and other output tokens, billed cost and observed HTTP latency. Separate the scheduled endpoint from an actual run's provider status. Use paired differences by prefix, averaging repeated samples in each arm, and a paired bootstrap by prefix for descriptive intervals. The prefix pool is small and clusters within four tasks. Differences do not establish whole-trajectory improvement.

Recommend fresh full-trajectory evaluation if Inkling gains at least 15 percentage points in valid multi-call batching on eligible prefixes, reviewed operation coverage increases at least 10 percentage points, the valid-batching paired interval excludes zero, and the observed invalid-call rate does not rise. Improvement based on extra irrelevant operations or optional setup calls does not qualify. Use the GPT comparison to check transfer and interpret ceiling effects. If results fall short, recommend reviewed local action-distillation work on different tasks, while retaining these four tasks as held-out evaluation fixtures.
