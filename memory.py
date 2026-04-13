import os
import sqlite3
import datetime
import requests
import json
from config import CONFIG

# ─────────────────────────────────────────────
# DB INIT
# ─────────────────────────────────────────────

def init_db():
    db_path = CONFIG["memory"]["db_path"]
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT,
            mode        TEXT,
            created_at  TEXT,
            last_active TEXT
        );

        CREATE TABLE IF NOT EXISTS messages (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  INTEGER,
            role        TEXT,
            content     TEXT,
            timestamp   TEXT,
            FOREIGN KEY(session_id) REFERENCES sessions(id)
        );

        CREATE TABLE IF NOT EXISTS summaries (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id  INTEGER UNIQUE,
            summary     TEXT,
            up_to_msg   INTEGER,
            created_at  TEXT,
            FOREIGN KEY(session_id) REFERENCES sessions(id)
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts
            USING fts5(content, session_name, role, timestamp, msg_id UNINDEXED);
    """)
    conn.commit()
    return conn

# ─────────────────────────────────────────────
# SESSIONS
# ─────────────────────────────────────────────

def new_session(conn, name, mode):
    now = datetime.datetime.now().isoformat()
    c = conn.cursor()
    c.execute(
        "INSERT INTO sessions (name, mode, created_at, last_active) VALUES (?,?,?,?)",
        (name, mode, now, now)
    )
    conn.commit()
    return c.lastrowid

def get_session_by_id(conn, session_id):
    c = conn.cursor()
    c.execute("SELECT id, name, mode FROM sessions WHERE id=?", (session_id,))
    return c.fetchone()

def list_sessions(conn):
    c = conn.cursor()
    c.execute(
        "SELECT id, name, mode, last_active FROM sessions ORDER BY last_active DESC LIMIT 20"
    )
    return c.fetchall()

def delete_session(conn, session_id):
    c = conn.cursor()
    # Remove FTS entries for this session's messages
    c.execute(
        "SELECT id FROM messages WHERE session_id=?", (session_id,)
    )
    msg_ids = [str(r[0]) for r in c.fetchall()]
    if msg_ids:
        placeholders = ",".join(msg_ids)
        c.execute(
            f"DELETE FROM messages_fts WHERE msg_id IN ({placeholders})"
        )
    c.execute("DELETE FROM messages WHERE session_id=?", (session_id,))
    c.execute("DELETE FROM summaries WHERE session_id=?", (session_id,))
    c.execute("DELETE FROM sessions WHERE id=?", (session_id,))
    conn.commit()

def delete_all_sessions(conn):
    c = conn.cursor()
    c.execute("DELETE FROM messages_fts")
    c.execute("DELETE FROM messages")
    c.execute("DELETE FROM summaries")
    c.execute("DELETE FROM sessions")
    conn.commit()

# ─────────────────────────────────────────────
# MESSAGES
# ─────────────────────────────────────────────

def save_message(conn, session_id, role, content):
    now = datetime.datetime.now().isoformat()
    c = conn.cursor()
    c.execute(
        "INSERT INTO messages (session_id, role, content, timestamp) VALUES (?,?,?,?)",
        (session_id, role, content, now)
    )
    msg_id = c.lastrowid
    c.execute("UPDATE sessions SET last_active=? WHERE id=?", (now, session_id))

    # Get session name for FTS
    c.execute("SELECT name FROM sessions WHERE id=?", (session_id,))
    row = c.fetchone()
    session_name = row[0] if row else ""

    # Index in FTS
    c.execute(
        "INSERT INTO messages_fts (content, session_name, role, timestamp, msg_id) VALUES (?,?,?,?,?)",
        (content, session_name, role, now, msg_id)
    )
    conn.commit()

def load_session_messages(conn, session_id, limit=40):
    c = conn.cursor()
    c.execute(
        "SELECT role, content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?",
        (session_id, limit)
    )
    rows = c.fetchall()
    rows.reverse()
    return [{"role": r, "content": ct} for r, ct in rows]

def count_session_messages(conn, session_id):
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM messages WHERE session_id=?", (session_id,))
    return c.fetchone()[0]

# ─────────────────────────────────────────────
# SEARCH (FTS + keyword fallback)
# ─────────────────────────────────────────────

def search_messages(conn, query, limit=10):
    c = conn.cursor()

    # Try FTS first
    try:
        c.execute(
            """
            SELECT s.name, m.role, m.content, m.timestamp
            FROM messages_fts f
            JOIN messages m ON m.id = f.msg_id
            JOIN sessions s ON m.session_id = s.id
            WHERE messages_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (query, limit)
        )
        results = c.fetchall()
        if results:
            return results, "fts"
    except Exception:
        pass

    # Fallback: LIKE keyword
    c.execute(
        """
        SELECT s.name, m.role, m.content, m.timestamp
        FROM messages m
        JOIN sessions s ON m.session_id = s.id
        WHERE m.content LIKE ?
        ORDER BY m.timestamp DESC
        LIMIT ?
        """,
        (f"%{query}%", limit)
    )
    return c.fetchall(), "keyword"

# ─────────────────────────────────────────────
# ROLLING SUMMARIZATION (via Groq)
# ─────────────────────────────────────────────

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

def _call_groq_summary(text):
    """Call Groq to summarize a block of conversation."""
    api_key = CONFIG["api_keys"]["groq"]
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": CONFIG["models"]["online"],
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a concise summarizer. "
                    "Summarize the following conversation excerpt into 3-6 bullet points. "
                    "Preserve key facts, decisions, file paths, code snippets, and any important context. "
                    "Be terse. No filler."
                )
            },
            {"role": "user", "content": text}
        ],
        "temperature": 0.3,
        "max_tokens": 512
    }
    try:
        resp = requests.post(GROQ_API_URL, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"].strip()
    except Exception:
        return None

def get_context_with_summary(conn, session_id):
    """
    Returns message list for AI context.
    If session exceeds summarize_after threshold:
      - Summarize older messages (or update existing summary)
      - Return [summary_msg] + recent N messages
    Otherwise return full history.
    """
    summarize_after = CONFIG["memory"].get("summarize_after", 30)
    keep_recent = CONFIG["memory"].get("summary_keep_recent", 10)

    total = count_session_messages(conn, session_id)

    if total <= summarize_after:
        return load_session_messages(conn, session_id, total)

    # Need summarization
    c = conn.cursor()

    # Get existing summary watermark
    c.execute("SELECT summary, up_to_msg FROM summaries WHERE session_id=?", (session_id,))
    existing = c.fetchone()

    # Get all messages ordered by id
    c.execute(
        "SELECT id, role, content FROM messages WHERE session_id=? ORDER BY id ASC",
        (session_id,)
    )
    all_msgs = c.fetchall()  # [(id, role, content), ...]

    # Messages to summarize = everything except the most recent `keep_recent`
    to_summarize = all_msgs[:-keep_recent]
    recent_msgs  = all_msgs[-keep_recent:]

    if not to_summarize:
        return [{"role": r, "content": ct} for _, r, ct in recent_msgs]

    last_summarized_id = existing[1] if existing else 0

    # Only re-summarize if there are new messages beyond last summary watermark
    new_to_summarize = [m for m in to_summarize if m[0] > last_summarized_id]

    if new_to_summarize or not existing:
        # Build text block for summarization
        block = "\n".join(
            f"{role.upper()}: {content}"
            for _, role, content in to_summarize
        )
        new_summary = _call_groq_summary(block)

        if new_summary:
            now = datetime.datetime.now().isoformat()
            last_id = to_summarize[-1][0]
            c.execute(
                """INSERT INTO summaries (session_id, summary, up_to_msg, created_at)
                   VALUES (?,?,?,?)
                   ON CONFLICT(session_id) DO UPDATE SET
                     summary=excluded.summary,
                     up_to_msg=excluded.up_to_msg,
                     created_at=excluded.created_at""",
                (session_id, new_summary, last_id, now)
            )
            conn.commit()
            summary_text = new_summary
        else:
            # Groq failed — fall back to existing or truncate
            summary_text = existing[0] if existing else "[Summary unavailable]"
    else:
        summary_text = existing[0]

    # Build context: summary injection + recent messages
    context = [
        {"role": "system", "content": f"[Conversation summary so far]\n{summary_text}"}
    ] + [{"role": r, "content": ct} for _, r, ct in recent_msgs]

    return context
