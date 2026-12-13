"""SQLite delivery journal linked to the shared history by message sequence."""
import re
from protocols import MessageStore, ProtocolError, StoredMessage
from . import auth, db, groups


def resolve(sender, target):
    if target.startswith("group:"):
        if not re.fullmatch(r"group:[1-9][0-9]{0,17}", target):
            raise ProtocolError("bad_group", "Invalid group number")
        members = groups.members_of(int(target[6:]))
        if sender not in members:
            raise ProtocolError("forbidden", "Group membership required", http_status=403)
        return members, target
    if not auth.user_exists(target):
        raise ProtocolError("unknown_recipient", "Unknown recipient", http_status=404)
    return [target], None


class SQLiteStore(MessageStore):
    def __init__(self):
        db.init_db()
        # Keep WAL open across short transactions. Otherwise SQLite checkpoints
        # and removes the side files on each last connection close.
        self._anchor = db._connect()
        with db.transaction() as con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS store_identity (
                    id INTEGER PRIMARY KEY CHECK(id=1), value TEXT NOT NULL);
                INSERT OR IGNORE INTO store_identity VALUES (1, hex(randomblob(16)));
                CREATE TABLE IF NOT EXISTS deliveries (
                    seq INTEGER REFERENCES messages(seq), username TEXT REFERENCES users(username),
                    client_ts REAL, received_at INTEGER, PRIMARY KEY(seq, username));
                CREATE INDEX IF NOT EXISTS inbox ON deliveries(username, seq);
            """)
            self.instance_id = con.execute("SELECT value FROM store_identity").fetchone()[0]

    @staticmethod
    def _rows(con, clause, params, limit=-1):
        rows = con.execute("""
            SELECT seq, client_id, sender, username, group_id, body,
                   created_at, client_ts, received_at
            FROM deliveries JOIN messages USING(seq)
            WHERE """ + clause + " ORDER BY seq LIMIT ?", (*params, limit))
        return [StoredMessage(seq, mid, sender, user, f"group:{gid}" if gid else user,
                              gid is not None, body, ts, client, received)
                for seq, mid, sender, user, gid, body, ts, client, received in rows]

    def find(self, sender, msg_id):
        with db.transaction() as con:
            return self._rows(con, "sender=? AND client_id=?", (sender, msg_id)) or None

    def add(self, *, sender, msg_id, target, is_group, recipients, body, client_ts):
        gid = int(target[6:]) if is_group else None
        with db.transaction() as con:
            cur = con.execute("""
                INSERT INTO messages(client_id,sender,recipient,group_id,body,created_at)
                VALUES(?,?,?,?,?,?) ON CONFLICT(sender,client_id) DO NOTHING
            """, (msg_id, sender, None if gid else target, gid, body, db.now_ms()))
            if cur.rowcount:
                con.executemany("INSERT INTO deliveries(seq,username,client_ts) VALUES(?,?,?)",
                                [(cur.lastrowid, u, client_ts) for u in recipients])
            records = self._rows(con, "sender=? AND client_id=?", (sender, msg_id))
            if not records:
                raise ProtocolError("id_conflict", "Message ID already in history",
                                    msg_id=msg_id, http_status=409)
            return records, not cur.rowcount

    def pending_for(self, user):
        with db.transaction() as con:
            return self._rows(con, "username=? AND received_at IS NULL", (user,))

    def since(self, user, after_seq, limit):
        with db.transaction() as con:
            return self._rows(con, "username=? AND seq>?", (user, min(after_seq, 2**63-1)), limit)

    def mark_received(self, user, seqs):
        seqs = [s for s in seqs if 0 < s < 2**63]
        if not seqs:
            return []
        where = "username=? AND received_at IS NULL AND seq IN (" + ",".join("?" * len(seqs)) + ")"
        with db.transaction() as con:
            con.execute("BEGIN IMMEDIATE")
            records = self._rows(con, where, (user, *seqs))
            now = db.now_ms()
            con.execute("UPDATE deliveries SET received_at=? WHERE " + where, (now, user, *seqs))
            for r in records:
                r.received_at = now
            return records

    def stats(self):
        with db.transaction() as con:
            total, pending = con.execute(
                "SELECT count(*), count(*)-count(received_at) FROM deliveries").fetchone()
        return dict(store="sqlite", store_id=self.instance_id, records_total=total,
                    pending_unacked=pending)
