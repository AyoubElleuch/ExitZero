from collections import deque


class SlidingWindowLimiter:
    def __init__(self, limit: int, window_s: float) -> None:
        if limit < 1 or window_s <= 0:
            raise ValueError("limit must be >= 1 and window_s must be > 0")
        self._limit = int(limit)
        self._window_s = float(window_s)
        self._events: dict[str, deque[float]] = {}

    def _evict(self, key: str, now: float) -> deque[float]:
        q = self._events.get(key)
        if q is None:
            q = deque()
            self._events[key] = q
        cutoff = float(now) - self._window_s
        while q and q[0] <= cutoff:
            q.popleft()
        return q

    def allow(self, key: str, now: float) -> bool:
        q = self._evict(key, now)
        if len(q) < self._limit:
            q.append(float(now))
            return True
        return False

    def count(self, key: str, now: float) -> int:
        q = self._events.get(key)
        if q is None:
            return 0
        cutoff = float(now) - self._window_s
        while q and q[0] <= cutoff:
            q.popleft()
        return len(q)
