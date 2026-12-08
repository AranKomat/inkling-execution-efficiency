# Writing prompt ablation pilot

The screen attempted one generation per cell on 32 tasks, across Inkling 2
Mini, GPT-6.2 Sol, Claude Opus 5.5, and four prompt conditions. There were
375 normally finished drafts out of 384 attempts. Decider and the GPT-6.2
Sol fidelity judge scored all 375 completed drafts, plus 16 released Prose
outputs and four human tweets. The 61 blind preference pairs are ready for
human review. Pangram was omitted.

## Detector and delivery results

Mean Decider v1.3 probability of human authorship is calculated on tasks
that finished in all four arms for the given model. These scores measure the
detector's response and should be read alongside human preference and fidelity.

| Model | Matched tasks | Stock | Full skill | Few-shot | Combined |
|---|---:|---:|---:|---:|---:|
| Inkling 2 Mini | 27 | 0.614 | 0.667 | 0.643 | 0.669 |
| GPT-6.2 Sol | 32 | 0.666 | 0.741 | 0.725 | 0.738 |
| Claude Opus 5.5 | 32 | 0.586 | 0.731 | 0.751 | 0.755 |

The full skill's detector gain was present in both task sets for each model.
On realistic tasks, Opus with both treatments scored 0.694 versus 0.754
with few-shot alone. On SlopBench, the same conditions scored 0.817 and
0.748. The four tasks containing human reference tweets averaged 0.933
for those references. The 16 Prose references averaged 0.717.

All nine token-cap outcomes came from Mini: one stock, three full skill,
and five combined. Mini's few-shot arm finished all 32. Mini median request
latency was 7.63 seconds for stock and 10.06 for few-shot, compared with
19.91 for the full skill and 19.52 for the combined arm. Reported token-cap
outcomes stay in the delivery counts and are excluded from draft scoring.

## API expenditure

| Component | USD |
|---|---:|
| Inkling 2 Mini generation | 0.019499 |
| GPT-6.2 Sol generation | 0.403457 |
| Claude Opus 5.5 generation | 3.965720 |
| Fidelity judging | 1.142699 |
| Decider v1.3 free | 0.000000 |
| **Total** | **5.531375** |

There was one sample per cell. Comparing submissions people would send
still requires blind review. The automated fidelity evaluator used
GPT-6.2 Sol, which was also one of the evaluated models.
