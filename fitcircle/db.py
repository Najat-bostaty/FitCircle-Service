import json
import sqlite3
import uuid
from contextlib import contextmanager


class Repository:
    def __init__(self, path: str):
        self.path = path
        self._memory_connection = sqlite3.connect(":memory:", check_same_thread=False) if path == ":memory:" else None
        self._init()

    @contextmanager
    def connect(self):
        conn = self._memory_connection or sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            if not self._memory_connection:
                conn.close()

    def _init(self):
        with self.connect() as conn:
            conn.executescript("""
            CREATE TABLE IF NOT EXISTS pending (conversation_id TEXT PRIMARY KEY, data TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS bookings (
              booking_id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL, venue_id TEXT NOT NULL,
              day TEXT NOT NULL, start_time TEXT NOT NULL, end_time TEXT NOT NULL, players INTEGER,
              UNIQUE(conversation_id, venue_id, day, start_time, end_time));
            """)
            conn.commit()

    def get_pending(self, conversation_id):
        with self.connect() as conn:
            row = conn.execute("SELECT data FROM pending WHERE conversation_id=?", (conversation_id,)).fetchone()
            return json.loads(row[0]) if row else None

    def save_pending(self, conversation_id, data):
        with self.connect() as conn:
            conn.execute("INSERT INTO pending VALUES (?,?) ON CONFLICT(conversation_id) DO UPDATE SET data=excluded.data", (conversation_id, json.dumps(data, ensure_ascii=False)))
            conn.commit()

    def clear_pending(self, conversation_id):
        with self.connect() as conn:
            conn.execute("DELETE FROM pending WHERE conversation_id=?", (conversation_id,))
            conn.commit()

    def bookings(self, venue_id, day):
        with self.connect() as conn:
            return [dict(x) for x in conn.execute("SELECT * FROM bookings WHERE venue_id=? AND day=?", (venue_id, day))]

    def create_booking(self, conversation_id, option, players):
        """Final overlap check and insert share one immediate transaction."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            duplicate = conn.execute("SELECT * FROM bookings WHERE conversation_id=? AND venue_id=? AND day=? AND start_time=? AND end_time=?", (conversation_id, option["venue_id"], option["date"], option["start_time"], option["end_time"])).fetchone()
            if duplicate:
                conn.commit()
                return dict(duplicate), True
            conflict = conn.execute("SELECT 1 FROM bookings WHERE venue_id=? AND day=? AND start_time < ? AND ? < end_time", (option["venue_id"], option["date"], option["end_time"], option["start_time"])).fetchone()
            if conflict:
                conn.rollback()
                return None, False
            booking_id = f"bk_{uuid.uuid4().hex[:10]}"
            conn.execute("INSERT INTO bookings VALUES (?,?,?,?,?,?,?)", (booking_id, conversation_id, option["venue_id"], option["date"], option["start_time"], option["end_time"], players))
            conn.commit()
            return {"booking_id": booking_id, "conversation_id": conversation_id, **option, "players": players}, False

