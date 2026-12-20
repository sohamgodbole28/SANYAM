"""Tests for the local-only self-update status and detached updater."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from backend.system_update import (
    UpdateError,
    is_local_host,
    is_local_origin,
    job_active,
    read_update_job,
    repo_report,
    start_update_job,
)

ROOT = Path(__file__).resolve().parents[1]
UPDATE_SCRIPT = ROOT / "scripts" / "update.py"


def _git(cwd: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.com",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.com",
    }
    proc = subprocess.run(
        ["git", *args], cwd=str(cwd), env=env,
        capture_output=True, text=True, check=True,
    )
    return proc.stdout.strip()


class SystemUpdateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.remote = self.base / "remote.git"
        self.remote.mkdir()
        _git(self.remote, "init", "--bare")
        self.work = self.base / "work"
        self.work.mkdir()
        _git(self.work, "init", "-b", "experimental")
        _git(self.work, "config", "user.name", "Test")
        _git(self.work, "config", "user.email", "test@example.com")
        (self.work / "app.txt").write_text("v1\n", encoding="utf-8")
        _git(self.work, "add", "app.txt")
        _git(self.work, "commit", "-m", "initial")
        _git(self.work, "remote", "add", "origin", str(self.remote))
        _git(self.work, "push", "-u", "origin", "experimental")

    def tearDown(self):
        self.tmp.cleanup()

    def _push_remote_commit(self, filename: str = "new.txt", content: str = "new\n") -> str:
        pusher = self.base / "pusher"
        _git(self.base, "clone", "-b", "experimental", str(self.remote), str(pusher))
        _git(pusher, "config", "user.name", "Test")
        _git(pusher, "config", "user.email", "test@example.com")
        (pusher / filename).write_text(content, encoding="utf-8")
        _git(pusher, "add", filename)
        _git(pusher, "commit", "-m", "remote update")
        _git(pusher, "push", "origin", "experimental")
        return _git(pusher, "rev-parse", "HEAD")

    def test_local_request_security_helpers(self):
        self.assertTrue(is_local_host("127.0.0.1"))
        self.assertTrue(is_local_host("::1"))
        self.assertTrue(is_local_host("localhost"))
        self.assertFalse(is_local_host("203.0.113.10"))
        self.assertTrue(is_local_origin(None))
        self.assertTrue(is_local_origin("http://localhost:3011"))
        self.assertTrue(is_local_origin("http://127.0.0.1:3011"))
        self.assertFalse(is_local_origin("https://evil.example"))
        self.assertFalse(is_local_origin("null"))

    def test_repo_report_detects_fast_forward_update_and_dirty_tree(self):
        clean = repo_report(self.work, "experimental", fetch=True)
        self.assertTrue(clean["ok"])
        self.assertTrue(clean["clean"])
        self.assertEqual(clean["behind"], 0)
        self.assertFalse(clean["can_update"])

        self._push_remote_commit()
        behind = repo_report(self.work, "experimental", fetch=True)
        self.assertTrue(behind["update_available"])
        self.assertTrue(behind["can_update"])
        self.assertEqual(behind["behind"], 1)
        self.assertTrue(behind["commits"])

        (self.work / "app.txt").write_text("dirty\n", encoding="utf-8")
        dirty = repo_report(self.work, "experimental", fetch=False)
        self.assertFalse(dirty["clean"])
        self.assertFalse(dirty["can_update"])
        self.assertIn("Local tracked changes", dirty["reason"])

    def test_update_script_fast_forwards_and_reports_progress(self):
        target = self._push_remote_commit()
        status = self.work / "data" / "update_status.json"
        log = self.work / "logs" / "update.log"
        status.parent.mkdir(parents=True, exist_ok=True)
        log.parent.mkdir(parents=True, exist_ok=True)
        env = {
            **os.environ,
            "SANYAM_UPDATE_TEST_SKIP_DEPS": "1",
            "SANYAM_UPDATE_TEST_SKIP_RESTART": "1",
        }
        proc = subprocess.run(
            [
                sys.executable, str(UPDATE_SCRIPT),
                "--root", str(self.work), "--branch", "experimental",
                "--job-id", "test-job", "--status-file", str(status), "--log-file", str(log),
            ],
            cwd=str(self.work), env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(_git(self.work, "rev-parse", "HEAD"), target)
        self.assertTrue((self.work / "new.txt").exists())
        data = json.loads(status.read_text())
        self.assertEqual(data["state"], "complete")
        self.assertEqual(data["stage"], "done")
        self.assertEqual(data["job_id"], "test-job")
        self.assertEqual(data["current_commit"], target[:7])

    def test_update_script_refuses_dirty_tree(self):
        self._push_remote_commit()
        (self.work / "app.txt").write_text("dirty\n", encoding="utf-8")
        status = self.work / "data" / "update_status.json"
        log = self.work / "logs" / "update.log"
        env = {**os.environ, "SANYAM_UPDATE_TEST_SKIP_DEPS": "1", "SANYAM_UPDATE_TEST_SKIP_RESTART": "1"}
        proc = subprocess.run(
            [sys.executable, str(UPDATE_SCRIPT), "--root", str(self.work), "--branch", "experimental",
             "--job-id", "dirty-job", "--status-file", str(status), "--log-file", str(log)],
            cwd=str(self.work), env=env, capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 1)
        data = json.loads(status.read_text())
        self.assertEqual(data["state"], "failed")
        self.assertIn("Local tracked changes", data["error"])

    def test_start_refuses_while_another_job_is_active(self):
        status = self.work / "data" / "update_status.json"
        status.parent.mkdir(parents=True, exist_ok=True)
        status.write_text(json.dumps({
            "job_id": "active", "state": "running", "pid": os.getpid(),
        }), encoding="utf-8")
        job = read_update_job(self.work)
        self.assertTrue(job_active(job))
        with self.assertRaises(UpdateError) as ctx:
            start_update_job(self.work, "experimental")
        self.assertIn("already in progress", str(ctx.exception))

    def test_start_refuses_when_up_to_date(self):
        clean = repo_report(self.work, "experimental", fetch=True)
        self.assertFalse(clean["can_update"])
        with self.assertRaises(UpdateError) as ctx:
            start_update_job(self.work, "experimental")
        self.assertIn("Already up to date", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
