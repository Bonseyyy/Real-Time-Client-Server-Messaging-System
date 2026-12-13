# Real-time messaging on a LAN
A laptop hosts the chat service. Each phone runs a mobile web client and can choose either messaging protocol without leaving its conversations.
## Network and link layer
- Connect the laptop and phones to the same Wi-Fi network. The access point must allow traffic between devices. The operating system handles local address resolution and Wi-Fi frames.
- The server listens on all IPv4 interfaces at port 8000. A route lookup selects a local address for the printed URL and QR code. Check the Wi-Fi address if a VPN changes the route.
- The phone opens the laptop's address. FastAPI serves the web page, JavaScript and API from the same origin. The client needs no installation.
## Transport and concurrent clients
- TCP carries ordered bytes in both protocols. A WebSocket starts with an HTTP upgrade. Server-Sent Events (SSE) keep an HTTP response open while the client sends separate requests.
- One asyncio event loop manages connections. Each username maps to a set of devices. Concurrent sends let a group member receive a message while another device responds slowly.
- A five-second send timeout isolates stalled connections. WebSocket pings and SSE keepalives help detect dropped connections. Presence changes to offline when the final connection closes.
## Application components
| Component | Main files | Responsibility |
|---|---|---|
| Server | server/main.py | Routes, sessions and metrics |
| Messaging | protocols/core.py | Validation, routing and replay |
| Database | storage/protocol_store.py | History and delivery state |
| Interface | client/app.js | Conversations and status |
## Monitoring during the demo
- Open /stats/ui to watch active connections, traffic rates, errors and WebSocket round-trip times. The dashboard refreshes once per second.
- Check /stats/protocols for pending deliveries, retries and replay counts. The LAN demo uses plain HTTP and WS. Use a trusted network and disposable credentials.
---
# Protocols and reliable delivery
Both protocols use the same message fields. A phone using one protocol can send a message to a phone using the other.
## Application protocol comparison
| Operation | WebSocket | REST with SSE |
|---|---|---|
| Connect | Upgrade at /ws | Open GET /sse |
| Send | JSON chat frame | POST /api/messages |
| Server reply | ACK on the socket | HTTP 201 or 200 on retry |
| Receive | JSON chat frame | SSE data with sequence ID |
| Confirm | received frame | POST /api/received |
| Recover | Reconnect and replay | EventSource reconnect |
- WebSocket supports both directions on one connection. REST separates each send into a request and response. SSE supplies the push channel and a last-event cursor on reconnect.
- A chat carries an ID, recipient, body and optional timestamp. The server checks field types and a 4,000-character limit. It takes the sender from the authenticated session.
## From send to receipt
- The client saves an outgoing message locally. The server commits the message and recipient rows in one SQLite transaction before pushing it and returning an acknowledgement (ACK).
- A retry uses the same sender and ID. The server returns the stored sequence without another push. Reusing an ID with different content returns a conflict.
- A recipient confirms the sequence. Until confirmation the server can replay it on reconnect. The browser filters repeated sequences and merges history by sender and ID.
## Extra feature 1   Accounts and persistent history
- Registration stores a salted PBKDF2 password hash. Login issues a random token. SQLite stores the token hash and checks the username before accepting a connection.
- A new device reads sent and received messages through paged /history requests. The local interface keeps separate logs for each person and group.
## Extra feature 2   Group chat
- Members address a group by ID. The server checks membership and pushes one stored message to the other members, tracking each recipient separately.
- A group update refreshes the directory. New members can read earlier group history. A receipt from one member confirms only that member's delivery.
---
# Performance and comparison
Windows, Python 3.11.9, 13 December 2026. Clients and server ran on one laptop using loopback and a temporary SQLite database. Results exclude Wi-Fi and phone rendering time.
## 1    Direct delivery and acknowledgement latency
- Each protocol sent 30 messages, one at a time. A shared client clock measured send to receipt and send to server ACK. The 95th percentile (p95) shows slower deliveries.
| Protocol | Mean delivery | p95 delivery | Mean ACK |
|---|---|---|---|
| WebSocket | 20.87 ms | 25.64 ms | 21.27 ms |
| REST + SSE | 29.01 ms | 34.45 ms | 36.87 ms |
- WebSocket averaged 8.14 ms less delivery time. REST sends a separate HTTP request for each message, while WebSocket reuses the open channel.
## 2    Throughput and delay under load
- Each client sent 10 messages to the next client in a ring. All 480 arrived. Rates count delivered messages per second. WS means WebSocket and SSE includes REST.
| Clients | WS msg/s | SSE msg/s | WS p95 | SSE p95 |
|---|---|---|---|---|
| 4 | 39.4 | 23.7 | 375 ms | 124 ms |
| 8 | 41.4 | 21.0 | 1,141 ms | 420 ms |
| 12 | 45.2 | 22.4 | 1,635 ms | 638 ms |
- At 12 clients WebSocket delivered more messages per second but had longer delays. It can queue sends while REST waits for a response before the next send.
## 3    Extra feature comparison across four clients
- In a separate trial, each protocol sent 30 messages per case. Timing stopped when the last intended recipient received the message. Group delivery reached three peers.
| Mean delivery | Direct to one | Group of four | Increase |
|---|---|---|---|
| WebSocket | 19.57 ms | 29.84 ms | 10.27 ms |
| REST + SSE | 37.62 ms | 70.83 ms | 33.21 ms |
## 4    Recovery and duplicate handling
- Each protocol delivered and acknowledged 60 of 60 messages across offline replay, a mid-stream disconnect and same-ID retries. No duplicate deliveries were observed.
- Recovering 20 queued messages took 399 ms on WS and 822 ms on SSE, including login and reconnection. Raw tables and charts are in benchmarks/results/.
