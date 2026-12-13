> Historical planning notes from before integration. For the running implementation and current test results see [the design report](design_document.md) and [revision summary](../output/pdf/member_summary.pdf).

# Frontend, Benchmarks & Documentation (Member 4)

Code: `client/` · `benchmarks/` · design document: `docs/design_document.md` → `docs/design_document.pdf`

## Setup
```bash
pip install -r requirements.txt
cd server && python main.py            # serves the UI at http://<laptop-IP>:8000/
```
Open the printed URL on each phone (same Wi-Fi), type a name, press **Join chat**.

```bash
pip install -r benchmarks/requirements.txt
python benchmarks/run_all.py           # starts its own server, runs everything, writes benchmarks/results/
pip install reportlab && python docs/build_pdf.py   # rebuild the PDF after editing design_document.md
```

## Client (`client/`)
- Plain HTML/CSS/JS, no build step; served by `server/main.py` at `/`.
- Uses only teammates' published interfaces: Member 2's `chat-transport.js` (both protocols, ACK, dedup, outbox retry,
  offline replay), Member 1's `/online` + `presence` + ping/`latency_report`, Member 3's REST API when present.
- **Adapts to the server mode** by reading `GET /stats/protocols`:
  - in-memory store (current `main.py`, storage not wired): name-only join, contacts from `/online` + presence, groups hidden;
  - SQLite store (once storage is wired): login/register, `/users`, groups (sent as `recipient: "group:<id>"`), `/history` sync.
- Features: WebSocket ⇄ REST+SSE switch at runtime, connection status, outbox counter, ✓ sent / ✓✓ delivered / failed,
  unread badges, last-message previews, live presence in the chat header, RTT display, local cache so reloads are instant.
- Safety: user text rendered with `textContent` only.

## Benchmarks (`benchmarks/`)
| Script | What it measures |
|---|---|
| `latency.py` | sender→recipient delivery and ACK round trip (mean/median/p95/p99), loss, duplicates |
| `scalability.py` | 5→100 concurrent clients in a ring: connect time, throughput, latency, loss |
| `reliability.py` | loss/duplicates when the recipient is offline, drops mid-stream, and when every message is retried with the same id |
| `plot_results.py` | `latency.png`, `scalability.png` from the CSVs |
| `run_all.py` | all of the above + `results/summary.md` |

All run against the **real** server (`mock_server.py` is not used for results). Use `--base http://<LAN-IP>:8000` from
another laptop/phone hotspot to include Wi-Fi effects.

## Verified end-to-end (10 Dec 2026, unchanged server/protocols/storage)
| Check | Result |
|---|---|
| Member 2 protocol test-suite | 59 / 59 passed |
| UI: alice (WebSocket) ↔ bob (REST+SSE) both directions | delivered, ✓✓ receipts shown |
| UI: bob logged out, alice sent 2 messages, bob rejoined | both replayed automatically, unread badge 2, no duplicates |
| UI: page reload | session, conversation and ticks restored |
| UI: live presence / RTT | header flips online↔offline; RTT 1-2 ms shown and recorded in `/stats` |
| Server counters after UI test | 4 stored, 2 live, 2 queued→replayed, 0 pending, 0 errors |
| Benchmarks (8,600 messages) | 0 lost, 0 duplicates on both protocols |

## Found while integrating (for teammates)
- **Members 1/3:** `storage/` is not yet wired into `server/main.py` (`authenticate()` is still the placeholder; Member 2's
  `messenger.set_store()` / `set_resolver()` are never called), so accounts, groups and persistence are inactive. Member 3's
  `delivery.handle_chat()` stores one row per message without per-recipient ack state, so the protocol layer's
  `MessageStore` interface (pending/received per recipient) still needs an adapter. The client switches to account mode
  automatically once `/stats/protocols` reports a `sqlite` store.
- Storage's `/register` and Member 2's REST/SSE use different username rules (3-32 chars `[A-Za-z0-9_.-]` vs any 1-64 chars).

## Known limits (be ready to explain)
- Benchmarks in the PDF were run on loopback; they measure server + protocol cost, not radio latency.
- SSE throughput saturates near ~950 msg/s at 100 clients (one HTTP request per message), WebSocket does not.
- Two browser tabs on the same laptop share `localStorage`, so the protocol choice is shared between them; on separate phones it is per device.
