import threading
import time
from collections import deque


class Limiter:
    """Counts failures per key in a sliding window.

    shortcut: in-process memory, so counters are per gunicorn worker and reset on restart;
    move to Redis/DB if the app ever runs more than one worker.
    """

    MAX_KEYS = 10_000  # bound memory under a username-spraying attack

    def __init__(self, max_attempts=10, window=900, clock=time.monotonic):
        self.max_attempts, self.window, self.clock = max_attempts, window, clock
        self.hits = {}
        self.lock = threading.Lock()

    def _recent(self, key, now):
        q = self.hits.get(key)
        while q and q[0] <= now - self.window:
            q.popleft()
        return q

    def blocked(self, key):
        with self.lock:
            q = self._recent(key, self.clock())
            return bool(q) and len(q) >= self.max_attempts

    def fail(self, key):
        with self.lock:
            now = self.clock()
            if len(self.hits) > self.MAX_KEYS:
                for k in [k for k in self.hits if not self._recent(k, now)]:
                    del self.hits[k]
            self.hits.setdefault(key, deque()).append(now)

    def reset(self, key):
        with self.lock:
            self.hits.pop(key, None)
