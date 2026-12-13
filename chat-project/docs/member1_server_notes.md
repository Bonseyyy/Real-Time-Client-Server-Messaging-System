> Historical planning notes from before integration. For the running implementation and current test results see [the design report](design_document.md) and [revision summary](../output/pdf/member_summary.pdf).

# Server, Network & Transport Layer (Member 1)

## Setup
```bash
pip install fastapi "uvicorn[standard]" qrcode
cd server
python main.py
```
The console prints the LAN URL and a QR code. Open it on each phone (same Wi-Fi).

## Making phones able to connect
- **Windows:** allow Python through the firewall, or run (admin PowerShell):
  `netsh advfirewall firewall add rule name="Chat8000" dir=in action=allow protocol=TCP localport=8000`
- **macOS/Linux:** allow inbound TCP 8000 (`sudo ufw allow 8000/tcp`).
- Use the laptop's **LAN IP** (not `localhost`). Campus Wi-Fi may isolate clients ("AP isolation");
  if so, use a phone hotspot or a personal router for the demo.

## Quick test (no UI needed)
```bash
pip install websockets
python -m websockets ws://localhost:8000/ws?user=alice     # terminal 1
python -m websockets ws://localhost:8000/ws?user=bob       # terminal 2
# in bob's terminal type:
{"id":"1","type":"chat","recipient":"alice","body":"hi"}
```
Then open `http://<ip>:8000/stats/ui`.

## Design points (for the PDF)
- **Network/Link:** server bound to `0.0.0.0`; clients reach it through LAN IP; QR code for discovery.
- **Transport:** TCP (WebSocket handshake over HTTP/1.1 upgrade); asyncio event loop handles many connections in one thread.
- **Connection manager:** `user -> set[Connection]` (multi-device), protocol-agnostic `send_fn`.
- **Fault isolation:** every send is wrapped (timeout + try/except); a failing socket is removed alone; `finally` block guarantees cleanup.
- **Liveness:** WebSocket ping/pong every 20 s detects half-open connections.
- **Metrics:** active/peak connections, msgs/s and bytes/s (5 s sliding window), avg/p95 RTT, error count.

## Contract with teammates
| Teammate | What they use |
|---|---|
| Member 2 | `set_message_handler(fn)`, `manager.send_to_user / send_to_users`, `Connection(..., protocol="sse")` |
| Member 3 | replace `authenticate()`; `send_to_users` for group fan-out |
| Member 4 | send `{"type":"ping","ts":Date.now()}`; on `pong` send `{"type":"latency_report","rtt_ms":now-ts}`; read `/stats` for benchmarks |
