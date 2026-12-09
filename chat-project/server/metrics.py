"""
metrics.py: real-time server metrics (Member 1).

Tracks everything the TA may ask to see on the monitoring page:
  * active / total connections (overall and per protocol)
  * messages and bytes in/out, plus messages-per-second rates
  * latency statistics (avg / p95) fed by client-reported RTT and server processing time
  * error and abnormal-disconnect counters

Everything runs on the asyncio event loop (single thread), so no locking is needed.
"""
import time
from collections import Counter, deque
from statistics import mean


class Metrics:
    RATE_WINDOW = 5.0  # seconds used to compute msgs/sec and bytes/sec

    def __init__(self) -> None:
        self.started_at = time.time()

        # connection counters
        self.active_connections = 0
        self.total_connections = 0
        self.peak_connections = 0
        self.active_by_protocol: Counter = Counter()
        self.disconnects = 0

        # traffic counters
        self.messages_in = 0
        self.messages_out = 0
        self.bytes_in = 0
        self.bytes_out = 0
        self.errors = 0

        # sliding windows: (timestamp, nbytes)
        self._in_window: deque = deque()
        self._out_window: deque = deque()

        # latency samples in milliseconds
        self._rtt: deque = deque(maxlen=1000)         # client-measured round trip (ping/pong)
        self._processing: deque = deque(maxlen=1000)  # server-side receive -> forward time

    # ---- connection events -------------------------------------------------
    def connection_opened(self, protocol: str) -> None:
        self.active_connections += 1
        self.total_connections += 1
        self.peak_connections = max(self.peak_connections, self.active_connections)
        self.active_by_protocol[protocol] += 1

    def connection_closed(self, protocol: str) -> None:
        self.active_connections = max(0, self.active_connections - 1)
        self.active_by_protocol[protocol] -= 1
        self.disconnects += 1

    # ---- traffic events ----------------------------------------------------
    def record_in(self, nbytes: int) -> None:
        self.messages_in += 1
        self.bytes_in += nbytes
        self._in_window.append((time.time(), nbytes))

    def record_out(self, nbytes: int) -> None:
        self.messages_out += 1
        self.bytes_out += nbytes
        self._out_window.append((time.time(), nbytes))

    def record_error(self) -> None:
        self.errors += 1

    def record_rtt(self, ms: float) -> None:
        self._rtt.append(ms)

    def record_processing(self, ms: float) -> None:
        self._processing.append(ms)

    # ---- reporting ---------------------------------------------------------
    def _rate(self, window: deque) -> tuple:
        """Return (msgs/sec, bytes/sec) over the last RATE_WINDOW seconds."""
        cutoff = time.time() - self.RATE_WINDOW
        while window and window[0][0] < cutoff:
            window.popleft()
        msgs = len(window)
        nbytes = sum(b for _, b in window)
        return msgs / self.RATE_WINDOW, nbytes / self.RATE_WINDOW

    @staticmethod
    def _summary(samples: deque) -> dict:
        if not samples:
            return {"count": 0, "avg_ms": None, "p95_ms": None, "max_ms": None}
        ordered = sorted(samples)
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
        return {
            "count": len(ordered),
            "avg_ms": round(mean(ordered), 2),
            "p95_ms": round(p95, 2),
            "max_ms": round(ordered[-1], 2),
        }

    def snapshot(self) -> dict:
        in_mps, in_bps = self._rate(self._in_window)
        out_mps, out_bps = self._rate(self._out_window)
        return {
            "uptime_s": round(time.time() - self.started_at, 1),
            "connections": {
                "active": self.active_connections,
                "peak": self.peak_connections,
                "total_ever": self.total_connections,
                "disconnects": self.disconnects,
                "by_protocol": {k: v for k, v in self.active_by_protocol.items() if v > 0},
            },
            "traffic": {
                "messages_in": self.messages_in,
                "messages_out": self.messages_out,
                "bytes_in": self.bytes_in,
                "bytes_out": self.bytes_out,
                "in_msgs_per_s": round(in_mps, 2),
                "out_msgs_per_s": round(out_mps, 2),
                "in_bytes_per_s": round(in_bps, 1),
                "out_bytes_per_s": round(out_bps, 1),
            },
            "latency": {
                "client_rtt": self._summary(self._rtt),
                "server_processing": self._summary(self._processing),
            },
            "errors": self.errors,
        }


# Single shared instance imported by every other module
metrics = Metrics()
