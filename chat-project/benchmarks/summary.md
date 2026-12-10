# Benchmark results

Run 2026-12-10 14:39 · server http://127.0.0.1:51090 · Darwin arm64 · Python 3.13.5

## Latency (one sender, one recipient)

| Protocol | Metric | n | mean | median | p95 | p99 | max | lost | dup |
|---|---|---|---|---|---|---|---|---|---|
| ws | delivery (ms) | 200 | 0.90 | 0.92 | 1.51 | 1.66 | 1.84 | 0 | 0 |
| ws | ACK RTT (ms) | 200 | 1.13 | 1.11 | 1.85 | 2.05 | 2.46 | 0 | 0 |
| sse | delivery (ms) | 200 | 2.38 | 2.35 | 3.76 | 4.45 | 6.66 | 0 | 0 |
| sse | ACK RTT (ms) | 200 | 4.06 | 4.15 | 5.90 | 6.63 | 7.92 | 0 | 0 |

![latency](latency.png)

## Scalability (20 messages per client, ring traffic)

| Protocol | Clients | Connect (s) | Delivered | Lost | Dup | msg/s | mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|
| ws | 5 | 0.01 | 100/100 | 0 | 0 | 97.1 | 1.45 | 2.01 |
| ws | 10 | 0.02 | 200/200 | 0 | 0 | 193.8 | 1.98 | 2.98 |
| ws | 25 | 0.04 | 500/500 | 0 | 0 | 484.8 | 3.03 | 5.08 |
| ws | 50 | 0.07 | 1000/1000 | 0 | 0 | 973.1 | 3.61 | 5.37 |
| ws | 100 | 0.15 | 2000/2000 | 0 | 0 | 1941.0 | 5.96 | 6.53 |
| sse | 5 | 0.01 | 100/100 | 0 | 0 | 89.3 | 3.00 | 4.48 |
| sse | 10 | 0.02 | 200/200 | 0 | 0 | 181.3 | 2.58 | 4.25 |
| sse | 25 | 0.05 | 500/500 | 0 | 0 | 444.7 | 2.85 | 9.70 |
| sse | 50 | 0.07 | 1000/1000 | 0 | 0 | 828.6 | 5.15 | 17.27 |
| sse | 100 | 0.16 | 2000/2000 | 0 | 0 | 948.4 | 29.66 | 65.13 |

![scalability](scalability.png)

## Reliability under failures

| Scenario | Protocol | Sent | Delivered | Lost | Duplicates | Replay time (ms) |
|---|---|---|---|---|---|---|
| offline | ws | 100 | 100 | 0 | 0 | 4.9 |
| flap | ws | 100 | 100 | 0 | 0 |  |
| retry | ws | 100 | 100 | 0 | 0 |  |
| offline | sse | 100 | 100 | 0 | 0 | 85.5 |
| flap | sse | 100 | 100 | 0 | 0 |  |
| retry | sse | 100 | 100 | 0 | 0 |  |
