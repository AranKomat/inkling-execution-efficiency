# Enterprise artifact OpenCode results

GPT-6.2 Sol Medium ran through OpenCode 1.19.6. The treatment appended the pinned full Work-humanizer skill, tells file, and supplied adapter. The same GPT model performed source-grounded fidelity scoring.

## Findings

Work-humanizer raised Decider on all four pairs where OpenCode saved both
artifacts. The largest changes were the inference report (+29.0 points),
financial memo (+27.7), and enterprise landing page (+25.7). The developer
landing-page difference was +5.5. On these four pairs, the skill reduced
total words from 1,352 to 1,198, about 11%. All eight draft comparisons are
shown below, including four model-authored drafts recovered directly from
unexecuted patches. Recovered drafts are excluded from matched delivery
statistics and the mean paired detector change.

The factual judge found no material omissions or unsupported claims in
either inference report or finance memo. Both finance memos correctly
derived the 7.2-quarter runway and recommended deferring the hiring
tranche. The skill page qualified the invoice-review result where it
appeared, while the stock headline needed a clearer pilot qualifier.
Both Relayline pages altered the HTML title outside the approved copy
slots. The fixed landing template had no functional CTA destination
for either arm, which limits publication readiness and is not evidence
of an omitted source fact.

## Execution and spend

The live Responses smoke passed on the Mac. The full batch hit local and
cloud runtime stalls even after successful provider replies. The primary
comparison used paired DigitalOcean reruns with buffered Chat Completions
and Bun JIT disabled. The same model, tools and limits were used within
each pair. Earlier attempts were archived. The watchdog separated a
stalled process from a saved artifact, and four documents could be
recovered exactly from the pending Add File patches. Recovery did not
alter the original workspace or count as agent delivery. The stock arm
saved six artifacts with four clean exits, and the skill arm saved six
with zero clean exits. The runtime stall pattern makes wall-clock
differences unsuitable as a clean estimate of skill overhead.

Across all eight attempts per arm, Work-humanizer added six model
requests and ten tool calls. Reasoning tokens increased from 685 to
1,219 and input tokens from 232,870 to 692,165, of which 616,617 were
cached in the skill arm. OpenRouter generation and judging cost $0.82
for the primary comparison and $2.03 across all attempts including
interrupted requests and the earlier smoke. The billed DigitalOcean
amount was unavailable at teardown. The worker's listed rate was
$0.07143 per hour, and deletion was verified.

The blind review contains the four pairs with saved artifacts on both
sides. The unblinded review includes all 16 draft texts and marks their
delivery status. The manual Pangram manifest includes 12 texts and
reserves two evaluations. Its recovered strategy memo is labeled.
The optional checker feedback pass was deferred pending human review.

## Per-task results

| Task | Decider, stock → skill | Seconds, stock → skill | Requests, stock → skill | Tool calls, stock → skill |
|---|---:|---:|---:|---:|
| Enterprise document operations landing page | 59.3 → 85.1 | 89.1 → 301.8 | 11 → 12 | 14 → 15 |
| Developer inference routing landing page | 76.0 → 81.5 | 87.3 → 301.8 | 8 → 13 | 11 → 15 |
| Inference research report | 31.4 → 60.4 | 319.1 → 211.4 | 10 → 11 | 12 → 13 |
| Quarterly financial analysis memo | 13.3 → 41.1 | 105.9 → 314.2 | 11 → 10 | 13 → 12 |
| AI agent approvals PRD | 38.7 → 61.9 | 308.0 → 275.4 | 8 → 7 | 9 → 10 |
| Inference runtime configuration guide | 75.6 → 81.1 | 49.4 → 420.5 | 7 → 7 | 7 → 10 |
| Startup market and strategy memo | 23.6 → 33.7 | 285.8 → 269.8 | 8 → 8 | 10 → 10 |
| Software incident postmortem | 43.8 → 74.6 | 269.7 → 257.7 | 7 → 8 | 10 → 11 |

## Per-arm usage

| Arm | Artifacts | Clean exits | Mean Decider | Median seconds | Requests | Tool calls | Input | Cached input | Reasoning | Other output | Generation USD | Fidelity USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| stock | 6/8 | 4/8 | 49.1 | 187.8 | 70 | 86 | 232870 | 195559 | 685 | 11602 | 0.2356 | 0.1045 |
| skill | 6/8 | 0/8 | 62.7 | 288.6 | 76 | 96 | 692165 | 616617 | 1219 | 11841 | 0.3810 | 0.0946 |

Mean paired Decider change over 4 matched tasks: +22.0 points.

The authorship detector is a secondary diagnostic. Each task had a single generation per condition. Human preference ratings are pending. Pangram and the optional checker-feedback experiment were left for separate evaluation.
