"""SQLite stand-in for the SharePoint ticket list and audit log."""
import json
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

# Vercel only allows writes under /tmp, and that storage is temporary
DEFAULT_DB = "/tmp/mss.db" if os.environ.get("VERCEL") else str(Path(__file__).parent.parent / "mss.db")
DB_PATH = os.environ.get("MSS_DB", DEFAULT_DB)
LOCK = threading.RLock()


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _connect():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.execute("CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY AUTOINCREMENT, data TEXT NOT NULL)")
    return con


CON = _connect()


def number(row_id: int) -> str:
    return f"MSS-{1000 + row_id}"


def create(ticket: dict) -> dict:
    with LOCK, CON:
        row_id = CON.execute("INSERT INTO tickets (data) VALUES ('{}')").lastrowid
        ticket.update(ticketNumber=number(row_id), createdAt=now())
        CON.execute("UPDATE tickets SET data=? WHERE id=?", (json.dumps(ticket), row_id))
    return ticket


def save(ticket: dict) -> dict:
    ticket["updatedAt"] = now()
    with LOCK, CON:
        CON.execute("UPDATE tickets SET data=? WHERE id=?",
                    (json.dumps(ticket), int(ticket["ticketNumber"][4:]) - 1000))
    return ticket


def all_tickets() -> list[dict]:
    with LOCK:
        return [json.loads(r[0]) for r in CON.execute("SELECT data FROM tickets ORDER BY id DESC")]


def get(ticket_number: str):
    return next((t for t in all_tickets() if t["ticketNumber"] == ticket_number.upper()), None)
