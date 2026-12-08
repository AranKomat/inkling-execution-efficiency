"""Replay complete provider turns to OpenCode with no provider credentials."""

import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
from threading import Thread
import time

import experiment as ex


def requests(source):
    for folder in sorted(source.glob("request-*")):
        raw = folder / "response.raw"
        if raw.is_file():
            payload = json.loads((folder / "opencode.json").read_text())
            yield payload, raw.read_bytes()


def replay(binary, source, dest, native=False, provider_sse=False):
    task = json.loads((source / "task.json").read_text())
    arm = source.name
    archive = list(requests(source))
    used = set()
    trace = []

    @contextmanager
    def gateway(record, arm, _key, _streaming=False):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_POST(self):
                incoming = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                match = next((i for i, (payload, _) in enumerate(archive)
                              if i not in used and bool(payload.get("tools")) == bool(incoming.get("tools"))), None)
                if match is None:
                    self.send_error(400, "Replay archive exhausted")
                    return
                used.add(match)
                raw = archive[match][1].replace(str(source / "workspace").encode(),
                                                str(record / "workspace").encode())
                # The Linux capture uses a different absolute path than its local archive.
                raw = raw.replace(f"/opt/enterprise/primary/{task['id']}/{arm}/workspace".encode(),
                                  str(record / "workspace").encode())
                trace.append({"request": match + 1, "time": time.monotonic(),
                              "tools": bool(incoming.get("tools"))})
                body = raw
                if not (native or provider_sse):
                    saved = json.loads(raw)
                    if not saved.get("choices"):
                        self.send_error(400, "Captured response has no choices")
                        return
                    body = ex.chat_events(saved)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                yield f"http://127.0.0.1:{server.server_port}/v1"
            finally:
                server.shutdown()
                thread.join()

    old = ex.gateway
    ex.gateway = gateway
    ex.CONFIG["run_timeout_seconds"] = 45
    if native:
        # Reuse the exact native Responses harness from the original revision.
        code = subprocess.check_output(["git", "show", "93fa58e:experiments/enterprise-artifacts/experiment.py"],
                                       cwd=ex.HERE, text=True)
        namespace = {"__file__": str(ex.HERE / "experiment.py"), "__name__": "archived_harness"}
        exec(compile(code, "archived_harness", "exec"), namespace)
        namespace["CONFIG"]["run_timeout_seconds"] = 45
        namespace["gateway"] = gateway
        trial = namespace["trial"]
    else:
        trial = ex.trial
    try:
        result = trial(binary, dest, task, arm, None)
    finally:
        ex.gateway = old
    record = dest / task["id"] / arm
    artifact = record / "workspace" / task["target"]
    result.update(turns_replayed=len(used), archive_turns=len(archive),
                  artifact_delivered=artifact.exists() and "[COPY:" not in artifact.read_text())
    ex.write_json(record / "replay.json", {"result": result, "sequence": trace})
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary", type=lambda p: str(Path(p).resolve()))
    p.add_argument("source", type=lambda p: Path(p).resolve())
    p.add_argument("output", type=lambda p: Path(p).resolve())
    modes = p.add_mutually_exclusive_group()
    modes.add_argument("--native", action="store_true", help="Replay native Responses SSE")
    modes.add_argument("--provider-sse", action="store_true", help="Replay provider Chat Completions SSE")
    a = p.parse_args()
    replay(a.binary, a.source, a.output, a.native, a.provider_sse)
