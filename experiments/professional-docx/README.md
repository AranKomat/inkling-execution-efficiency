# Professional DOCX comparison

Eight fictional task environments and private-at-generation evaluation references
are in `fixtures/tasks.json`. The runner materializes source files as text, CSV,
JSON, XLSX or DOCX. The legal fixture is contractual text for internal
analysis. The references stay outside the agent workspace and tool results.

Both arms use GPT-6.2 Sol Medium, a pinned OpenAI route through OpenRouter
with fallback disabled, the same captured OpenCode instructions and five
identical tools. The treatment also appends the original full skill, tells
file and original adapter with the supplied formatting amendment. Hashes
pin the template, adapters and fixtures. Prior enterprise experiments
retain their prompts, fixtures and settings.

Run on Ubuntu 24.04 with Python, Bubblewrap, LibreOffice Writer, Poppler and
the distro packages `python3-docx python3-openpyxl python3-pil python3-markdown-it`.
The Python tool uses a per-run workspace, read-only source mounts, no network
or provider environment, and process resource limits. The human-facing
review bundle uses unchanged DOCX artifacts, PDFs and page images. The
standardized view extracts headings, paragraphs and tables deterministically.

```bash
python3 run_docs.py "$RUN_ROOT" --preflight
python3 run_docs.py "$RUN_ROOT" --task 01 --workers 2 --budget 1.65
python3 assess_docs.py "$RUN_ROOT" --live
# After checking both smoke artifacts and their actual API spend:
python3 run_docs.py "$RUN_ROOT" --workers 4 --budget 6.50
python3 verify_archive.py "$RUN_ROOT"
python3 assess_docs.py "$RUN_ROOT" --live
# Optional position check on the same documents and judge settings:
python3 check_position.py "$RUN_ROOT" --live
python3 assess_docs.py "$RUN_ROOT"
```

Live commands read `OPENROUTER_API_KEY` from the environment. The run cap is
32 requests and 12,000 generation tokens per call, with a 900-second
elapsed limit checked between calls. Seed 72819 controls dispatch, and
270124 controls review presentation order. Completed and failed trials
stay in place. Use a different root for any new experimental draw.

`blind-review.html` offers rendered and standardized modes, original
DOCX downloads and four preference dimensions. `analysis.html` includes
the condition identities and automated findings. Source checks and
numerical presence probes complement source-grounded grading. Numeric
presence can detect a missing value but does not establish correct
attribution, sign, units or formula. The original word-processing files
and raw request, response, checkpoint and grader archives stay local.
