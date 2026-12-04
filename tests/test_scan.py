"""Regression tests for reading synthetic session files and their cache."""
import io
import json
import os
from pathlib import Path
import runpy
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stderr


PICKER = Path(__file__).resolve().parents[1] / "claude-pick"


class ScanTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name).resolve()
        self.logs = self.home / ".claude" / "projects" / "sample"
        self.logs.mkdir(parents=True)
        with mock.patch.dict(os.environ, HOME=str(self.home)):
            self.picker = runpy.run_path(str(PICKER))
        self.cache = Path(self.picker["CACHE"])

    def log(self, *records, name="example"):
        path = self.logs / (name + ".jsonl")
        path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
        return path

    def rows(self):
        return self.picker["scan"]()

    def test_title_precedence_and_late_cwd(self):
        first = {"type": "user", "message": {"content": "Example"}}
        summary = {"type": "summary", "summary": "First summary"}
        revised = {"type": "summary", "summary": "Revised summary"}
        directory = str(self.home / "sample dir")
        self.log(first, summary, {"cwd": "relative"}, *([{}] * 85), revised, {"cwd": directory})
        self.log(summary, {"type": "custom-title", "customTitle": "Old title"},
                 {"type": "custom-title", "customTitle": "New title"}, revised,
                 name="title:\n sample")
        rows = {r["uuid"]: r for r in self.rows()}
        self.assertEqual((rows["example"]["title"], rows["example"]["cwd"]),
                         ("Revised summary", directory))
        self.assertEqual(rows["title:\n sample"]["title"], "New title")

    def test_malformed_data_and_non_utf8(self):
        path = self.log(None, [], {"type": "user", "cwd": 1, "message": None},
                        {"type": "custom-title", "customTitle": ["wrong type"]},
                        {"type": "summary", "summary": 2},
                        {"type": "user", "message": {"content": " "}},
                        {"type": "user", "message": {"content": [
                            {"type": "text", "text": {}}, {"type": "text", "text": "OK"}]}},
                        {"type": "user", "message": {"content": "Later"}})
        path.write_bytes(b'\xff\n' + path.read_bytes())
        row, = self.rows()
        self.assertEqual((row["title"], row["cwd"]), ("OK", ""))
        path.write_bytes(b'not JSON\n{"type":"summary","summary":"a\xffb"}\n')
        self.assertEqual(self.rows()[0]["title"], "a\ufffdb")
        path.write_bytes(b"null\n[]\n")
        self.assertEqual(self.rows()[0]["title"], "(untitled)")
        literal = "<sample> " + "x" * 80
        self.log({"type": "user", "message": {"content": literal}})
        self.assertEqual(self.rows()[0]["title"], literal)

    def test_literal_home_and_nonregular_or_missing_logs(self):
        self.log({"type": "summary", "summary": "Visible"})
        (self.logs / "missing.jsonl").symlink_to(self.logs / "absent")
        (self.logs / "directory.jsonl").mkdir()
        (self.logs / "empty.jsonl").touch()
        os.mkfifo(self.logs / "pipe.jsonl")
        unusual = self.home / "local [x]*"
        unusual.mkdir()
        (self.home / ".claude").rename(unusual / ".claude")
        result = subprocess.run([sys.executable, PICKER, "--list"], capture_output=True,
                                text=True, env=dict(os.environ, HOME=str(unusual)),
                                timeout=5, check=True)
        self.assertIn("Visible", result.stdout)
        self.assertEqual(result.stdout.splitlines()[-1], "1 session")
        self.assertEqual(result.stderr, "")

    def test_refresh_and_order_within_one_second(self):
        tick = 1_000_000_000_000_000_000
        path = self.log({"type": "summary", "summary": "abc"})
        os.utime(path, ns=(tick, tick))
        self.assertEqual(self.rows()[0]["title"], "abc")
        self.log({"type": "summary", "summary": "xyz"})
        os.utime(path, ns=(tick, tick + 20))
        other = self.log({"type": "summary", "summary": "def"}, name="other")
        os.utime(other, ns=(tick, tick + 10))
        self.assertEqual([r["title"] for r in self.rows()], ["xyz", "def"])

    def test_invalid_or_unwritable_cache(self):
        self.log({"type": "summary", "summary": "Expected"})
        self.rows()
        key, = json.loads(self.cache.read_text())
        for data in ("{", "null", "[]", json.dumps({key: []}),
                     json.dumps({key: [0, "bad"]}), json.dumps({key: ["", ""]})):
            with self.subTest(data=data):
                self.cache.write_text(data)
                self.assertEqual(self.rows()[0]["title"], "Expected")
        self.cache.unlink()
        self.cache.parent.rmdir()
        self.cache.parent.touch()
        self.assertEqual(self.rows()[0]["title"], "Expected")

    def test_replaced_log_on_a_coarse_timestamp_filesystem(self):
        path = self.log({"type": "summary", "summary": "Old"})
        real_fstat = os.fstat

        def coarse_stat(fd):
            info = real_fstat(fd)
            return mock.Mock(wraps=info, st_mode=info.st_mode, st_size=info.st_size,
                             st_dev=info.st_dev, st_ino=info.st_ino, st_mtime=1,
                             st_mtime_ns=1_000_000_000, st_ctime_ns=1_000_000_000)

        with mock.patch("os.fstat", side_effect=coarse_stat):
            self.assertEqual(self.rows()[0]["title"], "Old")
            replacement = self.log({"type": "summary", "summary": "New"}, name="temp")
            replacement.replace(path)
            self.assertEqual(self.rows()[0]["title"], "New")

    def test_cache_is_private_and_failed_update_preserves_previous_copy(self):
        path = self.log({"type": "summary", "summary": "Old"})
        self.rows()
        self.assertEqual(stat.S_IMODE(self.cache.stat().st_mode), 0o600)
        old = self.cache.read_bytes()
        self.log({"type": "summary", "summary": "Updated"})
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            self.assertEqual(self.rows()[0]["title"], "Updated")
        self.assertEqual(self.cache.read_bytes(), old)
        self.assertEqual(list(self.cache.parent.iterdir()), [self.cache])
        path.unlink()
        self.assertEqual(self.rows(), [])
        self.assertEqual(json.loads(self.cache.read_text()), {})

    def test_unavailable_project_and_root(self):
        self.log({"type": "summary", "summary": "Visible"})
        blocked = self.logs.with_name("blocked")
        blocked.mkdir()
        real_listdir = os.listdir

        def listdir(path):
            if Path(path) == blocked:
                raise PermissionError("test directory unavailable")
            return real_listdir(path)

        with mock.patch("os.listdir", side_effect=listdir), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(self.rows()[0]["title"], "Visible")
        self.assertIn("Skipping project", err.getvalue())
        with mock.patch("os.listdir", side_effect=PermissionError()):
            with self.assertRaises(PermissionError):
                self.rows()


if __name__ == "__main__":
    unittest.main()
