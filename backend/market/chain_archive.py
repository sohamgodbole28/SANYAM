"""Local option-chain snapshot archive.

Upstox only exposes the current chain, not a historical chain API. Capturing the
real chain locally every few minutes gives future backtests real historical OI
instead of reconstructed OI.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from backend.config import DATA_DIR
from backend.market.calendar import IST

log = logging.getLogger(__name__)
ARCHIVE_DIR = DATA_DIR / "chain_archive"
_last_capture: dict[str, float] = {}


def _leg(leg: dict[str, Any] | None) -> dict[str, Any]:
    leg = leg or {}
    return {k: leg.get(k) for k in (
        "oi", "chg_oi", "prev_oi", "ltp", "iv", "volume", "bid", "ask",
        "mid", "spread_pct", "bid_qty", "ask_qty", "change_pct",
        "delta", "gamma", "theta",
    )}


def capture(chain: dict[str, Any], spot: float, source: str = "upstox", *, force: bool = False, interval: int = 300) -> dict[str, Any] | None:
    strikes = chain.get("strikes") or []
    if not strikes:
        return None
    now = datetime.now(IST)
    day = now.date().isoformat()
    if not force and now.timestamp() - _last_capture.get(day, 0) < interval:
        return None
    record = {
        "ts": now.isoformat(),
        "spot": round(float(spot or 0), 2),
        "expiry": chain.get("expiry"),
        "source": source,
        "strikes": [
            {
                "strike": s.get("strike"),
                "ce": _leg(s.get("ce")),
                "pe": _leg(s.get("pe")),
            }
            for s in strikes
        ],
    }
    try:
        ARCHIVE_DIR.mkdir(parents=True, exist_ok=True)
        path = ARCHIVE_DIR / f"{day}.jsonl"
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, separators=(",", ":"), default=str) + "\n")
        _last_capture[day] = now.timestamp()
        return {"ok": True, "path": str(path), "ts": record["ts"], "strikes": len(strikes)}
    except Exception as exc:
        log.warning("chain archive write failed: %s", exc)
        return {"ok": False, "error": str(exc)}


def load_day(d) -> list[dict[str, Any]]:
    day = d.isoformat() if hasattr(d, "isoformat") else str(d)[:10]
    path = ARCHIVE_DIR / f"{day}.jsonl"
    if not path.exists():
        return []
    rows = []
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                if row.get("ts") and row.get("strikes"):
                    rows.append(row)
            except Exception:
                continue
    except Exception:
        return []
    rows.sort(key=lambda r: str(r.get("ts")))
    return rows


def status() -> dict[str, Any]:
    if not ARCHIVE_DIR.exists():
        return {"days": 0, "snapshots": 0, "last": None, "latest_day": None}
    days = 0
    snapshots = 0
    latest = None
    latest_day = None
    for path in sorted(ARCHIVE_DIR.glob("*.jsonl")):
        days += 1
        latest_day = path.stem
        try:
            lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
            snapshots += len(lines)
            if lines:
                import json as _json
                latest = _json.loads(lines[-1]).get("ts")
        except Exception:
            continue
    return {"days": days, "snapshots": snapshots, "last": latest, "latest_day": latest_day}


def capture_now() -> dict[str, Any]:
    from backend.market import upstox
    if not upstox.configured():
        raise RuntimeError("Upstox is not configured.")
    snap = upstox.live_snapshot()
    result = capture(snap["option_chain"], snap["spot"], "upstox", force=True)
    if not result:
        raise RuntimeError("No option chain to capture.")
    return {**result, "status": status()}
