"""Replay a bounded subset of OpenCode actions against a real isolated Git worktree."""
from copy import deepcopy
from fnmatch import fnmatch
import json
from pathlib import Path
import subprocess

from collect import git, snapshot


def load(p):
    return json.loads(p.read_text())


def checkout(work, upstream, state):
    subprocess.run(["git", "clone", "--quiet", "--shared", str(upstream), str(work)], check=True, timeout=40)
    if state["patch"]:
        subprocess.run(["git", "apply", "--binary", "-"], cwd=work, input=state["patch"], text=True, check=True, timeout=10)
    for rel, text in state["untracked"].items():
        path = work / rel
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text)


def args(call):
    f = call["function"]
    return f["name"], json.loads(f["arguments"])


class Worktree:
    def __init__(self, root, incoming_root):
        self.root = root
        self.incoming_root = incoming_root
        self.reads = set()

    def path(self, value):
        p = Path(value)
        if p.is_absolute():
            p = p.relative_to(self.incoming_root)
        full = (self.root / p).resolve()
        if not full.is_relative_to(self.root.resolve()) or ".git" in p.parts:
            raise ValueError("Path outside worktree")
        return full

    def public(self, path):
        return str(self.incoming_root / path.relative_to(self.root))

    def execute(self, call):
        n, a = args(call)
        try:
            return True, self.apply(n, a)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return False, "Tool error: " + str(exc)

    def apply(self, name, a):
        if name == "read":
            p = self.path(a["filePath"])
            shown = self.public(p)
            if p.is_dir():
                contents = sorted(entry.name + ("/" if entry.is_dir() else "") for entry in p.iterdir() if entry.name != ".git")
                return f"<path>{shown}</path>\n<type>directory</type>\n<entries>\n" + "\n".join(contents) + "\n</entries>"
            text = p.read_text()
            self.reads.add(p)
            lines = text.splitlines()
            offset, limit = a.get("offset", 1), a.get("limit", 150)
            if offset < 1 or limit < 1 or offset > len(lines)+1:
                raise ValueError("Invalid read range")
            end = min(offset + min(limit, 300) - 1, len(lines))
            content = "\n".join(f"{i}: {lines[i-1]}" for i in range(offset, end+1))
            return f"<path>{shown}</path>\n<type>file</type>\n<content>\n{content}\n</content>"

        if name == "grep":
            p = self.path(a.get("path", "."))
            command = ["rg", "-n", "--color=never", "--no-heading", "--with-filename", "--max-count", "30"]
            if a.get("include"):
                command += ["-g", a["include"]]
            result = subprocess.run(command + ["--", a["pattern"], str(p.relative_to(self.root)) or "."],
                                    cwd=self.root, capture_output=True, text=True, timeout=6)
            if result.returncode not in (0,1):
                raise ValueError(result.stderr[:300])
            # Ripgrep interleaves matches across files nondeterministically.
            lines = sorted(result.stdout.splitlines())
            return "\n".join(lines[:70]) or "No files found"

        if name == "glob":
            root = self.path(a.get("path", "."))
            pat = a["pattern"]
            all_files = git(self.root, "ls-files", "--cached", "--others", "--exclude-standard").splitlines()
            result = []
            for p in all_files:
                f = self.root / p
                if f.is_relative_to(root):
                    relative = f.relative_to(root).as_posix()
                    if fnmatch(relative, pat) or (pat.startswith("**/") and fnmatch(relative, pat[3:])):
                        result.append(self.public(f))
            return "\n".join(sorted(result)[:80]) or "No files found"

        if name == "edit":
            p = self.path(a["filePath"])
            if p not in self.reads:
                raise ValueError("A native read is required before editing this existing file")
            s = p.read_text()
            before, after = a["oldString"], a["newString"]
            if not before or before == after or before not in s or (s.count(before) != 1 and not a.get("replaceAll")):
                raise ValueError("Expected a unique changed edit anchor")
            p.write_text(s.replace(before, after, -1 if a.get("replaceAll") else 1))
            return "Edit applied successfully."

        if name == "write":
            p = self.path(a["filePath"])
            if p.exists() and p not in self.reads:
                raise ValueError("Read the existing file before replacing it")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(a["content"])
            return "Wrote file successfully."

        if name == "todowrite":
            return json.dumps(a["todos"])

        raise ValueError("Tool not supported by local read/edit replay")


def readonly_reasoning(message):
    return deepcopy({k:v for k,v in message.items() if k in
                     ("role","content","reasoning","reasoning_details","reasoning_content","tool_calls")})
