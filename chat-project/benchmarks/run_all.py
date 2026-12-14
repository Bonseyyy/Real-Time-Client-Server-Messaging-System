"""
run_all.py: one command for every Member 4 benchmark.

    python benchmarks/run_all.py                    # starts the real server itself on a free port
    python benchmarks/run_all.py --base http://192.168.1.20:8000   # use an already running server (e.g. over Wi-Fi)

Runs latency, scalability and reliability for WebSocket and REST + SSE, then draws
the charts and writes results/summary.md (tables ready to paste into the report).
"""
import argparse
import asyncio
import datetime
import os
import platform
import socket
import subprocess
import sys
import time
import tempfile

import httpx

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER_DIR = os.path.join(HERE, "..", "server")
RESULTS = os.path.join(HERE, "results")
sys.path.insert(0, HERE)

import groups
import latency  # noqa: E402
import reliability  # noqa: E402
import scalability  # noqa: E402


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    return port


def start_server(db_path, log_path=None):
    port = free_port()
    log = open(log_path or os.path.join(RESULTS, "server.log"), "w")
    proc = subprocess.Popen([sys.executable, "main.py"], cwd=SERVER_DIR, stdout=log, stderr=subprocess.STDOUT,
                            env={**os.environ, "PORT": str(port), "CHAT_DB_PATH": db_path, "CHAT_HOST": "127.0.0.1"})
    base = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            if httpx.get(base + "/health", timeout=1).status_code == 200:
                return proc, base
        except httpx.HTTPError:
            pass
        if proc.poll() is not None:
            break
        time.sleep(0.2)
    proc.kill()
    sys.exit("server did not start: see benchmarks/results/server.log")


def md_latency(rows):
    out = ["| Protocol | Metric | n | mean | median | p95 | p99 | max | lost | dup |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        for m, label in (("delivery", "delivery"), ("ack_rtt", "ACK RTT")):
            s = r[m]
            out.append(f"| {r['proto']} | {label} (ms) | {s['n']} | {s['mean']:.2f} | {s['median']:.2f} | {s['p95']:.2f} | "
                       f"{s['p99']:.2f} | {s['max']:.2f} | {r['lost']} | {r['duplicates']} |")
    return "\n".join(out)


def md_scal(rows):
    out = ["| Protocol | Clients | Connect (s) | Delivered | Lost | Dup | msg/s | mean (ms) | p95 (ms) |", "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        L = r["latency"]
        out.append(f"| {r['proto']} | {r['clients']} | {r['connect_s']:.2f} | {r['delivered']}/{r['expected']} | {r['lost']} | "
                   f"{r['duplicates']} | {r['throughput_msg_s']:.1f} | {L['mean']:.2f} | {L['p95']:.2f} |")
    return "\n".join(out)


def md_rel(rows):
    out = ["| Scenario | Protocol | Sent | ACKed | Delivered | Lost | Duplicates | Replay time (ms) |", "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        extra = "" if r["extra_ms"] != r["extra_ms"] else f"{r['extra_ms']:.1f}"
        out.append(f"| {r['scenario']} | {r['proto']} | {r['sent']} | {r['acked']} | {r['delivered']} | {r['lost']} | {r['duplicates']} | {extra} |")
    return "\n".join(out)


async def run(base, args):
    lat = []
    for proto in ("ws", "sse"):
        print(f"latency {proto} ...", flush=True)
        lat.append(await latency.run_latency(base, proto, args.n))
    scal = []
    for proto in ("ws", "sse"):
        for c in args.clients:
            print(f"scalability {proto} {c} clients ...", flush=True)
            scal.append(await scalability.run_scalability(base, proto, c, args.m))
    print("reliability ...", flush=True)
    rel = await reliability.run_all(base, ["ws", "sse"], args.r)
    comparison = await groups.run(base, os.path.join(RESULTS, "groups.csv"), args.n)
    return lat, scal, rel, comparison


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--base", help="use a running server instead of starting one")
    p.add_argument("-n", type=int, default=200, help="latency: messages per protocol")
    p.add_argument("--clients", type=int, nargs="+", default=[5, 10, 25, 50, 100])
    p.add_argument("-m", type=int, default=20, help="scalability: messages per client")
    p.add_argument("-r", type=int, default=100, help="reliability: messages per scenario")
    args = p.parse_args()
    os.makedirs(RESULTS, exist_ok=True)

    proc = None
    base = args.base
    temp = tempfile.TemporaryDirectory()
    if not base:
        proc, base = start_server(os.path.join(temp.name, "bench.db"))
        print("started server at", base)
    try:
        lat, scal, rel, comparison = asyncio.run(run(base, args))
    finally:
        if proc:
            proc.terminate(); proc.wait(timeout=10)
        temp.cleanup()

    latency.save_csv(lat, os.path.join(RESULTS, "latency.csv"))
    scalability.save_csv(scal, os.path.join(RESULTS, "scalability.csv"))
    reliability.save_csv(rel, os.path.join(RESULTS, "reliability.csv"))
    import plot_results
    plot_results.main()

    env = (f"Run {datetime.datetime.now():%Y-%m-%d %H:%M} · server {base} · {platform.system()} {platform.machine()} · "
           f"Python {platform.python_version()}")
    summary = "\n\n".join([
        "# Benchmark results", env,
        "## Latency (one sender, one recipient)", md_latency(lat), "![latency](latency.png)",
        f"## Scalability ({args.m} messages per client, ring traffic)", md_scal(scal), "![scalability](scalability.png)",
        "## Direct and group delivery to last recipient", 
        "| Protocol | Recipients | Sends | Mean ms | p95 ms |\n|---|---|---|---|---|\n" +
        "\n".join("| " + " | ".join(map(str, row)) + " |" for row in comparison),
        "## Reliability under failures", md_rel(rel),
    ]) + "\n"
    with open(os.path.join(RESULTS, "summary.md"), "w", encoding="utf8") as f:
        f.write(summary)
    print(summary)


if __name__ == "__main__":
    main()
