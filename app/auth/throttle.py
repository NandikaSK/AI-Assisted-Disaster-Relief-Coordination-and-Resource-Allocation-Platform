"""Short, process-local sign-in windows for a threaded application server."""
from collections import OrderedDict
from math import ceil
from threading import Lock
from time import monotonic


class LoginWindows:
    def __init__(self, limit=8, seconds=60, capacity=8192):
        self.limit = limit
        self.seconds = seconds
        self.capacity = capacity
        self.windows = OrderedDict()
        self.lock = Lock()

    def retry_after(self, peer, account):
        """Reserve an attempt or return the seconds until the window expires."""
        key = (peer, account)
        with self.lock:
            now = monotonic()
            while self.windows:
                _, (expires, _) = next(iter(self.windows.items()))
                if expires > now:
                    break
                self.windows.popitem(last=False)
            if key not in self.windows and len(self.windows) >= self.capacity:
                oldest, _ = next(iter(self.windows.values()))
                return max(1, ceil(oldest - now))
            expires, attempts = self.windows.get(key, (now + self.seconds, 0))
            if attempts >= self.limit:
                return max(1, ceil(expires - now))
            self.windows[key] = (expires, attempts + 1)
            return 0
