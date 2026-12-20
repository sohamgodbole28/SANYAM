# In-app update (Settings → App Update)

Sanyam Experimental can pull fast-forward updates from GitHub, install dependencies, rebuild the Next.js UI, and restart both servers from **Settings → App Update**.

## What the button checks

- Current Git branch must be `experimental` (override with `SANYAM_UPDATE_BRANCH` if needed).
- Tracked working tree must be clean. Untracked files, `.env`, and `data/` are ignored by the check.
- `origin/experimental` is fetched and must be ahead of local without local commits ahead (fast-forward only).

## Update flow

1. Backend validates the local request and starts `scripts/update.py` detached.
2. Updater fetches `origin/experimental`, fast-forwards, installs `requirements.txt`, runs `npm install` and `npm run build`.
3. Updater launches `run.sh` (Linux) or `run.bat` (Windows) and waits for the API and UI health checks.
4. Progress is stored in `data/update_status.json` and `logs/update.log`; the Settings panel polls progress and reloads once the restarted app is healthy.

## Safety and security

- Endpoints are localhost-only and require the `X-Sanyam-Update: 1` confirmation header for POST.
- Dirty tracked files and diverged branches are refused instead of overwritten.
- Local data is preserved: `.env`, `data/`, SQLite databases, datasets, chain archive, logs and paper history.
- If fetch, install or build fails, the updater reports the error and does not restart the running servers.
- Git must be installed and the checkout must have a configured `origin` remote.

## Manual fallback

If an update fails, read `logs/update.log` and `logs/update_restart.log`, fix the checkout, then run:

```bash
# Linux
./setup.sh && ./run.sh
```

```bat
REM Windows
setup.bat
run.bat
```
