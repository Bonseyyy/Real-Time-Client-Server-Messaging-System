"""
reliability.py: message loss / duplication under failures (Member 4).

Three scenarios against the REAL server, for each protocol:

  offline     recipient is disconnected while N messages are sent, then reconnects.
              Measures: how many arrive (replay), and how long the replay takes.
  flap        recipient drops its connection in the middle of a stream of N
              messages and comes back. Measures loss and duplicates across the gap.
  retry       sender re-sends every message with the SAME id (as after a lost ACK).
              Measures: duplicates stored/delivered (should be 0) and that the
              second ACK says duplicate=true.

"duplicates" counts chat frames for a message id that the recipient had already
received (across both of its connections in the flap scenario). The server
promises at-least-once delivery, so replays are allowed in principle; the
browser library (chat-transport.js) additionally drops repeats by seq.

    python benchmarks/reliability.py --base http://127.0.0.1:8000 -n 100
"""
import argparse
import asyncio
import csv
import json
import os
import time
import uuid

from common import BenchClient, wait_until


def _seqs_seen(*clients):
    """Merge what several connections of the same user received: msg id -> count."""
    counts = {}
    for c in clients:
        for mid in c.recv_at:
            counts[mid] = counts.get(mid, 0) + 1
        # a client counts repeats of the same id in .duplicates
    return counts


async def offline(base, proto, n):
    tag = uuid.uuid4().hex[:6]
    a = BenchClient(base, f"rel_a_{tag}_{proto}", proto)
    b = BenchClient(base, f"rel_b_{tag}_{proto}", proto)
    await a.start(); await b.start(); await b.stop()          # b registered, then goes offline
    try:
        ids = [await a.send(b.name, f"offline {i}") for i in range(n)]
        await wait_until(lambda: all(i in a.ack_at for i in ids), timeout=10)
        b2 = BenchClient(base, b.name, proto)
        t0 = time.perf_counter()
        await b2.start()
        await wait_until(lambda: all(i in b2.recv_at for i in ids), timeout=15)
        replay_ms = (max(b2.recv_at.values()) - t0) * 1000 if b2.recv_at else float("nan")
        got = sum(1 for i in ids if i in b2.recv_at)
        await b2.stop()
        return {"scenario": "offline", "proto": proto, "sent": n, "acked": len(a.ack_at),
                "delivered": got, "lost": n - got, "duplicates": b2.duplicates, "extra_ms": round(replay_ms, 2)}
    finally:
        await a.stop()


async def flap(base, proto, n, interval=0.01):
    tag = uuid.uuid4().hex[:6]
    a = BenchClient(base, f"flap_a_{tag}_{proto}", proto)
    b1 = BenchClient(base, f"flap_b_{tag}_{proto}", proto)
    await a.start(); await b1.start()
    b2 = None
    try:
        ids = []
        for i in range(n):
            if i == n // 3:
                await b1.stop()                                # connection lost mid-stream
            if i == 2 * n // 3:
                b2 = BenchClient(base, b1.name, proto)
                await b2.start()                               # back online
            ids.append(await a.send(b1.name, f"flap {i}"))
            await asyncio.sleep(interval)
        await wait_until(lambda: all(i in b1.recv_at or i in b2.recv_at for i in ids), timeout=15)
        await wait_until(lambda: len(a.ack_at) == n, timeout=10)
        counts = _seqs_seen(b1, b2)
        got = sum(1 for i in ids if i in counts)
        raw_dups = sum(v - 1 for v in counts.values() if v > 1) + b1.duplicates + b2.duplicates
        return {"scenario": "flap", "proto": proto, "sent": n, "acked": len(a.ack_at),
                "delivered": got, "lost": n - got, "duplicates": raw_dups, "extra_ms": float("nan")}
    finally:
        await asyncio.gather(a.stop(), *(c.stop() for c in (b1, b2) if c), return_exceptions=True)


async def retry(base, proto, n):
    tag = uuid.uuid4().hex[:6]
    a = BenchClient(base, f"retry_a_{tag}_{proto}", proto)
    b = BenchClient(base, f"retry_b_{tag}_{proto}", proto)
    await a.start(); await b.start()
    try:
        ids = []
        for i in range(n):
            mid = str(uuid.uuid4())
            msg = {"type": "chat", "id": mid, "recipient": b.name, "body": f"retry {i}"}
            for _ in range(2):                                 # same id twice = retry after lost ACK
                if proto == "ws":
                    await a._ws.send(json.dumps(msg))
                else:
                    r = await a.http.post("/api/messages?" + a._params(), json=msg)
                    r.raise_for_status()
                    await a._dispatch(r.json())
            ids.append(mid)
        await wait_until(lambda: all(i in b.recv_at for i in ids), timeout=10)
        await wait_until(lambda: a.duplicate_acks == n, timeout=10)
        await asyncio.sleep(0.5)                               # give any wrong second copy time to arrive
        got = sum(1 for i in ids if i in b.recv_at)
        return {"scenario": "retry", "proto": proto, "sent": n, "acked": len(a.ack_at),
                "delivered": got, "lost": n - got, "duplicates": b.duplicates, "extra_ms": float("nan"),
                "duplicate_acks": a.duplicate_acks}
    finally:
        await asyncio.gather(a.stop(), b.stop())


FIELDS = ["scenario", "proto", "sent", "acked", "delivered", "lost", "duplicates", "extra_ms", "duplicate_acks"]


async def run_all(base, protos, n):
    rows = []
    for proto in protos:
        for fn in (offline, flap, retry):
            rows.append(await fn(base, proto, n))
    return rows


def print_table(rows):
    print("\n| scenario | proto | sent | delivered | lost | duplicates | replay time (ms) |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        extra = "" if r["extra_ms"] != r["extra_ms"] else f"{r['extra_ms']:.1f}"
        print(f"| {r['scenario']} | {r['proto']} | {r['sent']} | {r['delivered']} | {r['lost']} | "
              f"{r['duplicates']} | {extra} |")


def save_csv(rows, path):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://localhost:8000")
    p.add_argument("--proto", choices=["ws", "sse", "both"], default="both")
    p.add_argument("-n", type=int, default=100)
    p.add_argument("--out", default=os.path.join(os.path.dirname(__file__), "results", "reliability.csv"))
    a = p.parse_args()
    rows = asyncio.run(run_all(a.base, ["ws", "sse"] if a.proto == "both" else [a.proto], a.n))
    print_table(rows)
    save_csv(rows, a.out)
    print(f"\nSaved {a.out}")
