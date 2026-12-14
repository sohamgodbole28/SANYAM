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


if __name__ == "__main__":
    unittest.main()
