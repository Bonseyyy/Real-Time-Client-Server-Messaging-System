# Changes by team responsibility
This review follows the four roles in the project README. It describes revisions to each area. Individual authorship and participation must be verified through GitHub history.
## Member 1    Server, network and metrics
- Connected the account and group routes before the static web client. WebSocket, SSE and messaging requests now check that the token belongs to the claimed user.
- Updated the WebSocket loop to recognize a closed connection and reject binary input without interrupting other users. Reduced request logging to keep session tokens out of routine logs.
- Demo check. Open /stats/ui and disconnect one phone while the other phones exchange messages. Watch the active connection count and traffic rates.
## Member 2    Protocols and recovery
- Connected both protocols to the same persistent delivery records. The sender gets the original sequence on retry. A conflicting message ID produces an error.
- Attached the original message ID to recipient errors so the client can mark a rejected message as failed. Forwarded group updates through the browser transport.
- Demo check. Send from WebSocket to REST + SSE, then reconnect the recipient and check that each message appears once.
## Member 3    Accounts, storage and groups
- Added storage/protocol_store.py to save one history entry and a separate delivery status for every recipient. The database identity and pending deliveries survive a restart.
- Checked registered recipients and group membership before delivery. Added a restart test covering separate member receipts, unauthorized access, history and logout.
- Demo check. Sign in from a second browser and compare history. A user outside the group should see none of its messages.
## Member 4    Client, benchmarks and documentation
- Removed the name-only login path. Fixed incomplete history after reload, live group updates and the desktop sidebar disappearing after opening a chat.
- Isolated local benchmarks from the chat database. Measured actual retry ACKs and compared direct delivery with three-recipient group delivery on both protocols.
- Rebuilt the design report using the integrated server measurements. The README includes startup commands and a five-minute rehearsal.
## Verification and remaining work
- Passed 60 Python tests, 13 JavaScript transport tests and an Edge browser check at three viewport widths. The reliability trials delivered 120 of 120 with no observed duplicates.
- Rehearse with four physical phones on the assessment Wi-Fi. Confirm the repository link and each member's commits, upload the design PDF and print it for the TA.
