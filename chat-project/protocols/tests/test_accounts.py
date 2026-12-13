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
