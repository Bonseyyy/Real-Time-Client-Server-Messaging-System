# Real-Time Client-Server Messaging System (CSEN 503)

Python (FastAPI + asyncio) server on a laptop; phones connect via a mobile web UI over the local Wi-Fi.

## Team and ownership
| Member | Area | Folder |
|---|---|---|
| Member 1 | Server, network and transport layer, metrics | `server/` |
| Member 2 | Application-layer protocols, reliability (ACK, dedup, offline sync) | `protocols/` |
| Member 3 | Accounts, SQLite database, group chat | `storage/` |
| Member 4 | Frontend, benchmarks, documentation | `client/`, `benchmarks/`, `docs/` |

## Run on the laptop

Use Python 3.11+ from the project root. The revision was tested on Windows with Python 3.11.9.

```sh
python -m pip install -r requirements.txt
python server/main.py
```

Open the printed LAN URL from the phones on the same trusted Wi-Fi. Use the laptop's Wi-Fi IPv4 address if the QR code selects a VPN. Check /health and allow TCP 8000 on the private network if necessary. Use disposable credentials because HTTP and WS are unencrypted. Keep the SQLite database, logs and tokens out of Git. Set CHAT_DB_PATH to a local, non-synced database path if the folder is cloud-backed.

## Five-minute demo

Keep screens awake and rehearse on the actual hotspot. Enter inserts a line break. Tap Send or press Ctrl+Enter (Cmd+Enter on Mac) to send. Test Arabic, quotes, braces, pipes, backslashes, literal `\n` and `\t`, and real line breaks.

1. Register four users. Open /stats/ui on the laptop and check all four connections.
2. Select REST + SSE on one phone. Exchange direct messages both ways with a WebSocket user.
3. Create a group with the other three users. Send a message and verify separate direct and group logs.
4. Put one phone in airplane mode with Wi-Fi off. Keep others chatting. Watch the active count fall within about ten seconds. Send numbered direct and group messages, restore the network without touching the app and verify each arrives once in the correct chat. Repeat for both protocols.
5. Try a wrong password, sign in from a different browser to verify history, then restart the server with the same SQLite file. Check /stats/protocols for outstanding confirmations.

## Verification and reports

```sh
python -m pip install -r protocols/tests/requirements-test.txt -r benchmarks/requirements.txt reportlab
python -m pytest protocols/tests -q
node --experimental-eventsource protocols/tests/js_client_test.mjs
python benchmarks/run_all.py -n 30 --clients 4 8 12 -m 10 -r 20
python docs/build_pdf.py
```

Node with built-in WebSocket and EventSource is only needed for the JavaScript tests. Optional browser check on Windows with Edge installed, run `python -m pip install playwright` then `python benchmarks/browser_check.py`.

The wire tests use an isolated memory fixture. The account test starts the real server twice with one temporary database. Automatic benchmarks use a separate temporary database. Supplying --base writes test accounts to the selected server.

- [Three-page design report](docs/design_document.pdf) and [source](docs/design_document.md)
- [Measurements](benchmarks/results/summary.md) and [protocol reference](protocols/PROTOCOL.md)

The design report describes a dated run. Update the Markdown measurements before rebuilding after a new benchmark. Earlier member notes and the files directly under benchmarks/ describe the original prototype. Use benchmarks/results/ for the integrated application.
