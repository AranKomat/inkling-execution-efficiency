# Gemini 4 Neon writing pilot

Gemini 4 Neon ran once on each of the same 32 tasks with the stock prompt
and with the full Work-humanizer skill. The original comparison used
Medium reasoning and a 2,048-token cap. The 42 finished Neon drafts
received both free Decider v1.3 and GPT-6.2 Sol fidelity scores.

| Condition | Finished, all tasks | Decider mean | Decider on 13 paired tasks | Median latency |
|---|---:|---:|---:|---:|
| Neon stock | 29/32 | 62.5 | 67.3 | 10.4 s |
| Neon + Work-humanizer | 13/32 | 77.3 | 77.3 | 20.4 s |
| GPT + Work-humanizer, existing | 32/32 | 74.1 | 77.5 | 2.7 s |

Decider is shown on a 0–100 scale. The paired column uses the same 13
tasks for each condition. There were 3 stock token-cap outcomes and 19
Work-humanizer token-cap outcomes. On SlopBench, stock finished 13 of
16 and the skill finished 5 of 16. On those five shared tasks, stock
scored 78.8, Work-humanizer 87.5, Prose 85.8 and GPT + Work-humanizer
87.3. This comparison describes the subset that both Neon arms finished.

The original matched-cap experiment cost $2.14. A separate 8,192-token
display pass recovered 20 of the 22 capped drafts at a reported cost of
$1.22. OpenRouter returned insufficient credits for the two remaining
retries, the SlopBench client-delay email and the realistic research
update. The 20 recovered drafts have Decider scores. Recovery fidelity
scores were unavailable due to insufficient credits. Recovered drafts
are labeled in the viewing page and excluded from the original
quantitative comparison. Pangram remained off.

## Decider examples

Among the 16 shared SlopBench tasks, the highest task means across
Prose and the three GPT variants were the milestone post (96.9) and
game-development retrospective (95.7). The lowest were the warm
introduction reply (32.3) and cold outreach email (38.5).
