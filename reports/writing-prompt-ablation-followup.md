# Blader v4 and Inkling 2 Small writing follow-up

The follow-up added GPT-6.2 Sol with Blader Humanizer v4.0.0 and Inkling 2
Small with stock and Work-humanizer prompts. All three conditions covered
the same 32 tasks at Medium reasoning with the original 2,048-token cap.
Blader's full `SKILL.md` came from tag `v4.0.0`, commit
`b48c832f0f809c1b5658edbb838c2521b72f2413`, and was wrapped for one-call
direct generation from the same brief. Both GPT baseline conditions and
the released Prose samples are from the original pilot.

## SlopBench

Each detector mean is over completed drafts for the row. The last two
columns count drafts that GPT-6.2 Sol judged to contain at least one
material omission or unsupported claim. Detection, fidelity and preference
measure different outcomes.

| Condition | Finished | Decider mean | Material omission | Unsupported claim |
|---|---:|---:|---:|---:|
| Prose reference | 16/16 | 0.717 | 9 | 10 |
| GPT stock | 16/16 | 0.697 | 3 | 11 |
| GPT + Work-humanizer | 16/16 | 0.779 | 1 | 3 |
| GPT + Blader v4.0.0 | 16/16 | 0.766 | 0 | 7 |
| Inkling Small stock | 16/16 | 0.626 | 6 | 14 |
| Inkling Small + Work-humanizer | 12/16 | 0.816 | 2 | 7 |

Over the 12 SlopBench tasks where both Small arms finished, Decider
averaged 0.670 stock and 0.816 with the skill. All four token-cap outcomes
were in Small's Work-humanizer arm on SlopBench.

## All 32 tasks

| Condition | Finished | Decider mean | Material omission | Unsupported claim | Median latency |
|---|---:|---:|---:|---:|---:|
| GPT stock | 32/32 | 0.666 | 6 | 14 | 2.28 s |
| GPT + Work-humanizer | 32/32 | 0.741 | 1 | 4 | 2.67 s |
| GPT + Blader v4.0.0 | 32/32 | 0.715 | 1 | 10 | 3.07 s |
| Inkling Small stock | 32/32 | 0.596 | 11 | 25 | 3.12 s |
| Inkling Small + Work-humanizer | 28/32 | 0.741 | 6 | 14 | 4.69 s |

On the 28 tasks completed in both Small arms, the Decider mean rose from
0.610 to 0.741. GPT + Work-humanizer had fewer unsupported claims than
GPT + Blader in both the full set and the SlopBench subset. A single
completion per condition and task supports a directional comparison.
There are no new human preference ratings for the follow-up arms.

All 92 complete new outputs received both scores. The incremental API
cost was approximately $0.48, including generation and fidelity judging.
Decider v1.3 used the free route. Pangram was skipped.
