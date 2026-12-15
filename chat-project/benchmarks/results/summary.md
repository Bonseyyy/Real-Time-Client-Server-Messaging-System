# Benchmark results

Run 2026-12-13 13:17 · server http://127.0.0.1:56840 · Windows AMD64 · Python 3.11.9

## Latency (one sender, one recipient)

| Protocol | Metric | n | mean | median | p95 | p99 | max | lost | dup |
|---|---|---|---|---|---|---|---|---|---|
| ws | delivery (ms) | 30 | 20.87 | 20.27 | 25.64 | 29.73 | 29.73 | 0 | 0 |
| ws | ACK RTT (ms) | 30 | 21.27 | 20.69 | 26.07 | 30.07 | 30.07 | 0 | 0 |
| sse | delivery (ms) | 30 | 29.01 | 27.39 | 34.45 | 50.70 | 50.70 | 0 | 0 |
| sse | ACK RTT (ms) | 30 | 36.87 | 34.87 | 42.11 | 58.60 | 58.60 | 0 | 0 |

![latency](latency.png)

## Scalability (10 messages per client, ring traffic)

| Protocol | Clients | Connect (s) | Delivered | Lost | Dup | msg/s | mean (ms) | p95 (ms) |
|---|---|---|---|---|---|---|---|---|
| ws | 4 | 0.33 | 40/40 | 0 | 0 | 39.4 | 213.01 | 375.28 |
| ws | 8 | 0.47 | 80/80 | 0 | 0 | 41.4 | 552.99 | 1140.63 |
| ws | 12 | 0.69 | 120/120 | 0 | 0 | 45.2 | 955.24 | 1635.44 |
| sse | 4 | 0.46 | 40/40 | 0 | 0 | 23.7 | 91.90 | 123.89 |
| sse | 8 | 0.63 | 80/80 | 0 | 0 | 21.0 | 347.07 | 420.27 |
| sse | 12 | 0.75 | 120/120 | 0 | 0 | 22.4 | 487.42 | 637.69 |

![scalability](scalability.png)

## Direct and group delivery to last recipient

| Protocol | Recipients | Sends | Mean ms | p95 ms |
|---|---|---|---|---|
| ws | 1 | 30 | 19.57 | 22.55 |
| ws | 3 | 30 | 29.84 | 41.25 |
| sse | 1 | 30 | 37.62 | 41.55 |
| sse | 3 | 30 | 70.83 | 96.12 |

## Reliability under failures

| Scenario | Protocol | Sent | ACKed | Delivered | Lost | Duplicates | Replay time (ms) |
|---|---|---|---|---|---|---|---|
| offline | ws | 20 | 20 | 20 | 0 | 0 | 398.8 |
| flap | ws | 20 | 20 | 20 | 0 | 0 |  |
| retry | ws | 20 | 20 | 20 | 0 | 0 |  |
| offline | sse | 20 | 20 | 20 | 0 | 0 | 821.6 |
| flap | sse | 20 | 20 | 20 | 0 | 0 |  |
| retry | sse | 20 | 20 | 20 | 0 | 0 |  |
