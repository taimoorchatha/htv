"""Smoke tests: the package imports, `htv doctor` runs against a fake HOME,
and each adapter parses a small fixture session. Stdlib unittest only."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest

from htv_app import grep, sidecar
from htv_app.adapters import all_kinds, get_adapter_cls
from htv_app.config import HarnessConfig
from htv_app.proc import ProcIndex

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CWD = "/home/dev/code/api-server"
SID = "11111111-2222-3333-4444-555555555555"


def _write_jsonl(path: str, events: list[dict]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write("\n".join(json.dumps(e) for e in events) + "\n")


def make_fixture_home(home: str) -> None:
    """One Claude Code, one pi and one Kiro session, in each tool's own layout."""
    _write_jsonl(os.path.join(home, ".claude/projects/-home-dev-code-api-server", f"{SID}.jsonl"), [
        {"type": "permission-mode", "permissionMode": "default"},
        {"type": "user", "cwd": CWD, "message": {"role": "user", "content": "fix the flaky retry test"}},
        {"type": "assistant", "cwd": CWD, "message": {"role": "assistant", "content": [
            {"type": "text", "text": "The backoff jitter is unseeded."},
            {"type": "tool_use", "name": "Edit"}]}},
    ])
    _write_jsonl(os.path.join(home, ".pi/agent/sessions/--home-dev-code-web--", f"2026-05-08T15-39-05-932Z_{SID}.jsonl"), [
        {"type": "session", "version": 3, "id": SID, "cwd": "/home/dev/code/web"},
        {"type": "message", "message": {"role": "user", "content": [{"type": "text", "text": "add dark mode"}]}},
        {"type": "message", "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]}},
    ])
    kiro = os.path.join(home, ".kiro/sessions/cli")
    os.makedirs(kiro, exist_ok=True)
    with open(os.path.join(kiro, f"{SID}.json"), "w") as f:
        json.dump({"cwd": "/home/dev/code/infra", "title": "rotate staging certs",
                   "updated_at": "2026-05-08T15:39:05Z"}, f)
    _write_jsonl(os.path.join(kiro, f"{SID}.jsonl"), [
        {"kind": "Prompt", "data": {"content": [{"kind": "text", "data": "rotate staging certs"}]}},
        {"kind": "AssistantMessage", "data": {"content": [{"kind": "text", "data": "Rotating now."}]}},
    ])


def _adapter(kind: str, home: str):
    dirs = {"claude": ("projects_dir", ".claude/projects"),
            "pi": ("sessions_dir", ".pi/agent/sessions"),
            "kiro": ("session_dir", ".kiro/sessions/cli")}
    key, rel = dirs[kind]
    cfg = HarnessConfig(name=kind, kind=kind, resume_cmd=[kind, "--resume", "{sid}"],
                        extra={key: os.path.join(home, rel)})
    return get_adapter_cls(kind)(cfg)


class FixtureCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = self._tmp.name
        make_fixture_home(self.home)
        self.procs = ProcIndex(comms=())

    def tearDown(self) -> None:
        self._tmp.cleanup()


class AdapterTests(FixtureCase):
    def test_builtin_adapters_registered(self) -> None:
        self.assertEqual(all_kinds(), ["claude", "kiro", "pi"])

    def test_claude(self) -> None:
        adapter = _adapter("claude", self.home)
        [row] = adapter.list_sessions(self.procs)
        self.assertEqual((row.sid, row.cwd, row.msgs), (SID, CWD, 2))
        self.assertEqual(row.display_title, "fix the flaky retry test")
        self.assertEqual(adapter.tail_entries(row),
                         [("USER", "fix the flaky retry test"),
                          ("AI", "The backoff jitter is unseeded. [🔧 Edit]")])
        self.assertEqual(adapter.resume_argv(row), ["claude", "--resume", SID])

    def test_pi(self) -> None:
        adapter = _adapter("pi", self.home)
        [row] = adapter.list_sessions(self.procs)
        self.assertEqual((row.sid, row.cwd, row.title), (SID, "/home/dev/code/web", "add dark mode"))
        self.assertEqual(adapter.tail_entries(row), [("USER", "add dark mode"), ("AI", "Done.")])

    def test_kiro(self) -> None:
        adapter = _adapter("kiro", self.home)
        [row] = adapter.list_sessions(self.procs)
        self.assertEqual((row.cwd, row.title, row.active), ("/home/dev/code/infra", "rotate staging certs", False))
        self.assertEqual(adapter.tail_entries(row)[1], ("AI", "Rotating now."))

    def test_grep_finds_conversation_text(self) -> None:
        adapter = _adapter("claude", self.home)
        rows = adapter.list_sessions(self.procs)
        hits = grep.grep_sessions(rows, {"claude": adapter}, "JITTER")
        self.assertEqual(list(hits.values()), ["[AI] The backoff jitter is unseeded. [🔧 Edit]"])
        self.assertEqual(grep.grep_sessions(rows, {"claude": adapter}, "nowhere"), {})

    def test_sidecar_roundtrip(self) -> None:
        [row] = _adapter("claude", self.home).list_sessions(self.procs)
        sidecar.save(row.jsonl, name=" retry fix ", tags=["ci", " ", "flaky"])
        self.assertEqual(sidecar.load(row.jsonl), {"name": "retry fix", "tags": ["ci", "flaky"]})


class CliTests(FixtureCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        env = {**os.environ, "HOME": self.home, "XDG_CONFIG_HOME": os.path.join(self.home, ".config"),
               "PYTHONPATH": REPO}
        return subprocess.run([sys.executable, *args], env=env, capture_output=True, text=True, timeout=60)

    def test_doctor_with_fake_home(self) -> None:
        out = self._run("-m", "htv_app", "doctor")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("(wrote default)", out.stdout)
        for name in ("claude", "pi", "kiro"):
            self.assertRegex(out.stdout, rf"{name}\s+\({name}\s*\) →\s+1 sessions")
        self.assertTrue(os.path.exists(os.path.join(self.home, ".config/htv/config.toml")))

    def test_ui_module_imports(self) -> None:
        out = self._run("-c", "import htv_app.ui")
        self.assertEqual(out.returncode, 0, out.stderr)


if __name__ == "__main__":
    unittest.main()
