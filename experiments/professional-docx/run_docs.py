"""Run a staged, matched DOCX comparison using the synchronous agent."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import fnmatch
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo
from io import BytesIO

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / "enterprise-artifacts"
sys.path.insert(0, str(BASE))
from docx import Document
from openpyxl import Workbook
from experiment import verify_sources, write_json
from serial_agent import Budget, dispatch, load_template, perform, safe

TASKS = json.loads((HERE / "fixtures/tasks.json").read_text())
TARGET = "artifact.docx"
ARMS = ("stock", "skill")
SEED = 72819
MAX_REQUESTS = 32
MAX_OUTPUT = 12000
TIME_LIMIT = 900
NEUTRAL = """
## Professional document workspace
Read TASK.md and the source files before writing. The current working directory for the
python tool is the isolated task workspace. Use read for text and python for XLSX or DOCX
inspection, calculations, and creating the editable artifact.docx. python-docx, openpyxl,
Pillow, and pdftotext are installed. You can inspect and revise your saved document.
Network access is disabled. Leave every source file and TASK.md unchanged.
Make the document suitable for the audience. Use functional headings, emphasis, lists,
tables or charts where useful. Ensure all reported calculations and claims are grounded
in the sources. Keep the final chat reply brief after saving artifact.docx.
"""
PYTHON = {"type": "function", "function": {
    "name": "python",
    "description": "Execute Python 3 code in the isolated task workspace. Use print for observations. You can read source files and create or revise editable artifact.docx with python-docx. openpyxl and Pillow are available. Network is unavailable.",
    "parameters": {"type": "object", "properties": {
        "code": {"type": "string", "description": "Complete Python 3 source code to execute."}
    }, "required": ["code"], "additionalProperties": False}
}}


def verify():
    verify_sources()
    pins = json.loads((HERE / "provenance.json").read_text())
    for file, expected in pins.items():
        assert hashlib.sha256((HERE / file).read_bytes()).hexdigest() == expected, file
    assert (HERE / "AGENT-ADAPTER-formatting.md").read_bytes().startswith(
        (BASE / "AGENT-ADAPTER.md").read_bytes())


def prepare(task, workspace):
    source_dir = workspace / "sources"
    source_dir.mkdir(parents=True)
    (workspace / "TASK.md").write_text(
        f"# {task['name']}\n\nAudience: {task['audience']}\n\n{task['brief']}\n\n"
        "Read the files in sources/. Save the finished editable Word document as artifact.docx.\n",
        encoding="utf-8")
    for name, value in task["sources"].items():
        file = source_dir / name
        if file.suffix == ".xlsx":
            book = Workbook()
            book.remove(book.active)
            for sheet, rows in value.items():
                tab = book.create_sheet(sheet)
                for row in rows:
                    tab.append(row)
                tab.freeze_panes = "B2"
            save_office(book, file)
        elif file.suffix == ".docx":
            doc = Document()
            doc.add_heading(value["title"], 0)
            for section, text in value["sections"].items():
                doc.add_heading(section, 1)
                doc.add_paragraph(text)
            save_office(doc, file)
        elif isinstance(value, str):
            file.write_text(value, encoding="utf-8")
        else:
            write_json(file, value)


def save_office(document, file):
    buffer = BytesIO()
    document.save(buffer)
    with ZipFile(buffer) as original, ZipFile(file, "w", compression=ZIP_DEFLATED) as frozen:
        for name in original.namelist():
            content = original.read(name)
            if name == "docProps/core.xml" and file.suffix == ".xlsx":
                content = re.sub(rb'(<dcterms:(?:created|modified)[^>]*>)[^<]+',
                                 rb'\g<1>2026-12-08T00:00:00Z', content)
            info = ZipInfo(name, (2026, 12, 8, 0, 0, 0))
            frozen.writestr(info, content, compress_type=ZIP_DEFLATED)


def assemble(template, arm):
    payload = json.loads(json.dumps(template))
    instruction = next(item for item in reversed(payload["messages"])
                       if item["role"] in ("developer", "system"))
    suffix = NEUTRAL
    if arm == "skill":
        suffix += "\n\n" + "\n\n".join(path.read_bytes().decode("utf-8") for path in (
            BASE / "upstream/SKILL.md", BASE / "upstream/tells.md", HERE / "AGENT-ADAPTER-formatting.md"))
    content = instruction["content"]
    if isinstance(content, str):
        instruction["content"] += suffix
    else:
        content[-1]["text"] += suffix
    payload["tools"] = [tool for tool in payload["tools"]
                        if tool["function"]["name"] in {"read", "glob", "grep", "todowrite"}] + [PYTHON]
    return payload


def sandbox(workspace):
    # Mask the real root, expose installed read-only packages and mount only this workspace.
    cmd = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--cap-drop", "ALL",
           "--ro-bind", "/usr", "/usr"]
    for name in ("bin", "lib", "lib64", "sbin"):
        path = Path("/") / name
        if path.is_symlink():
            cmd += ["--symlink", os.readlink(path), str(path)]
        elif path.exists():
            cmd += ["--ro-bind", str(path), str(path)]
    return cmd + ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp",
                  "--bind", str(workspace), str(workspace),
                  "--ro-bind", str(workspace / "sources"), str(workspace / "sources"),
                  "--ro-bind", str(workspace / "TASK.md"), str(workspace / "TASK.md"),
                  "--clearenv", "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp",
                  "--setenv", "LC_ALL", "C.UTF-8", "--chdir", str(workspace)]


def execute(workspace, name, args, target):
    if name == "grep":
        directory = safe(workspace, args.get("path") or ".")
        files = sorted(directory.rglob("*")) if directory.is_dir() else [directory]
        regex = re.compile(args["pattern"])
        include = args.get("include") or "*"
        matches = []
        for candidate in files:
            if (candidate.is_symlink() or not candidate.is_file() or
                    not candidate.resolve().is_relative_to(workspace) or
                    not fnmatch.fnmatch(candidate.name, include) or
                    candidate.suffix in {".docx", ".xlsx", ".pdf", ".png"}):
                continue
            for i, line in enumerate(candidate.read_text(errors="replace").splitlines(), 1):
                if regex.search(line):
                    matches.append(f"{candidate}:{i}: {line}")
        return "\n".join(matches)[:14000]
    if name != "python":
        if name == "read":
            candidate = safe(workspace, args["filePath"])
            if candidate.is_file() and candidate.suffix in {".docx", ".xlsx", ".pdf"}:
                return "Binary document. Inspect it with the python tool."
        try:
            return dispatch(workspace, name, args, target)
        except UnicodeDecodeError:
            return "The search encountered a binary file. Use read on text files or python to inspect the document."
    original = safe(workspace, target)
    before = hashlib.sha256(original.read_bytes()).digest() if original.is_file() else None
    # Linux prlimit applies to the isolated Python process and its children.
    command = ["prlimit", "--fsize=25000000", "--as=1000000000", "--cpu=35", "--"] + sandbox(workspace)
    with TemporaryDirectory() as temporary, (Path(temporary) / "stdout").open("w+b") as output:
        try:
            completed = subprocess.run(command + ["/usr/bin/python3", "-"], input=args["code"].encode(),
                                       stdout=output, stderr=subprocess.STDOUT, timeout=45)
        except subprocess.TimeoutExpired:
            return "Python operation timed out after 45 seconds."
        output.seek(0)
        text = output.read(14000).decode(errors="replace")
        if output.read(1):
            text += "\n[output truncated]"
    report = f"Python exited {completed.returncode}.\n{text}"
    if original.is_file() and original.resolve().is_relative_to(workspace):
        data = original.read_bytes()
        if hashlib.sha256(data).digest() != before:
            try:
                Document(original)
            except (ValueError, OSError, BadZipFile):
                return report + "\nThe saved artifact is not a readable DOCX."
            folder = workspace.parent / "checkpoints"
            folder.mkdir(exist_ok=True)
            (folder / f"{len(list(folder.glob('*.docx'))) + 1:02}.docx").write_bytes(data)
            report += "\nSaved a readable artifact.docx."
    return report


def preflight():
    with TemporaryDirectory() as directory:
        root = Path(directory) / "workspace"
        task = TASKS[1]
        prepare(task, root)
        prepare(TASKS[6], Path(directory) / "legal")
        assert "Vendor may" in " ".join(p.text for p in Document(Path(directory) / "legal/sources/agreement.docx").paragraphs)
        result = execute(root, "python", {"code": """
from docx import Document
from openpyxl import load_workbook
from pathlib import Path
import socket
assert not Path('/opt/enterprise/provider.env').exists()
try:
    Path('TASK.md').write_text('unexpected')
except OSError:
    pass
else:
    raise AssertionError('TASK.md is writable')
try:
    socket.create_connection(('1.1.1.1', 443), timeout=1)
except OSError:
    pass
else:
    raise AssertionError('Network unexpectedly available')
rows = load_workbook('sources/monthly.xlsx', read_only=True).active.values
next(rows)
assert sum(r[1]-r[2]-r[3] for r in rows) == 1660
d = Document()
d.add_heading('Preflight document', 0)
d.add_paragraph('Verified worksheet totals and isolated execution.')
d.save('artifact.docx')
"""}, TARGET)
        print(result)
        assert "Saved a readable artifact.docx." in result, result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--task", action="append", choices=[t["id"] for t in TASKS])
    parser.add_argument("--preflight", action="store_true")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget", type=float)
    args = parser.parse_args()
    verify()
    if args.preflight:
        preflight()
        return
    if args.budget is None:
        parser.error("--budget is required for live generation")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    plan = [(task, arm) for task in TASKS if not args.task or task["id"] in args.task for arm in ARMS]
    random.Random(SEED).shuffle(plan)
    manifest = output / "dispatch.json"
    history = json.loads(manifest.read_text()) if manifest.exists() else []
    pending = [(task, arm) for task, arm in plan if not (output / task["id"] / arm).exists()]
    history.append({"budget": args.budget, "workers": args.workers, "seed": SEED,
                    "dispatch": [[task["id"], arm] for task, arm in pending]})
    write_json(manifest, history)
    template = load_template(BASE / "serial-template.json")
    template["messages"][-1] = {"role": "user", "content":
        "Complete the professional assignment in the workspace. Read WORKSPACE_PATH/TASK.md first and save the requested editable DOCX."}
    # Keep frozen grading references outside every model-visible workspace and capture.
    budget = Budget(args.budget)
    key = os.environ["OPENROUTER_API_KEY"]
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(perform, output, {k: v for k, v in task.items() if k != "reference"} | {"target": TARGET},
                               arm, template, key, budget, MAX_OUTPUT, prepare=prepare, assemble=assemble,
                               execute=execute, request_limit=MAX_REQUESTS, run_timeout=TIME_LIMIT,
                               audit_arguments=True) for task, arm in pending]
        for future in futures:
            future.result()


if __name__ == "__main__":
    main()
