"""Release stuck OpenCode processes after the model delivered its final reply and artifact."""
import argparse
import json
import os
from pathlib import Path
import signal
import time

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("binary", type=lambda p: Path(p).resolve())
parser.add_argument("roots", nargs="+", type=lambda p: Path(p).resolve())
args = parser.parse_args()
while True:
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            executable = (proc / 'exe').resolve(strict=True)
            cwd = (proc / 'cwd').resolve(strict=True)
            if executable != args.binary or cwd.name != "workspace" or len(cwd.parents) < 3 or cwd.parents[2] not in args.roots:
                continue
            record = cwd.parent
            marker = record/'delivery-watchdog.json'
            if marker.exists():
                saved = json.loads(marker.read_text())
                if int(proc.name) == saved["pid"] and time.time() - marker.stat().st_mtime > 15:
                    os.kill(int(proc.name), signal.SIGKILL)
                continue
            task = json.loads((record/'task.json').read_text())
            artifact = cwd/task['target']
            delivered = artifact.exists() and artifact.stat().st_size and '[COPY:' not in artifact.read_text()
            requests = sorted(record.glob('request-*/provider.json'))
            if not requests or not json.loads(requests[-1].read_text()).get('tools'):
                continue
            raw = requests[-1].with_name('response.raw')
            age = time.time() - raw.stat().st_mtime
            choice = json.loads(raw.read_text())['choices'][0]
            final = choice.get('finish_reason') == 'stop' and choice.get('message', {}).get('content')
            if final and delivered and age >= 55:
                reason = 'Provider returned a final reply and the artifact was present. OpenCode was still active after 55 seconds.'
            elif age >= 180 and (requests[-1].parent / 'timing.json').exists():
                reason = 'No model or tool progress for 180 seconds after the completed provider response.'
            else:
                continue
            marker.write_text(json.dumps({'reason':reason, 'artifact_present':bool(delivered), 'final_reply':bool(final), 'request':requests[-1].parent.name, 'pid':int(proc.name)},indent=2))
            os.kill(int(proc.name),signal.SIGTERM)
            print(f'Released {cwd}',flush=True)
        except (OSError, ValueError, KeyError, IndexError):
            continue
    time.sleep(6)
