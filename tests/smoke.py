"""Exercise the installed-style CLI with synthetic logs and an isolated PATH."""
import fcntl
import json
import os
from pathlib import Path
import pty
import runpy
import select
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest
import uuid


PICKER = Path(__file__).resolve().parents[1] / "claude-pick"
FIRST, SECOND = (str(uuid.UUID(hex=digit * 32, version=4)).upper() for digit in "ab")


class PickerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve() / "test home [0]"
        bin_dir = self.home / "bin"
        bin_dir.mkdir(parents=True)
        (bin_dir / "python3").symlink_to(sys.executable)
        self.env = dict(HOME=str(self.home), PATH=str(bin_dir), TMPDIR=str(self.home),
                        TERM="xterm-256color", PYTHONNOUSERSITE="1", PYTHONUTF8="1")
        self.logs = self.home / ".claude" / "projects" / "test-project"
        self.logs.mkdir(parents=True)
        self.stub = bin_dir / "claude"
        self.stub.write_text('#!/usr/bin/env python3\nimport json, os, sys\n'
                             'with open(os.path.expanduser("~/invocation"), "w") as f:\n'
                             '    json.dump([os.getcwd(), *sys.argv[1:]], f)\n')
        self.stub.chmod(0o755)
        self.invocation = self.home / "invocation"

    def log(self, session=FIRST, cwd=None, title="Fixture title"):
        record = {"type": "user", "cwd": cwd, "message": {"content": title}}
        path = self.logs / (session + ".jsonl")
        path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        return path

    def cli(self, *args):
        return subprocess.run([PICKER, *args], env=self.env, cwd=self.home, text=True,
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=8)

    def pick(self, keys=b"", *args, size=(24, 100), status=0, interrupt=False):
        master, slave = pty.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", *size, 0, 0))
            with subprocess.Popen([PICKER, *args], cwd=self.home, env=self.env,
                                  stdin=slave, stdout=slave, stderr=slave) as child:
                output = bytearray()
                try:
                    deadline = time.monotonic() + 8
                    while child.poll() is None or select.select([master], [], [], 0)[0]:
                        if time.monotonic() >= deadline:
                            self.fail(f"Picker timed out: {output[-400:]!r}")
                        if select.select([master], [], [], 0.1)[0]:
                            output.extend(os.read(master, 8192))
                            if keys and b"Search:" in output:
                                os.write(master, keys)
                                keys = b""
                            if interrupt and b"Search:" in output:
                                child.send_signal(signal.SIGINT)
                                interrupt = False
                    self.assertFalse(keys, output[-400:])
                    self.assertFalse(interrupt, output[-400:])
                    self.assertEqual(child.returncode, status, output[-400:])
                    self.assertNotIn(b"Traceback", output)
                    return output
                finally:
                    if child.poll() is None:
                        child.kill()
        finally:
            os.close(master)
            os.close(slave)

    def test_listing_and_cache(self):
        self.assertEqual(self.cli("--list").stdout.strip(), "0 sessions")
        self.assertEqual(self.cli().returncode, 0)
        older = self.log()
        self.assertEqual(self.cli("--list").stdout.splitlines()[-1], "1 session")
        newer = self.log(SECOND)
        with newer.open("a", encoding="utf-8") as f:
            for record in [{"type": "custom-title", "customTitle": "Selected title"},
                           {"type": "summary", "summary": "Later summary"}]:
                f.write(json.dumps(record) + "\n")
        os.utime(older, (100, 100))
        os.utime(newer, (200, 200))
        result = self.cli("--list")
        self.assertEqual(result.returncode, 0, result.stderr)
        latest, earliest, count = result.stdout.splitlines()
        self.assertIn(SECOND[:8], latest)
        self.assertIn("Selected title", latest)
        self.assertIn(FIRST[:8], earliest)
        self.assertIn("Fixture title", earliest)
        self.assertEqual(count, "2 sessions")
        self.assertTrue((self.home / ".cache" / "claude-pick-v3.json").is_file())
        self.assertEqual(self.cli("--list").stdout, result.stdout)

    def test_cancel_search_and_resume(self):
        project = self.home / "project $ (0)"
        project.mkdir()
        self.log(cwd=str(project))
        self.log(SECOND, title="Other fixture")
        self.pick(b"\x1b")
        self.assertFalse(self.invocation.exists())
        self.pick(b"project $ (0)\n")
        self.assertEqual(json.loads(self.invocation.read_text()), [str(project), "--resume", FIRST])
        self.pick(SECOND.lower().encode() + b"\n", "--remote-control")
        self.assertEqual(json.loads(self.invocation.read_text()),
                         [str(self.home), "--resume", SECOND, "--remote-control"])

    def test_argument_errors_and_help(self):
        help_result = self.cli("--help")
        self.assertEqual(help_result.returncode, 0)
        self.assertIn("--remote-control", help_result.stdout)
        for args in [("--unknown",), ("argument",), ("--rem",), ("--list", "--remote-control")]:
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args).returncode, 2)

    def test_arrow_keys_and_backspace(self):
        os.utime(self.log(), (-1, -1))
        os.utime(self.log(SECOND), (0, 0))
        # xterm sends these cursor keys in the picker's keypad mode.
        self.pick(b"mistyped" + b"\x7f" * 8 + b"\x1bOB\n")
        self.assertEqual(json.loads(self.invocation.read_text())[2], FIRST)
        self.pick(b"\x1bOB\x1bOA\n")
        self.assertEqual(json.loads(self.invocation.read_text())[2], SECOND)

    def test_project_root_error(self):
        projects = self.logs.parent
        projects.rename(self.home / "unused")
        projects.touch()
        result = self.cli("--list")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_piped_input_and_small_terminal(self):
        self.log()
        piped = self.cli()
        self.assertEqual(piped.returncode, 1)
        self.assertIn("--list", piped.stderr)
        self.assertNotIn("Traceback", piped.stderr)
        self.assertIn(b"at least", self.pick(size=(2, 10), status=1))
        self.pick(interrupt=True, status=130)
        self.assertFalse(self.invocation.exists())

    def test_closed_output_pipe(self):
        reader, writer = os.pipe()
        os.close(reader)
        with os.fdopen(writer, "wb") as stream:
            result = subprocess.run([PICKER, "--list"], cwd=self.home, env=self.env,
                                    stdout=stream, stderr=subprocess.PIPE, timeout=8)
        self.assertEqual(result.returncode, -signal.SIGPIPE)
        self.assertEqual(result.stderr, b"")

    def test_monochrome_terminal(self):
        self.log(title="A wide character \u754c")
        self.env.update(TERM="vt100", LC_ALL="C", PYTHONUTF8="0", PYTHONCOERCECLOCALE="0")
        self.pick(b"\n")
        self.assertEqual(json.loads(self.invocation.read_text())[1:], ["--resume", FIRST])

    def test_cli_errors_launching_claude(self):
        self.log()
        self.stub.chmod(0o644)
        self.assertIn(b"claude", self.pick(b"\n", status=126))
        self.stub.unlink()
        self.assertIn(b"claude", self.pick(b"\n", status=127))
        self.assertFalse(self.invocation.exists())

    def test_relative_path_lookup_before_changing_directory(self):
        project = self.home / "nested"
        project.mkdir()
        self.log(cwd=str(project))
        python_bin = self.home / "interpreter"
        python_bin.mkdir()
        (python_bin / "python3").symlink_to(sys.executable)
        self.env["PATH"] = os.pathsep.join(("bin", str(python_bin)))
        self.pick(b"\n")
        self.assertEqual(json.loads(self.invocation.read_text()), [str(project), "--resume", FIRST])

    def test_unavailable_or_relative_project_directory(self):
        (self.home / "relative").mkdir()
        for cwd in [str(self.home / "missing"), "relative", "bad\0path"]:
            with self.subTest(cwd=cwd):
                self.log(cwd=cwd)
                self.pick(b"\n")
                self.assertEqual(json.loads(self.invocation.read_text())[0], str(self.home))
                self.invocation.unlink()

    def test_option_like_session_name(self):
        self.log(session="--help")
        self.pick(b"\n", status=1)
        self.assertFalse(self.invocation.exists())

    def test_list_safe_text_and_trailing_slash(self):
        self.log(session="id\n0", cwd=str(self.home / "project\tlabel") + "/",
                 title="Line\nnext\x1b title\ud800")
        self.env.update(PYTHONIOENCODING="ascii:strict", LC_ALL="invalid-for-test")
        self.log(SECOND, title="Wide \u754c")
        result = self.cli("--list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(result.stdout.splitlines()), 3)
        self.assertIn("project label", result.stdout)
        self.assertIn("Line next", result.stdout)
        self.assertNotIn("\x1b", result.stdout)
        self.assertNotIn("\t", result.stdout)
        self.pick(b"line next\n")
        self.assertEqual(json.loads(self.invocation.read_text())[2], "id\n0")

    def test_clip_combining_and_wide_text(self):
        clip = runpy.run_path(str(PICKER))["clip"]
        self.assertEqual(clip("e\u0301\u754cX", 3), "e\u0301\u754c")


if __name__ == "__main__":
    subprocess.run([sys.executable, "-B", Path(__file__).with_name("test_scan.py")], check=True)
    unittest.main()
