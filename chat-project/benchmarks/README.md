# Member 4: benchmarks

These scripts generate real clients and measure the running server using the wire format in `protocols/PROTOCOL.md`. They support WebSocket (`ws`) and REST + Server-Sent Events (`sse`). They do not benchmark `mock_server.py`.

## Install

From the project root:

```bash
python -m pip install -r requirements.txt
python -m pip install -r benchmarks/requirements.txt
```

If the account routes from Member 3 are installed, benchmarks register unique test users (or log them in if they already exist). Without those routes (the current `server/main.py`, where `/register` answers 405), they use the standalone server's username-based identity. Run against an isolated test database if benchmark data should not remain in the project database.

## Run everything (one command)

From the project root:

```bash
python benchmarks/run_all.py
```

It starts the real server on a free port, runs latency, scalability (5-100 clients) and reliability for both protocols, stops the server, and writes `results/latency.csv`, `scalability.csv`, `reliability.csv`, `latency.png`, `scalability.png` and `summary.md`.

To measure over Wi-Fi, start the server on the laptop (`cd server && python main.py`) and from another machine on the same network run `python benchmarks/run_all.py --base http://<laptop-LAN-IP>:8000`.

Individual scripts (server must be running):

```bash
python benchmarks/latency.py --base http://127.0.0.1:8000 --proto both -n 200
python benchmarks/scalability.py --base http://127.0.0.1:8000 --proto both --clients 5 10 25 50 100 -m 20
python benchmarks/reliability.py --base http://127.0.0.1:8000 -n 100
python benchmarks/plot_results.py
```

## Measurements

| Script | Measurements |
|---|---|
| `latency.py` | Sender-to-recipient delivery latency and ACK round-trip time: mean, median, p95, p99, min, max, message loss, and duplicate deliveries. |
| `scalability.py` | Connection time, throughput, delivery latency, loss, and duplicates for increasing client counts. Clients send to the next client in a ring. |
| `reliability.py` | Loss and duplicates when the recipient is offline, drops mid-stream, or every message is retried with the same id (both protocols). |
| `protocol_compare.py` | Runs latency and scalability workloads over both protocols and prints a side-by-side summary. |
| `plot_results.py` / `run_all.py` | Charts for the report / everything in one go. |

## Reporting results

- Run each comparison several times under the same network conditions and report the sample size and median or p95, not only a single average.
- For the Wi-Fi comparison, run from the same device near and then farther from the access point, keeping message count and protocol fixed.
- Include at least three metrics in the design report. Useful choices are delivery p95, throughput, and message loss across client counts; include a WebSocket versus REST+SSE comparison as well.
- Record the server machine, client machine/network, client count, message count, protocol, and run date next to the results.
- Do not use benchmark results from `mock_server.py` in the report.
