# Writing prompt ablation

The pilot crosses Inkling 2 Mini, GPT-6.2 Sol and Claude Opus 5.5 with stock,
full Work-humanizer, output-only few-shot and both treatments. Each cell gets
one completion for 16 SlopBench tasks and 16 realistic tasks. The latter cover
held-out Tweet v5 sparks, source-grounded technical tweets, professional
email, assistant replies and technical writing.

Exact SlopBench stock messages and the released Prose sample at index zero
come from the same published records. The offline smoke test independently
reconstructs the stock system and user prompts from the upstream harness.
Four human Tweet v5 references give the spark tasks an additional comparator.
Keep these references out of all generation requests.

Few-shot arms share ten examples per format. The examples are human tweets
from the Tweet v5 train split, short EnronSent workplace email excerpts,
PEP passages for long-form writing and Python-Dev discussion replies for
Slack-style and assistant replies. The essay and Slack corpora are proxies
for those writing formats. Social tasks share the technical tweet set,
including the LinkedIn scenario. The frozen manifest records selected
source IDs and file hashes. Raw corpora, prepared requests and evaluation
outputs belong in the local run directory.

The skill arms embed the complete current published Work-humanizer
`SKILL.md` and `tells.md` at the revision recorded in `config.json`, with a
wrapper for one-shot writing and final-text extraction. All arms preserve
identical task inputs. Generation has no tool interface or checker feedback.
Medium reasoning is requested consistently. Sampling temperature and other
unlisted controls use provider defaults.

## Source setup

Put the following files and checkouts under a directory named
`sources`. Git and Hugging Face revisions are in `config.json`. Revisions
can be fetched using a shallow fetch of the exact commit. Keep the archive
filenames below so `prepare.py` can locate them.

| Local path | Upstream |
|---|---|
| `work-humanizer/` | [phuryn/work-humanizer](https://github.com/phuryn/work-humanizer) |
| `slop-index/` | [hgaddipati1118/slop-index](https://github.com/hgaddipati1118/slop-index) |
| `peps/` | [python/peps](https://github.com/python/peps) |
| `slop-outputs.parquet` | [Slop Index data/outputs.parquet](https://huggingface.co/datasets/hgaddipati/slop-index) |
| `tweet-writer_train_v5.jsonl` and `tweet-writer_eval_v5.jsonl` | [Tweet v5 writer JSONL files](https://huggingface.co/datasets/poseljacob/tweet-human-vs-ai-v5) |
| `enronsent.tar.gz` | [EnronSent v1](https://wstyler.ucsd.edu/files/enronsentv1.tar.gz) |
| `python-dev.mbox.gz` | [Python-Dev October 2020 thread archive](https://mail.python.org/archives/list/python-dev@python.org/2020/10/) via the month export link |

## Offline preflight

From this directory, with Python 3.11 or newer and a local data directory
set in `WRITING_DATA`:

```sh
uv run --no-project --with duckdb python prepare.py "$WRITING_DATA/sources" "$WRITING_DATA/frozen.json"
python3 run.py plan "$WRITING_DATA/frozen.json" "$WRITING_DATA/sources" "$WRITING_DATA/run"
python3 smoke.py "$WRITING_DATA/frozen.json" "$WRITING_DATA/sources" "$WRITING_DATA/smoke.json"
```

The tests check prompt provenance, arm isolation, output parsing, metrics,
and review-pair construction with simulated replies. Provider availability
and accepted reasoning settings require a live smoke test.

## Running and evaluating

Live generation and live grading require an explicit `--live` on their
respective commands. `generate --live --limit 3` checks the three models
on the first stock task. Each attempted job saves the credential-free
request, raw response or error, and elapsed time. A rerun uses existing
results when their payload matches. Inspect failed rows before selectively
moving them aside for a retry. Use a funded, spend-limited key for a full
run. Live generation uses `OPENROUTER_API_KEY`.

`evaluate` without `--live` runs the upstream checker and available
single-output SlopBench metrics locally. It prepares a separate answer key
and up to 64 blind preference pairs. It also prepares Decider and fidelity
requests for completed outputs and references. The live evaluator uses
`OPENROUTER_API_KEY` for fidelity and the free Decider v1.3 route. Use
`evaluate --pangram` to prepare the optional eight-task detector comparison.
Adding `--live` submits the pending requests and requires `PANGRAM_API_KEY`
if Pangram requests are pending. Use `--evaluator fidelity` or `--evaluator decider` to execute one scorer
independently. Completed evaluations are reused.
Use the returned Decider `answers.human.noul` probability for authorship,
and keep it separate from fidelity and reviewer preference.

Report results by dataset, format and treatment. Short inputs and tweets
have their own interpretation for detector scores. A one-sample pilot
cannot estimate SlopBench's repeated-output templating metric and does
not reproduce the leaderboard composite.

## Blader v4 and Inkling 2 Small follow-up

Clone [Blader's Humanizer v4.0.0](https://github.com/blader/humanizer/tree/v4.0.0)
into `$WRITING_DATA/sources/blader-v4`. The follow-up verifies the tag's
commit and uses its complete `SKILL.md` in a single direct-generation call.
It preserves the original user messages, Medium reasoning request and
2,048-token cap. It adds GPT-6.2 Sol with Blader and Inkling 2 Small with
stock and Work-humanizer prompts, each on all 32 frozen tasks. Existing
drafts and scores are reused. New results are kept under `followup/`.

```sh
python3 followup.py plan "$WRITING_DATA"
python3 followup.py generate "$WRITING_DATA" --live
python3 followup.py evaluate "$WRITING_DATA" --live
python3 followup_report.py "$WRITING_DATA"
```

The follow-up uses the same Decider and fidelity evaluators as the pilot.
The report includes completed-output means, matched-task means and
completion counts. The HTML comparison includes all 16 SlopBench cases
with released Prose drafts and links to the full writing briefs.

## Gemini 4 Neon and Decider examples

Add stock and Work-humanizer on the same 32 tasks with:

```sh
python3 followup.py plan "$WRITING_DATA" --neon
python3 followup.py generate "$WRITING_DATA" --live --neon
python3 followup.py evaluate "$WRITING_DATA" --live --neon
python3 neon_report.py "$WRITING_DATA"
```

The two arms use the original stock and Work-humanizer prompts with
Medium reasoning and the original token cap. Scoring uses the same
Decider and GPT fidelity judge. The HTML pages show the four Neon
comparators on the 16 shared SlopBench tasks and the two highest and two
lowest tasks by mean Decider score across Prose and the three GPT arms.
The extremes page can also be rendered separately using
`neon_report.py "$WRITING_DATA" --extremes-only`.

For a separate display-only pass on token-capped Neon drafts, add
`--recover-capped` to the Neon generation and evaluation commands. Retries
use an 8,192-token cap. The primary summary uses the original cap, and the
HTML labels recovered drafts.
