from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
  id TEXT PRIMARY KEY,
  campaign TEXT NOT NULL,
  title TEXT,
  path TEXT NOT NULL,
  url TEXT,
  duration REAL,
  width INTEGER,
  height INTEGER,
  fps REAL,
  has_audio INTEGER,
  created_at TEXT,
  meta TEXT
);

CREATE TABLE IF NOT EXISTS transcripts (
  source_id TEXT PRIMARY KEY,
  path TEXT NOT NULL,
  language TEXT,
  text TEXT,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS candidates (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id TEXT NOT NULL,
  start REAL NOT NULL,
  end REAL NOT NULL,
  score REAL,
  hook TEXT,
  why TEXT,
  title TEXT,
  self_contained INTEGER DEFAULT 1,
  layout TEXT,
  curation_prompt TEXT,
  score_breakdown TEXT,
  risk_flags TEXT,
  status TEXT DEFAULT 'new',
  created_at TEXT,
  UNIQUE(source_id, start, end)
);

CREATE TABLE IF NOT EXISTS clips (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  candidate_id INTEGER UNIQUE,
  source_id TEXT NOT NULL,
  path TEXT NOT NULL,
  srt_path TEXT,
  ass_path TEXT,
  thumb_path TEXT,
  duration REAL,
  hook TEXT,
  title TEXT,
  description TEXT,
  hashtags TEXT,
  transcript_text TEXT,
  status TEXT DEFAULT 'draft',
  qc TEXT,
  packaging TEXT,
  motion_path TEXT,
  motion_project TEXT,
  style_label TEXT,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS posts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clip_id INTEGER NOT NULL,
  platform TEXT NOT NULL,
  account TEXT,
  platform_id TEXT,
  url TEXT,
  status TEXT,
  error TEXT,
  published_at TEXT,
  meta TEXT,
  UNIQUE(clip_id, platform)
);

CREATE TABLE IF NOT EXISTS metrics (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL,
  ts TEXT NOT NULL,
  views INTEGER DEFAULT 0,
  likes INTEGER DEFAULT 0,
  comments INTEGER DEFAULT 0,
  shares INTEGER DEFAULT 0,
  avg_view_pct REAL,
  avg_view_duration REAL,
  follows INTEGER DEFAULT 0,
  reach INTEGER DEFAULT 0,
  saves INTEGER DEFAULT 0,
  UNIQUE(post_id, ts)
);

CREATE TABLE IF NOT EXISTS clip_features (
  clip_id INTEGER PRIMARY KEY,
  features TEXT,
  created_at TEXT
);

CREATE TABLE IF NOT EXISTS submissions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL,
  campaign TEXT NOT NULL,
  submitted_at TEXT,
  status TEXT DEFAULT 'submitted',
  notes TEXT,
  UNIQUE(post_id)
);

CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT NOT NULL,
  kind TEXT NOT NULL,
  payload TEXT
);

CREATE TABLE IF NOT EXISTS replies (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  post_id INTEGER NOT NULL,
  comment_id TEXT NOT NULL,
  text TEXT,
  status TEXT DEFAULT 'sent',
  created_at TEXT,
  UNIQUE(comment_id)
);

CREATE TABLE IF NOT EXISTS publish_queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  clip_id INTEGER NOT NULL,
  platform TEXT NOT NULL,
  scheduled_for TEXT NOT NULL,
  status TEXT DEFAULT 'pending',
  attempts INTEGER DEFAULT 0,
  last_error TEXT,
  created_at TEXT,
  updated_at TEXT,
  UNIQUE(clip_id, platform)
);
"""


class Database:
    def __init__(self, path: Path | None = None):
        self.path = path or settings.db_path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)
        self._migrate()
        self.conn.commit()

    def _migrate(self) -> None:
        """Add columns introduced after the first release."""

        def columns(table: str) -> set[str]:
            return {row[1] for row in self.conn.execute(f"PRAGMA table_info({table})")}

        additions = {
            "candidates": {
                "layout": "TEXT",
                "curation_prompt": "TEXT",
                "score_breakdown": "TEXT",
                "risk_flags": "TEXT",
            },
            "clips": {
                "packaging": "TEXT",
                "motion_path": "TEXT",
                "motion_project": "TEXT",
                "style_label": "TEXT",
            },
            "metrics": {
                "avg_view_pct": "REAL",
                "avg_view_duration": "REAL",
                "follows": "INTEGER DEFAULT 0",
                "reach": "INTEGER DEFAULT 0",
                "saves": "INTEGER DEFAULT 0",
            },
        }
        for table, cols in additions.items():
            existing = columns(table)
            for name, kind in cols.items():
                if name not in existing:
                    self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")

    def execute(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
        cur = self.conn.execute(sql, tuple(params))
        self.conn.commit()
        return cur

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        return list(self.conn.execute(sql, tuple(params)).fetchall())

    def one(self, sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
        return self.conn.execute(sql, tuple(params)).fetchone()

    def insert(self, table: str, data: dict) -> int:
        cols = ", ".join(data)
        marks = ", ".join("?" for _ in data)
        cur = self.conn.execute(
            f"INSERT INTO {table} ({cols}) VALUES ({marks})", tuple(data.values())
        )
        self.conn.commit()
        return int(cur.lastrowid)

    @contextmanager
    def tx(self):
        try:
            yield self.conn
            self.conn.commit()
        except Exception:
            self.conn.rollback()
            raise


_db: Database | None = None


def db() -> Database:
    global _db
    if _db is None:
        _db = Database()
    return _db
