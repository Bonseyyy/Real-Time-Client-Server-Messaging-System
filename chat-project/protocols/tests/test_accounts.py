"""Exercise the production entry point twice against the same temporary DB."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
from websockets.sync.client import connect


@contextmanager
def running(db):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    proc = subprocess.Popen([sys.executable, "server/main.py"],
        cwd=Path(__file__).resolve().parents[2],
        env=dict(os.environ, CHAT_DB_PATH=str(db), CHAT_HOST="127.0.0.1", PORT=str(port)))
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", trust_env=False) as api:
            for _ in range(100):
                assert proc.poll() is None
                try:
                    if api.get("/health").is_success:
                        break
                except httpx.ConnectError:
                    time.sleep(.1)
            else:
                raise TimeoutError("server startup")
            yield api, f"ws://127.0.0.1:{port}/ws"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_accounts_group_restart(tmp_path):
    db = tmp_path / "chat.db"
    with running(db) as (api, _):
        assert "LAN Chat" in api.get("/").text
        assert api.get("/history").status_code == 401
        users = {}
        for name in ("alice", "bob", "carol", "dave"):
            response = api.post("/register", json=dict(username=name, password="demo123"))
            assert response.status_code == 201
            users[name] = dict(user=name, token=response.json()["token"])
        assert api.post("/login", json=dict(username="alice", password="wrongpass")).status_code == 401
        assert api.get("/api/sync", params=dict(users["bob"], user="alice")).status_code == 401
        group = api.post("/groups", params=users["alice"],
                         json=dict(name="Team", members=["bob", "carol"])).json()
        msg = dict(id="g1", recipient=f"group:{group['id']}", body="hello", sender="dave")
        assert api.post("/api/messages", params=users["dave"], json=msg).status_code == 403
        ack = api.post("/api/messages", params=users["alice"], json=msg).json()
        assert ack["queued"] == 2
        seq = ack["seq"]
        api.post("/api/received", params=users["carol"], json=dict(seqs=[seq])).raise_for_status()
    with running(db) as (api, ws):
        assert api.get("/stats/protocols").json()["store"]["pending_unacked"] == 1
        assert api.post("/api/messages", params=users["alice"], json=msg).json()["duplicate"]
        assert api.post("/api/messages", params=users["alice"], json=dict(msg, body="changed")).status_code == 409
        assert not api.get("/history", params=users["dave"]).json()["messages"]
        with connect(ws+"?user=bob&token="+users["bob"]["token"]) as conn:
            assert json.loads(conn.recv(timeout=4))["pending"] == 1
            replay = json.loads(conn.recv(timeout=4))
            assert replay["seq"] == seq and replay["sender"] == "alice" and replay["replayed"]
            conn.send(json.dumps(dict(type="received", seqs=[seq])))
            conn.send(json.dumps(dict(type="chat", id="d1", recipient="alice", body="reply")))
            assert json.loads(conn.recv(timeout=4))["type"] == "ack"
        login = api.post("/login", json=dict(username="alice", password="demo123")).json()
        headers = {"Authorization": "Bearer " + login["token"]}
        assert [m["body"] for m in api.get("/history", headers=headers).json()["messages"]] == ["hello", "reply"]
        api.post("/logout", headers=headers).raise_for_status()
        assert api.get("/me", headers=headers).status_code == 401


def test_silent_connections_expire_independently(tmp_path):
    """Leave TCP open but withhold both kinds of heartbeat replies."""
    with running(tmp_path / "silent.db") as (api, ws):
        user = "alice"
        token = api.post("/register", json=dict(username=user, password="demo123")).json()["token"]
        params = dict(user=user, token=token, heartbeat=True)
        with connect(f"{ws}?user={user}&token={token}") as live, \
                socket.create_connection(("127.0.0.1", api.base_url.port), timeout=4) as silent, \
                api.stream("GET", "/sse", params=params, timeout=12) as stream:
            # Raw socket deliberately never responds to WS protocol pings.
            silent.sendall((
                f"GET /ws?user={user}&token={token} HTTP/1.1\r\nHost: localhost\r\n"
                "Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\n"
                "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n\r\n"
            ).encode())
            assert b"101 Switching Protocols" in silent.recv(1024)
            welcome = next(json.loads(line[6:]) for line in stream.iter_lines() if line.startswith("data: "))
            assert welcome["heartbeat_ms"] == 2500
            assert api.get("/stats").json()["connections"]["active"] == 3
            start = time.monotonic()
            while api.get("/stats").json()["connections"]["active"] != 1:
                assert time.monotonic() - start < 10
                time.sleep(.2)
            assert api.post("/api/heartbeat", params=dict(params, stream=welcome["stream"])).status_code == 410
            live.send(json.dumps(dict(type="ping", ts=123)))
            assert any(json.loads(live.recv(timeout=2))["type"] == "pong" for _ in range(5))
