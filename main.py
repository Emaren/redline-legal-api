from __future__ import annotations

import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(
    title="Redline Legal API",
    version="0.2.0",
)


def _parse_origins(raw: str) -> list[str]:
    return [o.strip() for o in raw.split(",") if o.strip()]


# Comma-separated list. Defaults are your public domains.
ALLOWED_ORIGINS = _parse_origins(
    os.getenv("REDLINE_ALLOWED_ORIGINS", "https://redlinelegal.ca,https://www.redlinelegal.ca")
)

# No cookies needed -> credentials off.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("REDLINE_CHAT_DB_PATH", str(BASE_DIR / "data" / "chat.db")))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA synchronous=NORMAL;")
    return conn


def init_db() -> None:
    with _db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              session_id TEXT NOT NULL,
              sender TEXT NOT NULL,
              message TEXT NOT NULL,
              timestamp TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_messages_session_time ON messages(session_id, timestamp);")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


init_db()


class ChatSendPayload(BaseModel):
    session_id: str = Field(min_length=1, max_length=200)
    message: str = Field(min_length=1, max_length=5000)
    sender: Literal["user", "admin"] = "user"


@app.get("/", tags=["meta"])
def root():
    return {"service": "redline-legal-api", "ok": True, "message": "Redline Legal API online"}


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


@app.post("/chat/send", tags=["chat"])
def chat_send(payload: ChatSendPayload):
    ts = utc_now_iso()
    with _db() as conn:
        conn.execute(
            "INSERT INTO messages (session_id, sender, message, timestamp) VALUES (?, ?, ?, ?)",
            (payload.session_id, payload.sender, payload.message, ts),
        )
    return {"success": True, "timestamp": ts}


@app.get("/chat/history", tags=["chat"])
def chat_history(session_id: str):
    if not session_id:
        raise HTTPException(status_code=400, detail="session_id is required")

    with _db() as conn:
        rows = conn.execute(
            "SELECT sender, message, timestamp FROM messages WHERE session_id = ? ORDER BY timestamp ASC",
            (session_id,),
        ).fetchall()

    return {
        "messages": [{"sender": r["sender"], "message": r["message"], "timestamp": r["timestamp"]} for r in rows]
    }


@app.get("/chat/sessions", tags=["chat"])
def chat_sessions():
    with _db() as conn:
        rows = conn.execute(
            """
            SELECT session_id, MAX(timestamp) AS latest
            FROM messages
            GROUP BY session_id
            ORDER BY latest DESC
            """
        ).fetchall()

    return {"sessions": [r["session_id"] for r in rows]}