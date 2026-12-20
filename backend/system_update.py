"""Local-only self-update status and detached updater launcher.

The app is source-based (Git checkout + venv + Next.js build), so updating is:
fetch the configured branch, fast-forward only when the tracked tree is clean,
install dependencies, rebuild the frontend, then restart through run.sh/run.bat.

The actual work runs in `scripts/update.py` as a detached process so it survives
the API restart. Progress is written to `data/update_status.json` and
`logs/update.log`, which the Settings -> App Update panel polls.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
STATUS_REL = Path("data") / "update_status.json"
LOG_REL = Path("logs") / "update.log"
UPDATE_HEADER = "X-Sanyam-Update"
ACTIVE_STATES = {"queued", "running", "restarting"}


class UpdateError(RuntimeError):
    """User-facing update refusal/error."""


def update_branch(branch: str | None = None) -> str:
    return str(branch or os.getenv("SANYAM_UPDATE_BRANCH") or "experimental").strip() or "experimental"


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _paths(root: Path | str | None = None) -> tuple[Path, Path, Path]:
    base = Path(root) if root else ROOT
    return base, base / STATUS_REL, base / LOG_REL


def _run_git(root: Path, args: list[str], timeout: int = 30) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(root),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout or "", proc.stderr or ""
    except FileNotFoundError:
        return 127, "", "Git is not installed or not on PATH."
    except subprocess.TimeoutExpired:
        return 124, "", f"git {' '.join(args)} timed out after {timeout}s."
    except Exception as exc:  # pragma: no cover - defensive
        return 1, "", f"{type(exc).__name__}: {exc}"


def _short_error(rc: int, out: str, err: str, fallback: str) -> str:
    text = (err or out or fallback).strip()
    return text[:400]


def _pid_alive(pid: Any) -> bool:
    try:
        n = int(pid)
        if n <= 0:
            return False
        os.kill(n, 0)
        return True
    except PermissionError:
        return True
    except Exception:
        return False


def job_active(job: dict[str, Any] | None) -> bool:
    if not isinstance(job, dict):
        return False
    if str(job.get("state") or "") not in ACTIVE_STATES:
        return False
    pid = job.get("pid")
    if pid and _pid_alive(pid):
        return True
    # Very short window before the detached script has even updated its pid/state.
    try:
        if str(job.get("state")) == "queued" and time.time() - float(job.get("created_epoch") or 0) < 30:
            return True
    except Exception:
        pass
    return False


def read_update_job(root: Path | str | None = None) -> dict[str, Any] | None:
    _, status_path, _ = _paths(root)
    try:
        data = json.loads(status_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def write_update_job(root: Path | str | None, data: dict[str, Any]) -> None:
    _, status_path, _ = _paths(root)
    status_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = status_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    tmp.replace(status_path)


def read_log_tail(root: Path | str | None = None, lines: int = 40) -> list[str]:
    _, _, log_path = _paths(root)
    try:
        rows = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        return rows[-max(1, int(lines)):]
    except Exception:
        return []


def repo_report(
    root: Path | str | None = None,
    branch: str | None = None,
    *,
    fetch: bool = False,
    timeout: int = 30,
) -> dict[str, Any]:
    """Inspect the local checkout and (optionally) fetch origin/branch."""
    base, _, _ = _paths(root)
    target = update_branch(branch)
    report: dict[str, Any] = {
        "ok": False,
        "root": str(base),
        "branch": target,
        "checked_at": _now(),
        "fetched": bool(fetch),
        "current_branch": None,
        "head": None,
        "head_short": None,
        "remote_url": None,
        "remote_ref": f"origin/{target}",
        "remote_commit": None,
        "clean": False,
        "dirty_files": [],
        "ahead": 0,
        "behind": 0,
        "update_available": False,
        "can_update": False,
        "fetch_error": None,
        "error": None,
        "reason": "",
        "commits": [],
    }

    rc, out, err = _run_git(base, ["rev-parse", "--is-inside-work-tree"], timeout=10)
    if rc != 0 or out.strip().lower() != "true":
        report["error"] = _short_error(rc, out, err, "Not a Git checkout.")
        report["reason"] = "This installation is not a Git checkout; auto-update is unavailable."
        return report

    rc, out, err = _run_git(base, ["rev-parse", "--abbrev-ref", "HEAD"], timeout=10)
    current_branch = out.strip() if rc == 0 else ""
    report["current_branch"] = current_branch

    rc, out, err = _run_git(base, ["rev-parse", "HEAD"], timeout=10)
    head = out.strip() if rc == 0 else ""
    report["head"] = head or None
    report["head_short"] = head[:7] if head else None

    rc, out, err = _run_git(base, ["remote", "get-url", "origin"], timeout=10)
    report["remote_url"] = out.strip() if rc == 0 else None

    rc, out, err = _run_git(base, ["status", "--porcelain", "--untracked-files=no"], timeout=15)
    dirty_lines = [line for line in (out or "").splitlines() if line.strip()]
    report["dirty_files"] = [line[3:] if len(line) > 3 else line for line in dirty_lines[:25]]
    report["clean"] = rc == 0 and not dirty_lines

    fetch_error = None
    if fetch:
        rc, out, err = _run_git(base, ["fetch", "--prune", "origin", target], timeout=max(10, int(timeout)))
        if rc != 0:
            fetch_error = _short_error(rc, out, err, "git fetch failed.")
            report["fetch_error"] = fetch_error

    remote_ref = f"origin/{target}"
    rc_ref, out_ref, err_ref = _run_git(base, ["rev-parse", "--verify", remote_ref], timeout=10)
    if rc_ref == 0:
        remote_sha = out_ref.strip()
        report["remote_commit"] = remote_sha[:7] if remote_sha else None
        rc, out, err = _run_git(base, ["rev-list", "--left-right", "--count", f"HEAD...{remote_ref}"], timeout=15)
        if rc == 0 and out.strip():
            parts = out.strip().split()
            if len(parts) == 2:
                try:
                    report["ahead"], report["behind"] = int(parts[0]), int(parts[1])
                except ValueError:
                    pass
        if report["behind"] > 0:
            rc, out, err = _run_git(base, ["log", "--oneline", f"HEAD..{remote_ref}", "-n", "12"], timeout=15)
            if rc == 0:
                report["commits"] = [line.strip() for line in out.splitlines() if line.strip()]
    else:
        upstream_error = _short_error(rc_ref, out_ref, err_ref, f"Missing remote branch {remote_ref}.")

    branch_ok = bool(current_branch) and current_branch == target
    clean = bool(report["clean"])
    report["update_available"] = bool(remote_sha if rc_ref == 0 else False) and report["behind"] > 0

    reason = ""
    if not branch_ok:
        reason = (
            f"Current branch is '{current_branch or 'detached HEAD'}'; auto-update only runs on "
            f"'{target}'. Switch to the update branch or pull manually."
        )
    elif not clean:
        reason = (
            f"Local tracked changes detected ({len(report['dirty_files'])} file(s)). "
            "Commit or stash them before updating."
        )
    elif fetch_error:
        reason = f"Could not fetch origin/{target}: {fetch_error}"
    elif rc_ref != 0:
        reason = f"Remote branch 'origin/{target}' is unavailable. Push it first or check the Git remote."
    elif report["ahead"] > 0:
        reason = (
            f"Local '{target}' has {report['ahead']} commit(s) not on origin/{target}; "
            "fast-forward update is unavailable."
        )
    elif report["behind"] == 0:
        reason = "Already up to date."
    report["reason"] = reason
    report["can_update"] = bool(
        branch_ok and clean and not fetch_error and rc_ref == 0
        and report["behind"] > 0 and report["ahead"] == 0
    )
    report["ok"] = True
    return report


def status_payload(
    root: Path | str | None = None,
    branch: str | None = None,
    *,
    fetch: bool = False,
    timeout: int = 30,
) -> dict[str, Any]:
    report = repo_report(root, branch, fetch=fetch, timeout=timeout)
    job = read_update_job(root)
    if job:
        job = {**job, "active": job_active(job)}
    return {
        **report,
        "update_branch": update_branch(branch),
        "job": job,
        "log_tail": read_log_tail(root, 40),
        "local_only": True,
    }


def start_update_job(root: Path | str | None = None, branch: str | None = None, timeout: int = 30) -> dict[str, Any]:
    """Validate and launch the detached updater. Raises UpdateError on refusal."""
    base, status_path, log_path = _paths(root)
    target = update_branch(branch)

    existing = read_update_job(base)
    if job_active(existing):
        raise UpdateError("An update is already in progress.")

    report = repo_report(base, target, fetch=True, timeout=timeout)
    if not report.get("ok"):
        raise UpdateError(report.get("error") or report.get("reason") or "Unable to inspect the Git checkout.")
    if not report.get("can_update"):
        raise UpdateError(report.get("reason") or "No fast-forward update is available.")

    status_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    now = _now()
    initial: dict[str, Any] = {
        "job_id": job_id,
        "state": "queued",
        "stage": "queued",
        "message": f"Update queued for origin/{target}…",
        "branch": target,
        "before_commit": report.get("head_short"),
        "before_head": report.get("head"),
        "target_commit": report.get("remote_commit"),
        "current_commit": report.get("head_short"),
        "started_at": now,
        "updated_at": now,
        "finished_at": None,
        "created_epoch": time.time(),
        "pid": None,
        "error": None,
    }
    write_update_job(base, initial)

    script = base / "scripts" / "update.py"
    cmd = [
        sys.executable,
        str(script),
        "--root", str(base),
        "--branch", target,
        "--job-id", job_id,
        "--status-file", str(status_path),
        "--log-file", str(log_path),
    ]
    env = os.environ.copy()
    env["SANYAM_UPDATE_BRANCH"] = target
    env["PYTHONUNBUFFERED"] = "1"

    kwargs: dict[str, Any] = {
        "cwd": str(base),
        "env": env,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        )
    else:
        kwargs["start_new_session"] = True

    try:
        with log_path.open("ab") as log_fh:
            log_fh.write(f"\n=== update job {job_id} · {now} · {target} ===\n".encode("utf-8"))
            log_fh.flush()
            proc = subprocess.Popen(cmd, stdout=log_fh, stderr=subprocess.STDOUT, **kwargs)
    except Exception as exc:
        failed = {
            **initial,
            "state": "failed",
            "stage": "spawn",
            "message": "Could not start the updater process.",
            "error": f"{type(exc).__name__}: {exc}",
            "updated_at": _now(),
            "finished_at": _now(),
        }
        write_update_job(base, failed)
        raise UpdateError(f"Could not start the updater process: {exc}") from exc

    initial["pid"] = proc.pid
    initial["updated_at"] = _now()
    write_update_job(base, initial)
    return {
        "ok": True,
        "started": True,
        "job": {**initial, "active": True},
        "branch": target,
        "before_commit": report.get("head_short"),
        "target_commit": report.get("remote_commit"),
    }


def is_local_host(host: str | None) -> bool:
    h = str(host or "").strip().lower()
    return h in {"127.0.0.1", "::1", "localhost", "testclient"}


def is_local_origin(origin: str | None) -> bool:
    if not origin:
        return True
    try:
        parsed = urlparse(str(origin))
        host = (parsed.hostname or "").lower()
        return parsed.scheme in {"http", "https"} and host in {"localhost", "127.0.0.1", "::1"}
    except Exception:
        return False
