from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any


class ShopDatabase:
    def __init__(self, path: Path, sql_path: Path):
        self.path = Path(path)
        self.sql_path = Path(sql_path)

    def initialize(self, reset: bool = False) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if reset and self.path.exists():
            self.path.unlink()
        new_database = not self.path.exists()
        conn = sqlite3.connect(self.path)
        try:
            if new_database:
                conn.executescript(self.sql_path.read_text(encoding="utf-8"))
            conn.execute("""CREATE TABLE IF NOT EXISTS refund_confirmations (
                token_hash TEXT PRIMARY KEY, email TEXT NOT NULL, order_id TEXT NOT NULL,
                amount INTEGER NOT NULL, expires_at TEXT NOT NULL, used_at TEXT
            )""")
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def connect(self):
        self.initialize()
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    @staticmethod
    def as_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
        return dict(row) if row is not None else None

