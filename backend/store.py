"""SQLite persistence for settings, signals, paper trades, shadow trades.

The DB is intentionally small and synchronous: this is a single-user trading
terminal, and every write is a few milliseconds. FastAPI endpoints call these
functions via ``asyncio.to_thread`` when they touch the disk.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from typing import Any, Iterator

from backend.config import DB_PATH
from backend.quant.lux_config import DEFAULT_LUXALGO_CONFIG

_lock = threading.RLock()

DEFAULT_SETTINGS: dict[str, Any] = {
    "risk": {
        "capital": 20000.0,
        "budget": 20000.0,
        "max_loss_per_trade": 3000.0,
        "daily_max_loss": 4000.0,
        "target_pct": 10.0,
        "sl_pct": 10.0,
        "min_confidence": 50.0,
        "proximity_points": 20.0,
        "max_spread_pct": 1.5,
        "min_premium": 55.0,
        "max_lots": 20,
        "allow_opening_range": False,
        "context_mode": True,
        "min_confluence": 2,
        "context_adjust": True,
        "sentiment_gate": True,
        "ai_policy": "advisory",
        "decision_mode": "5m",
        "decision_minutes": 5,
        "profile_id": 'pb_50_25_balanced',
        "trade_plan_id": '',
        "decision_trigger": "instant",
        "decision_scan_seconds": 5,
        "auto_profile_switch": False,
        "rr_ratio": 0.0,
        "ai_max_calls": 4,
        "ai_budget_seconds": 240,
        "breakeven_trigger_pct": 12.0,
        "breakeven_lock_pct": 2.0,
        "trail_pct": 15.0,
        "max_hold_minutes": 0,
        "profit_lock_trigger_pct": 0.0,
        "profit_lock_giveback_pct": 0.0,
        "momentum_exit": False,
        "momentum_min_profit_pct": 8.0,
        "momentum_score_min": 0.12,
        "momentum_minutes": 1,
        "exit_monitor_seconds": 10,
        "max_trades_per_day": 50,
        "max_consecutive_losses": 5,
        "max_open_positions": 2,
        "strategy_mode": "scalp",
        "scalp_timeframe": "5m",
        "scalp_target_points": 50.0,
        "scalp_sl_points": 25.0,
        "scalp_max_lots": 1,
        "scalp_min_adx": 14.0,
        "scalp_min_atr": 10.0,
        "scalp_rsi_bull": 55.0,
        "scalp_rsi_bear": 45.0,
        "scalp_ema_sep_min": 1.0,
        "scalp_tight_range": 40.0,
        "scalp_max_breakout_candle": 40.0,
        "scalp_min_delta": 0.50,
        "scalp_max_delta": 0.65,
        "scalp_itm_min_confidence": 60.0,
        "scalp_itm_max_delta": 0.85,
        "advisory_high_quality_min": 80.0,
        "advisory_auto_min_quality": 55.0,
        "small_target_enabled": False,
        "small_target_net_profit": 650.0,
        "small_target_max_loss": 650.0,
        "small_target_max_spread_ratio": 0.6,
        "small_target_min_stop_points": 0.10,
        "small_target_cooldown_minutes": 3,
        "scalp_windows": [["09:25", "15:20"]],
        "scalp_breakout_windows": [["09:25", "10:30"]],
        "scalp_pullback_windows": [["10:00", "11:30"], ["13:45", "15:20"]],
        "scalp_expiry_itm_after": "13:00",
        "scalp_delta_target": 0.55,
        "scalp_orb_enabled": False,
        "scalp_vwap_enabled": False,
        "scalp_midday_box_enabled": False,
        "scalp_allow_long": True,
        "scalp_allow_short": True,
        "scalp_breakout_enabled": False,
        "scalp_pullback_enabled": True,
        "scalp_htf_filter": False,
        "scalp_htf_neutral_min_score": 0.0,
        "scalp_orb30_enabled": False,
        "scalp_orb30_min_range": 40.0,
        "scalp_orb30_sl_points": 8.0,
        "scalp_orb30_target_points": 10.0,
        "scalp_orb30_direction_filter": False,
        "scalp_orb30_use_filters": False,
        "scalp_orb30_gap_max_pct": 0.8,
        "scalp_h2_enabled": False,
        "scalp_h2_min_adx": 14.0,
        "scalp_h2_rsi_bull": 50.0,
        "scalp_h2_rsi_bear": 50.0,
        "scalp_h2_sl_points": 8.0,
        "scalp_h2_target_points": 10.0,
        "scalp_h2_lookback": 10,
        "scalp_h2_use_htf": True,
        "scalp_dip_enabled": False,
        "scalp_dip_lookback": 6,
        "scalp_dip_min_drop_pct": 0.3,
        "scalp_dip_min_vwap_atr": 0.0,
        "scalp_dip_entry_start": "09:45",
        "scalp_dip_entry_end": "12:00",
        "scalp_dip_target_points": 50.0,
        "scalp_dip_sl_points": 25.0,
        "scalp_drive_enabled": False,
        "scalp_drive_lookback": 6,
        "scalp_drive_min_rise_pct": 0.4,
        "scalp_drive_entry_start": "13:00",
        "scalp_drive_entry_end": "14:30",
        "scalp_drive_target_points": 50.0,
        "scalp_drive_sl_points": 25.0,
        "show_advisory_calls": True,
        "advisory_min_confidence": 25.0,
        "scalp_pm_enabled": False,
        "scalp_pm_entry_start": "12:30",
        "scalp_pm_entry_end": "14:30",
        "scalp_pm_min_move_pct": 0.4,
        "scalp_pm_vwap_margin_atr": 0.15,
        "scalp_pm_target_points": 50.0,
        "scalp_pm_sl_points": 25.0,
        "scalp_ignition_enabled": False,
        "scalp_ignition_min_move_pct": 0.35,
        "scalp_ignition_min_body_pct": 0.60,
        "scalp_ignition_min_range_atr": 1.0,
        "scalp_ignition_target_points": 50.0,
        "scalp_ignition_sl_points": 25.0,
        "mode": 'signal',
        "entry_confirmation": 'none',
    },
    "ai": {
        "enabled": True,
        "fallback_to_fast": True,
        "fast": {
            "provider": "openai_compatible", "model": "deepseek-v4.1-flash",
            "base_url": "https://opencode.ai/inference/go/openai/v1",
            "api_key": "", "temperature": 0.1, "max_tokens": 400,
        },
        "deep": {
            "provider": "openai_compatible", "model": "deepseek-v4.1-flash",
            "base_url": "https://opencode.ai/inference/go/openai/v1",
            "api_key": "", "temperature": 0.2, "max_tokens": 900,
        },
    },
    "persona": {
        "enabled": True,
        "name": "Aarav",
        "provider": "openai_compatible",
        "model": "deepseek-v4.1-flash",
        "base_url": "https://opencode.ai/inference/go/openai/v1",
        "api_key": "",
        "temperature": 0.2,
        "max_tokens": 420,
        "interval_seconds": 60,
        "max_calls_per_day": 120,
        "only_market_hours": True,
    },
    "broker": {
        "provider": "upstox",
        "api_key": "", "api_secret": "", "access_token": "",
        "redirect_uri": "http://localhost:8011/api/broker/upstox/callback",
        "token_updated_at": "", "token_expires_at": "",
        "read_only": True, "status": "not_configured",
    },
    # Decision-engine switch. Sanyam remains the default and is untouched when
    # LuxAlgo mode is selected; the two engines persist separate signal streams.
    "engine": {
        "mode": "sanyam",
        "luxalgo": dict(DEFAULT_LUXALGO_CONFIG),
    },
    "paper": {
        "mode": 'autonomous',
        "wallet_mode": "continue",
        "starting_cash": 20000.0,
        "autonomous_scan_seconds": 60,
        "autonomous_use_ai": False,
        "feed_log_seconds": 300,
        "log_feed": True,
    },
    "ui": {
        "pivot_ref": "spot",
        "pivot_overlay": "fib",
        "show_vwap": True,
        "show_ema": True,
        "show_oi_walls": True,
        "sound_alerts": True,
        "auto_scan": '2m',
        "scenario": "auto",
        "sim_time": "",
        "theme": "dark",
    },
    "daily": {
        "reset_date": None,
        "manual_lock_date": None,
        "locked": False,
    },
}

SECRET_FIELDS = {"api_key", "api_secret", "access_token"}


def clean_secret(value: Any) -> str:
    """Strip UI mask bullets, whitespace and an accidental Bearer prefix."""
    s = str(value or "").strip()
    if not s:
        return ""
    s = "".join(ch for ch in s if ch not in "\u2022\u00b7\u2023\u25e6\u25cf\u25aa")
    s = s.strip()
    if s.lower().startswith("bearer "):
        s = s[7:].strip()
    return s.strip().strip('"').strip("'").strip()


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    """Open a short-lived connection and always close it.

    `with sqlite3.Connection` commits, but it does not close the file handle.
    The UI polls state every few seconds, so leaking one connection per query
    eventually exhausts the process file-descriptor limit and every endpoint
    starts failing with "unable to open database file". This wrapper commits or
    rolls back and closes the handle on every exit.
    """
    conn = sqlite3.connect(DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()
    finally:
        conn.close()


# Bump this when a new one-time settings migration should run once per DB.
SETTINGS_DEFAULTS_VERSION = 2
# Independent one-time migration for LuxAlgo config thresholds, so existing
# local databases pick up the eased default gates without touching Sanyam.
LUX_DEFAULTS_VERSION = 1
_BROKER_PRESERVE_KEYS = (
    "api_key", "api_secret", "access_token",
    "token_updated_at", "token_expires_at", "status",
    "token_present", "token_expired", "token_expiry_unknown",
    "token_refresh_needed", "token_hours_left",
)


def _copy_default(section: str) -> dict[str, Any]:
    return json.loads(json.dumps(DEFAULT_SETTINGS.get(section) or {}))


def _apply_settings_migrations() -> None:
    """Apply versioned one-time settings defaults without touching secrets/state.

    Version 2 migrates existing installations to the current Experimental
    defaults: 50/25 Pullback profile, ₹20k capital/budget, protection values,
    autonomous ₹20k paper settings, 2m auto-scan and DeepSeek provider config.
    Each machine's API keys, broker tokens, daily lock state and all paper
    history remain intact.
    """
    with _lock, get_db() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        row = conn.execute("SELECT value FROM app_meta WHERE key='settings_defaults_version'").fetchone()
        try:
            version = int(row["value"]) if row else 0
        except Exception:
            version = 0
        if version >= SETTINGS_DEFAULTS_VERSION:
            return

        stored: dict[str, Any] = {}
        for r in conn.execute("SELECT key, value FROM settings").fetchall():
            try:
                stored[r["key"]] = json.loads(r["value"])
            except Exception:
                pass

        now = datetime.now().isoformat()
        def put(key: str, value: Any) -> None:
            conn.execute(
                "INSERT INTO settings(key, value, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, json.dumps(value), now),
            )

        # Trading, paper and UI settings: set exactly to the current defaults.
        for section in ("risk", "paper", "ui"):
            put(section, _copy_default(section))

        # AI provider/model config: migrate non-secrets, preserve local API keys.
        old_ai = stored.get("ai") if isinstance(stored.get("ai"), dict) else {}
        ai = _copy_default("ai")
        for role in ("fast", "deep"):
            old_role = old_ai.get(role) if isinstance(old_ai.get(role), dict) else {}
            key = clean_secret(old_role.get("api_key"))
            if key:
                ai[role]["api_key"] = key
        put("ai", ai)

        # Persona config: migrate non-secrets, preserve local API key.
        old_persona = stored.get("persona") if isinstance(stored.get("persona"), dict) else {}
        persona = _copy_default("persona")
        p_key = clean_secret(old_persona.get("api_key"))
        if p_key:
            persona["api_key"] = p_key
        put("persona", persona)

        # Broker: set provider/redirect/read-only, preserve each machine's
        # credentials and token/connection state.
        old_broker = stored.get("broker") if isinstance(stored.get("broker"), dict) else {}
        broker = _copy_default("broker")
        for key in _BROKER_PRESERVE_KEYS:
            if key in old_broker:
                broker[key] = old_broker[key]
        if broker.get("api_key"):
            broker["api_key"] = clean_secret(broker.get("api_key"))
        if broker.get("api_secret"):
            broker["api_secret"] = clean_secret(broker.get("api_secret"))
        if broker.get("access_token"):
            broker["access_token"] = clean_secret(broker.get("access_token"))
        put("broker", broker)

        # Daily lock dates and all paper/data tables are intentionally untouched.
        conn.execute(
            "INSERT INTO app_meta(key, value, updated_at) VALUES('settings_defaults_version',?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (str(SETTINGS_DEFAULTS_VERSION), now),
        )


def _apply_lux_defaults_migration() -> None:
    """One-time LuxAlgo default threshold sync (60 score / 2 checks).

    Updates only the old defaults (70 score, 3 checks) in an existing stored
    Lux config; any custom value the user chose is left intact. Sanyam
    settings, secrets, tokens and history are never touched.
    """
    default_lux = DEFAULT_SETTINGS["engine"]["luxalgo"]
    with _lock, get_db() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
        )
        row = conn.execute("SELECT value FROM app_meta WHERE key='lux_defaults_version'").fetchone()
        try:
            version = int(row["value"]) if row else 0
        except Exception:
            version = 0
        if version >= LUX_DEFAULTS_VERSION:
            return
        now = datetime.now().isoformat()
        eng_row = conn.execute("SELECT value FROM settings WHERE key='engine'").fetchone()
        if eng_row:
            try:
                engine = json.loads(eng_row["value"])
            except Exception:
                engine = None
            if isinstance(engine, dict) and isinstance(engine.get("luxalgo"), dict):
                lux = engine["luxalgo"]
                if lux.get("min_confidence") in (None, 70, 70.0):
                    lux["min_confidence"] = float(default_lux.get("min_confidence", 60.0))
                if lux.get("min_confluence_checks") in (None, 3, 3.0):
                    lux["min_confluence_checks"] = int(default_lux.get("min_confluence_checks", 2))
                conn.execute(
                    "UPDATE settings SET value=?, updated_at=? WHERE key='engine'",
                    (json.dumps(engine), now),
                )
        conn.execute(
            "INSERT INTO app_meta(key, value, updated_at) VALUES('lux_defaults_version',?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
            (str(LUX_DEFAULTS_VERSION), now),
        )


def ensure_db() -> None:
    with _lock, get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS signals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                action TEXT NOT NULL,
                direction TEXT,
                setup_id TEXT,
                setup_name TEXT,
                timeframe TEXT,
                strike INTEGER,
                option_type TEXT,
                expiry TEXT,
                confidence INTEGER,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                ai_verdict TEXT,
                payload TEXT NOT NULL,
                engine_mode TEXT NOT NULL DEFAULT 'sanyam'
            );
            CREATE INDEX IF NOT EXISTS idx_signals_created ON signals(created_at DESC);
            CREATE TABLE IF NOT EXISTS paper_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER,
                created_at TEXT NOT NULL,
                entry_time TEXT NOT NULL,
                entry_price REAL NOT NULL,
                lots INTEGER NOT NULL,
                qty INTEGER NOT NULL,
                sl REAL NOT NULL,
                target REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'OPEN',
                exit_time TEXT,
                exit_price REAL,
                pnl REAL,
                charges REAL,
                payload TEXT,
                FOREIGN KEY(signal_id) REFERENCES signals(id)
            );
            CREATE INDEX IF NOT EXISTS idx_paper_status ON paper_trades(status);
            CREATE TABLE IF NOT EXISTS shadow_trades (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                signal_id INTEGER,
                created_at TEXT NOT NULL,
                setup_id TEXT,
                action TEXT,
                confidence INTEGER,
                entry_price REAL,
                sl REAL,
                target REAL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                outcome TEXT,
                pnl_pct REAL,
                resolved_at TEXT,
                payload TEXT,
                FOREIGN KEY(signal_id) REFERENCES signals(id)
            );
            CREATE TABLE IF NOT EXISTS backtest_cache (
                key TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                payload TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS scan_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                event TEXT NOT NULL,
                detail TEXT
            );
            CREATE TABLE IF NOT EXISTS paper_sessions (
                date TEXT PRIMARY KEY,
                mode TEXT NOT NULL DEFAULT 'manual',
                wallet_mode TEXT NOT NULL DEFAULT 'continue',
                starting_cash REAL NOT NULL,
                ending_cash REAL,
                ending_equity REAL,
                realized_pnl REAL DEFAULT 0,
                trades INTEGER DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'open',
                created_at TEXT NOT NULL,
                closed_at TEXT,
                meta TEXT
            );
            """
        )
        # Existing databases predate the engine_mode column. Default them to
        # "sanyam" so all historical signals stay attached to the original engine.
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(signals)").fetchall()}
        if "engine_mode" not in cols:
            conn.execute("ALTER TABLE signals ADD COLUMN engine_mode TEXT NOT NULL DEFAULT 'sanyam'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_signals_engine ON signals(engine_mode, created_at DESC)")
    _apply_settings_migrations()
    _apply_lux_defaults_migration()


def _merge(default: dict, stored: dict) -> dict:
    out = dict(default)
    for k, v in (stored or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _redact(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: ("••••" if k in SECRET_FIELDS and v else v) for k, v in obj.items()}
    return obj


def get_settings(redact: bool = True) -> dict[str, Any]:
    with _lock, get_db() as conn:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
    stored = {}
    for row in rows:
        try:
            stored[row["key"]] = json.loads(row["value"])
        except Exception:
            pass
    merged = _merge(DEFAULT_SETTINGS, stored)
    # Preserve the old UI auto-scan cadence if decision_minutes was never
    # stored (the new decision-cadence control writes risk.decision_minutes).
    try:
        if "decision_minutes" not in (stored.get("risk") or {}):
            auto = str((stored.get("ui") or {}).get("auto_scan") or "").strip().lower()
            if auto.endswith("m") and auto[:-1].isdigit() and 1 <= int(auto[:-1]) <= 60:
                merged.setdefault("risk", {})["decision_minutes"] = int(auto[:-1])
    except Exception:
        pass
    # Defensive cleanup: the UI shows broker secrets as bullet masks; never let
    # a mask prefix (e.g. "••••eyJ...") reach an HTTP header.
    for f in ("api_key", "api_secret", "access_token"):
        if isinstance(merged.get("broker"), dict) and merged["broker"].get(f):
            merged["broker"][f] = clean_secret(merged["broker"].get(f))
    # Environment fallbacks for keys (UI value wins).
    import os
    ai = merged["ai"]
    env_map = {
        "openai": "OPENAI_API_KEY",
        "anthropic": "ANTHROPIC_API_KEY",
        "google": "GEMINI_API_KEY",
        "openai_compatible": "OPENAI_COMPATIBLE_API_KEY",
    }
    for role in ("fast", "deep"):
        cfg = ai.get(role, {})
        if not cfg.get("api_key"):
            cfg["api_key"] = os.getenv(env_map.get(cfg.get("provider"), ""), "")
        cfg["has_key"] = bool(cfg.get("api_key")) or cfg.get("provider") == "ollama"
    persona = merged.setdefault("persona", {})
    if not persona.get("api_key"):
        persona["api_key"] = os.getenv(env_map.get(persona.get("provider"), ""), "")
    persona["has_key"] = bool(persona.get("api_key")) or persona.get("provider") in {"ollama", "mock"}
    if not redact:
        return merged
    out = json.loads(json.dumps(merged))
    for role in ("fast", "deep"):
        key = out["ai"][role].get("api_key")
        if key:
            out["ai"][role]["api_key"] = f"{key[:4]}...{key[-4:]}" if len(key) > 10 else "••••"
    p_key = (out.get("persona") or {}).get("api_key")
    if p_key:
        out["persona"]["api_key"] = f"{p_key[:4]}...{p_key[-4:]}" if len(p_key) > 10 else "••••"
    b = out["broker"]
    raw_broker = merged.get("broker") or {}
    token_present = bool(raw_broker.get("access_token"))
    for f in ("api_key", "api_secret", "access_token"):
        if b.get(f):
            b[f] = "••••"
    # Surface Upstox token validity so the UI can warn before the daily
    # 03:30 IST expiry instead of discovering it at the opening bell.
    try:
        from datetime import datetime as _dt, time as _time, timedelta as _td
        from backend.market.calendar import IST as _IST, is_trading_day as _is_td, next_trading_day as _next_td
        now = _dt.now(_IST)
        exp_raw = str(b.get("token_expires_at") or "")
        exp_dt = None
        if exp_raw:
            try:
                exp_dt = _dt.fromisoformat(exp_raw.replace("Z", "+00:00"))
                if exp_dt.tzinfo is None:
                    exp_dt = exp_dt.replace(tzinfo=_IST)
            except Exception:
                exp_dt = None
        expiry_unknown = False
        if token_present and exp_dt is None:
            updated_raw = str(b.get("token_updated_at") or "")
            updated_dt = None
            if updated_raw:
                try:
                    updated_dt = _dt.fromisoformat(updated_raw.replace("Z", "+00:00"))
                    if updated_dt.tzinfo is None:
                        updated_dt = updated_dt.replace(tzinfo=_IST)
                except Exception:
                    updated_dt = None
            if updated_dt is not None:
                exp_dt = updated_dt.replace(hour=3, minute=30, second=0, microsecond=0)
                if exp_dt <= updated_dt:
                    exp_dt += _td(days=1)
                b["token_expires_at"] = exp_dt.isoformat()
            else:
                # Never invent an expiry for a token whose issue time is unknown.
                # The safe assumption is that it may already be expired.
                expiry_unknown = True
        expired = bool(exp_dt and exp_dt <= now)
        if token_present and exp_dt is not None:
            in_live = _is_td(now.date()) and _time(9, 15) <= now.time() <= _time(15, 30)
            if in_live:
                refresh_needed = expired
            else:
                if _is_td(now.date()) and now.time() < _time(9, 15):
                    open_day = now.date()
                else:
                    open_day = _next_td(now.date())
                next_open = _dt.combine(open_day, _time(9, 15), tzinfo=_IST)
                refresh_needed = expired or exp_dt < next_open
            b["token_present"] = True
            b["token_expired"] = expired
            b["token_refresh_needed"] = refresh_needed
            b["token_hours_left"] = round((exp_dt - now).total_seconds() / 3600, 1)
        else:
            b["token_present"] = token_present
            b["token_expired"] = False
            b["token_expiry_unknown"] = bool(token_present and expiry_unknown)
            b["token_refresh_needed"] = bool(token_present and expiry_unknown)
            b["token_hours_left"] = None
    except Exception:
        pass
    return out


def save_settings(patch: dict[str, Any]) -> dict[str, Any]:
    """Deep-merge a patch. Masked/blank secret values are ignored."""
    current = get_settings(redact=False)
    merged = _merge(current, patch or {})
    for role in ("fast", "deep"):
        key = (patch.get("ai") or {}).get(role, {})
        incoming = key.get("api_key")
        if incoming in ("", "••••", None) or (isinstance(incoming, str) and "..." in incoming and len(incoming) < 24):
            merged["ai"][role]["api_key"] = current["ai"][role].get("api_key", "")
    p_incoming = (patch.get("persona") or {}).get("api_key") if isinstance(patch.get("persona"), dict) else None
    if p_incoming in ("", "••••", None) or (isinstance(p_incoming, str) and "..." in p_incoming and len(p_incoming) < 24):
        merged["persona"]["api_key"] = (current.get("persona") or {}).get("api_key", "")
    broker_patch = patch.get("broker") if isinstance(patch.get("broker"), dict) else {}
    current_broker = current.get("broker") or {}
    incoming_token = clean_secret(broker_patch.get("access_token"))
    for f in ("api_key", "api_secret", "access_token"):
        val = broker_patch.get(f)
        cleaned = clean_secret(val)
        masked_placeholder = (
            val is None
            or cleaned == ""
            or (isinstance(val, str) and "..." in val and len(val) < 32)
            or cleaned in {"••••", "****"}
        )
        if masked_placeholder:
            merged["broker"][f] = clean_secret(current_broker.get(f, ""))
        else:
            merged["broker"][f] = cleaned
    if incoming_token and not (isinstance(broker_patch.get("access_token"), str) and "..." in str(broker_patch.get("access_token")) and len(str(broker_patch.get("access_token"))) < 32):
        try:
            from datetime import timedelta as _td
            from backend.market.calendar import IST as _IST
            stamp = datetime.now(_IST)
            exp = stamp.replace(hour=3, minute=30, second=0, microsecond=0)
            if exp <= stamp:
                exp += _td(days=1)
            merged["broker"]["token_updated_at"] = stamp.isoformat()
            merged["broker"]["token_expires_at"] = exp.isoformat()
            merged["broker"]["status"] = "connected"
        except Exception:
            pass
    now = datetime.now().isoformat()
    with _lock, get_db() as conn:
        for key, value in merged.items():
            conn.execute(
                "INSERT INTO settings(key, value, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                (key, json.dumps(value), now),
            )
    return get_settings()


def save_signal(signal: dict[str, Any]) -> int:
    setup = signal.get("setup") or {}
    contract = signal.get("contract") or {}
    now = datetime.now().isoformat()
    engine_mode = str(signal.get("engine_mode") or "sanyam")
    with _lock, get_db() as conn:
        cur = conn.execute(
            """INSERT INTO signals(created_at, action, direction, setup_id, setup_name, timeframe,
               strike, option_type, expiry, confidence, status, ai_verdict, payload, engine_mode)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                now, signal.get("action") or "NO_TRADE", signal.get("direction"),
                setup.get("setup_id"), setup.get("name"), setup.get("timeframe"),
                int(contract["strike"]) if contract.get("strike") else None,
                contract.get("option_type"), contract.get("expiry"),
                int(signal.get("confidence") or 0), "ACTIVE",
                (signal.get("ai") or {}).get("verdict"), json.dumps(signal),
                engine_mode,
            ),
        )
        return int(cur.lastrowid)


def update_signal_ai(signal_id: int, signal: dict[str, Any]) -> None:
    with _lock, get_db() as conn:
        conn.execute(
            "UPDATE signals SET payload=?, ai_verdict=?, confidence=? WHERE id=?",
            (json.dumps(signal), (signal.get("ai") or {}).get("verdict"),
             int(signal.get("confidence") or 0), signal_id),
        )


def list_signals(limit: int = 20, actionable_only: bool = False,
                 engine_mode: str | None = None) -> list[dict[str, Any]]:
    with _lock, get_db() as conn:
        sql = "SELECT * FROM signals"
        where: list[str] = []
        params: list[Any] = []
        if actionable_only:
            where.append("action LIKE 'BUY%'")
        if engine_mode:
            where.append("engine_mode = ?")
            params.append(str(engine_mode))
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(int(limit))
        rows = conn.execute(sql, tuple(params)).fetchall()
    out = []
    for row in rows:
        try:
            payload = json.loads(row["payload"])
        except Exception:
            payload = {}
        payload["id"] = row["id"]
        payload["created_at"] = row["created_at"]
        payload["status"] = row["status"]
        payload.setdefault("engine_mode", row["engine_mode"] if "engine_mode" in row.keys() else "sanyam")
        out.append(payload)
    return out


def get_signal(signal_id: int) -> dict[str, Any] | None:
    with _lock, get_db() as conn:
        row = conn.execute("SELECT * FROM signals WHERE id=?", (signal_id,)).fetchone()
    if not row:
        return None
    payload = json.loads(row["payload"])
    payload["id"] = row["id"]
    payload["status"] = row["status"]
    payload["created_at"] = row["created_at"]
    payload.setdefault("engine_mode", row["engine_mode"] if "engine_mode" in row.keys() else "sanyam")
    return payload


def set_signal_status(signal_id: int, status: str) -> None:
    with _lock, get_db() as conn:
        conn.execute("UPDATE signals SET status=? WHERE id=?", (status, signal_id))


def create_paper_trade(signal: dict[str, Any], entry_price: float) -> dict[str, Any]:
    contract = signal.get("contract") or {}
    target = (contract.get("target") or {}).get("premium")
    sl = (contract.get("stop_loss") or {}).get("premium")
    lots = int(contract.get("lots") or 0)
    qty = int(contract.get("quantity") or 0)
    now = datetime.now().isoformat()
    with _lock, get_db() as conn:
        cur = conn.execute(
            """INSERT INTO paper_trades(signal_id, created_at, entry_time, entry_price, lots, qty,
               sl, target, status, payload) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (signal.get("id"), now, now, entry_price, lots, qty, sl, target, "OPEN", json.dumps(signal)),
        )
        if signal.get("id"):
            conn.execute("UPDATE signals SET status='PAPER_OPEN' WHERE id=?", (signal["id"],))
        new_id = int(cur.lastrowid)
    return get_paper_trade(new_id) or {}


def get_paper_trade(trade_id: int) -> dict[str, Any] | None:
    with _lock, get_db() as conn:
        row = conn.execute("SELECT * FROM paper_trades WHERE id=?", (trade_id,)).fetchone()
    return dict(row) if row else None


def list_paper_trades(limit: int = 50) -> list[dict[str, Any]]:
    with _lock, get_db() as conn:
        rows = conn.execute("SELECT * FROM paper_trades ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def close_paper_trade(trade_id: int, exit_price: float, reason: str) -> dict[str, Any] | None:
    from backend.quant.sizing import round_trip_charges

    trade = get_paper_trade(trade_id)
    if not trade or trade["status"] != "OPEN":
        return trade
    charges = round_trip_charges(float(trade["entry_price"]), exit_price, int(trade["qty"]))["total"]
    pnl = (exit_price - float(trade["entry_price"])) * int(trade["qty"]) - charges
    now = datetime.now().isoformat()
    with _lock, get_db() as conn:
        conn.execute(
            "UPDATE paper_trades SET status=?, exit_time=?, exit_price=?, pnl=?, charges=? WHERE id=?",
            (reason, now, exit_price, round(pnl, 2), charges, trade_id),
        )
        if trade.get("signal_id"):
            conn.execute("UPDATE signals SET status='PAPER_CLOSED' WHERE id=?", (trade["signal_id"],))
    return get_paper_trade(trade_id)


def record_shadow(signal: dict[str, Any]) -> dict[str, Any]:
    contract = signal.get("contract") or {}
    now = datetime.now().isoformat()
    with _lock, get_db() as conn:
        cur = conn.execute(
            """INSERT INTO shadow_trades(signal_id, created_at, setup_id, action, confidence,
               entry_price, sl, target, status, payload) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                signal.get("id"), now, (signal.get("setup") or {}).get("setup_id"),
                signal.get("action"), int(signal.get("confidence") or 0),
                contract.get("premium"), (contract.get("stop_loss") or {}).get("premium"),
                (contract.get("target") or {}).get("premium"), "PENDING", json.dumps(signal),
            ),
        )
        if signal.get("id"):
            conn.execute("UPDATE signals SET status='DISMISSED' WHERE id=?", (signal["id"],))
        return {"id": int(cur.lastrowid), "status": "PENDING"}


def list_shadow_trades(limit: int = 100) -> list[dict[str, Any]]:
    with _lock, get_db() as conn:
        rows = conn.execute("SELECT * FROM shadow_trades ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def resolve_shadow(trade_id: int, exit_price: float, outcome: str) -> None:
    trade = None
    with _lock, get_db() as conn:
        row = conn.execute("SELECT * FROM shadow_trades WHERE id=?", (trade_id,)).fetchone()
        trade = dict(row) if row else None
    if not trade or trade["status"] != "PENDING":
        return
    entry = float(trade.get("entry_price") or 0)
    pnl_pct = ((exit_price - entry) / entry * 100) if entry else 0.0
    with _lock, get_db() as conn:
        conn.execute(
            "UPDATE shadow_trades SET status='RESOLVED', outcome=?, pnl_pct=?, resolved_at=? WHERE id=?",
            (outcome, round(pnl_pct, 2), datetime.now().isoformat(), trade_id),
        )


def paper_pnl_today() -> float:
    """Realized P&L for the live paper account today.

    Prefers the genuine paper broker (pb_positions) and falls back to the legacy
    simple journal only if the broker is unavailable.
    """
    today = date.today().isoformat()
    try:
        from backend.paper.broker import live_broker
        return float(live_broker().realized_today(today))
    except Exception:
        pass
    with _lock, get_db() as conn:
        row = conn.execute(
            "SELECT COALESCE(SUM(pnl),0) AS pnl FROM paper_trades "
            "WHERE status IN ('TARGET','SL','MANUAL','CLOSED') AND substr(exit_time,1,10)=?",
            (today,),
        ).fetchone()
    return round(float(row["pnl"] or 0), 2)


def _today_entries(today: str) -> list[dict[str, Any]]:
    """Every live-paper position opened today, including still-open positions."""
    try:
        from backend.paper.broker import live_broker
        rows = live_broker().positions(open_only=False)
    except Exception:
        return []
    rows = [r for r in rows if str(r.get("entry_ts") or "").startswith(today)]
    rows.sort(key=lambda r: str(r.get("entry_ts") or ""))
    return rows


def _today_closed_trades(today: str) -> list[dict[str, Any]]:
    """Closed live-paper trades for today, oldest first."""
    try:
        from backend.paper.broker import live_broker
        rows = live_broker().trade_history(300, closed_only=True)
    except Exception:
        return []
    rows = [r for r in rows if str(r.get("exit_ts") or "").startswith(today)]
    rows.sort(key=lambda r: str(r.get("exit_ts") or ""))
    return rows


def _loss_streak(trades: list[dict[str, Any]]) -> int:
    streak = 0
    for t in reversed(trades):
        if float(t.get("realized_pnl") or 0) < 0:
            streak += 1
        else:
            break
    return streak


def daily_lock_state(daily_max_loss: float) -> dict[str, Any]:
    """One authoritative intraday lock: loss cap, trade cap, loss streak or manual stop.

    Auto guards can be overridden once per day with an explicit reset. A manual
    "stop for today" is cleared only by that reset, so the user cannot talk
    themselves back into a trade by simply waiting.
    """
    settings = get_settings(redact=False)
    risk = settings.get("risk") or {}
    daily = settings.get("daily") or {}
    pnl = paper_pnl_today()
    today = date.today().isoformat()
    trades = _today_closed_trades(today)
    entries = _today_entries(today)
    max_trades = int(risk.get("max_trades_per_day") or 0)
    max_losses = int(risk.get("max_consecutive_losses") or 0)
    streak = _loss_streak(trades)
    manual = daily.get("manual_lock_date") == today
    auto_reason = None
    if pnl <= -abs(daily_max_loss):
        auto_reason = "daily_loss"
    elif max_trades and len(entries) >= max_trades:
        auto_reason = "max_trades"
    elif max_losses and streak >= max_losses:
        auto_reason = "loss_streak"
    reset_today = daily.get("reset_date") == today
    locked = manual or (bool(auto_reason) and not reset_today)
    reason = "manual" if manual else (auto_reason if locked else None)
    labels = {
        "daily_loss": f"Daily loss cap reached (₹{abs(float(pnl)):,.2f} down).",
        "max_trades": f"Daily trade limit reached ({len(entries)}/{max_trades}).",
        "loss_streak": f"Consecutive-loss guard tripped ({streak} losses in a row).",
        "manual": "You stopped trading for today.",
    }
    return {
        "pnl_today": pnl,
        "locked": locked,
        "auto_locked": bool(auto_reason),
        "reason": reason,
        "reason_label": labels.get(reason),
        "reset_date": daily.get("reset_date"),
        "manual_lock_date": daily.get("manual_lock_date"),
        "manual_locked": manual,
        "daily_max_loss": daily_max_loss,
        "trades_today": len(entries),
        "closed_today": len(trades),
        "max_trades_per_day": max_trades,
        "consecutive_losses": streak,
        "max_consecutive_losses": max_losses,
    }


def lock_daily() -> dict[str, Any]:
    """Manual kill switch: block new entries for the rest of the trading day."""
    settings = get_settings(redact=False)
    settings.setdefault("daily", {})["manual_lock_date"] = date.today().isoformat()
    save_settings({"daily": settings["daily"]})
    return get_settings()


def reset_daily_lock() -> dict[str, Any]:
    settings = get_settings(redact=False)
    daily = settings.setdefault("daily", {})
    daily["reset_date"] = date.today().isoformat()
    daily["manual_lock_date"] = None
    save_settings({"daily": daily})
    return get_settings()


def log_scan_event(event: str, detail: str = "") -> None:
    with _lock, get_db() as conn:
        conn.execute(
            "INSERT INTO scan_events(created_at, event, detail) VALUES(?,?,?)",
            (datetime.now().isoformat(), event, detail),
        )


def get_backtest_cache(key: str, max_age_s: float = 3600) -> dict[str, Any] | None:
    with _lock, get_db() as conn:
        row = conn.execute("SELECT * FROM backtest_cache WHERE key=?", (key,)).fetchone()
    if not row:
        return None
    try:
        created = datetime.fromisoformat(row["created_at"])
        if (datetime.now() - created).total_seconds() > max_age_s:
            return None
        return json.loads(row["payload"])
    except Exception:
        return None


def set_backtest_cache(key: str, payload: dict[str, Any]) -> None:
    with _lock, get_db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO backtest_cache(key, created_at, payload) VALUES(?,?,?)",
            (key, datetime.now().isoformat(), json.dumps(payload)),
        )
