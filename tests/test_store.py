"""Database connection lifecycle: every short-lived connection must close."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import backend.store as store


class GetDbLifecycleTest(unittest.TestCase):
    def test_connection_is_closed_after_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(store, "DB_PATH", Path(tmp) / "test.db"):
                with store.get_db() as conn:
                    conn.execute("CREATE TABLE t (a INTEGER)")
                    conn.execute("INSERT INTO t VALUES (1)")
                with self.assertRaises(sqlite3.ProgrammingError):
                    conn.execute("SELECT * FROM t")

    def test_write_is_committed(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(store, "DB_PATH", Path(tmp) / "test.db"):
                with store.get_db() as conn:
                    conn.execute("CREATE TABLE t (a INTEGER)")
                with store.get_db() as conn:
                    conn.execute("INSERT INTO t VALUES (7)")
                with store.get_db() as conn:
                    row = conn.execute("SELECT a FROM t").fetchone()
                self.assertEqual(row["a"], 7)


class SettingsMigrationTest(unittest.TestCase):
    def test_one_time_migration_updates_defaults_and_preserves_secrets_and_state(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "legacy.db"
            with patch.object(store, "DB_PATH", db_path):
                with store.get_db() as conn:
                    conn.execute(
                        "CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)"
                    )
                    legacy = {
                        "risk": {"capital": 100000, "budget": 100000, "profile_id": "", "scalp_target_points": 10, "trail_pct": 0, "mode": "paper"},
                        "paper": {"mode": "manual", "starting_cash": 100000},
                        "ui": {"auto_scan": "5m"},
                        "ai": {
                            "enabled": True,
                            "fast": {"provider": "openai", "model": "gpt-4o-mini", "api_key": "fast-secret"},
                            "deep": {"provider": "openai", "model": "gpt-4o", "api_key": "deep-secret"},
                        },
                        "persona": {"enabled": False, "model": "gpt-4o-mini", "api_key": "persona-secret"},
                        "broker": {
                            "provider": "none", "api_key": "up-key", "api_secret": "up-secret",
                            "access_token": "up-token", "status": "connected",
                            "redirect_uri": "http://localhost:8010/api/broker/upstox/callback",
                        },
                        "daily": {"manual_lock_date": "2026-12-18"},
                    }
                    for k, v in legacy.items():
                        conn.execute("INSERT INTO settings(key,value,updated_at) VALUES(?,?,?)", (k, json.dumps(v), "2026-12-01T00:00:00"))

                store.ensure_db()
                live = store.get_settings(redact=False)
                risk = live["risk"]
                self.assertEqual(risk["capital"], 20000)
                self.assertEqual(risk["budget"], 20000)
                self.assertEqual(risk["profile_id"], "pb_50_25_balanced")
                self.assertEqual(risk["scalp_target_points"], 50)
                self.assertEqual(risk["scalp_sl_points"], 25)
                self.assertEqual(risk["trail_pct"], 15)
                self.assertEqual(risk["breakeven_trigger_pct"], 12)
                self.assertEqual(risk["breakeven_lock_pct"], 2)
                self.assertEqual(live["paper"]["mode"], "autonomous")
                self.assertEqual(live["paper"]["starting_cash"], 20000)
                self.assertEqual(live["ui"]["auto_scan"], "2m")
                self.assertEqual(live["ai"]["fast"]["provider"], "openai_compatible")
                self.assertEqual(live["ai"]["fast"]["model"], "deepseek-v4.1-flash")
                self.assertEqual(live["ai"]["fast"]["api_key"], "fast-secret")
                self.assertEqual(live["ai"]["deep"]["api_key"], "deep-secret")
                self.assertTrue(live["persona"]["enabled"])
                self.assertEqual(live["persona"]["provider"], "openai_compatible")
                self.assertEqual(live["persona"]["interval_seconds"], 60)
                self.assertEqual(live["persona"]["api_key"], "persona-secret")
                self.assertEqual(live["broker"]["provider"], "upstox")
                self.assertEqual(live["broker"]["redirect_uri"], "http://localhost:8011/api/broker/upstox/callback")
                self.assertEqual(live["broker"]["api_key"], "up-key")
                self.assertEqual(live["broker"]["api_secret"], "up-secret")
                self.assertEqual(live["broker"]["access_token"], "up-token")
                self.assertEqual(live["broker"]["status"], "connected")
                self.assertEqual(live["daily"]["manual_lock_date"], "2026-12-18")

                # Marker prevents the migration from running again after user edits.
                with store.get_db() as conn:
                    marker = conn.execute("SELECT value FROM app_meta WHERE key='settings_defaults_version'").fetchone()
                    self.assertEqual(int(marker["value"]), store.SETTINGS_DEFAULTS_VERSION)
                    old = json.loads(conn.execute("SELECT value FROM settings WHERE key='risk'").fetchone()["value"])
                    old["capital"] = 55555
                    conn.execute("UPDATE settings SET value=? WHERE key='risk'", (json.dumps(old),))
                store.ensure_db()
                after = store.get_settings(redact=False)
                self.assertEqual(after["risk"]["capital"], 55555)

    def test_lux_defaults_migration_updates_old_thresholds_once(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "lux.db"
            with patch.object(store, "DB_PATH", db_path):
                with store.get_db() as conn:
                    conn.execute("CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
                    conn.execute("CREATE TABLE app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL)")
                    conn.execute(
                        "INSERT INTO app_meta(key,value,updated_at) VALUES('settings_defaults_version','2','2026-12-26')"
                    )
                    engine = {
                        "mode": "luxalgo",
                        "luxalgo": {
                            "min_confidence": 70.0,
                            "min_confluence_checks": 3,
                            "ob_atr_min": 0.4,  # custom value must be preserved
                        },
                    }
                    conn.execute(
                        "INSERT INTO settings(key,value,updated_at) VALUES('engine',?,'2026-12-26')",
                        (json.dumps(engine),),
                    )
                store.ensure_db()
                lux = store.get_settings(redact=False)["engine"]["luxalgo"]
                self.assertEqual(lux["min_confidence"], 60.0)
                self.assertEqual(lux["min_confluence_checks"], 2)
                self.assertEqual(lux["ob_atr_min"], 0.4)
                # User customization after migration is never overwritten again.
                with store.get_db() as conn:
                    row = conn.execute("SELECT value FROM settings WHERE key='engine'").fetchone()
                    eng = json.loads(row["value"])
                    eng["luxalgo"]["min_confidence"] = 66.0
                    conn.execute("UPDATE settings SET value=? WHERE key='engine'", (json.dumps(eng),))
                store.ensure_db()
                self.assertEqual(store.get_settings(redact=False)["engine"]["luxalgo"]["min_confidence"], 66.0)

    def test_fresh_db_gets_current_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(store, "DB_PATH", Path(tmp) / "fresh.db"):
                store.ensure_db()
                live = store.get_settings(redact=False)
                self.assertEqual(live["risk"]["capital"], 20000)
                self.assertEqual(live["risk"]["profile_id"], "pb_50_25_balanced")
                self.assertEqual(live["paper"]["mode"], "autonomous")
                self.assertEqual(live["ui"]["auto_scan"], "2m")
                self.assertEqual(live["ai"]["fast"]["model"], "deepseek-v4.1-flash")


if __name__ == "__main__":
    unittest.main()
