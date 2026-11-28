"""SQLite persistence for plans, sessions, turns, scores and weaknesses (mixed into SQLiteStore)."""

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AppStoreMixin:
    """Requires `self.connection()` context manager yielding a sqlite3 connection."""

    # ---- plans ----

    @staticmethod
    def _plan(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        return {
            "id": d["id"], "user_id": d["user_id"], "company": d["target_company"], "role": d["target_role"],
            "rounds": json.loads(d["rounds_json"]), "interview_date": d["interview_date"], "persona": d["persona"],
            "culture": d["culture_profile"], "plan": json.loads(d["plan_json"]),
            "session_config": json.loads(d["session_config_json"]), "created_at": d["created_at"],
        }

    def save_plan(self, user_id, *, company, role, rounds, interview_date, persona, culture, plan, session_config):
        plan_id = f"pln_{uuid.uuid4().hex[:10]}"
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO plans (id, user_id, target_company, target_role, rounds_json, interview_date, persona, "
                "culture_profile, plan_json, session_config_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (plan_id, user_id, company, role, json.dumps(rounds), interview_date, persona, culture,
                 json.dumps(plan), json.dumps(session_config), _utc_now()),
            )
            return self._plan(conn.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone())

    def get_latest_plan(self, user_id):
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM plans WHERE user_id=? ORDER BY created_at DESC, rowid DESC LIMIT 1", (user_id,)
            ).fetchone()
            return self._plan(row) if row else None

    def get_plan(self, plan_id):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM plans WHERE id=?", (plan_id,)).fetchone()
            return self._plan(row) if row else None

    # ---- sessions & turns ----

    @staticmethod
    def _session(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        return {
            "id": d["id"], "user_id": d["user_id"], "plan_id": d["plan_id"], "company": d["company"],
            "role": d["role"], "persona": d["persona"], "status": d["status"],
            "difficulty": d["current_difficulty"], "state": json.loads(d["config_json"]),
            "started_at": d["started_at"], "ended_at": d["ended_at"],
        }

    def create_session(self, user_id, *, plan_id, company, role, persona, difficulty, state):
        sid = f"ses_{uuid.uuid4().hex[:10]}"
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO sessions (id, user_id, plan_id, company, role, persona, status, current_difficulty, "
                "config_json, started_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (sid, user_id, plan_id, company, role, persona, "active", difficulty, json.dumps(state), _utc_now()),
            )
            return self._session(conn.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone())

    def get_session(self, session_id):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
            return self._session(row) if row else None

    def update_session(self, session_id, *, state=None, difficulty=None, status=None):
        sets: List[str] = []
        vals: List[Any] = []
        if state is not None:
            sets.append("config_json=?")
            vals.append(json.dumps(state))
        if difficulty is not None:
            sets.append("current_difficulty=?")
            vals.append(difficulty)
        if status is not None:
            sets.append("status=?")
            vals.append(status)
            if status == "ended":
                sets.append("ended_at=?")
                vals.append(_utc_now())
        if sets:
            with self.connection() as conn:
                conn.execute(f"UPDATE sessions SET {', '.join(sets)} WHERE id=?", (*vals, session_id))
        return self.get_session(session_id)

    def list_sessions(self, user_id):
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM sessions WHERE user_id=? ORDER BY started_at DESC, rowid DESC", (user_id,)
            ).fetchall()
            return [self._session(r) for r in rows]

    def add_turn(self, session_id, *, turn_index, round_type, difficulty, question, answer, duration_sec,
                 telemetry, evaluation, score):
        tid = f"trn_{uuid.uuid4().hex[:10]}"
        with self.connection() as conn:
            conn.execute(
                "INSERT INTO turns (id, session_id, turn_index, round_type, difficulty, question, answer_transcript, "
                "duration_sec, telemetry_json, evaluation_json, score, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                (tid, session_id, turn_index, round_type, difficulty, question, answer, duration_sec,
                 json.dumps(telemetry), json.dumps(evaluation), score, _utc_now()),
            )
        return self.list_turns(session_id)[-1]

    def list_turns(self, session_id):
        with self.connection() as conn:
            rows = conn.execute(
                "SELECT * FROM turns WHERE session_id=? ORDER BY turn_index, rowid", (session_id,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            out.append({
                "id": d["id"], "turn_index": d["turn_index"], "round_type": d["round_type"],
                "difficulty": d["difficulty"], "question": d["question"], "answer": d["answer_transcript"],
                "duration_sec": d["duration_sec"], "telemetry": json.loads(d["telemetry_json"]),
                "evaluation": json.loads(d["evaluation_json"]), "score": d["score"], "created_at": d["created_at"],
            })
        return out

    # ---- scores ----

    @staticmethod
    def _scores(row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        return {
            "session_id": d["session_id"], "technical": d["technical"], "communication": d["communication"],
            "confidence": d["confidence"], "behavioral": d["behavioral"], "irs": d["irs"],
            "breakdown": json.loads(d["breakdown_json"]), "report": json.loads(d["report_json"]),
            "created_at": d["created_at"],
        }

    def save_scores(self, session_id, *, technical, communication, confidence, behavioral, irs, breakdown, report):
        with self.connection() as conn:
            conn.execute("DELETE FROM scores WHERE session_id=?", (session_id,))
            conn.execute(
                "INSERT INTO scores (id, session_id, technical, communication, confidence, behavioral, irs, "
                "breakdown_json, report_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (f"scr_{uuid.uuid4().hex[:10]}", session_id, technical, communication, confidence, behavioral, irs,
                 json.dumps(breakdown), json.dumps(report), _utc_now()),
            )
            return self._scores(conn.execute("SELECT * FROM scores WHERE session_id=?", (session_id,)).fetchone())

    def get_scores(self, session_id):
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM scores WHERE session_id=?", (session_id,)).fetchone()
            return self._scores(row) if row else None

    # ---- weaknesses ----

    def upsert_weakness(self, user_id, tag, category, details):
        now = _utc_now()
        with self.connection() as conn:
            cur = conn.execute(
                "UPDATE weaknesses SET occurrence_count=occurrence_count+1, last_seen_at=?, details_json=? "
                "WHERE user_id=? AND tag=?",
                (now, json.dumps(details), user_id, tag),
            )
            if cur.rowcount == 0:
                conn.execute(
                    "INSERT INTO weaknesses (id, user_id, tag, category, occurrence_count, last_seen_at, details_json) "
                    "VALUES (?,?,?,?,1,?,?)",
                    (f"wk_{uuid.uuid4().hex[:10]}", user_id, tag, category, now, json.dumps(details)),
                )

    def list_weaknesses(self, user_id, limit=None):
        sql = "SELECT * FROM weaknesses WHERE user_id=? ORDER BY occurrence_count DESC, last_seen_at DESC, rowid DESC"
        params: List[Any] = [user_id]
        if limit:
            sql += " LIMIT ?"
            params.append(limit)
        with self.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            {"tag": r["tag"], "category": r["category"], "count": r["occurrence_count"],
             "last_seen_at": r["last_seen_at"], "details": json.loads(r["details_json"])}
            for r in rows
        ]
