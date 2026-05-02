"""Persistent memory backed by SQLite.

Three stores:
  - short_term  : current working context (capped at ~2000 chars)
  - user_profile: facts about the user (capped at ~1400 chars)
  - sessions    : full-text-searchable session log
  - kv          : arbitrary key-value store for skills
"""
from __future__ import annotations

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .config import LEMON_DIR

DB_PATH = LEMON_DIR / "memory.db"

SHORT_TERM_LIMIT = 2000
USER_PROFILE_LIMIT = 1400


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS memory (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS sessions USING fts5(
                session_id,
                role,
                content,
                created_at UNINDEXED
            );

            CREATE TABLE IF NOT EXISTS kv (
                namespace TEXT NOT NULL,
                key       TEXT NOT NULL,
                value     TEXT NOT NULL,
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (namespace, key)
            );
        """)


@contextmanager
def _db():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# ── Short-term memory ──────────────────────────────────────────────────────

def get_short_term() -> str:
    with _db() as conn:
        row = conn.execute(
            "SELECT value FROM memory WHERE key = 'short_term'"
        ).fetchone()
        return row["value"] if row else ""


def set_short_term(text: str) -> None:
    text = text[-SHORT_TERM_LIMIT:]  # keep tail (most recent)
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO memory (key, value, updated_at) VALUES (?, ?, ?)",
            ("short_term", text, int(time.time())),
        )


def append_short_term(text: str) -> None:
    current = get_short_term()
    combined = (current + "\n" + text).strip()
    set_short_term(combined)


# ── User profile ───────────────────────────────────────────────────────────

def get_user_profile() -> str:
    with _db() as conn:
        row = conn.execute(
            "SELECT value FROM memory WHERE key = 'user_profile'"
        ).fetchone()
        return row["value"] if row else ""


def set_user_profile(text: str) -> None:
    text = text[-USER_PROFILE_LIMIT:]
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO memory (key, value, updated_at) VALUES (?, ?, ?)",
            ("user_profile", text, int(time.time())),
        )


# ── Session log ────────────────────────────────────────────────────────────

def log_message(session_id: str, role: str, content: str) -> None:
    with _db() as conn:
        conn.execute(
            "INSERT INTO sessions (session_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (session_id, role, content, int(time.time())),
        )


def search_sessions(query: str, limit: int = 10) -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT session_id, role, content, created_at FROM sessions "
            "WHERE sessions MATCH ? ORDER BY rank LIMIT ?",
            (query, limit),
        ).fetchall()
        return [dict(r) for r in rows]


# ── KV store for skills ────────────────────────────────────────────────────

def kv_set(namespace: str, key: str, value: Any) -> None:
    with _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO kv (namespace, key, value, updated_at) VALUES (?, ?, ?, ?)",
            (namespace, key, json.dumps(value, ensure_ascii=False), int(time.time())),
        )


def kv_get(namespace: str, key: str, default: Any = None) -> Any:
    with _db() as conn:
        row = conn.execute(
            "SELECT value FROM kv WHERE namespace = ? AND key = ?",
            (namespace, key),
        ).fetchone()
        if row:
            return json.loads(row["value"])
        return default


def kv_delete(namespace: str, key: str) -> None:
    with _db() as conn:
        conn.execute(
            "DELETE FROM kv WHERE namespace = ? AND key = ?",
            (namespace, key),
        )


def kv_list(namespace: str) -> dict[str, Any]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT key, value FROM kv WHERE namespace = ?",
            (namespace,),
        ).fetchall()
        return {r["key"]: json.loads(r["value"]) for r in rows}
