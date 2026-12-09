"""
connection_manager.py: tracks live clients and delivers messages (Member 1).

Design notes
  * Protocol-agnostic: a Connection only knows how to `send(str)`. A WebSocket
    wraps ws.send_text; an SSE stream (Member 2) wraps queue.put. The manager
    never touches sockets directly, so both protocols share the same routing.
  * One user may be logged in from several devices -> user maps to a SET of connections.
  * A failing connection is removed on its own; it never affects other clients.
  * Fan-out uses asyncio.gather so a slow phone does not delay the rest
    (each send also has a timeout).
"""
import asyncio
import itertools
import logging
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, Dict, Iterable, List, Set

from metrics import Metrics

log = logging.getLogger("connections")
_conn_ids = itertools.count(1)

SEND_TIMEOUT_S = 5.0


@dataclass(eq=False)  # eq=False -> hashable by identity, so it can live in a set
class Connection:
    user: str
    protocol: str                              # "websocket" | "sse" | ...
    send_fn: Callable[[str], Awaitable[None]]  # how to push a text frame to this client
    remote: str = ""                           # "ip:port" for debugging
    conn_id: int = field(default_factory=lambda: next(_conn_ids))
    connected_at: float = field(default_factory=time.time)

    async def send(self, data: str) -> None:
        await self.send_fn(data)

    def describe(self) -> dict:
        return {
            "id": self.conn_id,
            "user": self.user,
            "protocol": self.protocol,
            "remote": self.remote,
            "connected_for_s": round(time.time() - self.connected_at, 1),
        }


class ConnectionManager:
    def __init__(self, metrics: Metrics) -> None:
        self._by_user: Dict[str, Set[Connection]] = {}
        self._metrics = metrics

    # ---- registration ------------------------------------------------------
    def connect(self, conn: Connection) -> None:
        self._by_user.setdefault(conn.user, set()).add(conn)
        self._metrics.connection_opened(conn.protocol)
        log.info("connected   #%s user=%s via %s from %s", conn.conn_id, conn.user, conn.protocol, conn.remote)

    def disconnect(self, conn: Connection) -> None:
        """Idempotent: safe to call from several places (error path + finally)."""
        conns = self._by_user.get(conn.user)
        if not conns or conn not in conns:
            return
        conns.discard(conn)
        if not conns:
            del self._by_user[conn.user]
        self._metrics.connection_closed(conn.protocol)
        log.info("disconnected #%s user=%s", conn.conn_id, conn.user)

    # ---- queries -----------------------------------------------------------
    def is_online(self, user: str) -> bool:
        return user in self._by_user

    def online_users(self) -> List[str]:
        return sorted(self._by_user)

    def connections(self) -> List[dict]:
        return [c.describe() for conns in self._by_user.values() for c in conns]

    # ---- delivery ----------------------------------------------------------
    async def _safe_send(self, conn: Connection, data: str) -> bool:
        """Send to ONE connection; on any failure drop only that connection."""
        try:
            await asyncio.wait_for(conn.send(data), timeout=SEND_TIMEOUT_S)
            self._metrics.record_out(len(data.encode("utf-8")))
            return True
        except Exception as exc:  # closed socket, timeout, broken pipe...
            log.warning("send failed #%s user=%s (%s): dropping connection",
                        conn.conn_id, conn.user, type(exc).__name__)
            self._metrics.record_error()
            self.disconnect(conn)
            return False

    async def send_to_conn(self, conn: Connection, data: str) -> bool:
        return await self._safe_send(conn, data)

    async def send_to_user(self, user: str, data: str) -> int:
        """Deliver to every device of `user`. Returns number of successful deliveries
        (0 means the user is offline -> Member 2/3 should store it for later sync)."""
        conns = list(self._by_user.get(user, ()))
        if not conns:
            return 0
        results = await asyncio.gather(*(self._safe_send(c, data) for c in conns))
        return sum(results)

    async def send_to_users(self, users: Iterable[str], data: str) -> Dict[str, int]:
        """Fan-out (group chat). Returns {user: deliveries}."""
        users = list(dict.fromkeys(users))  # de-duplicate, keep order
        counts = await asyncio.gather(*(self.send_to_user(u, data) for u in users))
        return dict(zip(users, counts))

    async def broadcast(self, data: str, exclude: Connection = None) -> int:
        targets = [c for conns in self._by_user.values() for c in conns if c is not exclude]
        results = await asyncio.gather(*(self._safe_send(c, data) for c in targets))
        return sum(results)
