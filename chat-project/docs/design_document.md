# Real-Time Client-Server Messaging System: Design Document

CSEN 503 · Python (FastAPI + asyncio) server on a laptop · phones connect through a mobile web UI over the local Wi-Fi

## 1. Architecture

The system is one Python process on the laptop. Phones on the same Wi-Fi open the printed LAN URL (or scan the QR code) and load the web client from the same server, so nothing is installed on the phone.

| Layer | Owner | Responsibility |
|---|---|---|
| Network / transport (`server/`) | Member 1 | binds `0.0.0.0:8000`, TCP + HTTP/1.1, WebSocket upgrade, `ConnectionManager` (user → set of connections), fault isolation, `/stats` metrics |
| Application protocols (`protocols/`) | Member 2 | one JSON schema over two protocols, store-first routing, ACK, dedup, offline replay |
| Storage (`storage/`) | Member 3 | SQLite accounts (salted PBKDF2), tokens, persistent message log, groups, REST API |
| Client, benchmarks, docs | Member 4 | mobile web UI, benchmark suite, this document |

**Concurrency.** A single asyncio event loop serves every connection. A send to one phone has a 5 s timeout and is wrapped in its own `try`, so a dead or slow phone is dropped alone. Group fan-out uses `asyncio.gather`, and the server sends WebSocket pings every 20 s to detect half-open connections.

## 2. Application-layer protocols

Both protocols carry the **same JSON messages**: `chat`, `ack`, `receipt`, `welcome`, `presence`, `error`. A WebSocket phone and an SSE phone can therefore chat with each other, and the UI can switch protocol live.

| | Protocol A: JSON over WebSocket | Protocol B: REST + Server-Sent Events |
|---|---|---|
| Connection | one full-duplex TCP connection | long-lived `GET /sse` + one `POST` per message |
| Ack of a send | `ack` frame on the same socket | HTTP response (201 new / 200 duplicate) |
| Reconnect | client back-off with jitter | browser `EventSource` + `Last-Event-ID` |
| Per-message overhead | 2-6 byte frame header | full HTTP request headers |

**Encapsulation.** The server validates every field (id format, lengths, UTF-8) and builds each outgoing envelope itself. `sender` is taken from the authenticated connection, never from the payload, so it cannot be spoofed. Unknown fields are dropped, and a bad frame gets a typed `error` while the connection stays open.

## 3. Reliability: no loss, no duplicates

* **Store first, push second.** A message is stored before any push and stays *pending* until the recipient's device sends `received`.
* **Dedup by (sender, id).** The client chooses a UUID per message and re-sends with the *same* id after a reconnect or reload. The server answers a retry with the original ACK (`duplicate: true`) and routes nothing twice.
* **Offline sync.** On (re)connect the server sends `welcome {pending: N}` and replays every pending message without a manual refresh. The client remembers the `seq` values it has shown and drops repeats, so delivery is at-least-once and display is exactly-once.
* **Two ticks in the UI.** `ack` (stored on the server) shows ✓ sent; `receipt` (the recipient's phone has it) shows ✓✓ delivered.

## 4. Storage and accounts

Member 3's package provides SQLite tables `users`, `tokens`, `messages` (`UNIQUE(sender, client_id)`) and `chat_groups`/`group_members`. Passwords are stored as salted PBKDF2-SHA256 hashes and tokens as SHA-256 hashes. A transaction commits before the ACK, so an accepted message survives a restart. REST endpoints: `/register`, `/login`, `/users`, `/groups`, `/history`.

**Integration status.** In the current `server/main.py`, storage is **not yet wired in**: `authenticate()` is still the placeholder and the protocol layer uses its in-memory store. The server therefore runs in stand-alone mode (any username, history kept until restart). The client detects which mode the server is in and adapts (Section 5). Wiring storage in is a Member 1/3 task.

## 5. Mobile web client

A single static page (`client/`, about 500 lines of plain JS, no build step) served by the same server. It uses Member 2's `chat-transport.js` for both protocols and the client half of the reliability rules.

* **Mode detection.** `GET /stats/protocols` reports the active store. With the SQLite store the UI shows login/register, groups and `/history` sync. With the in-memory store (the current server) it shows a name-only join, builds the contact list from `GET /online` plus live `presence` events, and hides groups.
* **Phone-first layout.** On a phone it shows either the list or the chat; on a wide screen, both side by side. It follows the dark/light system theme, uses safe-area insets and has a 16 px base font.
* **Live state.** Connection status (online / connecting / offline), the number of messages waiting in the outbox, per-message ✓ / ✓✓ / failed, unread badges and last-message previews.
* **Latency.** On WebSocket it pings every 5 s and reports RTT to the server (`latency_report`), which feeds the average and p95 RTT on `/stats/ui`.
* **Safety.** All user text is rendered with `textContent` (no HTML injection), and the outbox and seen-seq filter are kept in `localStorage` so a reload loses nothing.

## 6. Performance evaluation

All numbers come from the real server (not a mock), run with `python benchmarks/run_all.py` on the laptop (loopback, Apple-silicon Mac, Python 3.13). They isolate server and protocol cost; a Wi-Fi run uses the same script with `--base http://<LAN-IP>:8000`.

![Latency: WebSocket vs REST+SSE](../benchmarks/results/latency.png)

| Metric (200 messages) | WebSocket | REST + SSE |
|---|---|---|
| Delivery latency, median / p95 | 0.92 / 1.51 ms | 2.35 / 3.76 ms |
| ACK round trip, median / p95 | 1.11 / 1.85 ms | 4.15 / 5.90 ms |
| Lost / duplicated | 0 / 0 | 0 / 0 |

![Scalability: throughput and p95 latency](../benchmarks/results/scalability.png)

| Clients (20 msg each, ring) | WS msg/s | WS p95 | SSE msg/s | SSE p95 |
|---|---|---|---|---|
| 10 | 194 | 3.0 ms | 181 | 4.3 ms |
| 50 | 973 | 5.4 ms | 829 | 17.3 ms |
| 100 | 1941 | 6.5 ms | 948 | 65.1 ms |

| Reliability (100 messages each) | WebSocket | REST + SSE |
|---|---|---|
| Recipient offline, then reconnects | 100/100, replay 4.9 ms | 100/100, replay 85.5 ms |
| Recipient drops mid-stream and returns | 100/100, 0 dup | 100/100, 0 dup |
| Every message re-sent with same id | 100/100, 0 dup | 100/100, 0 dup |

**Findings.** WebSocket is about 2.5× faster per message, because one open socket avoids a full HTTP request per send. It keeps up with the whole offered load at 100 clients. REST+SSE saturates near 950 msg/s, where p95 rises to 65 ms because every message is a separate HTTP request through the same event loop. Both protocols lost **0** of 8,600 messages and showed **0** duplicates under offline, flapping and retry conditions, which confirms the store-first + ACK + dedup design. SSE is still useful where WebSockets are blocked (proxies) and because the browser reconnects it automatically.

## 7. Limitations and next steps

* Storage is not yet wired into `server/main.py`, so the running server has no accounts, groups or persistence across restarts (the client is ready for them).
* The server uses plain HTTP on the LAN; HTTPS/WSS would be needed outside a trusted network.
* Benchmarks above were run on loopback. Wi-Fi runs (near vs far from the access point) add radio latency and should be reported separately.
