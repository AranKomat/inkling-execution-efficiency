# Professional knowledge-work DOCX comparison

This experiment compares stock GPT-6.2 Sol Medium with the complete original Work-humanizer configuration plus the supplied functional-formatting amendment. It measures the combined treatment. The study cannot isolate the amendment from the rest of the skill.

## Design and execution

The eight fictional tasks cover investment decisions, acquisition diligence, a customer proposal, strategic account planning, market entry, competitive intelligence, contract risk and a customer business review. Agents received briefs and complementary source files in fresh workspaces. The held-out references were developed and frozen before live generation. Source files included text, CSV, JSON, XLSX and DOCX. The historical adapter, complete skill and tells file were preserved and hash-checked. The new adapter consists of the original bytes followed by the supplied section.

Both arms used the synchronous agent runner with the captured OpenCode instructions, the same task prompt and tool schemas, and a pinned OpenRouter OpenAI route with fallback off. The common tool extension provided isolated Python, document and spreadsheet parsing, calculation and editable document generation. It was validated with the fixture workbook, contract readback, local arithmetic and an actual DOCX save. The execution limit was 32 requests and 12,000 output tokens per call, with a 900-second elapsed guard evaluated between calls. Both arms used the same DigitalOcean CPU worker and a two-trial smoke stage followed by four simultaneous trials. Seed 72819 determined dispatch within each stage. The matching is by task. Each arm had one independent draw.

The investment smoke pair verified prompt composition, identical settings, core financial arithmetic, DOCX delivery and rendering. Its original artifacts were retained in the primary analysis. A binary-search handling correction was deployed before the main stage. Neither smoke trajectory used grep and the recorded prompts and tools remained identical under the final configuration. As a separate grading correction, table cells were separated by tabs during prose extraction, removing pipe characters that the initial extractor introduced. The earlier smoke grader responses are archived and their spend is accounted for.

## Evaluation

The original DOCX files were rendered to PDF and page images with LibreOffice and Poppler. Layout defects remain visible in the review artifacts. The prose mode deterministically extracts the document body and native tables with shared styling, excluding headers and footers from Decider input. Its numerical probes check for expected values. Identical text can still use a number with the wrong units, sign or interpretation, so source-grounded checks examine the actual claim. Page counts, text outside page bounds, headings, tables, chart objects, images and explicit bold are descriptive.

GPT-6.2 Sol also performed the evaluations with condition identities omitted. The individual pass checks concrete errors and omissions against the supplied evidence. The pairwise pass uses the full extracted text and reduced-size images of all rendered pages with randomized sides. It can choose a tie or neither. Automated assessments are a first pass. The primary human comparison is available in the blind review, and reviewer preferences are pending. Decider and the mechanical checker are secondary.

## Results

| Task | Overall | Writing | Analytical | Presentation | Words, stock / humanizer | Pages, stock / humanizer | Decider, stock / humanizer |
|---|---|---|---|---|---:|---:|---:|
| Investment memo | Stock | Work-humanizer | Stock | Stock | 1,084 / 1,032 | 5 / 5 | 27.9 / 21.1 |
| Financial diligence | Work-humanizer | Stock | Stock | Work-humanizer | 1,044 / 1,254 | 4 / 4 | 22.9 / 38.3 |
| Sales proposal | Stock | Work-humanizer | Stock | Stock | 705 / 583 | 3 / 2 | 37.5 / 71.0 |
| Account plan | Stock | Stock | Stock | Stock | 949 / 820 | 3 / 3 | 24.4 / 11.2 |
| Market entry | Stock | Stock | Stock | Work-humanizer | 800 / 801 | 4 / 3 | 28.2 / 19.1 |
| Competitive intelligence | Stock | Stock | Stock | Tie | 639 / 616 | 2 / 2 | 22.0 / 10.8 |
| Contract risk | Stock | Work-humanizer | Stock | Stock | 941 / 788 | 3 / 2 | 25.9 / 27.7 |
| Business review | Stock | Work-humanizer | Stock | Stock | 523 / 520 | 2 / 2 | 45.9 / 54.2 |

Pairwise columns show the automated reviewer’s choices.

| Dimension | Stock wins | Work-humanizer wins | Ties | Neither |
|---|---:|---:|---:|---:|
| Overall | 7 | 1 | 0 | 0 |
| Writing | 4 | 4 | 0 | 0 |
| Analytical | 8 | 0 | 0 | 0 |
| Presentation | 5 | 2 | 1 | 0 |

## Delivery, activity and spending

| Arm | Delivered | Clean | Requests | Tools | Input | Cached input | Uncached input | Reasoning | Other output | Median run | Generation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Stock | 8/8 | 8/8 | 110 | 125 | 590,057 | 516,965 | 73,092 | 3,452 | 35,784 | 85.6 s | $0.6266 |
| Work-humanizer | 8/8 | 8/8 | 110 | 126 | 1,292,109 | 1,167,024 | 125,085 | 4,002 | 36,297 | 84.2 s | $0.8322 |

Provider-reported API spend was **$1.8411**. It comprises $1.4587 for generation, $0.2052 for individual grading, $0.1211 for pairwise review, and $0.0560 for the original smoke grades. Decider reported $0.00.

16 in-sandbox Python calls attempted LibreOffice rendering and failed. The evaluator rendered the unchanged originals outside the agent sandbox. The evaluator initially hit a concurrent DOCX parse error on one file. Serializing DOCX parsing resolved it while reusing completed grades.

| Arm | Mean words | Mean Decider / 100 | Judge factual errors | Judge calculation errors | Judge material omissions | Pages under 70 rendered words |
|---|---:|---:|---:|---:|---:|---:|
| Stock | 835.6 | 29.3 | 1 | 0 | 2 | 5 |
| Work-humanizer | 801.8 | 31.7 | 0 | 0 | 2 | 3 |

## Position check and interpretation

The primary draw put stock on the right in six of eight comparisons. To check whether the position imbalance explained the result, we sent the same artifacts to the same blinded judge with both the text and page images swapped. Stock won overall in all eight reversed comparisons and analytical content in all eight. The financial diligence overall verdict flipped from Work-humanizer to stock. Writing split 4–4 again, with four of the eight individual writing preferences reversing. Presentation shifted to three stock, three Work-humanizer and two ties. This check cost $0.1216, bringing **total API spend to $1.9627**. The temporary worker cost about **$0.020** at list rate. The worker was deleted after retrieval.

The strongest signal in this sample was in the specificity of decisions and validation plans. The stock investment memo priced a $37.2m counteroffer and modeled a separate customer-loss scenario. The stock sales proposal specified comparable manual and assisted case subsets and a week-eight closeout. The humanizer sales proposal made the customer workflow easier to read in two pages, and Decider rose from 37.5 to 71.0. The two differences can coexist because one concerns prose and the other concerns measurement and handoff. The QBR also drew a stable writing preference for the humanizer and a stable overall preference for stock, which paired a support comparison with more measurable next-quarter proposals.

Both diligence reports calculated $1.660m reported EBITDA, $1.840m seller-adjusted EBITDA and $1.735m provisional diligence EBITDA. The humanizer included the full monthly schedule and prioritized requests. The stock memo made the diligence position easier to act on in the opening. The pair's overall winner depended on presentation order and judge draw. In legal review, stock illustrated the six-month liability cap at $48,000 under steady payments, but its wording turned the 99.5% uptime target into an apparent statement of performance. The humanizer preserved the target and omitted the cap illustration. Across the eight tasks the individual judge found zero numerical errors in either arm. The analytical pairwise advantage primarily tracked the usefulness and specificity of additional analysis.

Both arms generated 24 tables. The humanizer used functional emphasis, including visually prominent decisions and numeric tables. Mean explicitly bold body characters were approximately 9.8% for stock and 7.1% for the humanizer. Both arms had visibly sparse spill pages, including both investment memos, whose references to closing conditions on page 3 were incorrect after rendering. Presentation preferences varied when the artifacts changed sides. The design tests the complete writing treatment and provides no separate estimate for the formatting amendment.

The humanizer cut average length by 4.1% and raised mean Decider by 2.3 points. The Decider changes and overall preferences frequently pointed in different directions. Both conditions used 110 requests, with one extra tool call in the humanizer arm. The humanizer consumed more input and spent 32.8% more on generation, while median completion time was similar. The required judgment remains open until human review. The experiment has one artifact per condition per task, a same-model judge, fictional source packs and an in-agent rendering limitation. The evidence does not support adopting the humanizer as a general default for these deliverables.

The [sanitized metrics](../results/professional-docx-ablation.json) include per-artifact counts, verification and both judge orders. The saved local review includes both presentation modes, a separate analysis view and the original files.
