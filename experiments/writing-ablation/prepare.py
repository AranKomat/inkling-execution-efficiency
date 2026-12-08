"""Freeze task inputs, human demonstrations and released comparison outputs."""

import argparse
import email
import email.policy
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tarfile

import duckdb

HERE = Path(__file__).resolve().parent


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def json_lines(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def key_by(rows, key):
    indexed = {row[key]: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError(f"Duplicate values of {key}")
    return indexed


def pep_excerpt(root, number, section, paragraphs):
    path = root / f"peps/peps/pep-{number:04}.rst"
    text = path.read_text(encoding="utf-8")
    match = re.search(rf"(?m)^{re.escape(section)}\n[-=]+\n", text)
    if not match:
        raise ValueError(f"PEP {number} lacks section {section}")
    body = re.split(r"(?m)^.+\n[-=]{3,}\n", text[match.end():], maxsplit=1)[0]
    return "\n\n".join(re.split(r"\n\s*\n", body.strip())[:paragraphs])


def human_examples(src, selection, tweets):
    examples = {name: [] for name in ("social", "email", "essay", "slack")}

    def add(domain, source_id, text):
        if not text.strip():
            raise ValueError(f"Empty demonstration {source_id}")
        examples[domain].append(dict(source_id=source_id, text=text.strip()))

    for key in selection["tweet_examples"]:
        add("social", key, tweets[key]["target_tweet"])
    with tarfile.open(src / "enronsent.tar.gz") as archive:
        for number, block in selection["email_examples"]:
            name = f"enronsent/enronsent{number:02d}"
            raw = archive.extractfile(name).read().decode("latin1")
            text = re.split(r"\n\s*\n", raw)[block]
            add("email", f"{name}#block-{block}", text)
    raw = gzip.decompress((src / "python-dev.mbox.gz").read_bytes())
    messages = re.split(br"^From .+\n", raw, flags=re.M)[1:]
    for number in selection["chat_examples"]:
        message = email.message_from_bytes(messages[number], policy=email.policy.default)
        text = message.get_body(preferencelist=("plain",)).get_content()
        text = re.sub(r"(?m)^>.*\n?", "", text)
        text = re.split(r"(?m)^-- *$|^_{5,}|^On .+ wrote:", text)[0].strip()
        text = re.sub(r"^[^\n]+(?:пише:|wrote:)\s*\n\n", "", text)
        add("slack", f"python-dev:2020-10#{number}", text)
    for number, section in selection["essay_examples"]:
        add("essay", f"PEP-{number}/{section}", pep_excerpt(src, number, section, 2))
    return examples


def freeze(src, out):
    selection = read_json(HERE / "selection.json")
    config = read_json(HERE / "config.json")
    for repo in ("work-humanizer", "slop-index", "peps"):
        head = subprocess.check_output(["git", "-C", src / repo, "rev-parse", "HEAD"], text=True)
        if head.strip() != config["source_revisions"][repo]:
            raise ValueError(f"Wrong revision for {repo}")
    sources = ["tweet-writer_train_v5.jsonl", "tweet-writer_eval_v5.jsonl",
               "slop-outputs.parquet", "enronsent.tar.gz", "python-dev.mbox.gz"]
    config["download_sha256"] = {
        name: hashlib.file_digest((src / name).open("rb"), "sha256").hexdigest()
        for name in sources
    }
    skill_dir = src / "work-humanizer/skills/work-humanizer"
    config["skill_sha256"] = {
        name: hashlib.sha256((skill_dir / name).read_bytes()).hexdigest()
        for name in ("SKILL.md", "tells.md", "check.py")
    }
    train = key_by(json_lines(src / sources[0]), "id")
    test = key_by(json_lines(src / sources[1]), "id")
    chosen_authors = {train[key]["author"].casefold() for key in selection["tweet_examples"]}
    heldout_authors = {row["author"].casefold() for row in test.values()}
    if chosen_authors & heldout_authors:
        raise ValueError(f"Tweet author leakage: {chosen_authors & heldout_authors}")
    examples = human_examples(src, selection, train)
    db = duckdb.connect()
    parquet = src / "slop-outputs.parquet"
    rows = db.execute("""SELECT scenario_id, domain, system_prompt, user_prompt, text,
                          length_target_words
                         FROM read_parquet(?) WHERE model = 'echo' AND sample = 0""",
                      [str(parquet)]).fetchall()
    by_id = {row[0]: row for row in rows}
    tasks = []
    for key in selection["slopbench"]:
        _, domain, system, user, prose, length = by_id[key]
        tasks.append(dict(id=key, dataset="slopbench", format=domain, system=system,
                          user=user, length=length, reference=prose, reference_type="Prose sample 0"))

    def realistic(key, fmt, user, **extra):
        return dict(id=key, dataset="realistic", format=fmt, user=user, **extra)

    systems = {task["format"]: task["system"] for task in tasks}
    for key in selection["tweet_evaluation"]:
        item = test[key]
        tasks.append(realistic(key, "social", f"Write one standalone technical tweet from this rough idea.\n\n{item['prompt']}",
                               reference=item["target_tweet"], reference_type="human", source_id=key))
    for row in read_json(HERE / "realistic.json"):
        user = row["request"]
        if "pep" in row:
            excerpt = pep_excerpt(src, row["pep"], row["section"], 4)
            user += f"\n\nSource excerpt (PEP {row['pep']}):\n{excerpt}"
        task = realistic(row["id"], row["format"], user)
        if row["id"].startswith("assistant."):
            task["system"] = "You are helping the user. Output only the requested response."
        tasks.append(task)
    for task in tasks:
        task.setdefault("system", systems[task["format"]])
    if len(key_by(tasks, "id")) != 32 or any(len(items) != 10 for items in examples.values()):
        raise ValueError("Unexpected task or demonstration count")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dict(config=config, tasks=tasks, examples=examples),
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    freeze(args.sources, args.output)
