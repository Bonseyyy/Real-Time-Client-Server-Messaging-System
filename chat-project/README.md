# Real-Time Client-Server Messaging System (CSEN 503)

Python (FastAPI + asyncio) server on a laptop; phones connect via a mobile web UI over the local Wi-Fi.

## Team and ownership
| Member | Area | Folder |
|---|---|---|
| Member 1 | Server, network and transport layer, metrics | `server/` |
| Member 2 | Application-layer protocols, reliability (ACK, dedup, offline sync) | `protocols/` |
| Member 3 | Accounts, SQLite database, group chat | `storage/` |
| Member 4 | Frontend, benchmarks, documentation | `client/`, `benchmarks/`, `docs/` |

## Run
```bash
pip install -r requirements.txt
cd server
python main.py
```
Open the printed LAN URL on a phone (same Wi-Fi). Stats dashboard: `/stats/ui`.

## Layout
```
server/      main.py, connection_manager.py, metrics.py, network_utils.py
protocols/   WebSocket + REST/SSE adapters, message schema   (Member 2)
storage/     db, auth, groups                                (Member 3)
client/      mobile web UI                                   (Member 4)
benchmarks/  latency / scalability scripts                   (Member 4)
docs/        design document (PDF source)
```

## Design document
See `docs/` (final 3-page PDF will be added here).
