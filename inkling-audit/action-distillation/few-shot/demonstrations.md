# Four replayed OpenCode demonstrations

The assistant decisions and final answers were authored for these fixtures. OpenCode 1.19.6 executed the shown operations against separate local repositories and returned the tool output below. Local checkout roots are displayed as `/examples/<repository>`. Call IDs use a fixture namespace.

## 1. Slate Routes | Four known retrieval targets

The symbol map establishes four useful files. The follow-up compares the CLI, loader, formatter and test together. This applies the True Myth read pattern to the same missed opportunity as the serial Textual reads.

### User request

Archived demonstration in a separate repository at /examples/slate-routes.

The daily route report accepts --zone. The terminal table respects it, but CSV still includes other zones. Trace the discrepancy and identify the existing test to extend. Leave the code unchanged.

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo1_1_1",
    "type": "function",
    "function": {
      "name": "bash",
      "arguments": "{\"command\":\"git grep -n -E -- '--zone|^def (load_routes|render_csv|render_table)\\\\(|^    def test_.*(csv|zone)'\",\"workdir\":\"/examples/slate-routes\"}"
    }
  }
]
```

**bash result · `call_demo1_1_1`**

```text
routes/cli.py:10:    parser.add_argument("--zone")
routes/export.py:5:def render_csv(routes):
routes/export.py:13:def render_table(routes, zone=None):
routes/loader.py:12:def load_routes(path):
tests/test_cli.py:9:    def test_csv_header(self):
tests/test_cli.py:15:    def test_table_zone_filter(self):
tests/test_cli.py:19:                main(["daily.json", "--zone", "north"])
```

### Assistant · 4 calls in one response · decision showcased

```json
[
  {
    "id": "call_demo1_2_1",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/slate-routes/routes/cli.py\"}"
    }
  },
  {
    "id": "call_demo1_2_2",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/slate-routes/routes/export.py\"}"
    }
  },
  {
    "id": "call_demo1_2_3",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/slate-routes/routes/loader.py\"}"
    }
  },
  {
    "id": "call_demo1_2_4",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/slate-routes/tests/test_cli.py\"}"
    }
  }
]
```

**read result · `call_demo1_2_1`**

```text
<path>/examples/slate-routes/routes/cli.py</path>
<type>file</type>
<content>
1: import argparse
2:
3: from .export import render_csv, render_table
4: from .loader import load_routes
5:
6:
7: def main(argv=None):
8:     parser = argparse.ArgumentParser()
9:     parser.add_argument("source")
10:     parser.add_argument("--zone")
11:     parser.add_argument("--format", choices=("table", "csv"), default="table")
12:     args = parser.parse_args(argv)
13:     routes = load_routes(args.source)
14:     if args.format == "csv":
15:         print(render_csv(routes), end="")
16:     else:
17:         print(render_table(routes, zone=args.zone))

(End of file - total 17 lines)
</content>
```

**read result · `call_demo1_2_2`**

```text
<path>/examples/slate-routes/routes/export.py</path>
<type>file</type>
<content>
1: import csv
2: from io import StringIO
3:
4:
5: def render_csv(routes):
6:     buffer = StringIO()
7:     writer = csv.writer(buffer)
8:     writer.writerow(("route", "zone"))
9:     writer.writerows((route.name, route.zone) for route in routes)
10:     return buffer.getvalue()
11:
12:
13: def render_table(routes, zone=None):
14:     return "\n".join(
15:         f"{route.name}: {route.zone}"
16:         for route in routes
17:         if zone is None or route.zone == zone
18:     )

(End of file - total 18 lines)
</content>
```

**read result · `call_demo1_2_3`**

```text
<path>/examples/slate-routes/routes/loader.py</path>
<type>file</type>
<content>
1: import json
2: from dataclasses import dataclass
3: from pathlib import Path
4:
5:
6: @dataclass(frozen=True)
7: class Route:
8:     name: str
9:     zone: str
10:
11:
12: def load_routes(path):
13:     records = json.loads(Path(path).read_text())
14:     return [Route(name=record["name"], zone=record["zone"]) for record in records]

(End of file - total 14 lines)
</content>
```

**read result · `call_demo1_2_4`**

```text
<path>/examples/slate-routes/tests/test_cli.py</path>
<type>file</type>
<content>
1: from unittest import TestCase
2: from unittest.mock import patch
3:
4: from routes.cli import main
5: from routes.loader import Route
6:
7:
8: class RouteReportTests(TestCase):
9:     def test_csv_header(self):
10:         with patch("routes.cli.load_routes", return_value=[Route("N1", "north")]):
11:             with patch("builtins.print") as output:
12:                 main(["daily.json", "--format", "csv"])
13:         self.assertTrue(output.call_args.args[0].startswith("route,zone"))
14:
15:     def test_table_zone_filter(self):
16:         rows = [Route("N1", "north"), Route("S1", "south")]
17:         with patch("routes.cli.load_routes", return_value=rows):
18:             with patch("builtins.print") as output:
19:                 main(["daily.json", "--zone", "north"])
20:         output.assert_called_once_with("N1: north")

(End of file - total 20 lines)
</content>
```

### Assistant reply

The CLI loads all routes, then forwards `args.zone` only to `render_table`. The CSV renderer writes every row it receives, and the loader does no filtering. Extend `test_table_zone_filter` with a CSV case using the same north and south inputs. Assert that `--zone north --format csv` keeps the header and includes only the north row.

## 2. Handoff Clock | Public helper, caller and export

Prior reads expose the parser definition area, CLI call site and public export. Three disjoint edits address them together and the first package-level check follows their acknowledgements. This mirrors the True Myth edit batch and the fragmentation seen in cattrs integration.

### User request

Archived demonstration in a separate repository at /examples/handoff-clock.

Expose a public handoff.parse_cutoff helper returning datetime.time and use it from the pickup CLI. Accept exactly HH:MM or HHMM and reject malformed or out-of-range times. The CLI should display HH:MM and keep its current usage error behavior.

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo2_1_1",
    "type": "function",
    "function": {
      "name": "bash",
      "arguments": "{\"command\":\"git grep -n -E 'format_cutoff|parse_cutoff|^def main' -- handoff tests\",\"workdir\":\"/examples/handoff-clock\"}"
    }
  }
]
```

**bash result · `call_demo2_1_1`**

```text
handoff/__init__.py:1:from .clock import format_cutoff
handoff/__init__.py:3:__all__ = ["format_cutoff"]
handoff/cli.py:4:from .clock import format_cutoff
handoff/cli.py:7:def main(argv=None):
handoff/cli.py:15:    print(format_cutoff(parsed))
handoff/clock.py:4:def format_cutoff(value: time) -> str:
tests/test_cutoff.py:11:    def test_parse_cutoff(self):
tests/test_cutoff.py:14:                self.assertEqual(handoff.parse_cutoff(raw), time(8, 30))
tests/test_cutoff.py:19:                handoff.parse_cutoff(raw)
```

### Assistant · 3 calls in one response

```json
[
  {
    "id": "call_demo2_2_1",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/handoff-clock/handoff/clock.py\"}"
    }
  },
  {
    "id": "call_demo2_2_2",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/handoff-clock/handoff/cli.py\"}"
    }
  },
  {
    "id": "call_demo2_2_3",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/handoff-clock/handoff/__init__.py\"}"
    }
  }
]
```

**read result · `call_demo2_2_1`**

```text
<path>/examples/handoff-clock/handoff/clock.py</path>
<type>file</type>
<content>
1: from datetime import time
2:
3:
4: def format_cutoff(value: time) -> str:
5:     return value.strftime("%H:%M")

(End of file - total 5 lines)
</content>
```

**read result · `call_demo2_2_2`**

```text
<path>/examples/handoff-clock/handoff/cli.py</path>
<type>file</type>
<content>
1: import argparse
2: from datetime import datetime
3:
4: from .clock import format_cutoff
5:
6:
7: def main(argv=None):
8:     parser = argparse.ArgumentParser()
9:     parser.add_argument("cutoff")
10:     args = parser.parse_args(argv)
11:     try:
12:         parsed = datetime.strptime(args.cutoff, "%H:%M").time()
13:     except ValueError as error:
14:         parser.error(str(error))
15:     print(format_cutoff(parsed))

(End of file - total 15 lines)
</content>
```

**read result · `call_demo2_2_3`**

```text
<path>/examples/handoff-clock/handoff/__init__.py</path>
<type>file</type>
<content>
1: from .clock import format_cutoff
2:
3: __all__ = ["format_cutoff"]

(End of file - total 3 lines)
</content>
```

### Assistant · 3 calls in one response · decision showcased

```json
[
  {
    "id": "call_demo2_3_1",
    "type": "function",
    "function": {
      "name": "edit",
      "arguments": "{\"filePath\":\"/examples/handoff-clock/handoff/clock.py\",\"oldString\":\"from datetime import time\",\"newString\":\"import re\\nfrom datetime import time\\n\\n\\ndef parse_cutoff(raw: str) -> time:\\n    match = re.fullmatch(r\\\"([0-9]{2}):?([0-9]{2})\\\", raw)\\n    if match is None:\\n        raise ValueError(\\\"cutoff must have format HH:MM or HHMM\\\")\\n    hour, minute = map(int, match.groups())\\n    return time(hour, minute)\"}"
    }
  },
  {
    "id": "call_demo2_3_2",
    "type": "function",
    "function": {
      "name": "edit",
      "arguments": "{\"filePath\":\"/examples/handoff-clock/handoff/cli.py\",\"oldString\":\"import argparse\\nfrom datetime import datetime\\n\\nfrom .clock import format_cutoff\\n\\n\\ndef main(argv=None):\\n    parser = argparse.ArgumentParser()\\n    parser.add_argument(\\\"cutoff\\\")\\n    args = parser.parse_args(argv)\\n    try:\\n        parsed = datetime.strptime(args.cutoff, \\\"%H:%M\\\").time()\\n    except ValueError as error:\\n        parser.error(str(error))\\n    print(format_cutoff(parsed))\",\"newString\":\"import argparse\\n\\nfrom .clock import format_cutoff, parse_cutoff\\n\\n\\ndef main(argv=None):\\n    parser = argparse.ArgumentParser()\\n    parser.add_argument(\\\"cutoff\\\")\\n    args = parser.parse_args(argv)\\n    try:\\n        parsed = parse_cutoff(args.cutoff)\\n    except ValueError as error:\\n        parser.error(str(error))\\n    print(format_cutoff(parsed))\"}"
    }
  },
  {
    "id": "call_demo2_3_3",
    "type": "function",
    "function": {
      "name": "edit",
      "arguments": "{\"filePath\":\"/examples/handoff-clock/handoff/__init__.py\",\"oldString\":\"from .clock import format_cutoff\\n\\n__all__ = [\\\"format_cutoff\\\"]\",\"newString\":\"from .clock import format_cutoff, parse_cutoff\\n\\n__all__ = [\\\"format_cutoff\\\", \\\"parse_cutoff\\\"]\"}"
    }
  }
]
```

**edit result · `call_demo2_3_1`**

```text
Edit applied successfully.
```

**edit result · `call_demo2_3_2`**

```text
Edit applied successfully.
```

**edit result · `call_demo2_3_3`**

```text
Edit applied successfully.
```

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo2_4_1",
    "type": "function",
    "function": {
      "name": "bash",
      "arguments": "{\"command\":\"python3 -m unittest discover -s tests -p test_cutoff.py\",\"workdir\":\"/examples/handoff-clock\"}"
    }
  }
]
```

**bash result · `call_demo2_4_1`**

```text
...
----------------------------------------------------------------------
Ran 3 tests in 0.001s

OK
```

### Assistant reply

Implemented the public `handoff.parse_cutoff` helper and routed CLI parsing through it. Both formats normalize to HH:MM, and invalid values still produce a CLI usage error. The three cutoff contract tests passed.

## 3. Preview Store | Edit the understood backend while investigating SQLite

The initial symbol search yields four useful files, and the assistant reads all four together. That batch establishes the interface and memory edit anchors and reveals which production adapter and migration to read next. The two independent edits can proceed while those two newly identified files are read.

### User request

Archived demonstration in a separate repository at /examples/preview-store.

Add count_prefix(prefix) to the shared preview-store interface, the in-memory store and the production backend selected by deployment. Prefixes are literal and case-sensitive. The empty prefix counts all entries. Preserve existing key lookup behavior.

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo3_1_1",
    "type": "function",
    "function": {
      "name": "bash",
      "arguments": "{\"command\":\"git grep -n -E '^class (PreviewStore|MemoryStore)(\\\\(|:)|^\\\\[production\\\\.storage\\\\]|^    def test_count_prefix_contract\\\\('\",\"workdir\":\"/examples/preview-store\"}"
    }
  }
]
```

**bash result · `call_demo3_1_1`**

```text
deploy/storage.toml:1:[production.storage]
preview_store/memory.py:4:class MemoryStore:
preview_store/store.py:4:class PreviewStore(Protocol):
tests/test_counts.py:13:    def test_count_prefix_contract(self):
```

### Assistant · 4 calls in one response

```json
[
  {
    "id": "call_demo3_2_1",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/preview-store/preview_store/store.py\"}"
    }
  },
  {
    "id": "call_demo3_2_2",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/preview-store/preview_store/memory.py\"}"
    }
  },
  {
    "id": "call_demo3_2_3",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/preview-store/deploy/storage.toml\"}"
    }
  },
  {
    "id": "call_demo3_2_4",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/preview-store/tests/test_counts.py\"}"
    }
  }
]
```

**read result · `call_demo3_2_1`**

```text
<path>/examples/preview-store/preview_store/store.py</path>
<type>file</type>
<content>
1: from typing import Protocol
2:
3:
4: class PreviewStore(Protocol):
5:     def get(self, key: str) -> bytes | None: ...

(End of file - total 5 lines)
</content>
```

**read result · `call_demo3_2_2`**

```text
<path>/examples/preview-store/preview_store/memory.py</path>
<type>file</type>
<content>
1: from collections.abc import Mapping
2:
3:
4: class MemoryStore:
5:     def __init__(self, entries: Mapping[str, bytes]):
6:         self._entries = dict(entries)
7:
8:     def get(self, key: str) -> bytes | None:
9:         return self._entries.get(key)

(End of file - total 9 lines)
</content>
```

**read result · `call_demo3_2_3`**

```text
<path>/examples/preview-store/deploy/storage.toml</path>
<type>file</type>
<content>
1: [production.storage]
2: factory = "preview_store.backends.catalog:CatalogStore"
3: bootstrap = "migrations/014_preview_keys.sql"
4: key_kind = "Unicode strings without NUL"

(End of file - total 4 lines)
</content>
```

**read result · `call_demo3_2_4`**

```text
<path>/examples/preview-store/tests/test_counts.py</path>
<type>file</type>
<content>
1: import sqlite3
2: import tomllib
3: from contextlib import closing
4: from importlib import import_module
5: from pathlib import Path
6: from unittest import TestCase
7:
8: from preview_store.memory import MemoryStore
9: from preview_store.store import PreviewStore
10:
11:
12: class StoreCounts(TestCase):
13:     def test_count_prefix_contract(self):
14:         entries = {"North/a": b"a", "north/b": b"b", "%literal": b"c", "_literal": b"d"}
15:         settings = tomllib.loads(Path("deploy/storage.toml").read_text())["production"]["storage"]
16:         module, name = settings["factory"].split(":")
17:         with closing(sqlite3.connect(":memory:")) as connection:
18:             connection.executescript(Path(settings["bootstrap"]).read_text())
19:             connection.executemany("INSERT INTO previews VALUES (?, ?)", entries.items())
20:             production = getattr(import_module(module), name)(connection)
21:             for backend in (MemoryStore(entries), production):
22:                 with self.subTest(backend=type(backend).__name__):
23:                     self.assertEqual(backend.count_prefix(""), 4)
24:                     self.assertEqual(backend.count_prefix("North/"), 1)
25:                     self.assertEqual(backend.count_prefix("NORTH/"), 0)
26:                     self.assertEqual(backend.count_prefix("%"), 1)
27:                     self.assertEqual(backend.count_prefix("_"), 1)
28:             self.assertEqual(production.get("NORTH/a"), b"a")
29:         self.assertIn("count_prefix", PreviewStore.__dict__)

(End of file - total 29 lines)
</content>
```

### Assistant · 4 calls in one response · decision showcased

```json
[
  {
    "id": "call_demo3_3_1",
    "type": "function",
    "function": {
      "name": "edit",
      "arguments": "{\"filePath\":\"/examples/preview-store/preview_store/store.py\",\"oldString\":\"class PreviewStore(Protocol):\\n    def get(self, key: str) -> bytes | None: ...\",\"newString\":\"class PreviewStore(Protocol):\\n    def get(self, key: str) -> bytes | None: ...\\n    def count_prefix(self, prefix: str) -> int: ...\"}"
    }
  },
  {
    "id": "call_demo3_3_2",
    "type": "function",
    "function": {
      "name": "edit",
      "arguments": "{\"filePath\":\"/examples/preview-store/preview_store/memory.py\",\"oldString\":\"class MemoryStore:\\n    def __init__(self, entries: Mapping[str, bytes]):\\n        self._entries = dict(entries)\\n\\n    def get(self, key: str) -> bytes | None:\\n        return self._entries.get(key)\",\"newString\":\"class MemoryStore:\\n    def __init__(self, entries: Mapping[str, bytes]):\\n        self._entries = dict(entries)\\n\\n    def get(self, key: str) -> bytes | None:\\n        return self._entries.get(key)\\n\\n    def count_prefix(self, prefix: str) -> int:\\n        return sum(key.startswith(prefix) for key in self._entries)\"}"
    }
  },
  {
    "id": "call_demo3_3_3",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/preview-store/preview_store/backends/catalog.py\"}"
    }
  },
  {
    "id": "call_demo3_3_4",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/preview-store/migrations/014_preview_keys.sql\"}"
    }
  }
]
```

**edit result · `call_demo3_3_1`**

```text
Edit applied successfully.
```

**edit result · `call_demo3_3_2`**

```text
Edit applied successfully.
```

**read result · `call_demo3_3_3`**

```text
<path>/examples/preview-store/preview_store/backends/catalog.py</path>
<type>file</type>
<content>
1: import sqlite3
2:
3:
4: class CatalogStore:
5:     def __init__(self, connection: sqlite3.Connection):
6:         self._db = connection
7:
8:     def get(self, key: str) -> bytes | None:
9:         row = self._db.execute(
10:             "SELECT payload FROM previews WHERE artifact_key = ?", (key,)
11:         ).fetchone()
12:         return None if row is None else row[0]

(End of file - total 12 lines)
</content>
```

**read result · `call_demo3_3_4`**

```text
<path>/examples/preview-store/migrations/014_preview_keys.sql</path>
<type>file</type>
<content>
1: CREATE TABLE previews (
2:     artifact_key TEXT COLLATE NOCASE PRIMARY KEY,
3:     payload BLOB NOT NULL
4: );

(End of file - total 4 lines)
</content>
```

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo3_4_1",
    "type": "function",
    "function": {
      "name": "edit",
      "arguments": "{\"filePath\":\"/examples/preview-store/preview_store/backends/catalog.py\",\"oldString\":\"        return None if row is None else row[0]\",\"newString\":\"        return None if row is None else row[0]\\n\\n    def count_prefix(self, prefix: str) -> int:\\n        row = self._db.execute(\\n            \\\"SELECT count(*) FROM previews \\\"\\n            \\\"WHERE substr(artifact_key, 1, length(?)) COLLATE BINARY = ?\\\",\\n            (prefix, prefix),\\n        ).fetchone()\\n        return int(row[0])\"}"
    }
  }
]
```

**edit result · `call_demo3_4_1`**

```text
Edit applied successfully.
```

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo3_5_1",
    "type": "function",
    "function": {
      "name": "bash",
      "arguments": "{\"command\":\"python3 -m unittest discover -s tests -p test_counts.py\",\"workdir\":\"/examples/preview-store\"}"
    }
  }
]
```

**bash result · `call_demo3_5_1`**

```text
.
----------------------------------------------------------------------
Ran 1 test in 0.001s

OK
```

### Assistant reply

Added `count_prefix` to the interface and both backends. SQLite counts literal, case-sensitive prefixes while its existing lookup still uses the schema's collation. The contract test passed, including empty prefixes and literal percent and underscore.

## 4. Tide Ingest | Discover the production driver before opening it

The worktree contains competing production and preview implementations. The search reveals which entry point production selects, following the discovery-then-read pattern in Textual.

### User request

Archived demonstration in a separate repository at /examples/tide-ingest.

Trace the production customer-archive worker. Can a malformed record trigger another download, or does only a transport timeout retry? Identify the behavior in code and leave the repository unchanged.

### Assistant · 1 call in one response · decision showcased

```json
[
  {
    "id": "call_demo4_1_1",
    "type": "function",
    "function": {
      "name": "bash",
      "arguments": "{\"command\":\"git grep -n -A 2 -F '[workers.customer-archive]' -- deploy\",\"workdir\":\"/examples/tide-ingest\"}"
    }
  }
]
```

**bash result · `call_demo4_1_1`**

```text
deploy/preview.toml:1:[workers.customer-archive]
deploy/preview.toml-2-module = "tide_ingest.drivers.fixture_import"
deploy/preview.toml-3-handler = "run"
--
deploy/production.toml:1:[workers.customer-archive]
deploy/production.toml-2-module = "tide_ingest.drivers.stream_import"
deploy/production.toml-3-handler = "run"
```

### Assistant · 1 call in one response

```json
[
  {
    "id": "call_demo4_2_1",
    "type": "function",
    "function": {
      "name": "read",
      "arguments": "{\"filePath\":\"/examples/tide-ingest/tide_ingest/drivers/stream_import.py\"}"
    }
  }
]
```

**read result · `call_demo4_2_1`**

```text
<path>/examples/tide-ingest/tide_ingest/drivers/stream_import.py</path>
<type>file</type>
<content>
1: import json
2:
3:
4: def run(download, publish):
5:     for attempt in range(3):
6:         try:
7:             lines = list(download())
8:         except TimeoutError:
9:             if attempt == 2:
10:                 raise
11:         else:
12:             break
13:     for line in lines:
14:         try:
15:             record = json.loads(line)
16:         except json.JSONDecodeError:
17:             continue
18:         publish(record)

(End of file - total 18 lines)
</content>
```

### Assistant reply

Production maps customer-archive to `tide_ingest/drivers/stream_import.py`. A timeout can cause up to three download attempts. Parsing runs after download, and `JSONDecodeError` skips the malformed record without restarting the download.
