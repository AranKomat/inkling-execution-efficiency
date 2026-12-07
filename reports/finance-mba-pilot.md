# MBABench pilot

Ten workbooks, one attempt per model, native OpenCode tools, medium reasoning. Four GPT workbooks were reused from November. The six fresh GPT runs and ten Inkling runs used two DigitalOcean 4-vCPU, 8-GB workers with two Docker solver slots each. Workbook grades are on a 100-point scale.

| Task | Inkling answers | GPT answers | Inkling workbook | GPT workbook |
|---|---:|---:|---:|---:|
| Three-statement model (2) | 50/50 | 49/50 | 78.1 | 83.2 |
| Debt waterfall (7) | 35/40 | 22/40 | 52.1 | 74.8 |
| Retirement plan (16) | No workbook | 27/50 | 0 | 76.9 |
| DCF valuation (23) | No workbook | 81/100 | 0 | 69.8 |
| Loan schedule (26) | 25/25 | 25/25 | 68.6 | 89.3 |
| Working capital (62) | 27/36 | 31/36 | 62.6 | 79.6 |
| Quarterly forecast (74) | 100/100 | 100/100 | 73.9 | 83.5 |
| Corporate bond (76) | 17/17 | 17/17 | 84.9 | 90.4 |
| Portfolio NAV (84) | 100/100 diagnostic | 100/100 | Unscored | 85.8 |
| Fund rebalancing (85) | 0/80 formula audit | No workbook | Unscored | 0 |

A missing submission receives zero operational credit. A submitted workbook whose grader failed has no score. The workbook rubric also covers structure, flexibility, formatting and documentation. Each numerical average below gives each workbook equal weight.

- Inkling 2 Small delivered 8/10. Numerical accuracy on 8 scored outcomes was 70.3%. The full ten-task mean is bounded by 56.2% and 76.2%.
- GPT-6.1 Sol delivered 9/10 and averaged 77.4% numerical accuracy across all ten.

Including the two independently audited Inkling outcomes gives 66.25% across ten workbooks. The diagnostic evidence and scoring status appear below.

## Cost and tokens

Provider usage from the 16 fresh solver episodes and their graders. Cached input is included in input. Reasoning is included in output.

| Work | Requests | Input | Cached | Output | Reasoning | USD |
|---|---:|---:|---:|---:|---:|---:|
| Inkling, 10 fresh | 326 | 21,263,158 | 20,286,336 | 430,607 | 214,124 | $0.9704 |
| GPT, 6 fresh | 138 | 3,635,497 | 3,445,049 | 96,298 | 26,261 | $0.8917 |
| Grading, including retries | 250 | 36,092,300 | 31,276,393 | 196,244 | 48,009 | $10.4167 |

Fresh API charges totaled $12.2788. The runtime-based estimate for the two temporary droplets was $0.33. The four reused GPT episodes originally cost $0.9210 in solver fees. Their historical charges are excluded from fresh spend.

Of all grader charges, $2.91 paid for calls outside the accepted grader trajectories. Exact responses reused by a successful recovery count toward its accepted trajectory.

Numerical answer fraction, rubric score, and delivery are separate outcomes. This was a one-attempt-per-task pilot. The two diagnostic workbook checks are separate from the official full-rubric grading.
