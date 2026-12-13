> Historical planning notes from before integration. For the running implementation and current test results see [the design report](design_document.md) and [revision summary](../output/pdf/member_summary.pdf).

# Accounts, Persistent Storage & Group Chat (Member 3)

These are the team's two **additional features**. The bullets below are ready to copy into the PDF.

## Files (`storage/`)
| File | Responsibility |
|---|---|
| `db.py` | SQLite file + schema, `transaction()` helper (commit or rollback, then close) |
| `auth.py` | register, login, logout, tokens, `authenticate()` used by the WebSocket |
| `messages.py` | message log with `seq`, de-duplication, `messages_for_user()` for history / sync |
| `groups.py` | create group, add member, membership queries |
| `delivery.py` | `handle_chat()`: validate → store → forward (1-to-1 or group fan-out) → ACK |
| `api.py` | REST routes `/register /login /logout /me /users /history /groups` |
| `errors.py` | `StorageError(message, status)`: one error type for REST and WebSocket |

## Database tables
- `users(username PK, pw_hash, salt, created_at)`
- `tokens(token_hash PK, username, created_at)`
- `chat_groups(id PK, name, created_by, created_at)`
- `group_members(group_id, username)`, with the pair as the primary key
- `messages(seq PK AUTOINCREMENT, client_id, sender, recipient|NULL, group_id|NULL, body, created_at)`
  - `UNIQUE(sender, client_id)`: the same message is never stored twice
  - `CHECK`: exactly one of `recipient` / `group_id` is set

## Feature 1: Registration + persistent storage
**What it does**
- Users register and log in with a username and password.
- Every message is saved in SQLite, so:
  - a second device that logs in sees the full history
  - restarting the server loses nothing

**How it works (main design decisions)**
- **Password hashing:** `hashlib.pbkdf2_hmac("sha256", password, salt, 200_000)`.
  - Each user gets a random 16-byte salt. Only the hash and the salt are stored.
  - Passwords are compared in constant time with `hmac.compare_digest`.
- **Login token:** a random `secrets.token_urlsafe(32)` token.
  - Only its SHA-256 is stored in the database.
  - The phone sends it as `Authorization: Bearer` (REST) or `?token=` (WebSocket / SSE).
  - The WebSocket is refused unless the token belongs to exactly the `user` in the URL. Nobody can join as someone else.
- **The sender comes from the login.** The server uses `conn.user` and ignores any `sender` field the client sends.
- **Store before ACK:** the message is committed to disk *before* the ACK goes out. An ACKed message survives a crash or restart.
- **Sequence numbers:** every stored message gets a growing `seq`.
  - The client asks `GET /history?since=<last seq>` and gets exactly what it missed.
  - `since=0` returns the full history for a new device.
- **De-duplication in the database:**
  - A re-sent `(sender, id)` is skipped by `ON CONFLICT DO NOTHING`.
  - The sender gets the same `seq` back (`duplicate: true`) and the message is not forwarded again.
  - This still works after a restart.
- **Event loop stays free:** database calls run in worker threads (`asyncio.to_thread`, and FastAPI's thread pool), so the server keeps serving other phones.

**Known limits**
- Tokens never expire. They are removed only by `/logout`.
- There is no password reset and no account deletion.
- SQLite allows one writer at a time. That is fine for a few phones, but not for thousands of users.
- Messages are stored in plain text on the laptop (there is no encryption at rest).
- The connection is HTTP, not HTTPS, so passwords and tokens cross the Wi-Fi unencrypted.

## Feature 2: Group chat
**What it does**
- A user creates a named group of two or more registered users and sends messages to it.
- Every member receives each message, including members who were offline (they get it when they come back).

**How it works (main design decision)**
- **One copy per group message**, not one copy per member.
  - The row has `group_id` set and `recipient = NULL`.
  - Who may read it is decided by `group_members` when the history is read.
- **Fan-out:** `delivery.py` loads the member list and calls Member 1's `manager.send_to_users(members)`.
  - The sender is left out, since their own screen already shows the message.
  - The sends run in parallel (`asyncio.gather`), each with a timeout, so one slow phone does not delay the rest.
- **Offline members:** they get the message from `/history?since=` when they come back.
  - Because sync uses `seq`, each missed message arrives **exactly once**.
- **Kept apart from 1-to-1 chats:** a group message carries `"group": <id>` and `"recipient": null`. The client files it under `group:<id>`, so it never appears in a one-to-one chat.
- **Permissions:** only members can post to a group or add people to it.
- **Live updates:** when a group is created or a member is added, online members get `{"type":"group_update"}`, so the group appears without a reload.

**Known limits**
- Members cannot leave or be removed. There are no admin roles.
- A member who is added later also sees the group's older messages.
- Group names do not need to be unique.

## Ideas for the performance section (additional-feature comparison)
- **Cost of persistence:**
  - Measure the round-trip time (ping vs. chat ACK) with the SQLite write, and without it (temporarily skip `save_message`).
  - Use 50+ messages and the same phone and distance for both.
- **Group fan-out latency:**
  - Measure the time from sending to the last member receiving, for groups of 2, 3 and 4 members.
  - Use 20+ messages per group size and present the results in a table.
