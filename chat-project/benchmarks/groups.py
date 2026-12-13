"""Compare time to the last recipient for direct and group messages."""
import asyncio
import csv
import time
import uuid
from common import BenchClient, summarize, wait_until


async def compare(base, proto, n):
    tag = uuid.uuid4().hex[:8]
    clients = [BenchClient(base, f"grp_{tag}_{i}", proto) for i in range(4)]
    sender, *others = clients
    try:
        await asyncio.gather(*(c.start() for c in clients))
        response = await sender.http.post("/groups",
            headers={"Authorization": f"Bearer {sender.token}"},
            json={"name": tag, "members": [c.name for c in others]})
        response.raise_for_status()
        group = "group:" + str(response.json()["id"])
        rows = []
        for target, receivers in [(others[0].name, others[:1]), (group, others)]:
            samples = []
            for _ in range(n):
                mid = await sender.send(target, "ping")
                if not await wait_until(lambda: all(mid in c.recv_at for c in receivers)
                                        and mid in sender.ack_at, 10):
                    raise TimeoutError("Missing group comparison delivery or ACK")
                samples.append(1000 * (max(c.recv_at[mid] for c in receivers) - sender.sent_at[mid]))
            stats = summarize(samples)
            rows.append([proto, len(receivers), n, round(stats["mean"], 2), round(stats["p95"], 2)])
        return rows
    finally:
        await asyncio.gather(*(c.stop() for c in clients))


async def run(base, path, n):
    rows = []
    for proto in ("ws", "sse"):
        rows.extend(await compare(base, proto, n))
    with open(path, "w", newline="") as f:
        csv.writer(f).writerows([["proto", "recipients", "n", "mean_ms", "p95_ms"], *rows])
    return rows
