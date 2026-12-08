"""Prepare twelve preselected slots for manual Pangram scoring. No API calls."""
import argparse
import html
import json
from pathlib import Path
import re
import subprocess

from assess import readable, MD
from experiment import write_json

EXISTING = ("essay.blogpost.002", "essay.argumentative.002")
ENTERPRISE = ("03", "04", "07")
HUMAN = (("0405", "Motivation"), ("0387", "Rationale"))
PEPS_REVISION = "11c90dd248b4d144a8ded297c40d14685087730f"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("writing", type=Path)
    parser.add_argument("enterprise", type=Path)
    args = parser.parse_args()
    metrics = json.loads((args.writing / "run/local-metrics.json").read_text())
    assessment = args.enterprise / "assessments.json"
    assessed = json.loads(assessment.read_text()) if assessment.exists() else {}
    rows = []

    def add(identifier, text, origin):
        rows.append({"id": identifier, "text": text, "source": origin, "words": len(text.split())})

    for id in EXISTING:
        for arm in ("reference", "sol--skill"):
            key = f"{id}--{arm}"
            add(key, readable(MD.render(metrics[key]["text"])), "Saved SlopBench pilot")
    for id in ENTERPRISE:
        for arm in ("stock", "skill"):
            key = f"{id}/{arm}"
            record = assessed.get(key, {})
            origin = "New enterprise pilot · recovered from unexecuted patch" if record.get("recovery") else "New enterprise pilot"
            add(key, record.get("prose", "") if not record.get("fixture_only") else "", origin)
    for number, section in HUMAN:
        repo = args.writing / "sources/peps"
        source = subprocess.check_output(
            ["git", "-C", repo, "show", f"{PEPS_REVISION}:peps/pep-{number}.rst"], text=True)
        assert "placed in the public domain" in source
        match = re.search(rf"(?m)^{section}\n=+\n+", source)
        excerpt = re.split(r"(?m)^.+\n=+\n", source[match.end():], maxsplit=1)[0].strip()
        excerpt = re.sub(r"\s*\[#\w+\]_", "", excerpt).replace("``", "").replace("`", "")
        add(f"pep-{number}-{section.lower()}", excerpt, f"https://peps.python.org/pep-{number}/ (public domain)")
    assert len(rows) == 12
    write_json(args.enterprise / "pangram-manual.json", rows)
    page = ['''<!doctype html><html lang="en"><meta charset="utf-8">
<title>Manual Pangram candidates</title>
<style>main{max-width:880px;margin:30px auto;font:16px/1.5 system-ui;padding:12px}textarea{width:100%;height:180px}section{padding:14px 0;border-top:1px solid #ddd}label{display:inline-block;margin:4px}button{font:inherit}</style>
<main><h1>Manual Pangram candidates</h1>
<p>Twelve candidate slots. Two daily evaluations are reserved. No submissions are made by this page.</p>
<p>Preselection uses two early long-form SlopBench cases, plus the enterprise research, financial and strategy documents. These three documents guarantee a consistent longer-form comparison without relying on the length of generated landing copy. Two public-domain PEP excerpts are human controls. Scores and preferences play no part in selection.</p>
<button id="save">Download recorded results</button>''']
    for row in rows:
        id = html.escape(row["id"])
        page.append(f'<section data-id="{id}"><h2>{id}</h2><p>{html.escape(row["source"])} · {row["words"]} words</p>')
        if row["text"]:
            page.append(f'<textarea readonly aria-label="Candidate text">{html.escape(row["text"])}</textarea>'
                        '<button class="copy" type="button">Copy text</button><br>')
        else:
            page.append('<p>Awaiting the corresponding enterprise artifact.</p>')
        for field in ("Detector version", "Label", "Human fraction", "AI fraction", "AI-assisted fraction"):
            page.append(f'<label>{field} <input name="{field}"></label>')
        page.append("</section>")
    page.append('''<script>
const sections = [...document.querySelectorAll('section')];
for (const button of document.querySelectorAll('.copy')) button.onclick = async () => {
  const text = button.closest('section').querySelector('textarea');
  text.select();
  try { await navigator.clipboard.writeText(text.value); } catch { document.execCommand('copy'); }
};
function results(){return sections.map(s=>({id:s.dataset.id,...Object.fromEntries([...s.querySelectorAll('input')].map(x=>[x.name,x.value]))}));}
const storageKey='pangram-manual:'+location.pathname;
try {const saved=new Map(JSON.parse(localStorage.getItem(storageKey)||'[]').map(x=>[x.id,x]));
  for(const s of sections){const row=saved.get(s.dataset.id);if(row)for(const x of s.querySelectorAll('input'))x.value=row[x.name]||'';}
} catch {}
document.addEventListener('input',()=>{try{localStorage.setItem(storageKey,JSON.stringify(results()));}catch{}});
document.querySelector('#save').onclick = () => {
  const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([JSON.stringify(results(),null,2)],{type:'application/json'}));
  a.download='pangram-manual-results.json'; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),1000);
};
</script></main></html>''')
    (args.enterprise / "pangram-manual.html").write_text("\n".join(page), encoding="utf-8")
    print(f"{sum(bool(row['text']) for row in rows)} of {len(rows)} text slots populated")


if __name__ == "__main__":
    main()
