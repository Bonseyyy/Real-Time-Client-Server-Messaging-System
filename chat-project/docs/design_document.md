# Real-time chat on a local network
- Four phones share one laptop server. Each browser can choose WebSocket or REST with Server-Sent Events (SSE). Both reach the same message store.
## Connecting the phones
- All phones and the laptop join one Wi-Fi network. The access point must allow device-to-device traffic. The operating systems handle address resolution and Wi-Fi frames.
- The server listens on port 8000 on all IPv4 interfaces. At startup it uses a route lookup to choose the address for the printed link and QR code. If a VPN changes the route, check that the link shows the laptop's Wi-Fi address.
- Scanning the code opens the chat in a browser. FastAPI serves the page, JavaScript and API from the same address, so the phones need no installation.
## How the server handles several devices
- Both protocols rely on TCP to keep bytes in order. A WebSocket connection starts with an HTTP upgrade. With SSE, the server keeps an HTTP response open to send events while the phone makes separate requests to send messages.
- One asyncio event loop manages the connections. The server sends to group members concurrently and gives each send five seconds. A slow phone can time out without holding up the rest of the group.
- WebSocket pings run every 3 seconds with a 4-second reply deadline. For SSE, the browser posts its stream ID to /api/heartbeat every 2.5 seconds. The server expires a stream after 8 seconds without a check-in.
- The server tracks each device separately. Closing one tab leaves the user's other connections online.
## Where the code lives
| Component | File | What it handles |
|---|---|---|
| Server | server/main.py | Routes, sessions and metrics |
| Messaging | protocols/core.py | Validation, routing and replay |
| Database | storage/protocol_store.py | History and delivery state |
| Interface | client/app.js | Conversations and status |
## Checking the demo
- /stats/ui refreshes every second and shows connections, traffic rates, errors and WebSocket round-trip times.
- /stats/protocols shows pending deliveries, retries and replays.
- The demo uses plain HTTP and WS. Use a trusted network and disposable credentials.
---
# From send to receipt
- Mariam can send to Omar while he is offline. An acknowledgement (ACK) tells her the server saved the message. Omar's browser confirms delivery separately.
## What each client sends
| Operation | WebSocket | REST with SSE |
|---|---|---|
| Connect | Upgrade at /ws | GET /sse |
| Send | JSON chat frame | POST /api/messages |
| Server reply | ACK on the socket | HTTP 201 or 200 on retry |
| Receive | JSON chat frame | SSE event with sequence ID |
| Confirm | received frame | POST /api/received |
| Recover | Reconnect and replay | EventSource reconnect |
- WebSocket carries JSON in both directions. Each REST send has its own HTTP reply. SSE pushes JSON in data fields, with the sequence as the event ID for reconnects.
- WebSocket example — {"type":"chat","id":"m1","recipient":"omar","body":"Hi"}
- The REST body omits type because the URL identifies the operation. JSON escapes quotes and line breaks. The optional ts records the client time in milliseconds.
## What happens if either phone loses its connection?
- The browser keeps an outbox. The server identifies the sender from the session, validates the target and limits the body to 4,000 characters.
- The server saves the message and its recipients in one SQLite transaction before it attempts delivery or sends the ACK.
- Retries reuse the same sender and id. The ACK returns the original seq with duplicate set to true. Reusing an id with a changed body or target raises a conflict.
- The ACK counts live pushes (delivered) and remaining recipients (queued). Omar confirms sequence numbers in received.seqs. A receipt reports delivery to Mariam if online.
- On reconnect, welcome identifies the store. The server replays unconfirmed messages. Omar's browser filters repeated sequences and confirms them again.
## Accounts and conversation history
- SQLite stores salted PBKDF2 password hashes and hashed session tokens. Login issues a random token. The server checks it against the username on connection.
- A second device loads sent and received messages from /history, merging by sender and ID per chat. History survives restarts but depends on the laptop's database file.
## Group chat
- The server checks membership, stores one message and tracks confirmations per member. A group ID keeps the chat separate. New members can see earlier history.
---
# How the two protocols performed
- On 13 December 2026 we ran Python 3.11.9 clients and a SQLite-backed server on one Windows laptop. Loopback excludes Wi-Fi distance and phone rendering. Body sizes exclude JSON and protocol overhead.
## How long did a single message take?
- Two clients exchanged 30 sequential 4-byte messages per protocol. One clock timed delivery and ACK from send. About 95% of deliveries finished within the p95 time.
| Protocol | Mean delivery | p95 delivery | Mean ACK |
|---|---|---|---|
| WebSocket | 20.87 ms | 25.64 ms | 21.27 ms |
| REST + SSE | 29.01 ms | 34.45 ms | 36.87 ms |
- WebSocket delivered a message 8.14 ms faster on average. It reused the open socket, while the REST client made a separate HTTP request for each send.
## What changed with more clients?
- Each client sent ten 1-byte messages to the next client in a ring. All 480 arrived across six runs. Throughput measures deliveries per second.
| Clients | WS msg/s | REST + SSE msg/s | WS p95 | REST + SSE p95 |
|---|---|---|---|---|
| 4 | 39.4 | 23.7 | 375 ms | 124 ms |
| 8 | 41.4 | 21.0 | 1,141 ms | 420 ms |
| 12 | 45.2 | 22.4 | 1,635 ms | 638 ms |
- At 12 clients, WebSocket (WS) delivered about twice as many messages per second, yet its p95 delay reached 1,635 ms. The WebSocket client could queue sends while the REST client waited for each response before sending again.
## How much time did group delivery add?
- Four clients exchanged 30 messages per case with 4-byte bodies. We timed the last arrival. A group requires three delivery records and pushes, so the slowest of three recipients determines its delay.
| Mean delivery | Direct | Group | Increase |
|---|---|---|---|
| WebSocket | 19.57 ms | 29.84 ms | 10.27 ms |
| REST + SSE | 37.62 ms | 70.83 ms | 33.21 ms |
## What happened after a disconnect?
- We tested offline replay, a disconnect during delivery and retries with the same ID. Each protocol delivered all 60 messages and received 60 confirmations. We saw no duplicates.
- Recovering 20 queued messages took 399 ms with WebSocket and 822 ms with REST + SSE, including login and reconnection.
- The raw results and charts are in benchmarks/results/.
