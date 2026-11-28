"""SQLite implementation of the Store interface."""

import sqlite3
import uuid
from contextlib import contextmanager
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from providers.base import Store
from providers.store_app import AppStoreMixin


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    auth_provider TEXT NOT NULL DEFAULT 'demo',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS profiles (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT 'resume_pdf',
    raw_text TEXT NOT NULL DEFAULT '',
    parsed_json TEXT NOT NULL DEFAULT '{}',
    flagged_skills_json TEXT NOT NULL DEFAULT '[]',
    baseline_score REAL,
    baseline_feedback_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    target_company TEXT NOT NULL,
    target_role TEXT NOT NULL,
    rounds_json TEXT NOT NULL DEFAULT '[]',
    interview_date TEXT,
    persona TEXT NOT NULL,
    culture_profile TEXT NOT NULL,
    plan_json TEXT NOT NULL DEFAULT '{}',
    session_config_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    plan_id TEXT,
    company TEXT NOT NULL,
    role TEXT NOT NULL,
    persona TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    current_difficulty TEXT NOT NULL DEFAULT 'Medium',
    config_json TEXT NOT NULL DEFAULT '{}',
    started_at TEXT NOT NULL,
    ended_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
    FOREIGN KEY (plan_id) REFERENCES plans (id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS turns (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    turn_index INTEGER NOT NULL,
    round_type TEXT NOT NULL DEFAULT 'Technical',
    difficulty TEXT NOT NULL,
    question TEXT NOT NULL,
    answer_transcript TEXT NOT NULL DEFAULT '',
    duration_sec REAL NOT NULL DEFAULT 0.0,
    telemetry_json TEXT NOT NULL DEFAULT '{}',
    evaluation_json TEXT NOT NULL DEFAULT '{}',
    score REAL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS scores (
    id TEXT PRIMARY KEY,
    session_id TEXT UNIQUE NOT NULL,
    technical REAL NOT NULL DEFAULT 0.0,
    communication REAL NOT NULL DEFAULT 0.0,
    confidence REAL NOT NULL DEFAULT 0.0,
    behavioral REAL NOT NULL DEFAULT 0.0,
    irs REAL NOT NULL DEFAULT 0.0,
    breakdown_json TEXT NOT NULL DEFAULT '{}',
    report_json TEXT NOT NULL DEFAULT '{}',
    pdf_path TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id) REFERENCES sessions (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS weaknesses (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    tag TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'technical',
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    last_seen_at TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    UNIQUE (user_id, tag),
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);
"""


class SQLiteStore(AppStoreMixin, Store):
    """Single-file SQLite store with JSON columns for prototype state."""

    provider_name = "sqlite"

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)

    def list_tables(self) -> List[str]:
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            return [row["name"] for row in rows]

    def health_check(self) -> bool:
        with self.connection() as conn:
            row = conn.execute("SELECT 1 AS ok").fetchone()
            return bool(row and row["ok"] == 1)

    def get_or_create_demo_user(self, email: str, name: str) -> Dict[str, Any]:
        with self.connection() as conn:
            existing = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if existing:
                return dict(existing)

            user_id = f"usr_{uuid.uuid4().hex[:10]}"
            created_at = _utc_now()
            conn.execute(
                "INSERT INTO users (id, email, name, auth_provider, created_at) VALUES (?, ?, ?, ?, ?)",
                (user_id, email, name, "demo", created_at),
            )
            created = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(created)

    def get_user(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return dict(row) if row else None

    @staticmethod
    def _decode_profile(row: sqlite3.Row) -> Dict[str, Any]:
        data = dict(row)
        return {
            "id": data["id"],
            "user_id": data["user_id"],
            "source_type": data["source_type"],
            "parsed": json.loads(data["parsed_json"]),
            "skill_check": json.loads(data["flagged_skills_json"]),
            "baseline_score": data["baseline_score"],
            "baseline_feedback": json.loads(data["baseline_feedback_json"]),
            "created_at": data["created_at"],
            "updated_at": data["updated_at"],
        }

    def save_profile(
        self,
        user_id: str,
        *,
        source_type: str,
        raw_text: str,
        parsed: Dict[str, Any],
        skill_check: Dict[str, Any],
    ) -> Dict[str, Any]:
        now = _utc_now()
        with self.connection() as conn:
            existing = conn.execute("SELECT id, created_at FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
            values = (source_type, raw_text, json.dumps(parsed), json.dumps(skill_check), now)
            if existing:
                conn.execute(
                    "UPDATE profiles SET source_type=?, raw_text=?, parsed_json=?, flagged_skills_json=?, "
                    "baseline_score=NULL, baseline_feedback_json='{}', updated_at=? WHERE id=?",
                    (*values, existing["id"]),
                )
                profile_id = existing["id"]
            else:
                profile_id = f"prf_{uuid.uuid4().hex[:10]}"
                conn.execute(
                    "INSERT INTO profiles (id, user_id, source_type, raw_text, parsed_json, flagged_skills_json, "
                    "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (profile_id, user_id, source_type, raw_text, json.dumps(parsed), json.dumps(skill_check), now, now),
                )
            row = conn.execute("SELECT * FROM profiles WHERE id = ?", (profile_id,)).fetchone()
            return self._decode_profile(row)

    def get_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
            return self._decode_profile(row) if row else None

    def save_baseline(self, user_id: str, score: float, feedback: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            cur = conn.execute(
                "UPDATE profiles SET baseline_score=?, baseline_feedback_json=?, updated_at=? WHERE user_id=?",
                (score, json.dumps(feedback), _utc_now(), user_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM profiles WHERE user_id = ?", (user_id,)).fetchone()
            return self._decode_profile(row)
