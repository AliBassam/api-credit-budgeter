from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from .models import UsageSnapshot


SCHEMA = """
CREATE TABLE IF NOT EXISTS snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    captured_at TEXT NOT NULL,
    captured_date TEXT NOT NULL,
    used REAL NOT NULL,
    "limit" REAL NOT NULL,
    units TEXT NOT NULL,
    period_start TEXT NOT NULL,
    period_end TEXT NOT NULL,
    raw_json TEXT NOT NULL,
    UNIQUE(provider, captured_date)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_provider_time ON snapshots(provider, captured_at);

CREATE TABLE IF NOT EXISTS alerts_sent (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    kind TEXT NOT NULL,
    sent_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerts_provider_time ON alerts_sent(provider, sent_at);
"""


class Store:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL;")
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def insert_snapshot(self, snap: UsageSnapshot) -> bool:
        """Insert. Returns True if inserted, False if duplicate for the day."""
        captured_date = snap.captured_at.date().isoformat()
        try:
            self.conn.execute(
                """INSERT INTO snapshots
                   (provider, captured_at, captured_date, used, "limit", units,
                    period_start, period_end, raw_json)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    snap.provider,
                    snap.captured_at.isoformat(),
                    captured_date,
                    float(snap.used),
                    float(snap.limit),
                    snap.units,
                    snap.period_start.isoformat(),
                    snap.period_end.isoformat(),
                    json.dumps(snap.raw, default=str),
                ),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def history(self, provider: str, limit: int = 30) -> list[sqlite3.Row]:
        cur = self.conn.execute(
            """SELECT * FROM snapshots WHERE provider = ?
               ORDER BY captured_at DESC LIMIT ?""",
            (provider, limit),
        )
        return list(cur.fetchall())

    def latest(self, provider: str) -> sqlite3.Row | None:
        cur = self.conn.execute(
            """SELECT * FROM snapshots WHERE provider = ?
               ORDER BY captured_at DESC LIMIT 1""",
            (provider,),
        )
        return cur.fetchone()

    def providers(self) -> list[str]:
        cur = self.conn.execute("SELECT DISTINCT provider FROM snapshots ORDER BY provider")
        return [r[0] for r in cur.fetchall()]

    def in_period(self, provider: str, period_start: datetime) -> list[sqlite3.Row]:
        cur = self.conn.execute(
            """SELECT * FROM snapshots WHERE provider = ? AND captured_at >= ?
               ORDER BY captured_at ASC""",
            (provider, period_start.isoformat()),
        )
        return list(cur.fetchall())

    def record_alert(self, provider: str, kind: str) -> None:
        self.conn.execute(
            "INSERT INTO alerts_sent (provider, kind, sent_at) VALUES (?, ?, ?)",
            (provider, kind, datetime.now(timezone.utc).isoformat()),
        )
        self.conn.commit()

    def last_alert(self, provider: str, kind: str) -> datetime | None:
        cur = self.conn.execute(
            """SELECT sent_at FROM alerts_sent WHERE provider = ? AND kind = ?
               ORDER BY sent_at DESC LIMIT 1""",
            (provider, kind),
        )
        row = cur.fetchone()
        if not row:
            return None
        return datetime.fromisoformat(row[0])
