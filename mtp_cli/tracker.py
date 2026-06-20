"""MTP data access layer — local SQLite cache + query helpers."""

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .client import WritableClient, STATUS_MAP, GOAL_NAMES, STATUS_REVERSE


class MTPTracker:
    """Sync MTP data from writable.site into local SQLite."""

    def __init__(self, ws_url: str, token_url: str, db_path: str):
        self.ws_url = ws_url
        self.token_url = token_url
        self.db_path = db_path
        self._client = None

    # ── Connect + sync ──────────────────────────────────────────

    async def _connect(self):
        self._client = WritableClient(self.ws_url)
        await self._client.connect()

    async def _auth(self):
        result = await self._client.rpc("useToken", self.token_url)
        return result.get("user", {}).get("home", "?")

    async def sync(self):
        """Pull all MTP data from writable.site into local SQLite."""
        print("Connecting to writable.site...")
        await self._connect()
        user_home = await self._auth()
        print(f"Authenticated as {user_home}")

        people, milestones = {}, {}
        waiting = asyncio.Event()

        def handler(event, pid, data):
            if event == "here" and pid and data and data.get("isMTP"):
                target = milestones if data.get("goal") is not None else people
                target[pid] = data
            elif event == "waiting":
                waiting.set()

        await self._client.streaming_view(
            f"sync_{int(datetime.now().timestamp())}",
            {"isMTP": True},
            handler=handler,
        )
        await asyncio.wait_for(waiting.wait(), timeout=15)

        self._write_db(people, milestones)
        await self._client.close()

        return people, milestones

    def _write_db(self, people, milestones):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.db_path)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute(
            """CREATE TABLE IF NOT EXISTS trainees (
                page_id TEXT PRIMARY KEY,
                last_name TEXT, first_name TEXT, team TEXT,
                division TEXT, mentor TEXT, status INTEGER,
                note TEXT, raw_data TEXT, updated_at TEXT
            )"""
        )
        db.execute(
            """CREATE TABLE IF NOT EXISTS milestones (
                page_id TEXT PRIMARY KEY,
                person_id TEXT, goal INTEGER, how_done INTEGER,
                completed_date TEXT, planned_date TEXT,
                note TEXT, raw_data TEXT, updated_at TEXT
            )"""
        )

        cur = db.cursor()
        now = datetime.now().isoformat()
        for pid, p in people.items():
            sv = p.get("status")
            if isinstance(sv, str):
                sv = STATUS_REVERSE.get(sv, sv)
            cur.execute(
                """INSERT OR REPLACE INTO trainees
                   VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (
                    pid,
                    p.get("lastName", ""),
                    p.get("firstName", ""),
                    str(p.get("team", "")),
                    p.get("division", ""),
                    p.get("mentor", ""),
                    sv,
                    p.get("note", ""),
                    json.dumps(p, default=str),
                    now,
                ),
            )

        for pid, m in milestones.items():
            cur.execute(
                """INSERT OR REPLACE INTO milestones
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (
                    pid,
                    m.get("person", ""),
                    m.get("goal"),
                    m.get("howDone"),
                    m.get("completedDate", ""),
                    m.get("plannedDate", ""),
                    m.get("note", ""),
                    json.dumps(m, default=str),
                    now,
                ),
            )

        db.commit()
        db.close()

    # ── Queries ─────────────────────────────────────────────────

    def _db(self):
        return sqlite3.connect(self.db_path)

    def get_trainee(self, name):
        """Look up a trainee + milestones by 'Last, First' or partial name."""
        db = self._db()
        parts = name.split(",", 1)
        if len(parts) == 2:
            row = db.execute(
                "SELECT * FROM trainees WHERE last_name=? AND first_name=?",
                (parts[0].strip(), parts[1].strip()),
            ).fetchone()
        else:
            row = db.execute(
                "SELECT * FROM trainees WHERE last_name LIKE ? OR first_name LIKE ? LIMIT 1",
                (f"%{name}%", f"%{name}%"),
            ).fetchone()
        if not row:
            db.close()
            return None
        ms = db.execute(
            "SELECT * FROM milestones WHERE person_id=? ORDER BY goal",
            (row[0],),
        ).fetchall()
        db.close()
        return {"trainee": row, "milestones": ms}

    def search(self, q):
        """Search trainees by name or status number."""
        db = self._db()
        if q.isdigit() and len(q) <= 2:
            rows = db.execute(
                "SELECT page_id,last_name,first_name,team,division,status FROM trainees WHERE status=?",
                (int(q),),
            ).fetchall()
        else:
            rows = db.execute(
                """SELECT page_id,last_name,first_name,team,division,status
                   FROM trainees
                   WHERE last_name LIKE ? OR first_name LIKE ?
                   ORDER BY last_name,first_name LIMIT 30""",
                (f"%{q}%", f"%{q}%"),
            ).fetchall()
        db.close()
        return rows

    def list_trainees(self, status=None):
        """List cached trainees, optionally filtered by status."""
        db = self._db()
        q = "SELECT page_id,last_name,first_name,team,division,status FROM trainees"
        params = []
        if status is not None:
            q += " WHERE status=?"
            params.append(status)
        q += " ORDER BY last_name,first_name LIMIT 100"
        rows = db.execute(q, params).fetchall()
        db.close()
        return rows

    def stats(self):
        """Return tuple counts: (total_trainees, total_milestones, status_counts)."""
        db = self._db()
        tc = db.execute("SELECT COUNT(*) FROM trainees").fetchone()[0]
        mc = db.execute("SELECT COUNT(*) FROM milestones").fetchone()[0]
        sc = db.execute(
            "SELECT status,COUNT(*) FROM trainees WHERE status IS NOT NULL GROUP BY status ORDER BY status"
        ).fetchall()
        db.close()
        return tc, mc, sc

    def find_person_id(self, name):
        """Look up a person's page_id by name."""
        db = self._db()
        parts = name.split(",", 1)
        if len(parts) == 2:
            row = db.execute(
                "SELECT page_id, last_name, first_name FROM trainees WHERE last_name=? AND first_name=?",
                (parts[0].strip(), parts[1].strip()),
            ).fetchone()
        else:
            row = db.execute(
                "SELECT page_id, last_name, first_name FROM trainees WHERE last_name LIKE ? OR first_name LIKE ? LIMIT 1",
                (f"%{name}%", f"%{name}%"),
            ).fetchone()
        db.close()
        return row

    def find_milestone_page(self, person_id, goal_num):
        """Find milestone page_id for a person+goal combo."""
        db = self._db()
        row = db.execute(
            "SELECT page_id, how_done, completed_date FROM milestones WHERE person_id=? AND goal=? LIMIT 1",
            (person_id, goal_num),
        ).fetchone()
        db.close()
        return row

    # ── Write commands ──────────────────────────────────────────

    async def complete_milestone(self, person_id, milestone_id, goal_num, date_str):
        """Mark a milestone complete via WebSocket, then verify."""
        c = WritableClient(self.ws_url)
        await c.connect()
        await c.rpc("useToken", self.token_url)
        await c.rpc("update", milestone_id, {"howDone": 2, "completedDate": date_str})
        verify = await c.rpc("read", milestone_id)
        await c.close()
        return verify

    async def uncomplete_milestone(self, person_id, milestone_id, goal_num):
        """Mark a milestone as not done via WebSocket, then verify."""
        c = WritableClient(self.ws_url)
        await c.connect()
        await c.rpc("useToken", self.token_url)
        await c.rpc("update", milestone_id, {"howDone": 1, "completedDate": ""})
        verify = await c.rpc("read", milestone_id)
        await c.close()
        return verify

    async def validate_token(self):
        """Test a token by connecting and authenticating. Returns (ok, message)."""
        try:
            c = WritableClient(self.ws_url)
            await c.connect()
            user = await c.rpc("useToken", self.token_url)
            await c.close()
            home = user.get("user", {}).get("home", "?")
            return True, f"Authenticated as {home}"
        except Exception as e:
            return False, str(e)


# Import asyncio here so the module-level import order works
import asyncio  # noqa: E402
