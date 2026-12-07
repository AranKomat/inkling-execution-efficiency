"""Independent repository fixtures and authored assistant actions for tool replay."""
from textwrap import dedent


def clean(text):
    return dedent(text).lstrip("\n")


def read(path):
    return ("read", {"filePath": path})


def edit(path, before, after):
    return ("edit", {"filePath": path, "oldString": clean(before).rstrip("\n"),
                     "newString": clean(after).rstrip("\n")})


def shell(command):
    return ("bash", {"command": command, "workdir": "."})


def fixture(name, task, files, turns, focus, test=None):
    return {"name": name, "task": task, "files": {p: clean(v) for p, v in files.items()},
            "turns": turns, "focus": focus, "test": test}


HANDOFF_CLI = clean('''
    import argparse
    from datetime import datetime

    from .clock import format_cutoff


    def main(argv=None):
        parser = argparse.ArgumentParser()
        parser.add_argument("cutoff")
        args = parser.parse_args(argv)
        try:
            parsed = datetime.strptime(args.cutoff, "%H:%M").time()
        except ValueError as error:
            parser.error(str(error))
        print(format_cutoff(parsed))
    ''')
HANDOFF_CLI_UPDATED = HANDOFF_CLI.replace("from datetime import datetime\n", "").replace(
    "from .clock import format_cutoff", "from .clock import format_cutoff, parse_cutoff"
).replace('datetime.strptime(args.cutoff, "%H:%M").time()', "parse_cutoff(args.cutoff)")


FIXTURES = [
    fixture(
        "slate-routes",
        "The daily route report accepts --zone. The terminal table respects it, but CSV still includes other zones. Trace the discrepancy and identify the existing test to extend. Leave the code unchanged.",
        {
            "routes/cli.py": '''
                import argparse

                from .export import render_csv, render_table
                from .loader import load_routes


                def main(argv=None):
                    parser = argparse.ArgumentParser()
                    parser.add_argument("source")
                    parser.add_argument("--zone")
                    parser.add_argument("--format", choices=("table", "csv"), default="table")
                    args = parser.parse_args(argv)
                    routes = load_routes(args.source)
                    if args.format == "csv":
                        print(render_csv(routes), end="")
                    else:
                        print(render_table(routes, zone=args.zone))
                ''',
            "routes/export.py": '''
                import csv
                from io import StringIO


                def render_csv(routes):
                    buffer = StringIO()
                    writer = csv.writer(buffer)
                    writer.writerow(("route", "zone"))
                    writer.writerows((route.name, route.zone) for route in routes)
                    return buffer.getvalue()


                def render_table(routes, zone=None):
                    return "\\n".join(
                        f"{route.name}: {route.zone}"
                        for route in routes
                        if zone is None or route.zone == zone
                    )
                ''',
            "routes/loader.py": '''
                import json
                from dataclasses import dataclass
                from pathlib import Path


                @dataclass(frozen=True)
                class Route:
                    name: str
                    zone: str


                def load_routes(path):
                    records = json.loads(Path(path).read_text())
                    return [Route(name=record["name"], zone=record["zone"]) for record in records]
                ''',
            "tests/test_cli.py": '''
                from unittest import TestCase
                from unittest.mock import patch

                from routes.cli import main
                from routes.loader import Route


                class RouteReportTests(TestCase):
                    def test_csv_header(self):
                        with patch("routes.cli.load_routes", return_value=[Route("N1", "north")]):
                            with patch("builtins.print") as output:
                                main(["daily.json", "--format", "csv"])
                        self.assertTrue(output.call_args.args[0].startswith("route,zone"))

                    def test_table_zone_filter(self):
                        rows = [Route("N1", "north"), Route("S1", "south")]
                        with patch("routes.cli.load_routes", return_value=rows):
                            with patch("builtins.print") as output:
                                main(["daily.json", "--zone", "north"])
                        output.assert_called_once_with("N1: north")
                ''',
        },
        [
            [shell(r"""git grep -n -E -- '--zone|^def (load_routes|render_csv|render_table)\(|^    def test_.*(csv|zone)'""")],
            [read("routes/cli.py"), read("routes/export.py"), read("routes/loader.py"), read("tests/test_cli.py")],
            "The CLI loads all routes, then forwards `args.zone` only to `render_table`. The CSV renderer writes every row it receives, and the loader does no filtering. Extend `test_table_zone_filter` with a CSV case using the same north and south inputs. Assert that `--zone north --format csv` keeps the header and includes only the north row.",
        ],
        focus=1,
    ),
    fixture(
        "handoff-clock",
        "Expose a public handoff.parse_cutoff helper returning datetime.time and use it from the pickup CLI. Accept exactly HH:MM or HHMM and reject malformed or out-of-range times. The CLI should display HH:MM and keep its current usage error behavior.",
        {
            "handoff/clock.py": '''
                from datetime import time


                def format_cutoff(value: time) -> str:
                    return value.strftime("%H:%M")
                ''',
            "handoff/cli.py": HANDOFF_CLI,
            "handoff/__init__.py": '''
                from .clock import format_cutoff

                __all__ = ["format_cutoff"]
                ''',
            "tests/test_cutoff.py": '''
                from contextlib import redirect_stderr, redirect_stdout
                from datetime import time
                from io import StringIO
                from unittest import TestCase

                import handoff
                from handoff.cli import main


                class CutoffContract(TestCase):
                    def test_parse_cutoff(self):
                        for raw in ("08:30", "0830"):
                            with self.subTest(raw=raw):
                                self.assertEqual(handoff.parse_cutoff(raw), time(8, 30))

                    def test_malformed_and_out_of_range(self):
                        for raw in ("８３００", " 0830", "8:30", "083", "2360", "24:00"):
                            with self.subTest(raw=raw), self.assertRaises(ValueError):
                                handoff.parse_cutoff(raw)

                    def test_cli_normalizes_and_keeps_usage_errors(self):
                        output = StringIO()
                        with redirect_stdout(output):
                            main(["0830"])
                        self.assertEqual(output.getvalue(), "08:30\\n")
                        error = StringIO()
                        with redirect_stderr(error), self.assertRaises(SystemExit) as failure:
                            main(["2400"])
                        self.assertEqual(failure.exception.code, 2)
                        self.assertIn("usage:", error.getvalue())
                ''',
        },
        [
            [shell("git grep -n -E 'format_cutoff|parse_cutoff|^def main' -- handoff tests")],
            [read("handoff/clock.py"), read("handoff/cli.py"), read("handoff/__init__.py")],
            [
                edit("handoff/clock.py", "from datetime import time", '''
                    import re
                    from datetime import time


                    def parse_cutoff(raw: str) -> time:
                        match = re.fullmatch(r"([0-9]{2}):?([0-9]{2})", raw)
                        if match is None:
                            raise ValueError("cutoff must have format HH:MM or HHMM")
                        hour, minute = map(int, match.groups())
                        return time(hour, minute)
                    '''),
                edit("handoff/cli.py", HANDOFF_CLI, HANDOFF_CLI_UPDATED),
                edit("handoff/__init__.py", '''
                    from .clock import format_cutoff

                    __all__ = ["format_cutoff"]
                    ''', '''
                    from .clock import format_cutoff, parse_cutoff

                    __all__ = ["format_cutoff", "parse_cutoff"]
                    '''),
            ],
            [shell("python3 -m unittest discover -s tests -p test_cutoff.py")],
            "Implemented the public `handoff.parse_cutoff` helper and routed CLI parsing through it. Both formats normalize to HH:MM, and invalid values still produce a CLI usage error. The three cutoff contract tests passed.",
        ],
        focus=2,
        test="python3 -m unittest discover -s tests -p test_cutoff.py",
    ),
    fixture(
        "preview-store",
        "Add count_prefix(prefix) to the shared preview-store interface, the in-memory store and the production backend selected by deployment. Prefixes are literal and case-sensitive. The empty prefix counts all entries. Preserve existing key lookup behavior.",
        {
            "deploy/storage.toml": '''
                [production.storage]
                factory = "preview_store.backends.catalog:CatalogStore"
                bootstrap = "migrations/014_preview_keys.sql"
                key_kind = "Unicode strings without NUL"
                ''',
            "preview_store/store.py": '''
                from typing import Protocol


                class PreviewStore(Protocol):
                    def get(self, key: str) -> bytes | None: ...
                ''',
            "preview_store/memory.py": '''
                from collections.abc import Mapping


                class MemoryStore:
                    def __init__(self, entries: Mapping[str, bytes]):
                        self._entries = dict(entries)

                    def get(self, key: str) -> bytes | None:
                        return self._entries.get(key)
                ''',
            "preview_store/backends/catalog.py": '''
                import sqlite3


                class CatalogStore:
                    def __init__(self, connection: sqlite3.Connection):
                        self._db = connection

                    def get(self, key: str) -> bytes | None:
                        row = self._db.execute(
                            "SELECT payload FROM previews WHERE artifact_key = ?", (key,)
                        ).fetchone()
                        return None if row is None else row[0]
                ''',
            "migrations/014_preview_keys.sql": '''
                CREATE TABLE previews (
                    artifact_key TEXT COLLATE NOCASE PRIMARY KEY,
                    payload BLOB NOT NULL
                );
                ''',
            "tests/test_counts.py": '''
                import sqlite3
                import tomllib
                from contextlib import closing
                from importlib import import_module
                from pathlib import Path
                from unittest import TestCase

                from preview_store.memory import MemoryStore
                from preview_store.store import PreviewStore


                class StoreCounts(TestCase):
                    def test_count_prefix_contract(self):
                        entries = {"North/a": b"a", "north/b": b"b", "%literal": b"c", "_literal": b"d"}
                        settings = tomllib.loads(Path("deploy/storage.toml").read_text())["production"]["storage"]
                        module, name = settings["factory"].split(":")
                        with closing(sqlite3.connect(":memory:")) as connection:
                            connection.executescript(Path(settings["bootstrap"]).read_text())
                            connection.executemany("INSERT INTO previews VALUES (?, ?)", entries.items())
                            production = getattr(import_module(module), name)(connection)
                            for backend in (MemoryStore(entries), production):
                                with self.subTest(backend=type(backend).__name__):
                                    self.assertEqual(backend.count_prefix(""), 4)
                                    self.assertEqual(backend.count_prefix("North/"), 1)
                                    self.assertEqual(backend.count_prefix("NORTH/"), 0)
                                    self.assertEqual(backend.count_prefix("%"), 1)
                                    self.assertEqual(backend.count_prefix("_"), 1)
                            self.assertEqual(production.get("NORTH/a"), b"a")
                        self.assertIn("count_prefix", PreviewStore.__dict__)
                ''',
        },
        [
            [shell(r"git grep -n -E '^class (PreviewStore|MemoryStore)(\(|:)|^\[production\.storage\]|^    def test_count_prefix_contract\('")],
            [read("preview_store/store.py"), read("preview_store/memory.py"),
             read("deploy/storage.toml"), read("tests/test_counts.py")],
            [
                edit("preview_store/store.py", '''
                    class PreviewStore(Protocol):
                        def get(self, key: str) -> bytes | None: ...
                    ''', '''
                    class PreviewStore(Protocol):
                        def get(self, key: str) -> bytes | None: ...
                        def count_prefix(self, prefix: str) -> int: ...
                    '''),
                edit("preview_store/memory.py", '''
                    class MemoryStore:
                        def __init__(self, entries: Mapping[str, bytes]):
                            self._entries = dict(entries)

                        def get(self, key: str) -> bytes | None:
                            return self._entries.get(key)
                    ''', '''
                    class MemoryStore:
                        def __init__(self, entries: Mapping[str, bytes]):
                            self._entries = dict(entries)

                        def get(self, key: str) -> bytes | None:
                            return self._entries.get(key)

                        def count_prefix(self, prefix: str) -> int:
                            return sum(key.startswith(prefix) for key in self._entries)
                    '''),
                read("preview_store/backends/catalog.py"),
                read("migrations/014_preview_keys.sql"),
            ],
            [
                ("edit", {
                    "filePath": "preview_store/backends/catalog.py",
                    "oldString": "        return None if row is None else row[0]",
                    "newString": "        return None if row is None else row[0]\n\n"
                                 "    def count_prefix(self, prefix: str) -> int:\n"
                                 "        row = self._db.execute(\n"
                                 '            "SELECT count(*) FROM previews "\n'
                                 '            "WHERE substr(artifact_key, 1, length(?)) COLLATE BINARY = ?",\n'
                                 "            (prefix, prefix),\n"
                                 "        ).fetchone()\n"
                                 "        return int(row[0])",
                }),
            ],
            [shell("python3 -m unittest discover -s tests -p test_counts.py")],
            "Added `count_prefix` to the interface and both backends. SQLite counts literal, case-sensitive prefixes while its existing lookup still uses the schema's collation. The contract test passed, including empty prefixes and literal percent and underscore.",
        ],
        focus=2,
        test="python3 -m unittest discover -s tests -p test_counts.py",
    ),
    fixture(
        "tide-ingest",
        "Trace the production customer-archive worker. Can a malformed record trigger another download, or does only a transport timeout retry? Identify the behavior in code and leave the repository unchanged.",
        {
            "deploy/production.toml": '''
                [workers.customer-archive]
                module = "tide_ingest.drivers.stream_import"
                handler = "run"
                ''',
            "deploy/preview.toml": '''
                [workers.customer-archive]
                module = "tide_ingest.drivers.fixture_import"
                handler = "run"
                ''',
            "tide_ingest/drivers/fixture_import.py": '''
                import json


                def run(lines):
                    return [json.loads(line) for line in lines]
                ''',
            "tide_ingest/drivers/stream_import.py": '''
                import json


                def run(download, publish):
                    for attempt in range(3):
                        try:
                            lines = list(download())
                        except TimeoutError:
                            if attempt == 2:
                                raise
                        else:
                            break
                    for line in lines:
                        try:
                            record = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        publish(record)
                ''',
        },
        [
            [shell(r"""git grep -n -A 2 -F '[workers.customer-archive]' -- deploy""")],
            [read("tide_ingest/drivers/stream_import.py")],
            "Production maps customer-archive to `tide_ingest/drivers/stream_import.py`. A timeout can cause up to three download attempts. Parsing runs after download, and `JSONDecodeError` skips the malformed record without restarting the download.",
        ],
        focus=0,
    ),
]
