#!/usr/bin/env python3
"""Detached self-updater for Sanyam Experimental.

Launched by the local-only POST /api/system/update endpoint. It fetches the
configured branch, fast-forwards only when the tracked tree is clean, installs
dependencies, rebuilds the Next.js UI, and restarts through run.sh/run.bat.
Progress is written to data/update_status.json and logs/update.log.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.request import urlopen


class UpdateFailure(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def log(message: str) -> None:
    stamp = datetime.now().strftime("%H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def atomic_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, indent=1, default=str), encoding="utf-8")
    tmp.replace(path)


def read_status(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def write_status(path: Path, **patch: Any) -> dict[str, Any]:
    data = read_status(path)
    data.update(patch)
    data["updated_at"] = now_iso()
    atomic_json(path, data)
    return data


def git(root: Path, args: list[str], timeout: int = 120) -> tuple[int, str, str]:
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
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", "Git is not installed or not on PATH."
    except subprocess.TimeoutExpired:
        return 124, "", f"git {' '.join(args)} timed out after {timeout}s."
    except Exception as exc:  # pragma: no cover
        return 1, "", f"{type(exc).__name__}: {exc}"


def run_step(cmd: list[str], *, cwd: Path, env: dict[str, str] | None = None,
             timeout: int = 900, label: str) -> None:
    log(f"$ {' '.join(cmd)}")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except FileNotFoundError as exc:
        raise UpdateFailure(f"{label} failed: command not found ({exc})") from exc
    except subprocess.TimeoutExpired as exc:
        raise UpdateFailure(f"{label} timed out after {timeout}s.") from exc
    if proc.stdout:
        for line in proc.stdout.splitlines()[-60:]:
            log(f"  {line}")
    if proc.stderr:
        for line in proc.stderr.splitlines()[-40:]:
            log(f"  ! {line}")
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        tail = detail[-1] if detail else f"exit {proc.returncode}"
        raise UpdateFailure(f"{label} failed: {tail[:350]}")


def load_env(root: Path) -> tuple[dict[str, str], str, str]:
    env = os.environ.copy()
    env_file = root / ".env"
    if env_file.exists():
        try:
            for raw in env_file.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key:
                    env[key] = value
        except Exception:
            pass

    backend_port = env.get("BACKEND_PORT") or "8011"
    frontend_port = env.get("FRONTEND_PORT") or "3011"
    env["BACKEND_PORT"] = backend_port
    env["FRONTEND_PORT"] = frontend_port
    env["NIFTY_SIM"] = env.get("NIFTY_SIM") or "0"
    env["API_PROXY"] = env.get("API_PROXY") or f"http://127.0.0.1:{backend_port}"
    env["NEXT_PUBLIC_API_BASE"] = env.get("NEXT_PUBLIC_API_BASE") or env["API_PROXY"]
    env["PORT"] = env.get("PORT") or frontend_port
    env["UPSTOX_REDIRECT_URI"] = env.get(
        "UPSTOX_REDIRECT_URI",
        f"http://localhost:{backend_port}/api/broker/upstox/callback",
    )

    # Make a setup-downloaded portable Node.js visible to npm in this process.
    node_dirs = [root / ".runtime" / "node" / "bin", root / ".runtime" / "node"]
    existing = env.get("PATH", "")
    prefix = [str(d) for d in node_dirs if d.exists()]
    if prefix:
        env["PATH"] = os.pathsep.join(prefix + ([existing] if existing else []))
    return env, backend_port, frontend_port


def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except Exception:
        return False


def health_ok(url: str) -> bool:
    try:
        with urlopen(url, timeout=2) as resp:
            return int(getattr(resp, "status", 200)) == 200
    except Exception:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--branch", default=os.getenv("SANYAM_UPDATE_BRANCH") or "experimental")
    ap.add_argument("--job-id", default="")
    ap.add_argument("--status-file", default="")
    ap.add_argument("--log-file", default="")
    args = ap.parse_args()

    root = Path(args.root).resolve()
    branch = str(args.branch or "experimental").strip()
    status_path = Path(args.status_file) if args.status_file else root / "data" / "update_status.json"
    job_id = args.job_id or read_status(status_path).get("job_id") or ""
    old_pid = os.getppid()
    stage = "starting"

    try:
        initial = read_status(status_path)
        write_status(
            status_path,
            job_id=job_id or initial.get("job_id"),
            state="running",
            stage="check",
            message="Checking checkout…",
            branch=branch,
            pid=os.getpid(),
            started_at=initial.get("started_at") or now_iso(),
            finished_at=None,
            error=None,
        )
        log(f"Update job {job_id} started for {root} (branch {branch})")

        # 1) Validate checkout state before touching anything.
        rc, cur, err = git(root, ["rev-parse", "--abbrev-ref", "HEAD"])
        if rc != 0:
            raise UpdateFailure(f"Not a Git checkout: {err or cur}")
        if cur != branch:
            raise UpdateFailure(
                f"Current branch is '{cur}', but auto-update only runs on '{branch}'. Switch branch or pull manually."
            )
        rc, dirty, _ = git(root, ["status", "--porcelain", "--untracked-files=no"])
        if rc != 0:
            raise UpdateFailure("Could not inspect Git working tree.")
        if dirty.strip():
            raise UpdateFailure("Local tracked changes detected; commit or stash them before updating.")

        rc, head, err = git(root, ["rev-parse", "HEAD"])
        if rc != 0 or not head:
            raise UpdateFailure(f"Could not read current commit: {err or head}")

        # 2) Fetch remote and fast-forward only.
        stage = "fetch"
        write_status(status_path, stage="fetch", message=f"Fetching origin/{branch}…")
        rc, out, err = git(root, ["fetch", "--prune", "origin", branch], timeout=180)
        if rc != 0:
            raise UpdateFailure(f"git fetch origin {branch} failed: {err or out}")

        rc, target, err = git(root, ["rev-parse", f"origin/{branch}"])
        if rc != 0 or not target:
            raise UpdateFailure(f"Remote branch origin/{branch} is unavailable: {err or target}")

        write_status(
            status_path,
            before_commit=head[:7],
            before_head=head,
            target_commit=target[:7],
            current_commit=head[:7],
        )
        log(f"HEAD {head[:7]} -> origin/{branch} {target[:7]}")

        if head == target:
            write_status(
                status_path,
                state="complete",
                stage="done",
                message="Already up to date.",
                current_commit=head[:7],
                finished_at=now_iso(),
            )
            log("Already up to date.")
            return 0

        rc, _, _ = git(root, ["merge-base", "--is-ancestor", head, target])
        if rc != 0:
            raise UpdateFailure(
                f"Local '{branch}' has commits not on origin/{branch}; fast-forward update is unavailable."
            )

        stage = "pull"
        write_status(status_path, stage="pull", message=f"Fast-forwarding to {target[:7]}…")
        rc, out, err = git(root, ["merge", "--ff-only", target], timeout=120)
        if rc != 0:
            raise UpdateFailure(f"git merge --ff-only failed: {err or out}")
        rc, new_head, _ = git(root, ["rev-parse", "HEAD"])
        if rc != 0 or new_head != target:
            raise UpdateFailure("Fast-forward did not produce the expected commit.")
        write_status(status_path, current_commit=target[:7])

        env, backend_port, frontend_port = load_env(root)
        skip_deps = os.getenv("SANYAM_UPDATE_TEST_SKIP_DEPS") == "1"

        # 3) Dependencies + frontend production build.
        if skip_deps:
            log("Test mode: skipping dependency install and frontend build.")
        else:
            stage = "python_deps"
            write_status(status_path, stage="python_deps", message="Installing Python dependencies…")
            run_step(
                [sys.executable, "-m", "pip", "install", "-r", str(root / "requirements.txt")],
                cwd=root, env=env, timeout=600, label="pip install",
            )

            frontend = root / "frontend"
            npm_cmd = ["cmd", "/c", "npm"] if os.name == "nt" else ["npm"]
            stage = "frontend_deps"
            write_status(status_path, stage="frontend_deps", message="Installing frontend dependencies…")
            run_step(
                [*npm_cmd, "install", "--no-audit", "--no-fund"],
                cwd=frontend, env=env, timeout=900, label="npm install",
            )

            stage = "build"
            write_status(status_path, stage="build", message="Building the Next.js frontend…")
            run_step(
                [*npm_cmd, "run", "build"],
                cwd=frontend, env=env, timeout=900, label="npm run build",
            )

        # 4) Restart API + UI through the normal one-click runner.
        if os.getenv("SANYAM_UPDATE_TEST_SKIP_RESTART") == "1":
            write_status(
                status_path,
                state="complete",
                stage="done",
                message=f"Updated to {target[:7]} (restart skipped in test mode).",
                current_commit=target[:7],
                finished_at=now_iso(),
            )
            log("Test mode: skipping restart.")
            return 0

        stage = "restart"
        write_status(
            status_path,
            state="restarting",
            stage="restart",
            message=f"Updated to {target[:7]} — restarting API and UI…",
        )
        run_env = env.copy()
        run_env["SANYAM_NO_BROWSER"] = "1"
        restart_log = root / "logs" / "update_restart.log"
        restart_log.parent.mkdir(parents=True, exist_ok=True)

        if os.name == "nt":
            cmd = ["cmd.exe", "/c", str(root / "run.bat")]
            flags = (
                getattr(subprocess, "DETACHED_PROCESS", 0)
                | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            )
            popen_kwargs: dict[str, Any] = {"creationflags": flags}
        else:
            cmd = ["bash", str(root / "run.sh")]
            popen_kwargs = {"start_new_session": True}

        with restart_log.open("ab") as restart_fh:
            restart_fh.write(f"\n=== restart after update to {target[:7]} · {now_iso()} ===\n".encode("utf-8"))
            restart_fh.flush()
            subprocess.Popen(
                cmd,
                cwd=str(root),
                env=run_env,
                stdin=subprocess.DEVNULL,
                stdout=restart_fh,
                stderr=subprocess.STDOUT,
                **popen_kwargs,
            )

        # Wait for the old API process to exit before trusting a health response.
        if old_pid > 1 and old_pid != os.getpid():
            stopped = False
            for _ in range(45):
                if not pid_alive(old_pid):
                    stopped = True
                    break
                time.sleep(1)
            if not stopped:
                raise UpdateFailure(
                    "Update built, but the old API process did not stop for restart. "
                    "Stop the running app manually and start it again with run.sh/run.bat."
                )

        health_url = f"http://127.0.0.1:{backend_port}/api/health"
        ui_url = f"http://127.0.0.1:{frontend_port}/"
        deadline = time.time() + 120
        backend_ready = False
        ui_ready = False
        while time.time() < deadline:
            backend_ready = backend_ready or health_ok(health_url)
            ui_ready = ui_ready or health_ok(ui_url)
            if backend_ready and ui_ready:
                break
            time.sleep(1)
        if not (backend_ready and ui_ready):
            raise UpdateFailure(
                "Update built, but the new servers did not become healthy within 120s. "
                "Check logs/backend.log, logs/frontend.log and logs/update_restart.log."
            )

        write_status(
            status_path,
            state="complete",
            stage="done",
            message=f"Updated to {target[:7]} and restarted.",
            current_commit=target[:7],
            finished_at=now_iso(),
        )
        log(f"Update complete: {target[:7]}. API {health_url} and UI {ui_url} are healthy.")
        return 0

    except UpdateFailure as exc:
        message = str(exc)
        log(f"UPDATE FAILED: {message}")
        write_status(
            status_path,
            state="failed",
            stage=stage,
            message=message,
            error=message,
            finished_at=now_iso(),
        )
        return 1
    except Exception as exc:  # pragma: no cover - unexpected
        log(traceback.format_exc())
        message = f"{type(exc).__name__}: {exc}"
        write_status(
            status_path,
            state="failed",
            stage=stage,
            message=message,
            error=message,
            finished_at=now_iso(),
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
