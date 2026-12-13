"""Loopback-only wire test fixture. Never used by the chat server."""
import os
import sys
import tempfile
from pathlib import Path
import uvicorn

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "server"))
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["CHAT_DB_PATH"] = os.path.join(tmp, "wire.db")
        import main
        from protocols import InMemoryStore
        from protocols.core import default_resolver
        main.authenticate = lambda user, token: bool(user.strip())
        main.messenger.set_store(InMemoryStore())
        main.messenger.set_resolver(default_resolver)
        uvicorn.run(main.app, host="127.0.0.1", port=main.PORT, ws="websockets-sansio")
