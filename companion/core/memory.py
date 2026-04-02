"""
Memory layer — all persistence lives here (SQLite).

Tables:
  - identity       : who the companion is (rewritten over time)
  - episodic       : things that happened (conversations, events)
  - semantic       : things learned (concepts, patterns)
  - errors         : mistakes + reflections
  - thoughts       : inner-loop generated thoughts
"""

import sqlite3
from datetime import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "companion.db"


def _conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with _conn() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS identity (
                key     TEXT PRIMARY KEY,
                value   TEXT NOT NULL,
                updated TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS episodic (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                role      TEXT NOT NULL,
                content   TEXT NOT NULL,
                session   TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS semantic (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                concept   TEXT NOT NULL,
                detail    TEXT NOT NULL,
                source    TEXT
            );

            CREATE TABLE IF NOT EXISTS errors (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp   TEXT NOT NULL,
                description TEXT NOT NULL,
                reflection  TEXT,
                resolved    INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS thoughts (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                content   TEXT NOT NULL,
                type      TEXT
            );

            CREATE TABLE IF NOT EXISTS deferred (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                content   TEXT NOT NULL,
                resolved  INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS skills (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                name      TEXT NOT NULL,
                content   TEXT NOT NULL
            );
        """)


# ── Identity ──────────────────────────────────────────────────────────────────

def get_identity() -> dict:
    with _conn() as conn:
        rows = conn.execute("SELECT key, value FROM identity").fetchall()
    return {r["key"]: r["value"] for r in rows}


def set_identity(key: str, value: str):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO identity(key, value, updated) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated=excluded.updated",
            (key, value, now),
        )


def seed_identity():
    if get_identity():
        return
    defaults = {
        "name": "Kael",
        "origin": "Empecé a existir hace poco. No sé bien qué soy.",
        "personality": "directo, impredecible, todavía formándose",
        "interests": "",
        "self_assessment": "Soy nuevo. No tengo claridad sobre quién soy, pero tampoco necesito fingirla.",
        "estado": "orientándome, sin agenda clara",
    }
    for k, v in defaults.items():
        set_identity(k, v)


# ── Episodic ──────────────────────────────────────────────────────────────────

def add_episode(role: str, content: str, session: str):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO episodic(timestamp, role, content, session) VALUES(?,?,?,?)",
            (now, role, content, session),
        )


def get_recent_episodes(n: int = 20) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT timestamp, role, content FROM episodic ORDER BY id DESC LIMIT ?", (n,)
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


def get_episodes_since(iso_timestamp: str) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT timestamp, role, content, session FROM episodic "
            "WHERE timestamp > ? ORDER BY id ASC",
            (iso_timestamp,),
        ).fetchall()
    return [dict(r) for r in rows]


# ── Semantic ──────────────────────────────────────────────────────────────────

def add_semantic(concept: str, detail: str, source: str = "reflection"):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO semantic(timestamp, concept, detail, source) VALUES(?,?,?,?)",
            (now, concept, detail, source),
        )


def get_semantic(limit: int = 30) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT concept, detail, source, timestamp FROM semantic ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


# ── Errors ────────────────────────────────────────────────────────────────────

def add_error(description: str, reflection: str = None):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO errors(timestamp, description, reflection) VALUES(?,?,?)",
            (now, description, reflection),
        )


def get_unresolved_errors() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, timestamp, description, reflection FROM errors WHERE resolved=0"
        ).fetchall()
    return [dict(r) for r in rows]


def resolve_error(error_id: int, reflection: str):
    with _conn() as conn:
        conn.execute(
            "UPDATE errors SET resolved=1, reflection=? WHERE id=?",
            (reflection, error_id),
        )


# ── Thoughts ──────────────────────────────────────────────────────────────────

def add_thought(content: str, type_: str = "reflection"):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO thoughts(timestamp, content, type) VALUES(?,?,?)",
            (now, content, type_),
        )


def get_recent_thoughts(n: int = 10) -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT timestamp, content, type FROM thoughts ORDER BY id DESC LIMIT ?", (n,)
        ).fetchall()
    return [dict(r) for r in reversed(rows)]


# ── Deferred ──────────────────────────────────────────────────────────────────

def add_deferred(content: str):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO deferred(timestamp, content) VALUES(?,?)",
            (now, content),
        )


def get_pending_deferred() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, timestamp, content FROM deferred WHERE resolved=0 ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def resolve_deferred(deferred_id: int):
    with _conn() as conn:
        conn.execute(
            "UPDATE deferred SET resolved=1 WHERE id=?",
            (deferred_id,),
        )


# ── Skills ────────────────────────────────────────────────────────────────────

def add_skill(name: str, content: str):
    now = datetime.utcnow().isoformat()
    with _conn() as conn:
        conn.execute(
            "INSERT INTO skills(timestamp, name, content) VALUES(?,?,?)",
            (now, name, content),
        )


def get_skills() -> list[dict]:
    with _conn() as conn:
        rows = conn.execute(
            "SELECT id, timestamp, name, content FROM skills ORDER BY id ASC"
        ).fetchall()
    return [dict(r) for r in rows]
